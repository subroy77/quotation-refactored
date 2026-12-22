"""Ring 3B Use Case: Frozen Proposal Issuance Seal & Won-PO Reconciliation (`issue_frozen_quote_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` inline PDF/DOCX rendering, `0` tenant/brand/country literals).
Enforces:
- Entra RS256 step-up freshness (`0..900s`), fail-closed JWT revocation checks, and 3-Axis Product Poset
  authority dominance (`compute_effective_authority_vector_v1`) with distinct-OID countersigning on escalations
- Causal read-your-writes stale-screen LSN fence (`WalLsn.parse(client_view_lsn) >= WalLsn.parse(committed_wal_lsn)`)
- `< 2 ms` Hybrid Commit-Time Epoch Fence (`evaluate_hybrid_quote_commit_epoch_fence`) on `ISSUE_FROZEN_OFFER`
  and `RECONCILE_PURCHASE_ORDER`
- Bilateral deviation schedule compilation (`compile_bilateral_deviation_schedule`), RFI deduplication
  (`synthesize_consolidated_rfi_questions`), and Two-Pass Pre-Issuance Release Gate
  (`evaluate_pre_commit_release_gate` + `evaluate_post_render_byte_release_gate`)
- Canonical 10-Tuple `CryptographicReproducibilityVector`, Beat-6 `GuardrailCommitGrant`, `FrozenQuoteSnapshot`,
  and asynchronous `ProposalRenderOutboxRequest` commit via `DemandQuoteCaseRepositoryPort`
- P1..P4 Purchase Order reconciliation (`evaluate_po_reconciliation_hyperedges`) + anti-autophagy slot filter
  (`filter_episodic_anti_autophagy_eligible_slots`) + independent `ReadAuditEventPort` logging
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import re
import time
from uuid import UUID, uuid4

from src.core.contexts.intake_triage.aggregates import AirlockDisposition
from src.core.contexts.proposal_closure.bilateral_deviation_compiler import (
    EngineerOverrideDeviationInput,
    compile_bilateral_deviation_schedule,
)
from src.core.contexts.proposal_closure.rfi_pack_synthesizer import (
    RfiCandidateGap,
    synthesize_consolidated_rfi_questions,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.demand_quote_case_repository_port import (
    DemandQuoteCaseRepositoryPort,
    FrozenQuoteIssuanceReceipt,
    ProposalRenderOutboxRequest,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandCalibrationRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    AuthorityApprovalPinCommand,
)
from src.core.shared_kernel.demand.demand_copilot_enums import TurnExecutionStatus
from src.core.shared_kernel.demand.demand_glassbox_models import (
    EvidenceSourceKind,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
    QuoteCommitTransitionKind,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    OverridePrecedenceRank,
    REQUIRED_SAFETY_ESCALATED_ISSUANCE_AUTHORITY,
    REQUIRED_STANDARD_ISSUANCE_AUTHORITY,
    REQUIRED_STATUTORY_WAIVER_ISSUANCE_AUTHORITY,
    StepUpPrincipalAttestation,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
    compute_effective_authority_vector_v1,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    OverridePromotionScope,
    PoCommercialSeverabilityMode,
    PoReconciliationHyperedgeResult,
    PoReconciliationVerdictKind,
    QuoteOverrideReasonKind,
    evaluate_po_reconciliation_hyperedges,
    filter_episodic_anti_autophagy_eligible_slots,
)
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    TenantId,
    WalLsn,
)
from src.core.shared_kernel.proposal_release_contracts import (
    BilateralDeviationEntry,
    PreIssuanceReleaseGateReport,
    SoRKycProfile,
    TaxIdValidationRule,
    TaxRegimeDetermination,
    WarrantyClauseSelection,
)
from src.core.shared_kernel.schedule_quotient_models import VerbalSalesAssertionReceipt
from src.core.shared_kernel.supply.supply_triage_contracts import DirectWakeupJobKind
from src.core.shared_kernel.frozen_snapshot_signing import (
    build_demand_frozen_snapshot_signable_bytes,
    compute_sql_060_worm_row_chain_sha256,
)
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    build_lifted_envelope_worm_blob_uri,
    canonicalize_jcs_bytes,
    compute_reproducibility_vector_jcs_sha256,
    compute_worm_row_chain_sha256,
)
from src.core.systems.bitemporal_epoch_switchgear import (
    QuoteLineActiveEpochCheck,
    evaluate_hybrid_quote_commit_epoch_fence,
)
from src.core.systems.epistemic_glassbox_compiler import EpistemicGlassboxCompiler
from src.core.systems.proposal_release_gate_engine import (
    evaluate_post_render_byte_release_gate,
    evaluate_pre_commit_release_gate,
)
from src.core.systems.quotation_lifecycle_engine import (
    HarelLifecycleStatechart,
    LifecycleStage,
    LifecycleTransitionError,
)
from src.core.systems.specification_compliance_engine import DeonticComplianceVerdict

from src.core.ports.driven.demand_use_case_extension_ports import (
    DEFAULT_CALIBRATION_MAP_SHA256,
    DEFAULT_TEMPLATE_PACK_SHA256,
    DemandTriageAndReleaseClosurePort,
    IssuanceReleaseContextReadPort,
    PoReconciliationEvidenceContext,
    QuoteIssuanceReleaseContext,
)

_HEX40_RE = re.compile(r"\A[0-9a-f]{40}\Z", re.ASCII)
_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
DEFAULT_KERNEL_GIT_SHA: str = "0" * 40
DEMAND_SANITIZED_STAGING_CONTAINER: str = "demand-rfq-sanitized"


# Pin kinds whose countersign is restricted to a safety approver
# (`QuotationCopilotUseCase.countersign_authority_pin_async`). Only these may stand in for a
# safety-approver countersignature at issuance.
_SAFETY_APPROVER_COUNTERSIGNED_PIN_KINDS: frozenset[str] = frozenset(
    {"SAFETY_WAIVER_PIN", "STATUTORY_DEVIATION_PIN", "STATUTORY_WAIVER_PIN"}
)

_ISSUANCE_RENDER_EVENT_TYPE = "PROPOSAL_BUNDLE_RENDER_REQUESTED"


_PLACEHOLDER_COUNTRY_ISO2: str = "ZZ"


def _default_kyc_profile() -> SoRKycProfile:
    return SoRKycProfile(
        legal_entity_name="TENANT_LEGAL_ENTITY_SOR",
        registered_address_lines=("REGISTERED_OFFICE_LINE_1",),
        home_country_iso2="ZZ",
        home_subdivision_code="SUB-01",
        tax_registrations=(),
        bank_mandate_reference="MANDATE-REF-DEFAULT",
        statutory_cert_refs=(),
    )


def _default_tax_regime() -> TaxRegimeDetermination:
    return TaxRegimeDetermination(
        seller_country_iso2="ZZ",
        seller_subdivision_code="SUB-01",
        bill_to_country_iso2="ZZ",
        bill_to_subdivision_code="SUB-01",
        routed_regime_code="DOMESTIC_INTRA_SUBDIVISION",
        rendered_tax_clause_text="Applicable domestic intra-subdivision tax extra as per prevailing law.",
    )


def _default_warranty_selections(scopes: frozenset[str]) -> tuple[WarrantyClauseSelection, ...]:
    selections: list[WarrantyClauseSelection] = []
    for scope_code in sorted(s.strip().upper() for s in scopes if s.strip()):
        if scope_code == "OUT_OF_SCOPE_REGRET":
            continue
        is_rma = scope_code == "FOREIGN_RMA_REPAIR"
        selections.append(
            WarrantyClauseSelection(
                scope_disposition_code=scope_code,
                warranty_clause_code=f"WARRANTY-{scope_code}",
                warranty_duration_days=90 if is_rma else 365,
                return_to_base_required=is_rma,
                rendered_clause_text=(
                    "Return-to-base workmanship warranty on repaired sub-assemblies."
                    if is_rma
                    else "Standard manufacturing defect warranty from date of dispatch."
                ),
                aligned_certificate_clause_text="Standard material and test certificates included.",
            )
        )
    return tuple(selections)


def _build_default_lines_from_pin(
    epoch_pin: HybridEpochDependencyPin,
) -> tuple[tuple[QuoteLineActiveEpochCheck, ...], tuple[tuple[int, FamilyLeafDependencyDigest], ...]]:
    checks: list[QuoteLineActiveEpochCheck] = []
    digests: list[tuple[int, FamilyLeafDependencyDigest]] = []
    for idx, leaf in enumerate(epoch_pin.family_leaf_digests, start=1):
        checks.append(
            QuoteLineActiveEpochCheck(
                line_number=idx,
                tag_number=f"TAG-{idx:03d}",
                family_code=leaf.family_code,
                selected_option_tokens=(leaf.variant_partition_key,),
            )
        )
        digests.append((idx, leaf))
    return tuple(checks), tuple(digests)


class IssueFrozenQuoteUseCase:
    """Async use case sealing immutable Stage S8 WORM offers and reconciling won Purchase Orders."""

    def __init__(
        self,
        *,
        case_repository: DemandQuoteCaseRepositoryPort,
        worm_notary: GovernanceWormNotaryPort,
        calibration_repository: DemandCalibrationRepositoryPort | None = None,
        release_context_port: IssuanceReleaseContextReadPort | None = None,
        triage_closure_port: DemandTriageAndReleaseClosurePort | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        read_audit_port: ReadAuditEventPort | None = None,
        glassbox_compiler: EpistemicGlassboxCompiler | None = None,
        job_wakeup_port: DirectCatalogJobWakeupPort | None = None,
        compress_envelope_fn: Callable[[bytes], bytes] | None = None,
        kernel_git_sha: str = DEFAULT_KERNEL_GIT_SHA,
        default_fencing_token: int = 1,
    ) -> None:
        clean_sha = kernel_git_sha.strip().lower()
        if not _HEX40_RE.fullmatch(clean_sha):
            raise ValueError("KERNEL_GIT_SHA_MUST_BE_40_LOWER_HEX")
        if (
            isinstance(default_fencing_token, bool)
            or not isinstance(default_fencing_token, int)
            or default_fencing_token < 1
        ):
            raise ValueError("DEFAULT_FENCING_TOKEN_MUST_BE_POSITIVE_INT")
        self._case_repository = case_repository
        self._worm_notary = worm_notary
        self._calibration_repository = calibration_repository
        self._release_context_port = release_context_port
        if triage_closure_port is not None:
            self._triage_closure_port: DemandTriageAndReleaseClosurePort | None = triage_closure_port
        elif isinstance(release_context_port, DemandTriageAndReleaseClosurePort):
            self._triage_closure_port = release_context_port
        else:
            self._triage_closure_port = None
        self._blob_vault = blob_vault
        self._read_audit_port = read_audit_port
        self._glassbox_compiler = glassbox_compiler or EpistemicGlassboxCompiler()
        self._job_wakeup_port = job_wakeup_port
        self._compress_envelope_fn = compress_envelope_fn
        self._kernel_git_sha = clean_sha
        self._default_fencing_token = default_fencing_token

    @staticmethod
    def _assert_issuance_principal(principal: AuthenticatedPrincipal) -> None:
        if not principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS):
            raise PermissionError("FROZEN_ISSUANCE_REQUIRES_AUTHOR_AND_REVIEW_QUOTATIONS")
        if (
            isinstance(principal.auth_age_seconds, bool)
            or principal.auth_age_seconds < 0
            or principal.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
        ):
            raise StepUpReauthRequiredError("FROZEN_ISSUANCE_STEP_UP_EXPIRED_GT_900S")

    @staticmethod
    def verify_rendered_proposal_bytes_gate(
        *,
        quote_case_uuid: UUID,
        revision_label: str,
        quote_reference_no: str,
        projected_text_surfaces: tuple[tuple[str, str], ...],
        suppress_local_agent_footer: bool,
        local_agent_forbidden_tokens: tuple[str, ...],
        kyc_profile: SoRKycProfile,
        tax_validation_rules: tuple[TaxIdValidationRule, ...],
        forbidden_internal_leak_tokens: tuple[str, ...],
        currency_family_patterns: tuple[tuple[str, str], ...],
        pricing_in_scope: bool,
        expected_tag_quantities: tuple[tuple[str, Decimal], ...],
        extracted_rendered_tag_quantities: tuple[tuple[str, Decimal], ...],
        deviations: tuple[BilateralDeviationEntry, ...],
        require_explicit_deviation_table_copy: bool,
        rendered_deviation_sheet_ids: frozenset[str],
    ) -> PreIssuanceReleaseGateReport:
        """Pass-2 deterministic byte/text surface release gate executed by async renderer before WORM upload."""
        return evaluate_post_render_byte_release_gate(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            quote_reference_no=quote_reference_no,
            projected_text_surfaces=projected_text_surfaces,
            suppress_local_agent_footer=suppress_local_agent_footer,
            local_agent_forbidden_tokens=local_agent_forbidden_tokens,
            kyc_profile=kyc_profile,
            tax_validation_rules=tax_validation_rules,
            forbidden_internal_leak_tokens=forbidden_internal_leak_tokens,
            currency_family_patterns=currency_family_patterns,
            pricing_in_scope=pricing_in_scope,
            expected_tag_quantities=expected_tag_quantities,
            extracted_rendered_tag_quantities=extracted_rendered_tag_quantities,
            deviations=deviations,
            require_explicit_deviation_table_copy=require_explicit_deviation_table_copy,
            rendered_deviation_sheet_ids=rendered_deviation_sheet_ids,
        )

    async def issue_frozen_quote_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        client_view_lsn: str,
        approval_pins: tuple[AuthorityApprovalPinCommand, ...],
        idempotency_key: str | None = None,
        expected_preemption_epoch: int | None = None,
        countersigner_attestation: StepUpPrincipalAttestation | None = None,
    ) -> FrozenQuoteIssuanceReceipt:
        """Verify authority poset, LSN fence, epoch fence & Pass-1 release gate; seal WORM + enqueue render outbox."""
        self._assert_issuance_principal(principal)
        for pin in approval_pins:
            if not pin.revocation_checked_fail_closed:
                raise PermissionError("APPROVAL_PIN_REVOCATION_CHECK_REQUIRED")
            if pin.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS:
                raise StepUpReauthRequiredError("APPROVAL_PIN_STEP_UP_EXPIRED")

        parsed_client_lsn = WalLsn.parse(client_view_lsn)
        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")
        if snap.epoch_pin is None:
            raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")

        occ_mismatch = snap.v_live != expected_v_live or snap.turn_seq != expected_turn_seq
        if occ_mismatch:
            # A retry of an issuance that already went through sees the advanced case state.
            # A revision is frozen at most once, so if its frozen snapshot was sealed from exactly
            # the state this request expected, this request is asking for that issuance and gets
            # its receipt back instead of a version conflict (with or without an idempotency key).
            prior = await self._case_repository.load_frozen_quote_issuance_receipt_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                committed_turn_seq=expected_turn_seq + 1,
                outbox_event_type=_ISSUANCE_RENDER_EVENT_TYPE,
            )
            if prior is not None and prior.v_live_sealed == expected_v_live.bump_slot("v_proposal"):
                return prior
        if expected_preemption_epoch is not None and expected_preemption_epoch != snap.preemption_epoch:
            raise ValueError("PREEMPTION_EPOCH_MISMATCH_ON_ISSUANCE")
        if occ_mismatch:
            raise ValueError("OCC_VERSION_OR_TURN_MISMATCH_ON_ISSUANCE")

        committed_lsn = WalLsn.parse(snap.committed_wal_lsn)
        if parsed_client_lsn < committed_lsn:
            raise ValueError(
                f"STALE_SCREEN_LSN_FENCE:client_view_lsn={parsed_client_lsn.canonical_str}<"
                f"committed_wal_lsn={committed_lsn.canonical_str}"
            )

        if self._triage_closure_port is not None:
            pins_snap = await self._triage_closure_port.list_authority_pins_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
            )
            pins_by_id: dict[UUID, AuthorityApprovalPinCommand] = {p.pin_id: p for p in approval_pins}
            candidate_countersigner: StepUpPrincipalAttestation | None = countersigner_attestation
            for ratified_pin in pins_snap.pins:
                if ratified_pin.pin_status != "RATIFIED_ACTIVE":
                    continue
                upper_kind = ratified_pin.pin_kind.upper()
                is_t0_kind = any(tok in upper_kind for tok in ("SAFETY", "STATUTORY", "WAIVER"))
                server_rank = (
                    OverridePrecedenceRank.T0_SAFETY_PHYSICS_INVARIANT
                    if is_t0_kind
                    else OverridePrecedenceRank.HUMAN_LOCKED_OVERRIDE
                )
                pins_by_id[ratified_pin.pin_id] = AuthorityApprovalPinCommand(
                    pin_id=ratified_pin.pin_id,
                    pin_kind=ratified_pin.pin_kind,
                    precedence_rank=server_rank,
                    target_spec_group_id=ratified_pin.target_spec_group_id,
                    premise_constraint_hash=ratified_pin.premise_constraint_hash,
                    rationale_text=ratified_pin.rationale_text,
                    auth_age_seconds=(
                        max(0, int(ratified_pin.countersigner_auth_age_seconds))
                        if ratified_pin.countersigner_auth_age_seconds is not None
                        else 0
                    ),
                    token_uti_sha256=(
                        ratified_pin.countersigner_token_uti_sha256
                        or hashlib.sha256(
                            f"ratified-pin:{ratified_pin.pin_id}:{ratified_pin.worm_event_id or ''}".encode(
                                "utf-8"
                            )
                        ).hexdigest()
                    ),
                    revocation_checked_fail_closed=True,
                )
                # A countersigner is inferred only from a pin that a safety approver had to
                # countersign, and only when the step-up age of that countersign was recorded.
                # Any other pin proves nothing about the countersigner's role or freshness.
                if (
                    candidate_countersigner is None
                    and ratified_pin.pin_kind in _SAFETY_APPROVER_COUNTERSIGNED_PIN_KINDS
                    and ratified_pin.countersigner_oid is not None
                    and ratified_pin.countersigner_oid != principal.entra_oid
                    and ratified_pin.countersigner_auth_age_seconds is not None
                ):
                    candidate_countersigner = StepUpPrincipalAttestation(
                        tenant_id=principal.tenant_id,
                        entra_tid=principal.entra_tid,
                        entra_oid=ratified_pin.countersigner_oid,
                        auth_scheme=principal.auth_mode,
                        token_uti_sha256=(
                            ratified_pin.countersigner_token_uti_sha256
                            or hashlib.sha256(
                                f"ratified-pin-countersign:{ratified_pin.pin_id}:{ratified_pin.countersigner_oid}:{ratified_pin.worm_event_id or ''}".encode(
                                    "utf-8"
                                )
                            ).hexdigest()
                        ),
                        auth_age_seconds=max(0, int(ratified_pin.countersigner_auth_age_seconds)),
                        effective_roles=(SystemRole.SAFETY_APPROVER,),
                        revocation_checked_fail_closed=True,
                    )
            approval_pins = tuple(pins_by_id.values())
            countersigner_attestation = candidate_countersigner

        if self._release_context_port is not None:
            release_ctx = await self._release_context_port.load_issuance_release_context_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
            )
        else:
            default_lines, default_digests = _build_default_lines_from_pin(snap.epoch_pin)
            release_ctx = QuoteIssuanceReleaseContext(
                active_tenant_activation_seq=snap.epoch_pin.pinned_activation_seq,
                line_checks=default_lines,
                line_leaf_digests=default_digests,
            )
        # A binding offer is never sealed on placeholder legal-entity or tax data.
        if release_ctx.kyc_profile is None or release_ctx.tax_regime is None:
            missing = ",".join(
                name
                for name, value in (
                    ("KYC_PROFILE", release_ctx.kyc_profile),
                    ("TAX_REGIME", release_ctx.tax_regime),
                )
                if value is None
            )
            raise PermissionError(f"PRE_COMMIT_RELEASE_GATE_BLOCKED:MISSING_SYSTEM_OF_RECORD:{missing}")
        # `ZZ` is the filler the release-context adapter writes when tenant settings carry no
        # home country; it marks an incomplete legal-entity record, not a real jurisdiction.
        if release_ctx.kyc_profile.home_country_iso2.strip().upper() in ("", _PLACEHOLDER_COUNTRY_ISO2):
            raise PermissionError(
                "PRE_COMMIT_RELEASE_GATE_BLOCKED:MISSING_SYSTEM_OF_RECORD:KYC_HOME_COUNTRY"
            )

        prior_env = snap.latest_glassbox_envelope
        has_blocking_radar = bool(
            prior_env is not None
            and any(item.blocks_frozen_issuance for item in prior_env.blind_spot_radar)
        )
        has_t0_pin = any(
            pin.precedence_rank is OverridePrecedenceRank.T0_SAFETY_PHYSICS_INVARIANT
            for pin in approval_pins
        )
        requires_statutory_waiver = release_ctx.requires_statutory_waiver or has_t0_pin
        requires_safety_escalation = (
            release_ctx.requires_safety_escalation
            or requires_statutory_waiver
            or has_blocking_radar
        )

        proposer_token_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        proposer_attestation = StepUpPrincipalAttestation(
            tenant_id=principal.tenant_id,
            entra_tid=principal.entra_tid,
            entra_oid=principal.entra_oid,
            auth_scheme=principal.auth_mode,
            token_uti_sha256=proposer_token_sha,
            auth_age_seconds=principal.auth_age_seconds,
            effective_roles=tuple(sorted(principal.effective_roles, key=lambda r: r.value)),
            revocation_checked_fail_closed=True,
        )
        effective_authority = compute_effective_authority_vector_v1(
            proposer_attestation,
            countersigner_attestation,
            requires_safety_escalation=requires_safety_escalation,
        )
        if requires_statutory_waiver:
            required_authority = REQUIRED_STATUTORY_WAIVER_ISSUANCE_AUTHORITY
        elif requires_safety_escalation:
            required_authority = REQUIRED_SAFETY_ESCALATED_ISSUANCE_AUTHORITY
        else:
            required_authority = REQUIRED_STANDARD_ISSUANCE_AUTHORITY

        if not effective_authority.dominates_or_equals(required_authority):
            raise PermissionError(
                f"INSUFFICIENT_THREE_AXIS_ISSUANCE_AUTHORITY:"
                f"effective=({effective_authority.tech_rank},{effective_authority.comm_rank},{effective_authority.legal_rank}),"
                f"required=({required_authority.tech_rank},{required_authority.comm_rank},{required_authority.legal_rank})"
            )

        fence_verdict = evaluate_hybrid_quote_commit_epoch_fence(
            quote_pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
            active_tenant_activation_seq=release_ctx.active_tenant_activation_seq,
            lines=release_ctx.line_checks,
            line_leaf_digests=release_ctx.line_leaf_digests,
            pinned_epoch_is_revoked=snap.epoch_pin.pinned_epoch_is_revoked,
            transition_kind=QuoteCommitTransitionKind.ISSUE_FROZEN_OFFER,
            quote_validity_expired=release_ctx.quote_validity_expired,
            recalled_families=release_ctx.recalled_families,
            recalled_family_tokens=release_ctx.recalled_family_tokens,
            recalled_family_leaf_digests=release_ctx.recalled_family_leaf_digests,
            discontinued_families=release_ctx.discontinued_families,
            supersession_remedy_pairs=release_ctx.supersession_remedy_pairs,
        )
        if not fence_verdict.export_commit_allowed:
            raise PermissionError(
                f"ISSUANCE_EPOCH_FENCE_BLOCKED:{fence_verdict.http_error_code or 'EPOCH_FENCE_DENIED'}:"
                f"blocked_lines={fence_verdict.blocked_line_numbers}"
            )

        deviations = compile_bilateral_deviation_schedule(
            override_inputs=release_ctx.override_inputs,
            compliance_verdicts=release_ctx.compliance_verdicts,
            verbal_assertions=release_ctx.verbal_assertions,
            require_buyer_schedule_copy=release_ctx.require_explicit_deviation_table_copy,
        )
        rfi_questions = (
            synthesize_consolidated_rfi_questions(release_ctx.rfi_candidates)
            if release_ctx.rfi_candidates
            else ()
        )

        kyc_profile = release_ctx.kyc_profile
        tax_regime = release_ctx.tax_regime
        warranty_selections = (
            release_ctx.warranty_selections
            if release_ctx.warranty_selections
            else _default_warranty_selections(release_ctx.line_scope_dispositions)
        )
        mirrored_ids = release_ctx.buyer_schedule_mirrored_deviation_ids
        if not release_ctx.require_explicit_deviation_table_copy and not mirrored_ids:
            mirrored_ids = frozenset(dev.deviation_id for dev in deviations)

        gate_report = evaluate_pre_commit_release_gate(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            deviations=deviations,
            require_explicit_deviation_table_copy=release_ctx.require_explicit_deviation_table_copy,
            buyer_schedule_mirrored_deviation_ids=mirrored_ids,
            line_scope_dispositions=release_ctx.line_scope_dispositions,
            warranty_selections=warranty_selections,
            tax_regime=tax_regime,
            suppress_local_agent_footer=release_ctx.suppress_local_agent_footer,
            local_agent_footer_scheduled=release_ctx.local_agent_footer_scheduled,
            kyc_profile=kyc_profile,
            tax_validation_rules=release_ctx.tax_validation_rules,
            expected_tag_quantities=release_ctx.expected_tag_quantities,
            compiled_tag_quantities=release_ctx.compiled_tag_quantities,
        )
        if not gate_report.is_issuable:
            blocker_rules = ",".join(
                f.rule_id for f in gate_report.findings if f.severity.value == "RED_BLOCKER"
            )
            raise PermissionError(f"PRE_COMMIT_RELEASE_GATE_BLOCKED:{blocker_rules}")

        calibration_map_sha256 = DEFAULT_CALIBRATION_MAP_SHA256
        if self._calibration_repository is not None:
            active_cal = await self._calibration_repository.get_latest_active_calibration_map_ro_async(
                tenant_id=principal.tenant_id,
                model_slot_name=release_ctx.model_slot_name,
                model_weight_epoch=release_ctx.model_weight_epoch,
            )
            if active_cal is not None:
                calibration_map_sha256 = active_cal.calibration_map_sha256

        v_live_sealed = expected_v_live.bump_slot("v_proposal")
        quote_ref_no = (
            release_ctx.quote_reference_no.strip()
            if release_ctx.quote_reference_no and release_ctx.quote_reference_no.strip()
            else f"{snap.external_case_ref}-{revision_label}"
        )

        lifted_envelope_payload = {
            "quote_case_uuid": str(quote_case_uuid),
            "revision_label": revision_label,
            "quote_reference_no": quote_ref_no,
            "v_live_sealed": list(v_live_sealed.as_tuple()),
            "pinned_epoch_sha256": snap.epoch_pin.pinned_epoch_sha256,
            "pinned_activation_seq": snap.epoch_pin.pinned_activation_seq,
            "release_gate_report_sha256": gate_report.report_sha256,
            "deviations": [
                {
                    "deviation_id": dev.deviation_id,
                    "source_origin": dev.source_origin,
                    "buyer_clause_reference": dev.buyer_clause_reference,
                    "offered_deviation_statement": dev.offered_deviation_statement,
                }
                for dev in deviations
            ],
            "open_rfi_codes": [q.rfi_code for q in rfi_questions],
            "tax_regime_code": tax_regime.routed_regime_code,
            "warranty_clause_codes": [w.warranty_clause_code for w in warranty_selections],
        }
        lifted_envelope_bytes = canonicalize_jcs_bytes(lifted_envelope_payload)
        lifted_envelope_sha256 = hashlib.sha256(lifted_envelope_bytes).hexdigest()

        lifted_blob_uri = build_lifted_envelope_worm_blob_uri(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            envelope_sha256=lifted_envelope_sha256,
        )
        # Option A (least-privilege rbacWorkbenchDemandOffers Reader-only RBAC):
        # Stage the lifted envelope in demand-rfq-sanitized (where gateway has Contributor RBAC);
        # demand-rfq-job compresses to zstd and WORM-locks into demand-issued-worm-offers.
        staged_blob_key = (
            f"{str(principal.tenant_id).lower()}/offers_staging/"
            f"{str(quote_case_uuid).lower()}/{revision_label}/"
            f"lifted_envelope-{lifted_envelope_sha256}.json.zst"
        )
        staged_blob_uri = f"blob://{DEMAND_SANITIZED_STAGING_CONTAINER}/{staged_blob_key}"
        if self._blob_vault is not None:
            staged_bytes = (
                self._compress_envelope_fn(lifted_envelope_bytes)
                if self._compress_envelope_fn is not None
                else lifted_envelope_bytes
            )
            staged_ct = "application/zstd" if self._compress_envelope_fn is not None else "application/json"
            await self._blob_vault.put_claim_check_blob(
                container_name=DEMAND_SANITIZED_STAGING_CONTAINER,
                content_bytes=staged_bytes,
                content_type=staged_ct,
                blob_name_override=staged_blob_key,
                tenant_id=principal.tenant_id,
            )

        demand_evidence_root = (
            release_ctx.demand_evidence_merkle_root
            if release_ctx.demand_evidence_merkle_root
            and _HEX64_RE.fullmatch(release_ctx.demand_evidence_merkle_root)
            else hashlib.sha256(
                canonicalize_jcs_bytes(
                    {
                        "citations": [
                            c.document_id
                            for c in (prior_env.causal_citations if prior_env is not None else ())
                        ],
                        "quote_case_uuid": str(quote_case_uuid),
                        "revision_label": revision_label,
                    }
                )
            ).hexdigest()
        )
        compliance_scope_sha = (
            release_ctx.compliance_and_scope_envelope_sha256
            if release_ctx.compliance_and_scope_envelope_sha256
            and _HEX64_RE.fullmatch(release_ctx.compliance_and_scope_envelope_sha256)
            else gate_report.report_sha256
        )
        authority_chain_sha = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "approval_pin_ids": [str(pin.pin_id) for pin in approval_pins],
                    "countersigner_oid": (
                        str(countersigner_attestation.entra_oid)
                        if countersigner_attestation is not None
                        else None
                    ),
                    "effective_authority": [
                        effective_authority.tech_rank,
                        effective_authority.comm_rank,
                        effective_authority.legal_rank,
                    ],
                    "proposer_oid": str(principal.entra_oid),
                    "proposer_token_uti_sha256": proposer_token_sha,
                }
            )
        ).hexdigest()

        next_turn_seq = expected_turn_seq + 1
        repro_vector = CryptographicReproducibilityVector(
            kernel_git_sha=self._kernel_git_sha,
            cartridge_merkle_root=snap.epoch_pin.pinned_epoch_sha256,
            demand_evidence_merkle_root=demand_evidence_root,
            lifted_symbolic_envelope_merkle_root=lifted_envelope_sha256,
            calibration_map_sha256=calibration_map_sha256,
            v_live_sealed=v_live_sealed.as_tuple(),
            compliance_and_scope_envelope_sha256=compliance_scope_sha,
            authority_grant_chain_sha256=authority_chain_sha,
            prev_worm_chain_sha256=snap.latest_worm_chain_sha256,
            kleppmann_fencing_token=next_turn_seq,
        )
        repro_vector_sha256, signable_seal_bytes = build_demand_frozen_snapshot_signable_bytes(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            repro_vector=repro_vector,
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_seal_bytes
        )
        worm_chain_sha256 = compute_sql_060_worm_row_chain_sha256(
            prev_worm_chain_sha256=snap.latest_worm_chain_sha256,
            turn_payload_sha256=repro_vector_sha256,
            notary_ed25519_sig_hex=ed25519_sig_hex,
        )

        grant_id = str(uuid4())
        notary_grant = GuardrailCommitGrant(
            grant_id=grant_id,
            canonical_case_id=snap.external_case_ref,
            revision_label=revision_label,
            expected_v_live=expected_v_live.as_tuple(),
            next_v_live=v_live_sealed.as_tuple(),
            snapshot_sha256=repro_vector_sha256,
            pinned_cartridge_sha256=snap.epoch_pin.pinned_epoch_sha256,
            client_view_lsn=parsed_client_lsn,
            conditional_holds_count=release_ctx.conditional_holds_count,
            ed25519_signature_hex=ed25519_sig_hex,
            notary_key_id=notary_key_id,
        )

        HarelLifecycleStatechart.validate_transition(
            snap.lifecycle_stage,
            LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
            safety_veto_passed=True,
            unratified_red_holds_count=release_ctx.unratified_red_holds_count,
            notary_commit_grant=notary_grant,
        )

        snapshot_id = str(uuid4())
        frozen_snapshot = FrozenQuoteSnapshot(
            snapshot_id=snapshot_id,
            parent_snapshot_id=None,
            canonical_case_id=snap.external_case_ref,
            revision_label=revision_label,
            quote_reference_no=quote_ref_no,
            v_live_sealed=v_live_sealed.as_tuple(),
            pinned_cartridge_sha256=snap.epoch_pin.pinned_epoch_sha256,
            conditional_holds_count=release_ctx.conditional_holds_count,
            snapshot_payload_json=lifted_envelope_bytes.decode("utf-8"),
            snapshot_sha256=repro_vector_sha256,
            prev_worm_sha256=snap.latest_worm_chain_sha256,
            worm_chain_sha256=worm_chain_sha256,
            notary_grant_sig_hex=ed25519_sig_hex,
        )

        prior_citations = prior_env.causal_citations if prior_env is not None else ()
        citation_receipts = tuple(
            VerifiedBuyerCitationReceipt(
                citation=cite,
                airlock_disposition_admitted=True,
                post_ocr_state_admitted=True,
                uses_redacted_chiral_projection=(cite.source_kind is EvidenceSourceKind.BUYER_ARTIFACT),
            )
            for cite in prior_citations
        )
        sealed_envelope = self._glassbox_compiler.compile_turn_envelope(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            turn_seq=expected_turn_seq + 1,
            v_live=v_live_sealed,
            turn_status=TurnExecutionStatus.ISSUED_FROZEN,
            deterministic_summary_lines=(
                f"Sealed frozen proposal {quote_ref_no} ({revision_label}) under 10-Tuple "
                f"{repro_vector_sha256[:16]} and enqueued asynchronous render outbox.",
            ),
            citation_receipts=citation_receipts,
            physics_proofs=prior_env.physics_proofs if prior_env is not None else (),
            applied_feedback_learnings=prior_env.applied_feedback_learnings if prior_env is not None else (),
            what_agent_plans_next="Asynchronous outbox worker projects DOCX/PDF/XLSX into WORM vault.",
            prioritized_human_actions=(),
            blind_spot_radar=prior_env.blind_spot_radar if prior_env is not None else (),
        )

        validity_expires_at = datetime.now(timezone.utc) + timedelta(days=max(1, release_ctx.validity_days))
        outbox_request = ProposalRenderOutboxRequest(
            event_type=_ISSUANCE_RENDER_EVENT_TYPE,
            channel_binding_code=release_ctx.channel_binding_code,
            template_pack_sha256=release_ctx.template_pack_sha256,
            quote_reference_no=quote_ref_no,
            lifted_envelope_claim_blob_uri=lifted_blob_uri,
            validity_expires_at_utc=validity_expires_at,
            include_qap_annexure=release_ctx.include_qap_annexure,
            include_regret_schedule=release_ctx.include_regret_schedule,
            staged_lifted_envelope_blob_uri=staged_blob_uri,
            lifted_envelope_sha256=lifted_envelope_sha256,
        )

        effective_idem_key = (
            idempotency_key.strip()
            if idempotency_key and idempotency_key.strip()
            else hashlib.sha256(
                f"issue:{quote_case_uuid}:{revision_label}:{expected_turn_seq}:{repro_vector_sha256}".encode(
                    "utf-8"
                )
            ).hexdigest()
        )
        receipt = await self._case_repository.commit_frozen_quote_issuance_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=expected_v_live,
            expected_turn_seq=expected_turn_seq,
            expected_preemption_epoch=snap.preemption_epoch,
            client_view_lsn=parsed_client_lsn.canonical_str,
            notary_grant=notary_grant,
            notary_key_id=notary_key_id,
            frozen_snapshot=frozen_snapshot,
            reproducibility_vector=repro_vector,
            pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
            glassbox_envelope=sealed_envelope,
            outbox_render_request=outbox_request,
            idempotency_key=effective_idem_key,
        )
        if self._job_wakeup_port is not None:
            mono_secs = Decimal(time.monotonic_ns()) / Decimal(1_000_000_000)
            await self._job_wakeup_port.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.DEMAND_RFQ.value,
                monotonic_now_seconds=mono_secs,
            )
        return receipt

    async def reconcile_won_po_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        po_reference_no: str,
        po_artifact_ids: tuple[UUID, ...],
    ) -> PoReconciliationHyperedgeResult:
        """Verify epoch recall fence, P1..P4 PO hyperedges, anti-autophagy filter & S8 -> S10 readiness."""
        if not principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS):
            raise PermissionError("PO_RECONCILIATION_REQUIRES_AUTHOR_AND_REVIEW_QUOTATIONS")
        if not po_reference_no.strip():
            raise ValueError("PO_REFERENCE_NO_REQUIRED")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")
        if snap.lifecycle_stage is not LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            raise LifecycleTransitionError(
                f"PO_RECONCILIATION_REQUIRES_S8_FROZEN_PROPOSAL_ISSUED:got={snap.lifecycle_stage.value}"
            )
        if snap.v_live != expected_v_live:
            raise ValueError("OCC_VERSION_VECTOR_MISMATCH_ON_PO_RECONCILIATION")
        if snap.epoch_pin is None:
            raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")

        if self._release_context_port is not None:
            po_ctx = await self._release_context_port.load_po_reconciliation_context_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                po_reference_no=po_reference_no,
                po_artifact_ids=po_artifact_ids,
            )
        else:
            default_lines, default_digests = _build_default_lines_from_pin(snap.epoch_pin)
            po_ctx = PoReconciliationEvidenceContext(
                active_tenant_activation_seq=snap.epoch_pin.pinned_activation_seq,
                line_checks=default_lines,
                line_leaf_digests=default_digests,
            )

        fence_verdict = evaluate_hybrid_quote_commit_epoch_fence(
            quote_pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
            active_tenant_activation_seq=po_ctx.active_tenant_activation_seq,
            lines=po_ctx.line_checks,
            line_leaf_digests=po_ctx.line_leaf_digests,
            pinned_epoch_is_revoked=snap.epoch_pin.pinned_epoch_is_revoked,
            transition_kind=QuoteCommitTransitionKind.RECONCILE_PURCHASE_ORDER,
            quote_validity_expired=po_ctx.quote_validity_expired,
            recalled_families=po_ctx.recalled_families,
            recalled_family_tokens=po_ctx.recalled_family_tokens,
            recalled_family_leaf_digests=po_ctx.recalled_family_leaf_digests,
            discontinued_families=po_ctx.discontinued_families,
        )

        episodic_slots = filter_episodic_anti_autophagy_eligible_slots(
            po_ctx.candidate_episodic_slot_records
        )
        mismatch_details = list(po_ctx.mismatch_details)
        if not fence_verdict.export_commit_allowed and fence_verdict.http_error_code:
            mismatch_details.append(fence_verdict.http_error_code)

        result = evaluate_po_reconciliation_hyperedges(
            reconciliation_id=uuid4(),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            po_reference_no=po_reference_no.strip(),
            epoch_fence_passed=fence_verdict.export_commit_allowed,
            open_conditional_holds_count=po_ctx.open_conditional_holds_count,
            p1_technical_containment_passed=po_ctx.p1_technical_containment_passed,
            p2_waiver_survival_passed=po_ctx.p2_waiver_survival_passed,
            p3_gtc_clauses_aligned=po_ctx.p3_gtc_clauses_aligned,
            p4_physical_lot_conservation_passed=po_ctx.p4_physical_lot_conservation_passed,
            mismatch_details=tuple(mismatch_details),
            episodic_eligible_slot_ids=episodic_slots,
            commercial_severability_mode=po_ctx.commercial_severability_mode,
        )

        if result.verdict is PoReconciliationVerdictKind.CLOSED_WON_VERIFIED:
            HarelLifecycleStatechart.validate_transition(
                LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
                LifecycleStage.S10_CLOSED_WON_PO_RECONCILED,
                conditional_holds_count=po_ctx.open_conditional_holds_count,
            )

        if self._triage_closure_port is not None:
            verdict_bits = (
                f"{int(result.p1_technical_containment_passed)}"
                f"{int(result.p2_waiver_survival_passed)}"
                f"{int(result.p3_gtc_and_zero_holds_passed)}"
                f"{int(result.p4_physical_lot_conservation_passed)}"
                f"{int(result.epoch_fence_passed)}"
            )
            await self._triage_closure_port.record_po_reconciliation_worm_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                artifact_id=(po_artifact_ids[0] if po_artifact_ids else UUID(int=0)),
                po_reference_no=result.po_reference_no,
                sanitized_sha256=hashlib.sha256(result.po_reference_no.encode("utf-8")).hexdigest(),
                sanitized_blob_uri=(
                    f"reconcile-verdict://{result.verdict.value}/{result.reconciliation_id}/{verdict_bits}"
                ),
                redacted_commercial_tokens_count=0,
                airlock_disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
                actor_oid=principal.entra_oid,
            )

        if self._read_audit_port is not None:
            digest = hashlib.sha256(
                canonicalize_jcs_bytes(
                    {
                        "po_artifact_ids": [str(aid) for aid in po_artifact_ids],
                        "po_reference_no": result.po_reference_no,
                        "quote_case_uuid": str(quote_case_uuid),
                        "reconciliation_id": str(result.reconciliation_id),
                        "revision_label": revision_label,
                        "verdict": result.verdict.value,
                    }
                )
            ).hexdigest()
            await self._read_audit_port.append_read_audit_event_async(
                event=ReadAuditEventRecord(
                    event_id=uuid4(),
                    tenant_id=tenant_id_vo,
                    actor_oid=principal.entra_oid,
                    action_code="PO_RECONCILIATION_RECORDED",
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    resource_digest_sha256=digest,
                )
            )

        return result


__all__: tuple[str, ...] = (
    "DEFAULT_CALIBRATION_MAP_SHA256",
    "DEFAULT_KERNEL_GIT_SHA",
    "DEFAULT_TEMPLATE_PACK_SHA256",
    "IssuanceReleaseContextReadPort",
    "IssueFrozenQuoteUseCase",
    "PoReconciliationEvidenceContext",
    "QuoteIssuanceReleaseContext",
)
