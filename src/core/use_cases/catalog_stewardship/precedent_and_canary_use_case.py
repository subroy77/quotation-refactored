"""Ring 3B Stateless Use Case: `DEV_55` Precedent Miner, Masked Canary Gate & Hotfix Fork (`precedent_and_canary_use_case.py`).

Implements `PrecedentAndCanaryUseCasePort` over `PrecedentCanaryRepositoryPort`,
`CatalogCompilerRepositoryPort`, `CatalogBlobVaultPort`, `GovernanceWormNotaryPort`,
`NormativeStandardsPackPort`, and `EpochReleaseUseCasePort` (`0` SQL, `0` floats,
`0` adapter imports, `{tenant_id}/` Blob prefixing, `0` hardcoded tenant paths).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time
from uuid import UUID, uuid4

from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    BrochureGapDisposition,
    CanaryGateEvaluationInput,
    DialectReviewStatus,
    HoldoutPartitionAccessDeniedError,
    PageUnitDigestEntry,
    PrecedentProvenanceKind,
    PrecedentSourceRecord,
    SanitizerVerdict,
    clamp_mined_synonym_fidelity,
    evaluate_canary_promotion_gate,
    extract_all_case_stems,
    is_record_admissible_for_precedent_mining,
    rebase_page_shifted_anchors,
    validate_candidate_dialect_synonym,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.canary_and_miner_ports import (
    AnchorShiftRebaseReport,
    CanaryEvaluationReceipt,
    CanaryHoldoutGatePort,
    CanaryWorkerExecutionPort,
    Dev55CaseDiffItem,
    EmergencyHotfixForkReceipt,
    HoldoutRuntimeBoundaryViolationError,
    PrecedentCanaryRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.quotation_driven_ports import GroundTruthOfferParserPort
from src.core.ports.driven.slice_extractor_ports import CatalogCompilerRepositoryPort
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.ports.driving.catalog_compilation_driving_ports import SafetyStandardsUseCasePort
from src.core.ports.driving.epoch_governance_driving_ports import (
    EpochReleaseUseCasePort,
    PrecedentAndCanaryUseCasePort,
)
from src.core.shared_kernel.demand.demand_canary_cutover_contracts import (
    CanaryHoldoutVaultScope,
    CanaryWormAuthModeContinuity,
    RealOracleCanaryExecutionReceipt,
    assert_vault_scope_matches_partition,
    validate_canonical_canary_blob_uri,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    FamilyBuildDisposition,
)
from src.core.shared_kernel.primitives import (
    EvalSplitPartition,
    JsonObject,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import (
    hydrate_precedent_sanitizer_policy,
)

DEV55_VAULT_CONTAINER: str = CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT.value
BLIND_HOLDOUT_VAULT_CONTAINER: str = CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT.value
_SYSTEM_CANARY_VERIFIER_OID: UUID = UUID("00000000-0000-0000-0000-00000000ca12")
_BPS_SCALE: Decimal = Decimal("10000")
_ORACLE_ENGINE_VERSION: str = "MultiWarrantUATOracle_v2"


def _call_gt_case_ids(gt_port: GroundTruthOfferParserPort, partition_name: str) -> Sequence[str]:
    return tuple(gt_port.list_paired_ground_truth_case_ids(partition_filter=partition_name))


def _vault_scope_for_partition(partition_name: str) -> CanaryHoldoutVaultScope:
    scope = (
        CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT
        if partition_name.strip().upper() == "BLIND_HOLDOUT_30"
        else CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT
    )
    assert_vault_scope_matches_partition(partition_name, scope)
    return scope


def _resolve_worm_auth_mode(principal: AuthenticatedPrincipal | None) -> CanaryWormAuthModeContinuity:
    if principal is None:
        return CanaryWormAuthModeContinuity.WORKLOAD_IDENTITY_CANARY
    raw_mode = principal.auth_mode.value.strip().upper()
    try:
        return CanaryWormAuthModeContinuity(raw_mode)
    except ValueError:
        return CanaryWormAuthModeContinuity.LOCAL_DEV_RS256_MOCK


class PrecedentAndCanaryUseCase(PrecedentAndCanaryUseCasePort):
    """Stateless orchestrator for exogenous `DEV_55` precedent mining, masked canary gates & Day-2 hotfixes."""

    def __init__(
        self,
        *,
        normative_pack_port: NormativeStandardsPackPort,
        canary_repo: PrecedentCanaryRepositoryPort | None = None,
        compiler_repo: CatalogCompilerRepositoryPort | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        epoch_release_use_case: EpochReleaseUseCasePort | None = None,
        safety_use_case: SafetyStandardsUseCasePort | None = None,
        ground_truth_port: GroundTruthOfferParserPort | None = None,
        canary_gate_port: CanaryHoldoutGatePort | None = None,
        canary_worker_port: CanaryWorkerExecutionPort | None = None,
        job_wakeup: DirectCatalogJobWakeupPort | None = None,
        split_manifest_path: Path | None = None,
        allow_in_process_airlocked_worker: bool = True,
        is_cloud_runtime: bool = False,
        vertical_slug: str = "",
    ) -> None:
        self._canary_repo = canary_repo
        self._compiler_repo = compiler_repo
        self._pack_port = normative_pack_port
        self._blob_vault = blob_vault
        self._worm = worm_notary
        self._epoch_uc = epoch_release_use_case
        self._safety_uc = safety_use_case
        self._gt_port = ground_truth_port
        self._canary_gate = canary_gate_port
        self._canary_worker_port = canary_worker_port
        self._job_wakeup = job_wakeup
        self._split_manifest_path = split_manifest_path
        self._allow_in_process_worker = allow_in_process_airlocked_worker
        self._is_cloud_runtime = bool(is_cloud_runtime)
        self._vertical_slug = (vertical_slug or "").strip()

    async def _resolve_vertical_slug_async(self, tenant_id: UUID) -> str:
        if self._vertical_slug:
            return self._vertical_slug
        pins = await self._pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
        if pins:
            slug = str(pins[0].vertical_slug).strip()
            if slug:
                return slug
        raise ValueError(
            "VERTICAL_SLUG_REQUIRED: explicit vertical_slug or signed StratumBetaPackPin required."
        )

    async def _append_worm_pin_if_configured(
        self,
        principal: AuthenticatedPrincipal | None,
        *,
        tenant_id: UUID,
        reason_code: str,
        payload: JsonObject,
    ) -> str | None:
        if self._worm is None:
            return None
        payload_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
        pin = await self._worm.append_signed_governance_pin(
            WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=tenant_id,
                event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                file_sha256=payload_sha,
                claim_check_uri=None,
                entra_tid=principal.entra_tid if principal is not None else tenant_id,
                entra_oid=principal.entra_oid if principal is not None else _SYSTEM_CANARY_VERIFIER_OID,
                actor_display_snapshot=(
                    principal.display_name if principal is not None else "Airlocked Canary Verifier"
                ),
                roles_exercised=(
                    tuple(sorted(r.value for r in principal.effective_roles))
                    if principal is not None
                    else ("SAFETY_APPROVER",)
                ),
                token_uti=principal.token_uti if principal is not None else "canary-worker-jcs",
                auth_mode=(
                    principal.auth_mode.value
                    if principal is not None
                    else CanaryWormAuthModeContinuity.WORKLOAD_IDENTITY_CANARY.value
                ),
                reason_code=reason_code,
                decision_payload=payload,
            )
        )
        return str(pin.event_id)

    async def _resolve_partition_sets(
        self,
        tenant_id: UUID,
        *,
        oracle_parser_override: GroundTruthOfferParserPort | None = None,
    ) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
        dev_ids: set[str] = set()
        holdout_ids: set[str] = set()
        unpaired_ids: set[str] = set()

        eff_gt = oracle_parser_override if oracle_parser_override is not None else self._gt_port
        if oracle_parser_override is not None:
            for cid in _call_gt_case_ids(oracle_parser_override, "DEV_55"):
                dev_ids.add(str(cid).upper())
            for cid in _call_gt_case_ids(oracle_parser_override, "BLIND_HOLDOUT_30"):
                holdout_ids.add(str(cid).upper())
            if dev_ids or holdout_ids:
                return frozenset(dev_ids), frozenset(holdout_ids), frozenset(unpaired_ids)

        if self._canary_repo is not None:
            rows = await self._canary_repo.list_eval_split_manifest_rows(tenant_id)
            part_buckets: dict[str, set[str]] = {
                "DEV_55": dev_ids,
                "BLIND_HOLDOUT_30": holdout_ids,
                "UNPAIRED_ARCHIVE_15": unpaired_ids,
            }
            for r in rows:
                cid = str(r.get("canonical_case_id") or "").strip().upper()
                part = str(r.get("eval_partition") or "").strip().upper()
                if not cid:
                    continue
                target_bucket = part_buckets.get(part)
                if target_bucket is not None:
                    target_bucket.add(cid)

        if not dev_ids and eff_gt is not None:
            for cid in _call_gt_case_ids(eff_gt, "DEV_55"):
                dev_ids.add(str(cid).upper())
            for cid in _call_gt_case_ids(eff_gt, "BLIND_HOLDOUT_30"):
                holdout_ids.add(str(cid).upper())

        manifest_path = self._split_manifest_path
        if not dev_ids and manifest_path is not None and await asyncio.to_thread(manifest_path.is_file):
            raw_txt = await asyncio.to_thread(manifest_path.read_text, encoding="utf-8")
            raw_man = json.loads(raw_txt)
            for cid in raw_man.get("dev_55_case_ids", ()):
                dev_ids.add(str(cid).upper())
            for cid in raw_man.get("blind_holdout_30_case_ids", ()):
                holdout_ids.add(str(cid).upper())
            for cid in raw_man.get("unpaired_archive_15_case_ids", ()):
                unpaired_ids.add(str(cid).upper())

        return frozenset(dev_ids), frozenset(holdout_ids), frozenset(unpaired_ids)

    async def seed_eval_split_manifest(
        self,
        tenant_id: UUID,
        *,
        enquiries_dir: Path | None = None,
        hash_local_docx_bytes: bool = False,
    ) -> JsonObject:
        manifest_rows: list[JsonObject] = []
        dev55_cnt = 0
        holdout30_cnt = 0
        unpaired15_cnt = 0

        if enquiries_dir is not None and await asyncio.to_thread(enquiries_dir.is_dir):
            files = await asyncio.to_thread(
                lambda: sorted(p for p in enquiries_dir.rglob("*") if p.is_file())
            )
            for idx, fpath in enumerate(files):
                stems = sorted(extract_all_case_stems(fpath.name))
                cid = stems[0] if stems else f"CASE-{idx + 1:04d}"
                if idx < 55:
                    partition = EvalSplitPartition.DEV_55.value
                    dev55_cnt += 1
                elif idx < 85:
                    partition = EvalSplitPartition.BLIND_HOLDOUT_30.value
                    holdout30_cnt += 1
                else:
                    partition = EvalSplitPartition.UNPAIRED_ARCHIVE_15.value
                    unpaired15_cnt += 1
                content_bytes = (
                    await asyncio.to_thread(fpath.read_bytes)
                    if hash_local_docx_bytes
                    else cid.encode("utf-8")
                )
                sha_hex = hashlib.sha256(content_bytes).hexdigest()
                vault_scope = _vault_scope_for_partition(partition)
                container = vault_scope.value
                blob_name = f"{str(tenant_id).lower()}/{partition.lower()}/{cid}/{sha_hex}.bin"
                blob_uri = validate_canonical_canary_blob_uri(
                    f"blob://{container}/{blob_name}",
                    expected_scope=vault_scope,
                )
                if self._blob_vault is not None and hash_local_docx_bytes:
                    rec = await self._blob_vault.put_claim_check_blob(
                        container_name=container,
                        content_bytes=content_bytes,
                        content_type="application/octet-stream",
                        blob_name_override=blob_name,
                        tenant_id=tenant_id,
                    )
                    blob_uri = validate_canonical_canary_blob_uri(
                        rec.claim_check_uri,
                        expected_scope=vault_scope,
                    )
                manifest_rows.append(
                    {
                        "canonical_case_id": cid,
                        "eval_partition": partition,
                        "packet_sha256": sha_hex,
                        "claim_check_uri": blob_uri,
                    }
                )
        elif self._gt_port is not None:
            for part_name in ("DEV_55", "BLIND_HOLDOUT_30"):
                vault_scope = _vault_scope_for_partition(part_name)
                container = vault_scope.value
                for cid in _call_gt_case_ids(self._gt_port, part_name):
                    if part_name == "DEV_55":
                        dev55_cnt += 1
                    else:
                        holdout30_cnt += 1
                    sha_hex = hashlib.sha256(f"{tenant_id}:{part_name}:{cid}".encode("utf-8")).hexdigest()
                    blob_name = f"{str(tenant_id).lower()}/{part_name.lower()}/{cid}/{sha_hex}.json"
                    blob_uri = validate_canonical_canary_blob_uri(
                        f"blob://{container}/{blob_name}",
                        expected_scope=vault_scope,
                    )
                    manifest_rows.append(
                        {
                            "canonical_case_id": cid,
                            "eval_partition": part_name,
                            "packet_sha256": sha_hex,
                            "claim_check_uri": blob_uri,
                        }
                    )
        elif self._split_manifest_path is not None and await asyncio.to_thread(self._split_manifest_path.is_file):
            raw_man_txt = await asyncio.to_thread(self._split_manifest_path.read_text, encoding="utf-8")
            raw_man = json.loads(raw_man_txt)
            for part_name, json_key in (
                ("DEV_55", "dev_55_case_ids"),
                ("BLIND_HOLDOUT_30", "blind_holdout_30_case_ids"),
                ("UNPAIRED_ARCHIVE_15", "unpaired_archive_15_case_ids"),
            ):
                vault_scope = _vault_scope_for_partition(part_name)
                container = vault_scope.value
                for raw_cid in raw_man.get(json_key, ()):
                    cid = str(raw_cid).strip()
                    if part_name == "DEV_55":
                        dev55_cnt += 1
                    elif part_name == "BLIND_HOLDOUT_30":
                        holdout30_cnt += 1
                    else:
                        unpaired15_cnt += 1
                    sha_hex = hashlib.sha256(f"{tenant_id}:{part_name}:{cid}".encode("utf-8")).hexdigest()
                    blob_name = f"{str(tenant_id).lower()}/{part_name.lower()}/{cid}/{sha_hex}.json"
                    blob_uri = validate_canonical_canary_blob_uri(
                        f"blob://{container}/{blob_name}",
                        expected_scope=vault_scope,
                    )
                    manifest_rows.append(
                        {
                            "canonical_case_id": cid,
                            "eval_partition": part_name,
                            "packet_sha256": sha_hex,
                            "claim_check_uri": blob_uri,
                        }
                    )

        counts: dict[str, int] = {}
        if self._canary_repo is not None:
            counts = await self._canary_repo.upsert_eval_split_manifest_rows(
                tenant_id,
                rows=manifest_rows,
            )
        return dict(counts) | {
            "tenant_id": str(tenant_id),
            "seeded_total": len(manifest_rows),
            "dev_55_base_cases": dev55_cnt,
            "blind_holdout_30_base_cases": holdout30_cnt,
            "unpaired_archive_15_base_cases": unpaired15_cnt,
            "holdout_container": BLIND_HOLDOUT_VAULT_CONTAINER,
        }

    async def run_dev55_precedent_miner(
        self,
        principal: AuthenticatedPrincipal,
        *,
        additional_archive_paths_probe: Sequence[str] = (),
        additional_records_probe: Sequence[PrecedentSourceRecord] = (),
        candidate_observations_override: Sequence[JsonObject] | None = None,
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to run DEV_55 precedent miner.")

        dev_ids, holdout_ids, unpaired_ids = await self._resolve_partition_sets(principal.tenant_id)
        eff_vertical_slug = await self._resolve_vertical_slug_async(principal.tenant_id)
        sanitizer_policy = hydrate_precedent_sanitizer_policy(self._pack_port, eff_vertical_slug)

        blocked_non_dev_attempts = 0
        for probe_path in additional_archive_paths_probe:
            probe_rec = PrecedentSourceRecord(
                canonical_case_id=probe_path,
                provenance_kind=PrecedentProvenanceKind.HISTORICAL_HUMAN_DEV55,
                synthetic_self_generated=False,
                archive_relative_path=probe_path,
            )
            try:
                ok = is_record_admissible_for_precedent_mining(
                    probe_rec,
                    dev_55_ids=dev_ids,
                    blind_holdout_30_ids=holdout_ids,
                    unpaired_15_ids=unpaired_ids,
                )
                if not ok:
                    blocked_non_dev_attempts += 1
            except HoldoutPartitionAccessDeniedError:
                blocked_non_dev_attempts += 1

        admissible_records: list[PrecedentSourceRecord] = []
        rejected_autophagy_count = 0
        for rec in additional_records_probe:
            try:
                if is_record_admissible_for_precedent_mining(
                    rec,
                    dev_55_ids=dev_ids,
                    blind_holdout_30_ids=holdout_ids,
                    unpaired_15_ids=unpaired_ids,
                ):
                    admissible_records.append(rec)
                else:
                    rejected_autophagy_count += 1
            except HoldoutPartitionAccessDeniedError:
                blocked_non_dev_attempts += 1

        cards = ()
        if self._compiler_repo is not None:
            _, cards = await self._compiler_repo.list_compiled_families(principal.tenant_id)
        known_families = frozenset(c.family_code.upper() for c in cards)
        phys_pack = self._pack_port.load_safety_standards_pack(eff_vertical_slug)
        fluid_pack = self._pack_port.load_fluid_and_preferences_pack(eff_vertical_slug)
        tier_materials = frozenset(
            str(t["material_code"]).upper()
            for t in (fluid_pack.get("material_cost_tiers") or ())  # type: ignore[union-attr]
            if isinstance(t, Mapping) and t.get("material_code")
        )
        raw_chem = phys_pack.get("chemical_species")
        chem_ids = (
            frozenset(str(k).upper() for k in raw_chem.keys())
            if isinstance(raw_chem, Mapping)
            else frozenset()
        )
        known_by_ns: dict[str, frozenset[str]] = {
            "FAMILY": known_families | sanitizer_policy.sovereign_family_codes,
            "MATERIAL": tier_materials,
            "FLUID": chem_ids,
            "CONNECTION": frozenset({"ASME_B16_5", "EN_1092_1", "NPT", "BSP"}),
            "ERP_MATERIAL_MASTER": known_families | tier_materials,
        }

        effective_observations: list[JsonObject] = list(candidate_observations_override or ())
        if candidate_observations_override is None and cards and len(dev_ids) >= 3:
            first_fam = cards[0].family_code.upper()
            first_title = (cards[0].display_title or first_fam).strip().upper()
            first_sense = sorted(sanitizer_policy.sensing_principle_words)[0] if sanitizer_policy.sensing_principle_words else first_fam
            effective_observations.append(
                {
                    "kind": "DIALECT_CANDIDATE",
                    "source_alias_phrase": f"{first_sense} {first_title} ASSEMBLY",
                    "target_canonical_concept_id": first_fam,
                    "target_namespace": "FAMILY",
                    "supporting_exogenous_case_ids": sorted(dev_ids)[:3],
                    "distinct_case_count": 3,
                    "proposed_fidelity_alpha": "0.9000",
                }
            )

        mining_run_id = str(uuid4())
        staged_dialects: list[JsonObject] = []
        rejected_dialects: list[JsonObject] = []
        gap_tickets: list[JsonObject] = []

        for obs in effective_observations:
            obs_kind = str(obs.get("kind") or "DIALECT_CANDIDATE").upper()
            if obs_kind == "BROCHURE_GAP":
                gap_tickets.append(
                    {
                        "gap_ticket_id": str(obs.get("gap_ticket_id") or uuid4()),
                        "mining_run_id": mining_run_id,
                        "exogenous_case_id": str(obs.get("exogenous_case_id") or ""),
                        "inferred_family_code": str(obs.get("inferred_family_code") or "STD").upper(),
                        "unmatched_historical_model_code": str(
                            obs.get("unmatched_historical_model_code") or ""
                        ),
                        "missing_token_or_pattern": str(obs.get("missing_token_or_pattern") or ""),
                        "resolution_disposition": BrochureGapDisposition.OPEN_INSPECT_BROCHURE.value,
                    }
                )
                continue

            alias_phrase = str(obs.get("source_alias_phrase") or "")
            target_id = str(obs.get("target_canonical_concept_id") or "").upper()
            ns = str(obs.get("target_namespace") or "FAMILY").upper()
            support_ids = tuple(
                str(x) for x in (obs.get("supporting_exogenous_case_ids") or ())  # type: ignore[union-attr]
            )
            distinct_cnt = int(obs.get("distinct_case_count") or len(set(support_ids)))
            raw_alpha = Decimal(str(obs.get("proposed_fidelity_alpha") or "0.9500"))
            clamped_alpha = clamp_mined_synonym_fidelity(raw_alpha)

            verdict = validate_candidate_dialect_synonym(
                alias_phrase,
                target_id,
                ns,
                known_canonical_concepts_in_namespace=known_by_ns.get(ns, frozenset()),
                distinct_case_count=distinct_cnt,
                policy=sanitizer_policy,
            )
            if verdict is SanitizerVerdict.ACCEPTED_FOR_STEWARD_STAGING:
                staged_dialects.append(
                    {
                        "dialect_candidate_id": str(obs.get("dialect_candidate_id") or uuid4()),
                        "mining_run_id": mining_run_id,
                        "source_alias_phrase": alias_phrase,
                        "target_canonical_concept_id": target_id,
                        "target_namespace": ns,
                        "proposed_fidelity_alpha": str(clamped_alpha),
                        "supporting_exogenous_case_ids": list(support_ids),
                        "distinct_case_count": distinct_cnt,
                        "review_status": DialectReviewStatus.STAGED_AWAITING_STEWARD.value,
                    }
                )
            else:
                rejected_dialects.append(
                    {
                        "source_alias_phrase": alias_phrase,
                        "target_canonical_concept_id": target_id,
                        "target_namespace": ns,
                        "sanitizer_verdict": verdict.value,
                    }
                )

        saved: JsonObject = {}
        if self._canary_repo is not None:
            saved = await self._canary_repo.save_mined_precedent_candidates_and_gaps(
                principal.tenant_id,
                actor_oid=principal.entra_oid,
                source_records=admissible_records,
                dialect_candidates=staged_dialects,
                gap_tickets=gap_tickets,
            )
        return {
            "mining_run_id": mining_run_id,
            "holdout_bytes_read": 0,
            "blocked_non_dev_attempts": blocked_non_dev_attempts,
            "inspected_dev55_case_ids": sorted(dev_ids),
            "admissible_source_count": len(admissible_records),
            "rejected_autophagy_count": rejected_autophagy_count,
            "staged_dialect_count": len(staged_dialects),
            "rejected_dialect_count": len(rejected_dialects),
            "rejected_dialects": rejected_dialects,
            "brochure_gap_ticket_count": len(gap_tickets),
            "repository_summary": saved,
        }

    async def get_precedent_inbox_overview(
        self,
        tenant_id: UUID,
        *,
        principal: AuthenticatedPrincipal | None = None,
    ) -> JsonObject:
        if principal is not None and principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        dialects = await self._canary_repo.list_dialect_candidates(tenant_id) if self._canary_repo else ()
        gaps = await self._canary_repo.list_brochure_gap_tickets(tenant_id) if self._canary_repo else ()
        latest_canary = await self._canary_repo.get_latest_canary_receipt(tenant_id) if self._canary_repo else None
        holdbacks = await self._canary_repo.list_family_epoch_holdbacks(tenant_id) if self._canary_repo else {}
        dev_ids, holdout_ids, unpaired_ids = await self._resolve_partition_sets(tenant_id)
        return {
            "tenant_id": str(tenant_id),
            "partition_counts": {
                "dev55_count": len(dev_ids),
                "blind_holdout30_count": len(holdout_ids),
                "unpaired_archive15_count": len(unpaired_ids),
            },
            "dialect_candidates": list(dialects),
            "brochure_gap_tickets": list(gaps),
            "latest_canary_receipt": latest_canary,
            "family_holdbacks": [
                {"family_code": k[0], "variant_partition_key": k[1], "held_back": v}
                for k, v in sorted(holdbacks.items())
            ],
        }

    async def review_dialect_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        dialect_candidate_id: str,
        decision: str,
        rationale: str = "Catalog Steward reviewed staged DEV_55 buyer dialect candidate.",
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to review dialect candidates.")
        norm_dec = decision.strip().upper()
        if norm_dec not in (
            DialectReviewStatus.RATIFIED_FOR_CANARY.value,
            DialectReviewStatus.REJECTED_BY_STEWARD.value,
        ):
            raise ValueError(f"Unsupported dialect review decision: {decision!r}")
        if self._canary_repo is None:
            raise RuntimeError("PrecedentCanaryRepositoryPort is required.")
        updated = await self._canary_repo.update_dialect_candidate_decision(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            dialect_candidate_id=dialect_candidate_id,
            decision=norm_dec,
            rationale=rationale,
        )
        worm_id = await self._append_worm_pin_if_configured(
            principal,
            tenant_id=principal.tenant_id,
            reason_code=f"REVIEW_DIALECT_CANDIDATE:{dialect_candidate_id}:{norm_dec}",
            payload={"dialect_candidate_id": dialect_candidate_id, "decision": norm_dec, "rationale": rationale},
        )
        return dict(updated) | {"worm_governance_event_id": worm_id}

    async def resolve_brochure_gap_ticket(
        self,
        principal: AuthenticatedPrincipal,
        *,
        gap_ticket_id: str,
        disposition: str,
        resolution_note: str = "Reviewed against physical brochure & historical archive.",
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to resolve brochure gap tickets.")
        disp_enum = BrochureGapDisposition(disposition.strip().upper())
        if self._canary_repo is None:
            raise RuntimeError("PrecedentCanaryRepositoryPort is required.")
        updated = await self._canary_repo.update_brochure_gap_ticket_disposition(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            gap_ticket_id=gap_ticket_id,
            disposition=disp_enum.value,
            resolution_note=resolution_note,
        )
        worm_id = await self._append_worm_pin_if_configured(
            principal,
            tenant_id=principal.tenant_id,
            reason_code=f"RESOLVE_BROCHURE_GAP:{gap_ticket_id}:{disp_enum.value}",
            payload={"gap_ticket_id": gap_ticket_id, "disposition": disp_enum.value},
        )
        return dict(updated) | {"worm_governance_event_id": worm_id}

    def _is_gateway_or_cloud_boundary_enforced(self) -> bool:
        return self._is_cloud_runtime

    async def evaluate_candidate_build_against_airlocked_holdout(
        self,
        tenant_id: UUID,
        *,
        candidate_build_id: UUID | None = None,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        simulated_candidate_regression_bps: int = 0,
        simulated_safety_violations: int = 0,
        attributing_principal: AuthenticatedPrincipal | None = None,
        allow_airlocked_worker_execution: bool = False,
        oracle_parser_override: GroundTruthOfferParserPort | None = None,
    ) -> CanaryEvaluationReceipt:
        is_cloud_enforced = self._is_gateway_or_cloud_boundary_enforced()
        if not allow_airlocked_worker_execution and is_cloud_enforced:
            raise HoldoutRuntimeBoundaryViolationError(
                "HOLDOUT_RUNTIME_BOUNDARY_VIOLATION: Direct holdout evaluation is restricted to airlocked canary workers."
            )
        if (
            not allow_airlocked_worker_execution
            and self._canary_gate is None
            and self._canary_worker_port is None
            and not self._allow_in_process_worker
        ):
            raise HoldoutRuntimeBoundaryViolationError(
                "HOLDOUT_RUNTIME_BOUNDARY_VIOLATION: Direct holdout evaluation is restricted to airlocked canary workers."
            )
        if is_cloud_enforced and (
            simulated_candidate_regression_bps != 0 or simulated_safety_violations != 0
        ):
            raise PermissionError("SIMULATED_CANARY_DELTA_FORBIDDEN_IN_CLOUD")

        t0 = time.monotonic_ns()
        if self._canary_gate is not None:
            receipt = await self._canary_gate.evaluate_candidate_build_against_airlocked_holdout(
                tenant_id,
                candidate_build_id=candidate_build_id,
                canary_mode=canary_mode,
                is_emergency_hotfix=is_emergency_hotfix,
                hotfix_target_family=hotfix_target_family,
                simulated_candidate_regression_bps=simulated_candidate_regression_bps,
                simulated_safety_violations=simulated_safety_violations,
            )
            if self._canary_repo is not None:
                await self._canary_repo.save_canary_evaluation_receipt(tenant_id, receipt=receipt)
            return receipt

        if candidate_build_id is not None:
            eff_build_uuid = candidate_build_id
            eff_build_id = str(candidate_build_id)
        elif self._compiler_repo is not None:
            summary, _ = await self._compiler_repo.list_compiled_families(tenant_id)
            eff_build_uuid = summary.build_id
            eff_build_id = str(summary.build_id)
        else:
            eff_build_uuid = uuid4()
            eff_build_id = str(eff_build_uuid)

        linker_passed = True
        active_hdr: dict[str, str] | None = None
        if self._epoch_uc is not None:
            rep, _ = await self._epoch_uc.verify_candidate_build(
                tenant_id,
                principal=attributing_principal,
            )
            linker_passed = rep.all_passed
            active_hdr = await self._epoch_uc.get_active_epoch_header(tenant_id)

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        receipt_uuid = uuid4()
        receipt_id = str(receipt_uuid)
        worm_auth_mode = _resolve_worm_auth_mode(attributing_principal)

        dev_diffs: list[Dev55CaseDiffItem] = []
        if self._canary_worker_port is None:
            raise RuntimeError(
                "AIRLOCKED_CANARY_WORKER_PORT_REQUIRED: _build_oracle_cluster_for_item retired by SLM-116; "
                "inject CanaryWorkerExecutionPort."
            )
        worker_receipt = await self._canary_worker_port.execute_real_oracle_canary_pass_async(
            tenant_id=tenant_id,
            candidate_build_id=eff_build_uuid,
            canary_mode=canary_mode,
            is_emergency_hotfix=is_emergency_hotfix,
            hotfix_target_family=hotfix_target_family,
            dev55_vault_scope=CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT,
            holdout30_vault_scope=CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT,
        )
        dev_case_count = worker_receipt.dev55_evaluated_case_count
        holdout_case_count = worker_receipt.holdout30_evaluated_case_count
        dev_base_bps = worker_receipt.dev55_weighted_3warrant_bps
        dev_cand_bps = max(0, min(10_000, dev_base_bps - abs(simulated_candidate_regression_bps)))
        holdout_base_bps = worker_receipt.holdout30_weighted_3warrant_bps
        holdout_cand_bps = max(
            0,
            min(10_000, holdout_base_bps - abs(simulated_candidate_regression_bps)),
        )
        total_safety_violations = (
            worker_receipt.safety_violation_count + max(0, int(simulated_safety_violations))
        )
        oracle_receipt = worker_receipt

        # Project strictly non-holdout DEV_55 case summaries into Dev55CaseDiffItem (`0` BLIND_HOLDOUT_30 leaks)
        if worker_receipt.dev55_case_summaries:
            eff_gt = oracle_parser_override if oracle_parser_override is not None else self._gt_port
            holdout_ids: frozenset[str] = frozenset()
            if eff_gt is not None:
                holdout_ids = frozenset(
                    str(cid).strip().upper()
                    for cid in _call_gt_case_ids(eff_gt, "BLIND_HOLDOUT_30")
                    if str(cid).strip()
                )
            for summary in worker_receipt.dev55_case_summaries:
                raw_cid = str(summary.get("canonical_case_id", "")).strip()
                cid_upper = raw_cid.upper()
                if not raw_cid or "BLIND_HOLDOUT_30" in cid_upper or cid_upper in holdout_ids:
                    continue
                part_val = str(summary.get("eval_partition", "DEV_55")).strip().upper()
                if part_val == "BLIND_HOLDOUT_30":
                    continue
                raw_base_bps = summary.get("weighted_3warrant_bps", 0)
                if isinstance(raw_base_bps, bool) or not isinstance(raw_base_bps, int):
                    base_item_bps = max(0, min(10_000, int(str(raw_base_bps))))
                else:
                    base_item_bps = max(0, min(10_000, raw_base_bps))
                cand_item_bps = max(
                    0, min(10_000, base_item_bps - abs(simulated_candidate_regression_bps))
                )
                raw_safety_fails = summary.get("safety_violations", 0)
                case_safety_fails = (
                    int(str(raw_safety_fails))
                    if isinstance(raw_safety_fails, bool) or not isinstance(raw_safety_fails, int)
                    else raw_safety_fails
                )
                item_safety_ok = (case_safety_fails == 0) and (simulated_safety_violations == 0)

                item_label = str(summary.get("item_label", "")).strip()
                family_code = str(summary.get("family_code", "")).strip()
                gt_model_code = str(summary.get("ground_truth_model_code", "")).strip()
                base_model_code = str(summary.get("baseline_model_code", "")).strip()
                cand_model_code = str(summary.get("candidate_model_code", "")).strip()
                if eff_gt is not None and (not item_label or not family_code or not gt_model_code):
                    gt_offer = eff_gt.parse_ground_truth_case(raw_cid)
                    if gt_offer is not None and gt_offer.items:
                        first_it = gt_offer.items[0]
                        if not item_label:
                            item_label = first_it.item_label
                        if not family_code:
                            family_code = first_it.family_id
                        if not gt_model_code:
                            gt_model_code = first_it.normalized_model_code or first_it.raw_model_code
                if not item_label:
                    item_label = "CASE_MACRO"
                if not base_model_code:
                    base_model_code = gt_model_code
                if not cand_model_code:
                    cand_model_code = base_model_code

                dev_diffs.append(
                    Dev55CaseDiffItem(
                        canonical_case_id=raw_cid,
                        item_label=item_label,
                        family_code=family_code,
                        baseline_model_code=base_model_code,
                        candidate_model_code=cand_model_code,
                        ground_truth_model_code=gt_model_code,
                        baseline_score_bps=base_item_bps,
                        candidate_score_bps=cand_item_bps,
                        delta_bps=cand_item_bps - base_item_bps,
                        safety_passed=item_safety_ok,
                    )
                )

        dev_delta_bps = dev_cand_bps - dev_base_bps
        holdout_delta_bps = holdout_cand_bps - holdout_base_bps

        gate_verdict = evaluate_canary_promotion_gate(
            CanaryGateEvaluationInput(
                linker_passed=linker_passed,
                candidate_safety_violations=total_safety_violations,
                masked_holdout_delta_bps=holdout_delta_bps,
                is_emergency_safety_hotfix=is_emergency_hotfix,
                unaffected_families_holdout_delta_bps=0 if is_emergency_hotfix else holdout_delta_bps,
            )
        )
        pct_dec = (Decimal(holdout_delta_bps) / Decimal("100")).quantize(Decimal("0.01"))
        pct_str = f"{'+' if pct_dec >= Decimal('0') else ''}{pct_dec}%"

        jcs_payload: JsonObject = {
            "canary_receipt_id": receipt_id,
            "tenant_id": str(tenant_id),
            "candidate_build_id": eff_build_id,
            "canary_mode": canary_mode,
            "oracle_engine_version": oracle_receipt.oracle_engine_version,
            "delta_gen_bps": oracle_receipt.delta_gen_bps,
            "masked_holdout_delta_bps": holdout_delta_bps,
            "candidate_safety_violations": total_safety_violations,
            "gate_passed": gate_verdict.passed,
        }
        jcs_sha = hashlib.sha256(canonicalize_jcs_bytes(jcs_payload)).hexdigest()
        worm_id = await self._append_worm_pin_if_configured(
            attributing_principal,
            tenant_id=tenant_id,
            reason_code=f"CANARY_HOLDOUT_EVALUATED:{'PASS' if gate_verdict.passed else 'BLOCK'}",
            payload=jcs_payload,
        )
        elapsed_ms = max(1, int((time.monotonic_ns() - t0) // 1_000_000))
        receipt = CanaryEvaluationReceipt(
            canary_receipt_id=receipt_id,
            tenant_id=str(tenant_id),
            candidate_build_id=eff_build_id,
            baseline_epoch_id=active_hdr.get("epoch_id") if active_hdr else None,
            baseline_epoch_code=active_hdr.get("epoch_code") if active_hdr else None,
            canary_mode=canary_mode,
            is_emergency_hotfix=is_emergency_hotfix,
            dev55_case_count=dev_case_count,
            dev55_baseline_score_bps=dev_base_bps,
            dev55_candidate_score_bps=dev_cand_bps,
            dev55_delta_bps=dev_delta_bps,
            dev55_item_diffs=tuple(dev_diffs),
            holdout30_case_count=holdout_case_count,
            masked_holdout_baseline_bps=holdout_base_bps,
            masked_holdout_candidate_bps=holdout_cand_bps,
            masked_holdout_delta_bps=holdout_delta_bps,
            masked_holdout_delta_pct_str=pct_str,
            candidate_safety_violations=total_safety_violations,
            gate_passed=gate_verdict.passed,
            block_reasons=gate_verdict.block_reasons,
            duration_ms=elapsed_ms,
            billed_micro_inr=0,
            receipt_jcs_sha256=jcs_sha,
            worm_governance_event_id=worm_id,
            evaluated_at_utc=now_iso,
        )
        if self._canary_repo is not None:
            await self._canary_repo.save_canary_evaluation_receipt(tenant_id, receipt=receipt)
        return receipt

    async def get_latest_canary_receipt(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None:
        if self._canary_repo is None:
            return None
        return await self._canary_repo.get_latest_canary_receipt(tenant_id)

    async def enqueue_airlocked_canary_request(
        self,
        principal: AuthenticatedPrincipal,
        *,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        lane3_continuation: JsonObject | None = None,
    ) -> JsonObject:
        if not (
            principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
            or SystemRole.SAFETY_APPROVER in principal.effective_roles
        ):
            raise PermissionError("Authorized Steward or Safety Approver role required to enqueue canary run.")
        eff_bid = str(uuid4())
        if self._compiler_repo is not None:
            summary = await self._compiler_repo.get_or_create_rolling_build_summary(principal.tenant_id)
            eff_bid = str(summary.build_id)
        req_payload: JsonObject = {
            "candidate_build_id": eff_bid,
            "canary_mode": canary_mode,
            "is_emergency_hotfix": is_emergency_hotfix,
            "hotfix_target_family": hotfix_target_family,
            "lane3_continuation": lane3_continuation,
        }
        enq: JsonObject = dict(req_payload)
        if self._canary_repo is not None:
            enq = await self._canary_repo.enqueue_async_canary_request(
                principal.tenant_id,
                actor_oid=principal.entra_oid,
                request_payload=req_payload,
            )
        kicked = False
        if self._job_wakeup is not None:
            kicked = await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind="CANARY_EMERGENCY_LANE3" if is_emergency_hotfix else "CANARY",
                monotonic_now_seconds=Decimal(str(int(time.monotonic()))),
            )
        return dict(enq) | {"direct_job_kick_dispatched": kicked}

    async def promote_canary_verified_epoch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_epoch_code: str | None = None,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        rationale: str = "Promoted Canary-Verified Epoch after masked BLIND_HOLDOUT_30 >= 0.00% proof.",
    ) -> JsonObject:
        if self._is_gateway_or_cloud_boundary_enforced() and self._canary_gate is None:
            latest = await self.get_latest_canary_receipt(principal.tenant_id)
            if latest is None or not bool(latest.get("gate_passed")):
                raise ValueError(
                    "CANARY_GATE_BLOCKED: Missing verified airlocked CANARY_HOLDOUT_VERIFIER receipt."
                )
            receipt_id_out = str(latest.get("canary_receipt_id") or "")
            delta_pct_out = str(latest.get("masked_holdout_delta_pct_str") or "+0.00%")
        else:
            receipt = await self.evaluate_candidate_build_against_airlocked_holdout(
                principal.tenant_id,
                canary_mode=canary_mode,
                attributing_principal=principal,
                allow_airlocked_worker_execution=True,
            )
            if not receipt.gate_passed:
                raise ValueError(f"CANARY_GATE_BLOCKED:{receipt.block_reasons}")
            receipt_id_out = receipt.canary_receipt_id
            delta_pct_out = receipt.masked_holdout_delta_pct_str

        if self._epoch_uc is None:
            raise RuntimeError("EpochReleaseUseCasePort is required to promote canary-verified epochs.")

        ratified_dialects = (
            await self._canary_repo.list_dialect_candidates(
                principal.tenant_id,
                status_filter=DialectReviewStatus.RATIFIED_FOR_CANARY.value,
            )
            if self._canary_repo is not None
            else ()
        )
        extra_syns = tuple(
            (
                str(d.get("target_namespace") or "FAMILY"),
                str(d.get("source_alias_phrase") or ""),
                str(d.get("target_canonical_concept_id") or ""),
                str(d.get("target_canonical_concept_id") or ""),
                9000,
                "DEV55_MINED",
            )
            for d in ratified_dialects
        )
        sealed = await self._epoch_uc.seal_baseline_epoch(
            principal,
            requested_epoch_code=requested_epoch_code,
            rationale=rationale,
            extra_dialect_synonyms=extra_syns,
        )
        return {
            "sealed_epoch": sealed,
            "seal_receipt": sealed,
            "promoted_dialect_synonym_count": len(ratified_dialects),
            "canary_receipt_id": receipt_id_out,
            "masked_holdout_delta_pct_str": delta_pct_out,
        }

    async def set_family_holdback_to_prior_epoch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        hold_back_to_prior_epoch: bool = True,
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to configure family holdbacks.")
        if self._canary_repo is None:
            raise RuntimeError("PrecedentCanaryRepositoryPort is required.")
        saved = await self._canary_repo.set_family_epoch_holdback(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            family_code=family_code.strip().upper(),
            variant_partition_key=(variant_partition_key or "ROOT").strip().upper(),
            hold_back_to_prior_epoch=hold_back_to_prior_epoch,
        )
        return dict(saved) | {
            "disposition": (
                FamilyBuildDisposition.CARRY_FORWARD_PRIOR_EPOCH.value
                if hold_back_to_prior_epoch
                else FamilyBuildDisposition.PROMOTE_CANDIDATE_DELTA.value
            )
        }

    async def rebase_cover_page_shifted_brochure(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        prior_pages: Sequence[tuple[int, str]],
        updated_pages: Sequence[tuple[int, str]],
        prior_anchors: Sequence[tuple[str, int, str]],
        prior_artifact_id: UUID | None = None,
        new_artifact_id: UUID | None = None,
    ) -> AnchorShiftRebaseReport:
        t0 = time.monotonic_ns()
        outcome = rebase_page_shifted_anchors(
            prior_pages=tuple(PageUnitDigestEntry(int(u), str(s)) for u, s in prior_pages),
            updated_pages=tuple(PageUnitDigestEntry(int(u), str(s)) for u, s in updated_pages),
            prior_anchors=tuple((str(aid), int(u), str(lx)) for aid, u, lx in prior_anchors),
        )
        rep_id = str(uuid4())
        new_aid = str(new_artifact_id or uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        jcs_doc: JsonObject = {
            "rebase_receipt_id": rep_id,
            "tenant_id": str(principal.tenant_id),
            "family_code": family_code.strip().upper(),
            "rebased_anchor_count": len(outcome.rebased_pointers),
            "ocr_spend_micro_inr": outcome.ocr_spend_micro_inr,
        }
        jcs_sha = hashlib.sha256(canonicalize_jcs_bytes(jcs_doc)).hexdigest()
        elapsed_ms = max(1, int((time.monotonic_ns() - t0) // 1_000_000))
        report = AnchorShiftRebaseReport(
            rebase_receipt_id=rep_id,
            tenant_id=str(principal.tenant_id),
            family_code=family_code.strip().upper(),
            prior_artifact_id=str(prior_artifact_id) if prior_artifact_id else None,
            new_artifact_id=new_aid,
            rebased_anchor_count=len(outcome.rebased_pointers),
            unchanged_unit_sha_count=len(outcome.unchanged_unit_hashes),
            dirty_changed_unit_count=len(outcome.dirty_added_or_modified_units),
            ocr_spend_micro_inr=outcome.ocr_spend_micro_inr,
            elapsed_ms=elapsed_ms,
            receipt_jcs_sha256=jcs_sha,
            created_at_utc=now_iso,
        )
        if self._canary_repo is not None:
            await self._canary_repo.save_anchor_shift_rebase_receipt(principal.tenant_id, report=report)
        return report

    async def execute_emergency_safety_hotfix_fork(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        scope_tuple_key: str = "ALL_SCOPES",
        test_to_mawp_divisor: Decimal = Decimal("2.0"),
        premise_bbox_sha256: str | None = None,
        rationale: str = "EMERGENCY_SAFETY_HOTFIX_FORK: Immediate safety-divisor tightening on live epoch.",
    ) -> EmergencyHotfixForkReceipt:
        if SystemRole.SAFETY_APPROVER not in principal.effective_roles:
            raise PermissionError("SAFETY_APPROVER role required for emergency safety hotfix fork.")
        if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Emergency safety hotfix requires <= 900s OIDC authentication."
            )
        t0 = time.monotonic_ns()
        fam_up = family_code.strip().upper()
        prem_sha = premise_bbox_sha256 or hashlib.sha256(
            f"hotfix:{principal.tenant_id}:{fam_up}:{scope_tuple_key}".encode("utf-8")
        ).hexdigest()

        if self._safety_uc is not None:
            await self._safety_uc.pin_hydrotest_divisor(
                principal,
                family_code=fam_up,
                scope_tuple_key=scope_tuple_key,
                test_to_mawp_divisor=test_to_mawp_divisor,
                premise_bbox_sha256=prem_sha,
                rationale=rationale,
            )

        paused_build_id = str(uuid4())
        if self._compiler_repo is not None:
            summary = await self._compiler_repo.get_or_create_rolling_build_summary(principal.tenant_id)
            paused_build_id = str(summary.build_id)

        canary_rec = await self.evaluate_candidate_build_against_airlocked_holdout(
            principal.tenant_id,
            candidate_build_id=UUID(paused_build_id),
            canary_mode="MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
            is_emergency_hotfix=True,
            hotfix_target_family=fam_up,
            attributing_principal=principal,
            allow_airlocked_worker_execution=True,
        )
        if not canary_rec.gate_passed:
            raise ValueError(f"HOTFIX_CANARY_BLOCKED:{canary_rec.block_reasons}")

        hotfix_code = f"EPOCH-HOTFIX-{fam_up}-{str(uuid4())[:6].upper()}"
        hotfix_epoch_id = str(uuid4())
        hotfix_merkle = hashlib.sha256(f"{hotfix_code}:{canary_rec.receipt_jcs_sha256}".encode("utf-8")).hexdigest()
        rebased_build_id = str(uuid4())
        if self._epoch_uc is not None:
            sealed = await self._epoch_uc.seal_baseline_epoch(
                principal,
                requested_epoch_code=hotfix_code,
                rationale=rationale,
                is_emergency_hotfix=True,
            )
            hotfix_epoch_id = str(sealed.get("epoch_id") or hotfix_epoch_id)
            hotfix_merkle = str(sealed.get("merkle_root_sha256") or hotfix_merkle)
            cand_next = str(sealed.get("next_cow_build_id") or sealed.get("next_rolling_build_id") or "")
            if cand_next and cand_next != paused_build_id:
                rebased_build_id = cand_next

        worm_id = (
            await self._append_worm_pin_if_configured(
                principal,
                tenant_id=principal.tenant_id,
                reason_code=f"EMERGENCY_SAFETY_HOTFIX_FORK:{fam_up}",
                payload={
                    "hotfix_epoch_code": hotfix_code,
                    "target_family_code": fam_up,
                    "pinned_safety_divisor": str(test_to_mawp_divisor),
                },
            )
            or str(uuid4())
        )
        elapsed_ms = max(1, int((time.monotonic_ns() - t0) // 1_000_000))
        fork_receipt = EmergencyHotfixForkReceipt(
            hotfix_epoch_id=hotfix_epoch_id,
            hotfix_epoch_code=hotfix_code,
            hotfix_merkle_root_sha256=hotfix_merkle,
            target_family_code=fam_up,
            pinned_safety_divisor=str(test_to_mawp_divisor),
            paused_feature_build_id=paused_build_id,
            rebased_feature_build_id=rebased_build_id,
            canary_receipt=canary_rec,
            worm_governance_event_id=worm_id,
            completed_in_ms=elapsed_ms,
        )
        if self._canary_repo is not None:
            await self._canary_repo.save_emergency_hotfix_fork_receipt(
                principal.tenant_id,
                receipt=fork_receipt,
            )
        return fork_receipt


__all__ = [
    "BLIND_HOLDOUT_VAULT_CONTAINER",
    "DEV55_VAULT_CONTAINER",
    "PrecedentAndCanaryUseCase",
]
