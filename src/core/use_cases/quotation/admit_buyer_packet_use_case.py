"""Ring 3B Use Case: Buyer Packet Admission, Quarantine Staging & RO Optical Allowlist (`admit_buyer_packet_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals). Enforces:
- Mode-5C manual sandbox promotion & sealed `HybridEpochDependencyPin` binding on case creation
- 25 MiB direct-stream SHA-256 parity staging & 250 MiB User Delegation SAS preflight
- Two-stage pre-OCR/post-OCR airlock (`PreOcrIntakeClassifier`, `PostOcrTitleBlockVerifier`),
  chiral spreadsheet masking (`classify_spreadsheet_columns_chiral`), Excel formula taint checking
  (`parse_excel_formula_ast`), and four-modality PDF annotation classification (`classify_page_annotations`)
- Conjunctive positive allowlist (`Wall1QuarantineBypassError`) on every read-only optical projection
- Hard-immutable Wall-1 (`QUARANTINE_INTERNAL_COSTING`) & Wall-5 (`QUARANTINE_CURRENT_QUOTE_OUTPUT`)
  override denial (only `QUARANTINE_CROSS_CASE_MISFILE` is overridable)
- Independent `ReadAuditEventPort` logging outside read-only transactions
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import re
import time
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    AirlockPolicyConfig,
    ChiralRedactionReceipt,
    PostOcrTitleBlockVerdict,
    PostOcrVerificationState,
    PreOcrArtifactClassification,
)
from src.core.contexts.intake_triage.airlock_classifier import (
    PostOcrTitleBlockVerifier,
    PreOcrIntakeClassifier,
)
from src.core.contexts.intake_triage.chiral_redaction import (
    ChiralColumnClassificationResult,
    SpreadsheetColumnSample,
    classify_spreadsheet_columns_chiral,
)
from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    BatchExecutionMode,
    EnqueueBatchInput,
    NewFencedJobItemInput,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.demand_optical_ports import RasterOverflowApprovalGrant
from src.core.ports.driven.demand_quote_case_repository_port import (
    DemandQuoteCaseRepositoryPort,
    ManualSandboxDraftLookupPort,
    QuoteCaseCreationRecord,
    QuoteRevisionSeedRecord,
)
from src.core.ports.driven.document_intake_ports import (
    AsyncDocumentIntakeAirlockPort,
    ChiralWorkbookRedactionPort,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeEpochMetadata,
    CartridgeRegistryPort,
    DemandArtifactPreflightCandidate,
    DemandArtifactPreflightDecision,
    DemandPreflightDisposition,
    UploadLaneKind,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    ArtifactMisfileOverrideReceipt,
    ArtifactOpticalManifestRecord,
    AuthorizedPagePngBlobCoord,
    CreateQuoteCaseCommand,
    PacketAdmissionReceipt,
    QuarantineSasMintReceipt,
    QuoteCaseHeadView,
    QuoteCaseListPage,
    RasterOverflowApprovalReceipt,
    SinglePageOpticalAnchorsRecord,
    UploadedArtifactDescriptor,
)
from src.core.shared_kernel.complexity_scoring_engine import (
    ComplexityScoringInput,
    evaluate_technical_complexity_c_f01,
)
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_copilot_enums import TurnExecutionStatus
from src.core.shared_kernel.epoch_dependency_pin import HybridEpochDependencyPin
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.shared_kernel.pdf_visual_signals import (
    ClassifiedPdfAnnotation,
    PdfAnnotationWitness,
)
from src.core.shared_kernel.primitives import (
    TenantId,
    WalLsn,
    bind_tenant_execution_context,
)
from src.core.shared_kernel.sourcing_and_valuation_models import CommercialScopeMode
from src.core.shared_kernel.supply.supply_triage_contracts import DirectWakeupJobKind
from src.core.systems.excel_formula_ast import (
    FormulaAstEnvelope,
    detect_commercial_formula_taint,
    parse_excel_formula_ast,
)
from src.core.systems.pdf_annotation_classifier import (
    PageTextSpanBBox,
    classify_page_annotations,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

MAX_DIRECT_STREAM_BYTES: int = 26_214_400
MAX_QUARANTINE_ARTIFACT_BYTES: int = 262_144_000
QUARANTINE_CONTAINER_NAME: str = "demand-rfq-quarantine"

ADMITTED_AIRLOCK_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
        AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
    }
)

ADMITTED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)

IMMUTABLE_WALL_QUARANTINE_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
        AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
    }
)

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_REV_LABEL_RE = re.compile(r"\AR[0-9]{1,4}\Z", re.ASCII)
_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+", re.ASCII)
_SPREADSHEET_SUFFIX_FORMAT: dict[str, Literal["XLSX", "BIFF8_XLS", "CSV"]] = {
    ".xlsx": "XLSX",
    ".xls": "BIFF8_XLS",
    ".csv": "CSV",
}


def _require_permission(principal: AuthenticatedPrincipal, permission: SystemPermission) -> None:
    if not principal.has_permission(permission):
        raise PermissionError(f"MISSING_REQUIRED_PERMISSION:{permission.value}")


def _require_intake_or_daemon_permission(principal: AuthenticatedPrincipal) -> None:
    if principal.is_app_only_daemon:
        _require_permission(principal, SystemPermission.DAEMON_INGEST_DEMAND_PACKET)
    else:
        _require_permission(principal, SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)


def _validate_revision_label(revision_label: str) -> str:
    cleaned = revision_label.strip()
    if not _REV_LABEL_RE.fullmatch(cleaned):
        raise ValueError(f"INVALID_REVISION_LABEL:{revision_label!r}")
    return cleaned


def _validate_sha256_lower(raw_sha: str, field_name: str) -> str:
    cleaned = raw_sha.strip().lower()
    if not _HEX64_RE.fullmatch(cleaned):
        raise ValueError(f"INVALID_SHA256_HEX:{field_name}")
    return cleaned


def _require_strict_int_range(value: int, field_name: str, lo: int, hi: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"STRICT_INT_REQUIRED:{field_name}")
    if value < lo or (hi is not None and value > hi):
        raise ValueError(f"INT_OUT_OF_RANGE:{field_name}={value}")
    return value


def _is_tenant_scoped_quarantine_uri(uri: str, tenant_prefix: str) -> bool:
    """True only for a canonical staging URI that cannot resolve outside `tenant_prefix`.

    A bare prefix test is not enough: `<prefix>../<other-tenant>/...` starts with the prefix and
    still names another tenant's blob once a store normalises the path.
    """
    if not isinstance(uri, str) or not uri.startswith(tenant_prefix):
        return False
    remainder = uri[len(tenant_prefix) :]
    if not remainder or "\\" in remainder or "%" in remainder or "?" in remainder or "#" in remainder:
        return False
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in remainder):
        return False
    return all(segment not in ("", ".", "..") for segment in remainder.split("/"))


def _sanitize_filename(original_filename: str) -> str:
    trimmed = original_filename.strip()
    if not trimmed or ".." in trimmed or "/" in trimmed or "\\" in trimmed:
        raise ValueError(f"INVALID_ORIGINAL_FILENAME:{original_filename!r}")
    safe = _SAFE_SEGMENT_RE.sub("_", trimmed)[:96].strip("._")
    if not safe:
        raise ValueError(f"INVALID_ORIGINAL_FILENAME:{original_filename!r}")
    return safe


def _assert_artifact_optical_allowlisted(
    *,
    disposition: AirlockDisposition,
    post_ocr_state: PostOcrVerificationState,
    has_redacted_projection: bool,
    artifact_ref: str,
) -> None:
    """Enforces conjunctive positive allowlist before exposing any optical manifest, anchors, or PNG."""
    if disposition not in ADMITTED_AIRLOCK_DISPOSITIONS:
        raise Wall1QuarantineBypassError(
            f"OPTICAL_READ_BLOCKED_UNADMITTED_DISPOSITION:{artifact_ref}:{disposition.value}"
        )
    if post_ocr_state not in ADMITTED_POST_OCR_STATES:
        raise Wall1QuarantineBypassError(
            f"OPTICAL_READ_BLOCKED_UNVERIFIED_POST_OCR:{artifact_ref}:{post_ocr_state.value}"
        )
    if disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE and not has_redacted_projection:
        raise Wall1QuarantineBypassError(
            f"OPTICAL_READ_BLOCKED_CHIRAL_MISSING_REDACTED_PROJECTION:{artifact_ref}"
        )


def _compute_weak_etag(scope_tag: str, seed_material: str) -> str:
    digest = hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:24]
    return f'W/"{scope_tag}:{digest}"'


from src.core.ports.driven.demand_use_case_extension_ports import (
    ActiveEpochPinProviderPort,
    ArtifactAirlockGuardMeta,
    ArtifactPreflightLookupHit,
    DemandArtifactStagingPort,
    DemandIntakeCatalogReadPort,
)


@dataclass(frozen=True, slots=True)
class PreOcrPacketInspectionHint:
    """Optional pre-OCR spreadsheet columns, formula strings, and PDF annotation witnesses."""

    artifact_id: UUID
    preview_text: str = ""
    spreadsheet_columns: tuple[SpreadsheetColumnSample, ...] = ()
    formula_cells: tuple[tuple[str, str], ...] = ()
    vaulted_commercial_coords: frozenset[str] = frozenset()
    pdf_annotations: tuple[PdfAnnotationWitness, ...] = ()
    page_text_spans: tuple[PageTextSpanBBox, ...] = ()
    is_drawing_page: bool = False
    requires_post_ocr_title_block: bool = False


class _AsyncTenantCartridgeHydrator(ABC):
    """Structural ABC checking async PG16 cartridge hydration capability (`0` rogue Protocol / `0` getattr)."""

    @abstractmethod
    async def ensure_tenant_epoch_hydrated_async(
        self,
        tenant_id: UUID,
        allow_pre_e0_null: bool = False,
    ) -> CartridgeEpochMetadata | None: ...

    @classmethod
    def __subclasshook__(cls, candidate: type) -> bool:
        if cls is _AsyncTenantCartridgeHydrator:
            return any(
                "ensure_tenant_epoch_hydrated_async" in base.__dict__
                for base in candidate.__mro__
            )
        return NotImplemented


class AdmitBuyerPacketUseCase:
    """Async use case owning case creation, staging, airlock admission, optical RO gates & overrides."""

    def __init__(
        self,
        *,
        case_repository: DemandQuoteCaseRepositoryPort,
        read_audit_port: ReadAuditEventPort,
        blob_vault_port: CatalogBlobVaultPort | None = None,
        airlock_port: AsyncDocumentIntakeAirlockPort | None = None,
        chiral_redaction_port: ChiralWorkbookRedactionPort | None = None,
        job_queue_port: PlatformFencedJobQueuePort | None = None,
        job_wakeup_port: DirectCatalogJobWakeupPort | None = None,
        sandbox_draft_lookup_port: ManualSandboxDraftLookupPort | None = None,
        epoch_pin_provider: ActiveEpochPinProviderPort | None = None,
        cartridge_registry: CartridgeRegistryPort | None = None,
        intake_read_port: DemandIntakeCatalogReadPort | None = None,
        artifact_staging_port: DemandArtifactStagingPort | None = None,
        default_airlock_policy: AirlockPolicyConfig | None = None,
        default_optical_policy: OpticalMetrologyPolicyProfile | None = None,
        ensure_cartridge_hydrated_fn: (
            Callable[[UUID, bool], Awaitable[CartridgeEpochMetadata | None]] | None
        ) = None,
    ) -> None:
        self._case_repo = case_repository
        self._read_audit = read_audit_port
        self._blob_vault = blob_vault_port
        self._airlock_port = airlock_port
        self._chiral_port = chiral_redaction_port
        self._job_queue = job_queue_port
        self._job_wakeup = job_wakeup_port
        self._sandbox_lookup = sandbox_draft_lookup_port
        self._epoch_pin_provider = epoch_pin_provider
        self._cartridge_registry = cartridge_registry
        self._intake_read = intake_read_port
        self._staging = artifact_staging_port
        self._default_airlock_policy = default_airlock_policy
        self._default_optical_policy = default_optical_policy
        self._ensure_cartridge_hydrated_fn = ensure_cartridge_hydrated_fn

    async def _ensure_tenant_cartridge_hydrated_async(
        self,
        *,
        tenant_id: UUID,
        allow_pre_e0_null: bool,
    ) -> CartridgeEpochMetadata | None:
        if self._ensure_cartridge_hydrated_fn is not None:
            return await self._ensure_cartridge_hydrated_fn(tenant_id, allow_pre_e0_null)
        if isinstance(self._cartridge_registry, _AsyncTenantCartridgeHydrator):
            return await self._cartridge_registry.ensure_tenant_epoch_hydrated_async(
                tenant_id,
                allow_pre_e0_null=allow_pre_e0_null,
            )
        return None

    async def _resolve_active_epoch_pin(
        self,
        *,
        tenant_id: TenantId,
        pinned_activation_seq_override: int | None = None,
        allow_pre_e0_null: bool = False,
    ) -> HybridEpochDependencyPin | None:
        await self._ensure_tenant_cartridge_hydrated_async(
            tenant_id=tenant_id.value,
            allow_pre_e0_null=allow_pre_e0_null,
        )
        if self._epoch_pin_provider is not None:
            pin = await self._epoch_pin_provider.get_active_sealed_epoch_pin_async(
                tenant_id=tenant_id
            )
            if pin is not None:
                return pin
            if allow_pre_e0_null and (
                self._cartridge_registry is None
                or isinstance(self._cartridge_registry, _AsyncTenantCartridgeHydrator)
            ):
                return None
        if self._cartridge_registry is not None:
            try:
                with bind_tenant_execution_context(tenant_id):
                    meta = self._cartridge_registry.get_active_epoch_metadata()
            except (KeyError, LookupError) as exc:
                if allow_pre_e0_null:
                    return None
                raise LookupError(f"ACTIVE_CARTRIDGE_EPOCH_REQUIRED:{tenant_id.value}") from exc
            seq = (
                pinned_activation_seq_override
                if (
                    pinned_activation_seq_override is not None
                    and not isinstance(pinned_activation_seq_override, bool)
                    and pinned_activation_seq_override > 0
                )
                else 1
            )
            return HybridEpochDependencyPin(
                pinned_epoch_sha256=meta.merkle_root_sha256,
                pinned_activation_seq=seq,
                pinned_epoch_is_revoked=False,
                leaf_ont_sha256=meta.leaf_ont_sha256,
                leaf_policy_sha256=meta.leaf_policy_sha256,
                leaf_workflow_sha256=meta.leaf_workflow_sha256,
                leaf_pref_val_sha256=meta.leaf_pref_val_sha256,
                leaf_crucible_sha256=meta.leaf_crucible_sha256,
                family_leaf_digests=(),
            )
        if allow_pre_e0_null:
            return None
        raise LookupError(f"ACTIVE_CARTRIDGE_EPOCH_REQUIRED:{tenant_id.value}")

    async def create_or_import_case_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        command: CreateQuoteCaseCommand,
    ) -> QuoteCaseHeadView:
        """Creates a new quote case or promotes a manual sandbox draft pinned to an active sealed epoch."""
        _require_intake_or_daemon_permission(principal)
        tenant_id = TenantId(principal.tenant_id)
        market_channel_code = command.market_channel_lens_code
        buyer_account_id = command.buyer_account_id
        consultant_profile_id = command.consultant_profile_id
        seq_override: int | None = None

        if command.source_sandbox_draft_id is not None:
            if self._sandbox_lookup is None:
                raise RuntimeError("SANDBOX_DRAFT_LOOKUP_PORT_REQUIRED")
            promo_ref = await self._sandbox_lookup.load_manual_sandbox_draft_for_promotion_async(
                tenant_id=tenant_id,
                source_sandbox_draft_id=command.source_sandbox_draft_id,
            )
            if promo_ref is None:
                raise LookupError(f"SANDBOX_DRAFT_NOT_FOUND:{command.source_sandbox_draft_id}")
            seq_override = promo_ref.pinned_activation_seq
            if market_channel_code is None and promo_ref.market_channel_code.strip():
                market_channel_code = promo_ref.market_channel_code.strip()
            if buyer_account_id is None:
                buyer_account_id = promo_ref.buyer_account_profile_id
            if consultant_profile_id is None:
                consultant_profile_id = promo_ref.consultant_profile_id

        epoch_pin = await self._resolve_active_epoch_pin(
            tenant_id=tenant_id,
            pinned_activation_seq_override=seq_override,
            allow_pre_e0_null=(command.source_sandbox_draft_id is None),
        )
        if epoch_pin is not None and epoch_pin.pinned_epoch_is_revoked:
            raise ValueError("CANNOT_BIND_NEW_CASE_TO_REVOKED_EPOCH")

        case_uuid = uuid5(
            NAMESPACE_URL,
            f"demand-quote-case:{principal.tenant_id}:{command.external_case_ref.strip().upper()}",
        )
        case_record = QuoteCaseCreationRecord(
            quote_case_uuid=case_uuid,
            external_case_ref=command.external_case_ref.strip(),
            enquiry_title=command.enquiry_title.strip(),
            customer_name_display=command.customer_name_display.strip(),
            created_by_entra_oid=principal.entra_oid,
            eval_split_partition="LIVE_PRODUCTION",
            source_sandbox_draft_id=command.source_sandbox_draft_id,
        )
        revision_seed = QuoteRevisionSeedRecord(
            revision_label="R0",
            epoch_pin=epoch_pin,
            pace_mode=command.pace_mode,
            parent_revision_label=None,
            trigger_regime="INITIAL_INTAKE",
            market_channel_lens_code=market_channel_code,
            buyer_account_id=buyer_account_id,
            consultant_profile_id=consultant_profile_id,
            valid_until_date=command.valid_until_date,
        )
        receipt = await self._case_repo.create_or_import_case_async(
            tenant_id=tenant_id,
            case_record=case_record,
            initial_revision=revision_seed,
        )
        return QuoteCaseHeadView(
            tenant_id=principal.tenant_id,
            quote_case_uuid=receipt.quote_case_uuid,
            external_case_ref=receipt.external_case_ref,
            enquiry_title=case_record.enquiry_title,
            customer_name_display=case_record.customer_name_display,
            revision_label=receipt.revision_label,
            lifecycle_stage=LifecycleStage.S1_ENQUIRY_INGESTED,
            turn_exec_status=TurnExecutionStatus.QUEUED,
            pace_mode=command.pace_mode,
            commercial_scope_mode=CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY,
            v_live=receipt.v_live,
            turn_seq=receipt.turn_seq,
            preemption_epoch=receipt.preemption_epoch,
            committed_wal_lsn=receipt.committed_wal_lsn,
            created_at_utc=receipt.created_at_utc,
        )

    async def list_quote_cases_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        offset: int = 0,
        min_wal_lsn: str | None = None,
        if_none_match_etag: str | None = None,
    ) -> QuoteCaseListPage:
        """Returns tenant-scoped quote case heads with Weak-ETag 304 and independent read audit."""
        _require_permission(principal, SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        clean_limit = _require_strict_int_range(limit, "limit", 1, 200)
        clean_offset = _require_strict_int_range(offset, "offset", 0)
        if min_wal_lsn is not None:
            WalLsn.parse(min_wal_lsn)
        if self._intake_read is None:
            raise RuntimeError("DEMAND_INTAKE_CATALOG_READ_PORT_REQUIRED")

        tenant_id = TenantId(principal.tenant_id)
        items, total_count, etag_seed = await self._intake_read.list_quote_cases_ro_async(
            tenant_id=tenant_id,
            limit=clean_limit,
            offset=clean_offset,
            min_wal_lsn=min_wal_lsn,
        )
        weak_etag = _compute_weak_etag("cases", f"{principal.tenant_id}:{total_count}:{clean_offset}:{etag_seed}")
        resource_digest = hashlib.sha256(weak_etag.encode("utf-8")).hexdigest()
        await self._read_audit.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=tenant_id,
                actor_oid=principal.entra_oid,
                action_code="CONTROL_ROOM_OVERVIEW_READ",
                quote_case_uuid=None,
                revision_label=None,
                resource_digest_sha256=resource_digest,
            )
        )
        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return QuoteCaseListPage(
                items=(),
                total_count=total_count,
                weak_etag=weak_etag,
                not_modified_304=True,
            )
        return QuoteCaseListPage(
            items=items,
            total_count=total_count,
            weak_etag=weak_etag,
            not_modified_304=False,
        )

    async def check_artifact_hashes_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        candidates: tuple[DemandArtifactPreflightCandidate, ...],
    ) -> tuple[DemandArtifactPreflightDecision, ...]:
        """Evaluates content-hash dedup and selects 25 MiB multipart vs 250 MiB SAS upload lane."""
        _require_intake_or_daemon_permission(principal)
        clean_rev = _validate_revision_label(revision_label)
        if not candidates:
            return ()

        validated_shas: list[str] = []
        for cand in candidates:
            clean_sha = _validate_sha256_lower(cand.client_sha256, "client_sha256")
            _require_strict_int_range(cand.byte_size, "byte_size", 1, MAX_QUARANTINE_ARTIFACT_BYTES)
            if ".." in cand.normalized_relative_path:
                raise ValueError("PATH_TRAVERSAL_FORBIDDEN_IN_PREFLIGHT")
            validated_shas.append(clean_sha)

        existing_map: dict[str, ArtifactPreflightLookupHit] = {}
        if self._staging is not None:
            hits = await self._staging.lookup_artifact_hashes_ro_async(
                tenant_id=TenantId(principal.tenant_id),
                quote_case_uuid=quote_case_uuid,
                revision_label=clean_rev,
                sha256_list=tuple(sorted(set(validated_shas))),
            )
            existing_map = {h.client_sha256.lower(): h for h in hits}

        decisions: list[DemandArtifactPreflightDecision] = []
        seen_batch_shas: set[str] = set()
        for cand, clean_sha in zip(candidates, validated_shas, strict=True):
            hit = existing_map.get(clean_sha)
            if hit is not None and hit.disposition is not DemandPreflightDisposition.UPLOAD_REQUIRED:
                decisions.append(
                    DemandArtifactPreflightDecision(
                        client_sha256=clean_sha,
                        normalized_relative_path=cand.normalized_relative_path,
                        disposition=hit.disposition,
                        recommended_lane=UploadLaneKind.NONE,
                        existing_artifact_id=hit.existing_artifact_id,
                        existing_job_id=hit.existing_job_id,
                    )
                )
            elif clean_sha in seen_batch_shas:
                decisions.append(
                    DemandArtifactPreflightDecision(
                        client_sha256=clean_sha,
                        normalized_relative_path=cand.normalized_relative_path,
                        disposition=DemandPreflightDisposition.DEDUP_ALIAS_LINKED_NO_UPLOAD,
                        recommended_lane=UploadLaneKind.NONE,
                        existing_artifact_id=None,
                        existing_job_id=None,
                    )
                )
            else:
                seen_batch_shas.add(clean_sha)
                lane = (
                    UploadLaneKind.H1A_GATEWAY_MULTIPART
                    if cand.byte_size <= MAX_DIRECT_STREAM_BYTES
                    else UploadLaneKind.H1B_PRESIGNED_BLOB_SAS
                )
                decisions.append(
                    DemandArtifactPreflightDecision(
                        client_sha256=clean_sha,
                        normalized_relative_path=cand.normalized_relative_path,
                        disposition=DemandPreflightDisposition.UPLOAD_REQUIRED,
                        recommended_lane=lane,
                        existing_artifact_id=None,
                        existing_job_id=None,
                    )
                )
        return tuple(decisions)

    async def stage_quarantine_artifact_stream_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_sha256: str,
        normalized_relative_path: str,
        original_filename: str,
        declared_mime_type: str,
        raw_bytes: bytes,
    ) -> UploadedArtifactDescriptor:
        """Streams <= 25 MiB artifact bytes into demand-rfq-quarantine after verifying SHA-256 parity."""
        _require_intake_or_daemon_permission(principal)
        _validate_revision_label(revision_label)
        expected_clean = _validate_sha256_lower(expected_sha256, "expected_sha256")
        if ".." in normalized_relative_path or not normalized_relative_path.strip():
            raise ValueError("INVALID_NORMALIZED_RELATIVE_PATH")
        safe_name = _sanitize_filename(original_filename)
        byte_len = len(raw_bytes)
        if byte_len < 1 or byte_len > MAX_DIRECT_STREAM_BYTES:
            raise ValueError(f"DIRECT_STREAM_SIZE_OUT_OF_BOUNDS:{byte_len}")

        actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if actual_sha256 != expected_clean:
            raise ValueError("ARTIFACT_SHA256_PARITY_MISMATCH")

        blob_name = f"staging/{str(principal.tenant_id).lower()}/{quote_case_uuid}/{actual_sha256}/{safe_name}"
        if self._blob_vault is not None:
            receipt = await self._blob_vault.put_claim_check_blob(
                container_name=QUARANTINE_CONTAINER_NAME,
                content_bytes=raw_bytes,
                content_type=declared_mime_type.strip() or "application/octet-stream",
                blob_name_override=blob_name,
                tenant_id=principal.tenant_id,
            )
            quarantine_uri = receipt.claim_check_uri
        else:
            quarantine_uri = f"blob://{QUARANTINE_CONTAINER_NAME}/{blob_name}"

        return UploadedArtifactDescriptor(
            upload_id=uuid4(),
            original_filename=original_filename.strip(),
            normalized_relative_path=normalized_relative_path.strip(),
            declared_mime_type=declared_mime_type.strip() or "application/octet-stream",
            declared_byte_size=byte_len,
            sha256=actual_sha256,
            quarantine_blob_uri=quarantine_uri,
        )

    async def mint_quarantine_sas_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        client_sha256: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
    ) -> QuarantineSasMintReceipt:
        """Mints a short-lived 15-minute sp=cw User Delegation SAS for > 25..250 MiB quarantine uploads."""
        _require_intake_or_daemon_permission(principal)
        clean_rev = _validate_revision_label(revision_label)
        clean_sha = _validate_sha256_lower(client_sha256, "client_sha256")
        _sanitize_filename(original_filename)
        if ".." in normalized_relative_path or not normalized_relative_path.strip():
            raise ValueError("INVALID_NORMALIZED_RELATIVE_PATH")
        _require_strict_int_range(declared_byte_size, "declared_byte_size", 1, MAX_QUARANTINE_ARTIFACT_BYTES)
        if self._staging is None:
            raise RuntimeError("DEMAND_ARTIFACT_STAGING_PORT_REQUIRED")
        return await self._staging.mint_quarantine_sas_async(
            tenant_id=TenantId(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            client_sha256=clean_sha,
            original_filename=original_filename.strip(),
            normalized_relative_path=normalized_relative_path.strip(),
            declared_mime_type=declared_mime_type.strip() or "application/octet-stream",
            declared_byte_size=declared_byte_size,
        )

    def verify_spreadsheet_formulas_and_chiral_columns(
        self,
        *,
        columns: tuple[SpreadsheetColumnSample, ...],
        formula_cells: tuple[tuple[str, str], ...],
        vaulted_commercial_coords: frozenset[str],
        policy: AirlockPolicyConfig,
    ) -> tuple[ChiralColumnClassificationResult, tuple[FormulaAstEnvelope, ...]]:
        """Runs pure symbolic chiral column masking plus bounded Excel formula AST taint checks."""
        chiral_result = classify_spreadsheet_columns_chiral(columns, policy=policy)
        formula_envelopes: list[FormulaAstEnvelope] = []
        for sheet_name, raw_formula in formula_cells:
            if not raw_formula.strip():
                continue
            parsed = parse_excel_formula_ast(
                raw_formula,
                default_sheet=sheet_name,
                vaulted_commercial_coords=vaulted_commercial_coords,
            )
            checked = detect_commercial_formula_taint(
                parsed,
                vaulted_commercial_coords=vaulted_commercial_coords,
            )
            formula_envelopes.append(checked)
        return chiral_result, tuple(formula_envelopes)

    def classify_packet_pdf_annotations(
        self,
        *,
        witnesses: tuple[PdfAnnotationWitness, ...],
        page_text_spans: tuple[PageTextSpanBBox, ...],
        optical_policy: OpticalMetrologyPolicyProfile,
        is_drawing_page: bool = False,
    ) -> tuple[ClassifiedPdfAnnotation, ...]:
        """Classifies pre-OCR PDF annotation witnesses using declarative optical policy rules."""
        return classify_page_annotations(
            witnesses,
            page_text_spans=page_text_spans,
            policy=optical_policy,
            is_drawing_page=is_drawing_page,
        )

    def verify_post_ocr_title_block(
        self,
        *,
        pre_ocr: PreOcrArtifactClassification,
        active_enquiry_code: str,
        extracted_header_text: str,
        title_block_ocr_conf_bps: int,
        policy: AirlockPolicyConfig,
    ) -> PostOcrTitleBlockVerdict:
        """Runs deterministic fail-closed post-OCR title-block adjudication."""
        return PostOcrTitleBlockVerifier.verify_title_block(
            pre_ocr=pre_ocr,
            active_enquiry_code=active_enquiry_code,
            extracted_header_text=extracted_header_text,
            title_block_ocr_conf_bps=title_block_ocr_conf_bps,
            policy=policy,
        )

    async def admit_buyer_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        uploaded_artifacts: tuple[UploadedArtifactDescriptor, ...],
        upload_session_id: UUID | None = None,
        is_buyer_rfi_trickle_reply: bool = False,
        inspection_hints: tuple[PreOcrPacketInspectionHint, ...] = (),
        airlock_policy: AirlockPolicyConfig | None = None,
        optical_policy: OpticalMetrologyPolicyProfile | None = None,
    ) -> PacketAdmissionReceipt:
        """Admits staged buyer artifacts through two-stage airlock, chiral redaction, and fenced enqueue."""
        _require_intake_or_daemon_permission(principal)
        clean_rev = _validate_revision_label(revision_label)
        if not uploaded_artifacts:
            raise ValueError("ADMIT_BUYER_PACKET_REQUIRES_AT_LEAST_ONE_ARTIFACT")

        tenant_prefix = f"blob://{QUARANTINE_CONTAINER_NAME}/staging/{str(principal.tenant_id).lower()}/"
        for desc in uploaded_artifacts:
            if not _is_tenant_scoped_quarantine_uri(desc.quarantine_blob_uri, tenant_prefix):
                raise PermissionError(f"CROSS_TENANT_QUARANTINE_URI_FORBIDDEN:{desc.upload_id}")

        snap = await self._case_repo.load_case_for_turn_async(
            tenant_id=TenantId(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
        )
        if snap is None:
            # No such case or revision: nothing may be admitted against it or queued for lifting.
            raise LookupError(f"QUOTE_REVISION_NOT_FOUND:{quote_case_uuid}:{clean_rev}")
        active_enquiry_code = snap.external_case_ref
        eff_airlock_policy = airlock_policy or self._default_airlock_policy
        if eff_airlock_policy is None:
            # Without a policy no artifact is classified, so admitting would wave everything through.
            raise RuntimeError("AIRLOCK_POLICY_REQUIRED_FOR_PACKET_ADMISSION")
        eff_optical_policy = optical_policy or self._default_optical_policy
        hints_by_id = {h.artifact_id: h for h in inspection_hints}

        classifications: list[PreOcrArtifactClassification] = []
        dispositions_out: list[tuple[str, AirlockDisposition, PostOcrVerificationState]] = []
        admitted_count = 0
        quarantined_count = 0

        for desc in uploaded_artifacts:
            hint = hints_by_id.get(desc.upload_id)
            non_link_annots_count = 0
            if hint is not None and hint.pdf_annotations and eff_optical_policy is not None:
                classified_annots = self.classify_packet_pdf_annotations(
                    witnesses=hint.pdf_annotations,
                    page_text_spans=hint.page_text_spans,
                    optical_policy=eff_optical_policy,
                    is_drawing_page=hint.is_drawing_page,
                )
                non_link_annots_count = len(classified_annots)

            chiral_receipt: ChiralRedactionReceipt | None = None
            is_pricing_only_sheet = False
            lower_name = desc.original_filename.lower()
            dot_idx = lower_name.rfind(".")
            ext = lower_name[dot_idx:] if dot_idx >= 0 else ""
            sheet_fmt = _SPREADSHEET_SUFFIX_FORMAT.get(ext)

            if sheet_fmt is not None and eff_airlock_policy is not None:
                if hint is not None and (hint.spreadsheet_columns or hint.formula_cells):
                    chiral_eval, formula_envs = self.verify_spreadsheet_formulas_and_chiral_columns(
                        columns=hint.spreadsheet_columns,
                        formula_cells=hint.formula_cells,
                        vaulted_commercial_coords=hint.vaulted_commercial_coords,
                        policy=eff_airlock_policy,
                    )
                    if any(env.purity == "EXTERNAL_BLOCKED" for env in formula_envs):
                        is_pricing_only_sheet = True
                    elif (
                        not chiral_eval.is_chiral_admissible
                        and chiral_eval.redacted_col_count > 0
                        and chiral_eval.technical_col_count < eff_airlock_policy.min_technical_columns_for_chiral
                    ):
                        is_pricing_only_sheet = True
                if self._chiral_port is not None and not is_pricing_only_sheet:
                    chiral_receipt = await self._chiral_port.sanitize_chiral_workbook(
                        tenant_id=principal.tenant_id,
                        quarantine_blob_uri=desc.quarantine_blob_uri,
                        source_sha256=desc.sha256,
                        source_format=sheet_fmt,
                        policy=eff_airlock_policy,
                    )

            if self._airlock_port is not None and eff_airlock_policy is not None:
                pre_cls = await self._airlock_port.classify_pre_ocr_artifact(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    active_enquiry_code=active_enquiry_code,
                    quarantine_blob_uri=desc.quarantine_blob_uri,
                    normalized_relative_path=desc.normalized_relative_path,
                    doc_sha256=desc.sha256,
                    policy=eff_airlock_policy,
                )
            elif eff_airlock_policy is not None:
                sanitized_uri = (
                    f"blob://demand-rfq-sanitized/{str(principal.tenant_id).lower()}"
                    f"/{quote_case_uuid}/{desc.sha256}"
                )
                pre_cls = PreOcrIntakeClassifier.classify_pre_ocr(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    artifact_id=str(desc.upload_id),
                    original_filename=desc.original_filename,
                    normalized_relative_path=desc.normalized_relative_path,
                    doc_sha256=desc.sha256,
                    quarantine_blob_uri=desc.quarantine_blob_uri,
                    active_enquiry_code=active_enquiry_code,
                    policy=eff_airlock_policy,
                    raw_sanitized_blob_uri=sanitized_uri,
                    payload_size_bytes=desc.declared_byte_size,
                    extracted_preview_text=hint.preview_text if hint is not None else "",
                    non_link_annots_count=non_link_annots_count,
                    chiral_receipt=chiral_receipt,
                    is_spreadsheet_with_pricing_only=is_pricing_only_sheet,
                    requires_stage_0b_title_block=(
                        hint.requires_post_ocr_title_block if hint is not None else False
                    ),
                )
            else:
                sanitized_uri = (
                    f"blob://demand-rfq-sanitized/{str(principal.tenant_id).lower()}"
                    f"/{quote_case_uuid}/{desc.sha256}"
                )
                disp = (
                    AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                    if chiral_receipt is not None
                    else AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
                )
                pre_cls = PreOcrArtifactClassification(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    artifact_id=str(desc.upload_id),
                    original_filename=desc.original_filename,
                    normalized_relative_path=desc.normalized_relative_path,
                    doc_sha256=desc.sha256,
                    quarantine_blob_uri=desc.quarantine_blob_uri,
                    raw_sanitized_blob_uri=sanitized_uri,
                    redacted_projection_blob_uri=(
                        chiral_receipt.redacted_projection_blob_uri if chiral_receipt is not None else None
                    ),
                    disposition=disp,
                    post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                    non_link_annots_count=non_link_annots_count,
                    chiral_receipt=chiral_receipt,
                    diagnostic_code="ADMITTED_WITHOUT_CUSTOM_POLICY_OVERRIDE",
                )

            if (
                pre_cls.disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                and not pre_cls.redacted_projection_blob_uri
            ):
                raise Wall1QuarantineBypassError(
                    f"CHIRAL_TURNAROUND_MISSING_REDACTED_PROJECTION:{pre_cls.artifact_id}"
                )

            classifications.append(pre_cls)
            dispositions_out.append((pre_cls.artifact_id, pre_cls.disposition, pre_cls.post_ocr_state))
            if pre_cls.disposition in ADMITTED_AIRLOCK_DISPOSITIONS:
                admitted_count += 1
            else:
                quarantined_count += 1

        dedup_alias_count = 0
        committed_wal_lsn = snap.committed_wal_lsn if snap is not None else WalLsn.zero().canonical_str
        if self._staging is not None:
            dedup_alias_count, committed_wal_lsn = await self._staging.record_packet_admission_async(
                tenant_id=TenantId(principal.tenant_id),
                quote_case_uuid=quote_case_uuid,
                revision_label=clean_rev,
                classifications=tuple(classifications),
                upload_session_id=upload_session_id,
                is_buyer_rfi_trickle_reply=is_buyer_rfi_trickle_reply,
            )

        enqueued_job_id: UUID | None = None
        is_parked_pre_e0 = snap is not None and snap.epoch_pin is None
        admitted_items = [
            cls_item
            for cls_item in classifications
            if cls_item.disposition in ADMITTED_AIRLOCK_DISPOSITIONS
        ]
        if admitted_items and not is_parked_pre_e0 and self._job_queue is not None:
            trace_id_hex = uuid4().hex
            intake_complexity = evaluate_technical_complexity_c_f01(
                ComplexityScoringInput(
                    line_item_count=len(admitted_items),
                    untrusted_prose_snippet=" ".join(
                        item.original_filename for item in admitted_items
                    ),
                )
            )
            item_priority = (
                10
                if is_buyer_rfi_trickle_reply
                else (5 if intake_complexity.requires_senior_routing else 0)
            )
            job_items = tuple(
                NewFencedJobItemInput(
                    item_index=idx,
                    item_label=item.original_filename,
                    source_kind="PACKET_AIRLOCK_AND_LIFT",
                    file_sha256=item.doc_sha256,
                    total_units=1,
                    priority=item_priority,
                    claim_check_uri=(
                        item.redacted_projection_blob_uri
                        if item.disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                        else item.raw_sanitized_blob_uri
                    ),
                )
                for idx, item in enumerate(admitted_items)
            )
            _batch_str, job_records = await self._job_queue.enqueue_batch(
                EnqueueBatchInput(
                    batch_id=quote_case_uuid,
                    tenant_id=principal.tenant_id,
                    created_by_oid=principal.entra_oid,
                    created_by_display=principal.display_name,
                    batch_label=f"demand-rfq:{quote_case_uuid}:{clean_rev}",
                    execution_mode=BatchExecutionMode.KEDA_ACA_JOB,
                    w3c_traceparent=f"00-{trace_id_hex}-0000000000000001-01",
                    items=job_items,
                    batch_kind="DEMAND_RFQ_ADMISSION",
                )
            )
            if job_records:
                enqueued_job_id = UUID(job_records[0].job_id)

        if admitted_items and not is_parked_pre_e0 and self._job_wakeup is not None:
            monotonic_secs = Decimal(time.monotonic_ns()) / Decimal(1_000_000_000)
            await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.DEMAND_RFQ.value,
                monotonic_now_seconds=monotonic_secs,
            )

        return PacketAdmissionReceipt(
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            admitted_count=admitted_count,
            quarantined_count=quarantined_count,
            dedup_alias_count=dedup_alias_count,
            artifact_dispositions=tuple(dispositions_out),
            enqueued_job_id=enqueued_job_id,
            committed_wal_lsn=committed_wal_lsn,
        )

    async def read_artifact_pages_manifest_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        sub_span_ref: str | None = None,
        focus_page: int | None = None,
        progressive: bool = True,
        include_all_page_anchors: bool = False,
        if_none_match_etag: str | None = None,
    ) -> ArtifactOpticalManifestRecord:
        """Serves artifact optical manifest strictly after conjunctive positive allowlist verification."""
        _require_permission(principal, SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        clean_rev = _validate_revision_label(revision_label)
        if focus_page is not None:
            _require_strict_int_range(focus_page, "focus_page", 1)
        if self._intake_read is None:
            raise RuntimeError("DEMAND_INTAKE_CATALOG_READ_PORT_REQUIRED")

        tenant_id = TenantId(principal.tenant_id)
        guard_meta = await self._intake_read.get_artifact_airlock_meta_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
        )
        if guard_meta is None:
            raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")
        _assert_artifact_optical_allowlisted(
            disposition=guard_meta.disposition,
            post_ocr_state=guard_meta.post_ocr_state,
            has_redacted_projection=bool(guard_meta.redacted_projection_blob_uri),
            artifact_ref=str(artifact_id),
        )

        manifest = await self._intake_read.read_artifact_pages_manifest_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
            sub_span_ref=sub_span_ref,
            focus_page=focus_page,
            progressive=progressive,
            include_all_page_anchors=include_all_page_anchors,
        )
        if manifest is None:
            raise LookupError(f"ARTIFACT_OPTICAL_MANIFEST_NOT_FOUND:{artifact_id}")

        await self._read_audit.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=tenant_id,
                actor_oid=principal.entra_oid,
                action_code="BUYER_EVIDENCE_PAGE_READ",
                quote_case_uuid=quote_case_uuid,
                revision_label=clean_rev,
                resource_digest_sha256=_validate_sha256_lower(manifest.file_sha256, "file_sha256"),
            )
        )
        if if_none_match_etag is not None and if_none_match_etag.strip() == manifest.weak_etag:
            return ArtifactOpticalManifestRecord(
                tenant_id=manifest.tenant_id,
                artifact_id=manifest.artifact_id,
                original_filename=manifest.original_filename,
                file_sha256=manifest.file_sha256,
                artifact_status=manifest.artifact_status,
                extraction_gen=manifest.extraction_gen,
                active_extractor_version=manifest.active_extractor_version,
                page_count=manifest.page_count,
                billed_pages_count=manifest.billed_pages_count,
                cache_avoided_pages_count=manifest.cache_avoided_pages_count,
                billed_micro_inr=manifest.billed_micro_inr,
                avoided_micro_inr=manifest.avoided_micro_inr,
                formatted_billed_inr=manifest.formatted_billed_inr,
                formatted_avoided_inr=manifest.formatted_avoided_inr,
                pages=(),
                anchors_by_page=(),
                hydrated_sidecar_pages=(),
                spotlight_target=None,
                weak_etag=manifest.weak_etag,
                not_modified_304=True,
            )
        return manifest

    async def read_artifact_page_anchors_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        page_no: int,
        hydrate_sidecar: bool = True,
        sub_span_ref: str | None = None,
        if_none_match_etag: str | None = None,
    ) -> SinglePageOpticalAnchorsRecord:
        """Serves single-page spatial anchors strictly after conjunctive positive allowlist verification."""
        _require_permission(principal, SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        clean_rev = _validate_revision_label(revision_label)
        clean_page_no = _require_strict_int_range(page_no, "page_no", 1)
        if self._intake_read is None:
            raise RuntimeError("DEMAND_INTAKE_CATALOG_READ_PORT_REQUIRED")

        tenant_id = TenantId(principal.tenant_id)
        guard_meta = await self._intake_read.get_artifact_airlock_meta_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
        )
        if guard_meta is None:
            raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")
        _assert_artifact_optical_allowlisted(
            disposition=guard_meta.disposition,
            post_ocr_state=guard_meta.post_ocr_state,
            has_redacted_projection=bool(guard_meta.redacted_projection_blob_uri),
            artifact_ref=str(artifact_id),
        )

        anchors_rec = await self._intake_read.read_artifact_page_anchors_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
            page_no=clean_page_no,
            hydrate_sidecar=hydrate_sidecar,
            sub_span_ref=sub_span_ref,
        )
        if anchors_rec is None:
            raise LookupError(f"ARTIFACT_PAGE_ANCHORS_NOT_FOUND:{artifact_id}:p{clean_page_no}")

        await self._read_audit.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=tenant_id,
                actor_oid=principal.entra_oid,
                action_code="BUYER_EVIDENCE_PAGE_READ",
                quote_case_uuid=quote_case_uuid,
                revision_label=clean_rev,
                resource_digest_sha256=_validate_sha256_lower(anchors_rec.page.unit_sha256, "unit_sha256"),
            )
        )
        if if_none_match_etag is not None and if_none_match_etag.strip() == anchors_rec.weak_etag:
            return SinglePageOpticalAnchorsRecord(
                tenant_id=anchors_rec.tenant_id,
                artifact_id=anchors_rec.artifact_id,
                extraction_gen=anchors_rec.extraction_gen,
                unit_index=anchors_rec.unit_index,
                page=anchors_rec.page,
                anchors=(),
                hydrated_sidecar=False,
                spotlight_target=None,
                weak_etag=anchors_rec.weak_etag,
                not_modified_304=True,
            )
        return anchors_rec

    async def resolve_authorized_page_png_blob_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        unit_sha256: str,
        if_none_match_etag: str | None = None,
    ) -> AuthorizedPagePngBlobCoord:
        """Resolves a page PNG Blob coordinate strictly after conjunctive positive allowlist verification."""
        _require_permission(principal, SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        clean_sha = _validate_sha256_lower(unit_sha256, "unit_sha256")
        if self._intake_read is None:
            raise RuntimeError("DEMAND_INTAKE_CATALOG_READ_PORT_REQUIRED")

        tenant_id = TenantId(principal.tenant_id)
        guard_meta = await self._intake_read.get_artifact_airlock_meta_by_unit_sha_ro_async(
            tenant_id=tenant_id,
            unit_sha256=clean_sha,
        )
        if guard_meta is None:
            raise LookupError(f"PAGE_UNIT_NOT_FOUND:{clean_sha}")
        _assert_artifact_optical_allowlisted(
            disposition=guard_meta.disposition,
            post_ocr_state=guard_meta.post_ocr_state,
            has_redacted_projection=bool(guard_meta.redacted_projection_blob_uri),
            artifact_ref=clean_sha,
        )

        coord = await self._intake_read.resolve_page_png_blob_coord_ro_async(
            tenant_id=tenant_id,
            unit_sha256=clean_sha,
        )
        if coord is None:
            raise LookupError(f"PAGE_PNG_BLOB_NOT_FOUND:{clean_sha}")

        await self._read_audit.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=tenant_id,
                actor_oid=principal.entra_oid,
                action_code="BUYER_EVIDENCE_PAGE_READ",
                quote_case_uuid=guard_meta.quote_case_uuid,
                revision_label=guard_meta.revision_label,
                resource_digest_sha256=clean_sha,
            )
        )
        if if_none_match_etag is not None and if_none_match_etag.strip() == coord.etag:
            return AuthorizedPagePngBlobCoord(
                unit_sha256=coord.unit_sha256,
                container_name=coord.container_name,
                blob_key=coord.blob_key,
                etag=coord.etag,
                byte_length=coord.byte_length,
                not_modified_304=True,
            )
        return coord

    async def override_artifact_misfile_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        target_disposition: AirlockDisposition,
        justification_note: str,
    ) -> ArtifactMisfileOverrideReceipt:
        """Overrides ONLY QUARANTINE_CROSS_CASE_MISFILE; hard-rejects Wall-1 & Wall-5 overrides."""
        _require_permission(principal, SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        clean_rev = _validate_revision_label(revision_label)
        clean_note = justification_note.strip()
        if not clean_note or len(clean_note) > 2048:
            raise ValueError("JUSTIFICATION_NOTE_MUST_BE_1_TO_2048_CHARS")
        if target_disposition not in ADMITTED_AIRLOCK_DISPOSITIONS:
            raise ValueError(f"OVERRIDE_TARGET_MUST_BE_ADMITTED_DISPOSITION:{target_disposition.value}")
        if self._intake_read is None or self._staging is None:
            raise RuntimeError("INTAKE_READ_AND_STAGING_PORTS_REQUIRED_FOR_MISFILE_OVERRIDE")

        tenant_id = TenantId(principal.tenant_id)
        current_meta = await self._intake_read.get_artifact_airlock_meta_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
        )
        if current_meta is None:
            raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")

        if current_meta.disposition is AirlockDisposition.QUARANTINE_INTERNAL_COSTING:
            raise Wall1QuarantineBypassError(
                "WALL_1_NO_PRICING:QUARANTINE_INTERNAL_COSTING_OVERRIDE_FORBIDDEN"
            )
        if current_meta.disposition is AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT:
            raise Wall1QuarantineBypassError(
                "WALL_5_HOLDOUT_AIRLOCK:QUARANTINE_CURRENT_QUOTE_OUTPUT_OVERRIDE_FORBIDDEN"
            )
        if current_meta.disposition is not AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE:
            raise Wall1QuarantineBypassError(
                f"ONLY_QUARANTINE_CROSS_CASE_MISFILE_IS_OVERRIDABLE:{current_meta.disposition.value}"
            )

        return await self._staging.override_artifact_misfile_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=clean_rev,
            artifact_id=artifact_id,
            target_disposition=target_disposition,
            justification_note=clean_note,
            actor_oid=principal.entra_oid,
        )

    async def approve_ocr_raster_overflow_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        artifact_id: UUID,
        approved_page_indices: tuple[int, ...],
        estimated_micro_inr: int,
    ) -> RasterOverflowApprovalReceipt:
        """Authorizes raster-cap overflow pages for QUOTATION_ENGINEER or FINOPS_ADMIN callers."""
        has_engineer = SystemRole.QUOTATION_ENGINEER in principal.effective_roles
        has_finops = SystemRole.FINOPS_ADMIN in principal.effective_roles
        if not (has_engineer or has_finops):
            raise PermissionError("OCR_RASTER_OVERFLOW_REQUIRES_QUOTATION_ENGINEER_OR_FINOPS_ADMIN")
        if not approved_page_indices:
            raise ValueError("APPROVED_PAGE_INDICES_REQUIRED")
        cleaned_pages = tuple(
            sorted({_require_strict_int_range(p, "approved_page_index", 0) for p in approved_page_indices})
        )
        clean_micro_inr = _require_strict_int_range(estimated_micro_inr, "estimated_micro_inr", 0)
        approved_role = (
            SystemRole.FINOPS_ADMIN.value if has_finops else SystemRole.QUOTATION_ENGINEER.value
        )
        grant = RasterOverflowApprovalGrant(
            quote_case_uuid=quote_case_uuid,
            tenant_id=principal.tenant_id,
            approved_by_oid=principal.entra_oid,
            approved_role=approved_role,
            approved_page_indices=cleaned_pages,
            estimated_micro_inr=clean_micro_inr,
        )
        enqueued_job_id: UUID | None = None
        if self._staging is not None:
            enqueued_job_id = await self._staging.record_raster_overflow_grant_async(
                grant=grant,
                artifact_id=artifact_id,
            )
        if self._job_wakeup is not None:
            monotonic_secs = Decimal(time.monotonic_ns()) / Decimal(1_000_000_000)
            await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.DEMAND_RFQ.value,
                monotonic_now_seconds=monotonic_secs,
            )
        return RasterOverflowApprovalReceipt(
            grant=grant,
            artifact_id=artifact_id,
            enqueued_job_id=enqueued_job_id,
        )


__all__: tuple[str, ...] = (
    "ADMITTED_AIRLOCK_DISPOSITIONS",
    "ADMITTED_POST_OCR_STATES",
    "ActiveEpochPinProviderPort",
    "AdmitBuyerPacketUseCase",
    "ArtifactAirlockGuardMeta",
    "ArtifactPreflightLookupHit",
    "DemandArtifactStagingPort",
    "DemandIntakeCatalogReadPort",
    "IMMUTABLE_WALL_QUARANTINE_DISPOSITIONS",
    "MAX_DIRECT_STREAM_BYTES",
    "MAX_QUARANTINE_ARTIFACT_BYTES",
    "PreOcrPacketInspectionHint",
    "QUARANTINE_CONTAINER_NAME",
)
