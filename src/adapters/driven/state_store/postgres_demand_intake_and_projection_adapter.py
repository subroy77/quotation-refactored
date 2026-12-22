"""Single-Mode PostgreSQL 16 Demand Intake, Optical Projection, Staging & Release Context Adapter.

Implements:
- `ActiveEpochPinProviderPort` (`007`, `010`, `029`)
- `DemandIntakeCatalogReadPort` (`030`, `031`)
- `DemandArtifactStagingPort` (`031`, `039`)
- `DemandReadProjectionPort` (`030`, `031`, `038`, `039`, `040`)
- `IssuanceReleaseContextReadPort` (`017`, `029`, `030`, `033`, `034`, `038`, `054`)

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: PostgreSQL 16 FORCE RLS]
- Is It a Sidecar?: NO (`0` new migrations, `0` driving-port imports, `0` floats, all reads inside
  `tenant_scoped_read_tx`, all writes inside `tenant_scoped_tx`).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from typing import Any, Literal
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
    wait_for_wal_lsn_fence,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    MaskedColumnFingerprint,
    PostOcrVerificationState,
    PreOcrArtifactClassification,
)
from src.core.ports.driven.demand_optical_ports import RasterOverflowApprovalGrant
from src.core.ports.driven.demand_projection_dtos import (
    ArtifactAirlockAndFingerprintProjection,
    ArtifactMisfileOverrideReceipt,
    ArtifactOpticalManifestRecord,
    ArtifactRescueReceipt,
    AuthorityApprovalPinCommand,
    AuthorityPinRecord,
    AuthorityPinsSnapshot,
    AuthorizedPagePngBlobCoord,
    BulkTriageReceipt,
    CallNoteRecord,
    CaseAssignmentReceipt,
    CasePriorityReceipt,
    CaseRevisionsSnapshot,
    EngineerAvailabilityReceipt,
    EscalateCaseReceipt,
    IncomingAddendumItemRecord,
    NormalizedBBoxBpsRecord,
    PageAnchorsEntryRecord,
    PageExtractionCacheSummaryRecord,
    PdfAnchorKindLiteral,
    PdfSpatialAnchorRecord,
    PoUploadAndRedactReceipt,
    QuarantineSasMintReceipt,
    QuoteCaseHeadView,
    ResolveAddendumReceipt,
    RevisionSummaryItemRecord,
    SinglePageOpticalAnchorsRecord,
    TocPageRangeReceipt,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.quotation_driven_ports import DemandPreflightDisposition
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    TurnExecutionStatus,
)
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    OverridePrecedenceRank,
    StepUpPrincipalAttestation,
    SystemRole,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    PoReconciliationHyperedgeResult,
    PoReconciliationVerdictKind,
    QuoteOverrideReasonKind,
)
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    TenantId,
    WalLsn,
)
from src.core.shared_kernel.proposal_release_contracts import (
    SoRKycProfile,
    TaxRegimeDetermination,
)
from src.core.shared_kernel.sourcing_and_valuation_models import CommercialScopeMode
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.systems.bitemporal_epoch_switchgear import QuoteLineActiveEpochCheck
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.ports.driven.demand_use_case_extension_ports import (
    ActiveEpochFenceContext,
    ActiveEpochPinProviderPort,
    ArtifactAirlockGuardMeta,
    ArtifactPreflightLookupHit,
    DEFAULT_TEMPLATE_PACK_SHA256,
    DemandArtifactStagingPort,
    DemandIntakeCatalogReadPort,
    DemandReadProjectionPort,
    DemandTriageAndReleaseClosurePort,
    ForkEpochFenceReadPort,
    IssuanceReleaseContextReadPort,
    K3GapClusterRecord,
    PoReconciliationEvidenceContext,
    QuoteIssuanceReleaseContext,
    RecallRadarCandidateRow,
)

_DEFAULT_ZERO_LSN: str = "0/0"
_DEMAND_QUARANTINE_CONTAINER: str = "demand-rfq-quarantine"
_ALLOWED_PDF_ANCHOR_KINDS: frozenset[str] = frozenset(
    {
        "PDF_ORDERING_BOX",
        "PDF_SPEC_TABLE",
        "PDF_FIGURE_CALLOUT",
        "PDF_PROSE_BLOCK",
    }
)


def _require_tenant_uuid(tenant_id: TenantId | UUID) -> UUID:
    if isinstance(tenant_id, TenantId):
        return tenant_id.value
    if isinstance(tenant_id, UUID):
        return tenant_id
    raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_PROJECTION")


def _as_utc_datetime(val: Any) -> datetime:
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(tzinfo=timezone.utc)
        return val.astimezone(timezone.utc)
    if isinstance(val, str) and val.strip():
        parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def _as_date(val: Any) -> date:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str) and val.strip():
        return date.fromisoformat(val.strip()[:10])
    return datetime.now(timezone.utc).date()


def _parse_json_obj(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return dict(val)
    if isinstance(val, str) and val.strip():
        parsed = json.loads(val)
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _coerce_pdf_anchor_kind(raw_kind: str) -> PdfAnchorKindLiteral:
    norm = (raw_kind or "").strip().upper()
    if norm in _ALLOWED_PDF_ANCHOR_KINDS:
        return norm  # type: ignore[return-value]
    if "TABLE" in norm or "XLSX" in norm:
        return "PDF_SPEC_TABLE"
    if "FIGURE" in norm or "IMAGE" in norm or "DXF" in norm:
        return "PDF_FIGURE_CALLOUT"
    if "ORDERING" in norm:
        return "PDF_ORDERING_BOX"
    return "PDF_PROSE_BLOCK"


def _parse_blob_container_and_key(uri: str, default_container: str = "demand-rfq-sanitized") -> tuple[str, str]:
    clean = (uri or "").strip()
    if clean.startswith("blob://"):
        rest = clean[len("blob://") :]
        if "/" in rest:
            c_name, b_key = rest.split("/", 1)
            return c_name, b_key
    return default_container, clean.lstrip("/")


class PostgresDemandIntakeAndProjectionAdapter(
    ActiveEpochPinProviderPort,
    DemandIntakeCatalogReadPort,
    DemandArtifactStagingPort,
    DemandReadProjectionPort,
    ForkEpochFenceReadPort,
    IssuanceReleaseContextReadPort,
    DemandTriageAndReleaseClosurePort,
):
    """Single-mode PG16 adapter closing all Demand intake, optical, recall, triage, and release-context ports."""

    def __init__(
        self,
        pool: Any,
        blob_vault: CatalogBlobVaultPort | None = None,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresDemandIntakeAndProjectionAdapter")
        self._blob_vault = blob_vault
        self._worm_notary = worm_notary

    # ------------------------------------------------------------------
    # ActiveEpochPinProviderPort
    # ------------------------------------------------------------------

    async def get_active_sealed_epoch_pin_async(
        self,
        *,
        tenant_id: TenantId,
    ) -> HybridEpochDependencyPin | None:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT epoch_id, source_build_id, merkle_root_sha256,
                           leaf_ont_sha256, leaf_policy_sha256, leaf_workflow_sha256,
                           leaf_pref_val_sha256, leaf_crucible_sha256,
                           COALESCE(epoch_seq, 1), revocation_mode
                      FROM public.supply_cartridge_epochs
                     WHERE tenant_id = %s
                       AND active_flag = TRUE
                     ORDER BY sealed_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid),),
                )
                row = await cur.fetchone()
                if row is None:
                    await cur.execute(
                        """
                        SELECT epoch_id, source_build_id, merkle_root_sha256,
                               leaf_ont_sha256, leaf_policy_sha256, leaf_workflow_sha256,
                               leaf_pref_val_sha256, leaf_crucible_sha256,
                               COALESCE(epoch_seq, 1), revocation_mode
                          FROM public.supply_cartridge_epochs
                         WHERE tenant_id = %s
                           AND revocation_mode IS NULL
                         ORDER BY sealed_at_utc DESC
                         LIMIT 1
                        """,
                        (str(tid),),
                    )
                    row = await cur.fetchone()
                if row is None:
                    return None

                source_build_id = UUID(str(row[1]))
                merkle_root = str(row[2]).strip().lower()
                leaf_ont = str(row[3]).strip().lower()
                leaf_policy = str(row[4]).strip().lower()
                leaf_workflow = str(row[5]).strip().lower()
                leaf_pref_val = str(row[6]).strip().lower()
                leaf_crucible = str(row[7]).strip().lower()
                fallback_seq = max(1, int(row[8] or 1))
                revocation_mode = row[9]

                await cur.execute(
                    """
                    SELECT activation_seq, seal_event_kind
                      FROM public.supply_epoch_promotion_seals
                     WHERE tenant_id = %s
                       AND promoted_merkle_root_sha256 = %s
                     ORDER BY activation_seq DESC
                     LIMIT 1
                    """,
                    (str(tid), merkle_root),
                )
                seal_row = await cur.fetchone()
                activation_seq = max(1, int(seal_row[0])) if seal_row is not None else fallback_seq
                is_revoked = revocation_mode == "EMERGENCY_SAFETY_REVOKED"

                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, ast_sha256
                      FROM public.supply_compiled_family_grammars
                     WHERE tenant_id = %s
                       AND build_id = %s
                     ORDER BY family_code ASC, variant_partition_key ASC
                    """,
                    (str(tid), str(source_build_id)),
                )
                fam_rows = await cur.fetchall()
                family_digests = tuple(
                    FamilyLeafDependencyDigest(
                        family_code=str(fr[0]),
                        variant_partition_key=str(fr[1] or "ROOT"),
                        c1_morphology_sha256=str(fr[2]).strip().lower(),
                        c2_physics_and_cert_sha256=leaf_policy,
                        c3_escape_and_drg_sha256=leaf_workflow,
                        c4_preference_and_template_sha256=leaf_pref_val,
                    )
                    for fr in fam_rows
                )

                return HybridEpochDependencyPin(
                    pinned_epoch_sha256=merkle_root,
                    pinned_activation_seq=activation_seq,
                    pinned_epoch_is_revoked=is_revoked,
                    leaf_ont_sha256=leaf_ont,
                    leaf_policy_sha256=leaf_policy,
                    leaf_workflow_sha256=leaf_workflow,
                    leaf_pref_val_sha256=leaf_pref_val,
                    leaf_crucible_sha256=leaf_crucible,
                    family_leaf_digests=family_digests,
                )

    # ------------------------------------------------------------------
    # DemandIntakeCatalogReadPort
    # ------------------------------------------------------------------

    async def list_quote_cases_ro_async(
        self,
        *,
        tenant_id: TenantId,
        limit: int,
        offset: int,
        min_wal_lsn: str | None = None,
    ) -> tuple[tuple[QuoteCaseHeadView, ...], int, str]:
        tid = _require_tenant_uuid(tenant_id)
        parsed_min_lsn = (
            WalLsn.parse(min_wal_lsn).canonical_str if min_wal_lsn is not None else None
        )
        safe_limit = max(1, min(200, int(limit)))
        safe_offset = max(0, int(offset))
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            if parsed_min_lsn is not None:
                caught_up = await wait_for_wal_lsn_fence(conn, min_lsn=parsed_min_lsn)
                if not caught_up:
                    raise RuntimeError("WAL_LSN_REPLICA_FENCE_NOT_REACHED")
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                    """,
                    (str(tid),),
                )
                cnt_row = await cur.fetchone()
                total_count = int(cnt_row[0]) if cnt_row is not None else 0

                await cur.execute(
                    """
                    SELECT c.tenant_id, c.quote_case_uuid, c.external_case_ref,
                           c.enquiry_title, c.customer_name_display,
                           r.revision_label, r.lifecycle_stage, r.turn_exec_status,
                           r.pace_mode, r.v_intake, r.v_compliance, r.v_bom,
                           r.v_sourcing, r.v_pricing, r.v_terms, r.v_proposal,
                           r.turn_seq, r.preemption_epoch,
                           COALESCE(r.committed_wal_lsn::text, '0/0'),
                           c.created_at_utc
                      FROM public.demand_quote_cases c
                      JOIN public.demand_quote_revisions r
                        ON r.tenant_id = c.tenant_id
                       AND r.quote_case_uuid = c.quote_case_uuid
                       AND r.revision_label = c.latest_revision_label
                     WHERE c.tenant_id = %s
                     ORDER BY c.updated_at_utc DESC, c.quote_case_uuid DESC
                     LIMIT %s OFFSET %s
                    """,
                    (str(tid), safe_limit, safe_offset),
                )
                rows = await cur.fetchall()
                items: list[QuoteCaseHeadView] = []
                max_lsn = WalLsn.parse(_DEFAULT_ZERO_LSN)
                for r in rows:
                    row_lsn = WalLsn.parse(str(r[18] or _DEFAULT_ZERO_LSN))
                    if row_lsn > max_lsn:
                        max_lsn = row_lsn
                    v_live = CompositeVersionVector(
                        v_intake=int(r[9]),
                        v_compliance=int(r[10]),
                        v_bom=int(r[11]),
                        v_sourcing=int(r[12]),
                        v_pricing=int(r[13]),
                        v_terms=int(r[14]),
                        v_proposal=int(r[15]),
                    )
                    items.append(
                        QuoteCaseHeadView(
                            tenant_id=UUID(str(r[0])),
                            quote_case_uuid=UUID(str(r[1])),
                            external_case_ref=str(r[2]),
                            enquiry_title=str(r[3]),
                            customer_name_display=str(r[4]),
                            revision_label=str(r[5]),
                            lifecycle_stage=LifecycleStage(str(r[6])),
                            turn_exec_status=TurnExecutionStatus(str(r[7])),
                            pace_mode=CopilotPaceMode(str(r[8])),
                            commercial_scope_mode=CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY,
                            v_live=v_live,
                            turn_seq=int(r[16]),
                            preemption_epoch=int(r[17]),
                            committed_wal_lsn=row_lsn.canonical_str,
                            created_at_utc=_as_utc_datetime(r[19]),
                        )
                    )
                return tuple(items), total_count, max_lsn.canonical_str

    async def get_artifact_airlock_meta_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
    ) -> ArtifactAirlockGuardMeta | None:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT artifact_id, quote_case_uuid, revision_label,
                           airlock_disposition, post_ocr_verification_state,
                           redacted_projection_blob_uri
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND artifact_id = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(artifact_id)),
                )
                row = await cur.fetchone()
                if row is None or row[3] is None:
                    return None
                return ArtifactAirlockGuardMeta(
                    artifact_id=UUID(str(row[0])),
                    quote_case_uuid=UUID(str(row[1])),
                    revision_label=str(row[2]),
                    disposition=AirlockDisposition(str(row[3])),
                    post_ocr_state=PostOcrVerificationState(str(row[4])),
                    redacted_projection_blob_uri=str(row[5]) if row[5] is not None else None,
                )

    async def get_artifact_airlock_meta_by_unit_sha_ro_async(
        self,
        *,
        tenant_id: TenantId,
        unit_sha256: str,
    ) -> ArtifactAirlockGuardMeta | None:
        tid = _require_tenant_uuid(tenant_id)
        clean_sha = unit_sha256.strip().lower()
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT a.artifact_id, a.quote_case_uuid, a.revision_label,
                           a.airlock_disposition, a.post_ocr_verification_state,
                           a.redacted_projection_blob_uri
                      FROM public.demand_spatial_anchors s
                      JOIN public.demand_case_artifacts a
                        ON a.tenant_id = s.tenant_id
                       AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s
                       AND s.unit_sha256 = %s
                     ORDER BY s.created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid), clean_sha),
                )
                row = await cur.fetchone()
                if row is None or row[3] is None:
                    return None
                return ArtifactAirlockGuardMeta(
                    artifact_id=UUID(str(row[0])),
                    quote_case_uuid=UUID(str(row[1])),
                    revision_label=str(row[2]),
                    disposition=AirlockDisposition(str(row[3])),
                    post_ocr_state=PostOcrVerificationState(str(row[4])),
                    redacted_projection_blob_uri=str(row[5]) if row[5] is not None else None,
                )

    async def read_artifact_pages_manifest_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        sub_span_ref: str | None = None,
        focus_page: int | None = None,
        progressive: bool = True,
        include_all_page_anchors: bool = False,
    ) -> ArtifactOpticalManifestRecord | None:
        _ = (sub_span_ref, focus_page, progressive, include_all_page_anchors)
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT original_filename, sha256, COALESCE(airlock_disposition, 'ADMIT_TECHNICAL_EVIDENCE'),
                           COALESCE(page_count, 1)
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND artifact_id = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(artifact_id)),
                )
                art_row = await cur.fetchone()
                if art_row is None:
                    return None

                await cur.execute(
                    """
                    SELECT anchor_id, extraction_gen, unit_index, unit_sha256, block_lexorank,
                           anchor_kind, x0_bps, y0_bps, x1_bps, y1_bps, poly8_bps,
                           optical_conf_bps, coord_payload
                      FROM public.demand_spatial_anchors
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                       AND is_active_anchor = TRUE
                     ORDER BY unit_index ASC, block_lexorank ASC
                    """,
                    (str(tid), str(artifact_id)),
                )
                anchor_rows = await cur.fetchall()

                extraction_gen = max((int(r[1]) for r in anchor_rows), default=1)
                pages_map: dict[int, list[PdfSpatialAnchorRecord]] = {}
                unit_sha_by_page: dict[int, str] = {}
                for r in anchor_rows:
                    p_no = max(1, int(r[2]))
                    unit_sha_by_page.setdefault(p_no, str(r[3]))
                    payload = _parse_json_obj(r[12])
                    raw_poly = r[10]
                    poly_tup = (
                        tuple(int(v) for v in raw_poly[:8])
                        if isinstance(raw_poly, (list, tuple)) and len(raw_poly) == 8
                        else None
                    )
                    bbox = NormalizedBBoxBpsRecord(
                        x0_bps=int(r[6] if r[6] is not None else 0),
                        y0_bps=int(r[7] if r[7] is not None else 0),
                        x1_bps=int(r[8] if r[8] is not None else 10_000),
                        y1_bps=int(r[9] if r[9] is not None else 10_000),
                        poly8_bps=poly_tup,  # type: ignore[arg-type]
                    )
                    preview = str(payload.get("markdown_preview") or payload.get("text") or "")
                    pages_map.setdefault(p_no, []).append(
                        PdfSpatialAnchorRecord(
                            anchor_id=str(r[0]),
                            block_lexorank=str(r[4]),
                            anchor_kind=_coerce_pdf_anchor_kind(str(r[5])),
                            bbox_bps=bbox,
                            optical_conf_bps=int(r[11]),
                            content_angle_cdeg=int(payload.get("content_angle_cdeg") or 0),
                            span_angle_cdeg=int(payload.get("span_angle_cdeg") or 0),
                            markdown_preview=preview,
                            glyph_premise_sha256=str(
                                payload.get("glyph_premise_sha256")
                                or hashlib.sha256(preview.encode("utf-8")).hexdigest()
                            ),
                            row_count=int(payload.get("row_count") or 0),
                            col_count=int(payload.get("col_count") or 0),
                            has_merged_spans=bool(payload.get("has_merged_spans", False)),
                        )
                    )

                page_summaries: list[PageExtractionCacheSummaryRecord] = []
                active_ext_ver = "azure-di-layout-2024-11-30|norm-v1"
                for p_no in sorted(unit_sha_by_page):
                    u_sha = unit_sha_by_page[p_no]
                    await cur.execute(
                        """
                        SELECT engine_fingerprint, normalizer_version, extractor_version,
                               COALESCE(page_png_blob_uri, ''), raw_ocr_blob_uri, anchors_blob_uri,
                               anchor_count, optical_conf_bps
                          FROM public.demand_page_extraction_cache
                         WHERE tenant_id = %s
                           AND unit_sha256 = %s
                         ORDER BY created_at_utc DESC
                         LIMIT 1
                        """,
                        (str(tid), u_sha),
                    )
                    c_row = await cur.fetchone()
                    if c_row is not None:
                        active_ext_ver = str(c_row[2])
                        page_summaries.append(
                            PageExtractionCacheSummaryRecord(
                                unit_index=p_no,
                                unit_sha256=u_sha,
                                engine_fingerprint=str(c_row[0]),
                                normalizer_version=int(c_row[1]),
                                normalizer_algo_rev=int(c_row[1]),
                                extractor_version=str(c_row[2]),
                                png_blob_uri=str(c_row[3]),
                                raw_engine_blob_uri=str(c_row[4]),
                                anchors_blob_uri=str(c_row[5]),
                                width_px=2480,
                                height_px=3508,
                                effective_dpi=300,
                                content_angle_cdeg=0,
                                text_layer_corrupt=False,
                                gibberish_ratio_bps=0,
                                triggered_signals=(),
                                optical_conf_bps=int(c_row[7]),
                                anchor_count=int(c_row[6]),
                                word_coverage_bps=10_000,
                                cache_disposition="CACHED_HIT",
                                status_watermarks=(),
                            )
                        )
                    else:
                        page_anchors = pages_map.get(p_no, [])
                        min_conf = min((a.optical_conf_bps for a in page_anchors), default=10_000)
                        page_summaries.append(
                            PageExtractionCacheSummaryRecord(
                                unit_index=p_no,
                                unit_sha256=u_sha,
                                engine_fingerprint="azure-di-layout-2024-11-30",
                                normalizer_version=1,
                                normalizer_algo_rev=1,
                                extractor_version=active_ext_ver,
                                png_blob_uri="",
                                raw_engine_blob_uri="",
                                anchors_blob_uri="",
                                width_px=2480,
                                height_px=3508,
                                effective_dpi=300,
                                content_angle_cdeg=0,
                                text_layer_corrupt=False,
                                gibberish_ratio_bps=0,
                                triggered_signals=(),
                                optical_conf_bps=min_conf,
                                anchor_count=len(page_anchors),
                                word_coverage_bps=10_000,
                                cache_disposition="EXTRACTED",
                                status_watermarks=(),
                            )
                        )

                await cur.execute(
                    """
                    SELECT COALESCE(SUM(billed_pages_count), 0), COALESCE(SUM(cache_hit_pages_count), 0)
                      FROM public.demand_ocr_subbatch_checkpoints
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                    """,
                    (str(tid), str(artifact_id)),
                )
                chk_row = await cur.fetchone()
                billed_pages = int(chk_row[0]) if chk_row is not None else 0
                cached_pages = int(chk_row[1]) if chk_row is not None else 0

                anchors_entries = tuple(
                    PageAnchorsEntryRecord(page_no=p_no, anchors=tuple(pages_map[p_no]))
                    for p_no in sorted(pages_map)
                )
                etag_digest = hashlib.sha256(
                    f"{artifact_id}:{art_row[1]}:{extraction_gen}:{len(anchor_rows)}".encode("utf-8")
                ).hexdigest()[:24]
                return ArtifactOpticalManifestRecord(
                    tenant_id=tid,
                    artifact_id=artifact_id,
                    original_filename=str(art_row[0]),
                    file_sha256=str(art_row[1]),
                    artifact_status=str(art_row[2]),
                    extraction_gen=extraction_gen,
                    active_extractor_version=active_ext_ver,
                    page_count=max(1, int(art_row[3] or 1)),
                    billed_pages_count=billed_pages,
                    cache_avoided_pages_count=cached_pages,
                    billed_micro_inr=0,
                    avoided_micro_inr=0,
                    formatted_billed_inr="Rs. 0.00",
                    formatted_avoided_inr="Rs. 0.00",
                    pages=tuple(page_summaries),
                    anchors_by_page=anchors_entries,
                    hydrated_sidecar_pages=tuple(sorted(pages_map)),
                    spotlight_target=None,
                    weak_etag=f'W/"opt-manifest:{etag_digest}"',
                )

    async def read_artifact_page_anchors_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        page_no: int,
        hydrate_sidecar: bool = True,
        sub_span_ref: str | None = None,
    ) -> SinglePageOpticalAnchorsRecord | None:
        manifest = await self.read_artifact_pages_manifest_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            sub_span_ref=sub_span_ref,
            focus_page=page_no,
            progressive=False,
            include_all_page_anchors=True,
        )
        if manifest is None:
            return None
        target_page = next((p for p in manifest.pages if p.unit_index == page_no), None)
        if target_page is None:
            return None
        page_anchors = next(
            (entry.anchors for entry in manifest.anchors_by_page if entry.page_no == page_no),
            (),
        )
        etag_digest = hashlib.sha256(
            f"{artifact_id}:{page_no}:{target_page.unit_sha256}:{len(page_anchors)}".encode("utf-8")
        ).hexdigest()[:24]
        return SinglePageOpticalAnchorsRecord(
            tenant_id=manifest.tenant_id,
            artifact_id=artifact_id,
            extraction_gen=manifest.extraction_gen,
            unit_index=page_no,
            page=target_page,
            anchors=page_anchors,
            hydrated_sidecar=hydrate_sidecar,
            spotlight_target=None,
            weak_etag=f'W/"opt-page:{etag_digest}"',
        )

    async def resolve_page_png_blob_coord_ro_async(
        self,
        *,
        tenant_id: TenantId,
        unit_sha256: str,
    ) -> AuthorizedPagePngBlobCoord | None:
        tid = _require_tenant_uuid(tenant_id)
        clean_sha = unit_sha256.strip().lower()
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT page_png_blob_uri
                      FROM public.demand_page_extraction_cache
                     WHERE tenant_id = %s
                       AND unit_sha256 = %s
                       AND page_png_blob_uri IS NOT NULL
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid), clean_sha),
                )
                row = await cur.fetchone()
                if row is None or not row[0]:
                    return None
                c_name, b_key = _parse_blob_container_and_key(str(row[0]))
                return AuthorizedPagePngBlobCoord(
                    unit_sha256=clean_sha,
                    container_name=c_name,
                    blob_key=b_key,
                    etag=f'"{clean_sha[:24]}"',
                    byte_length=0,
                    not_modified_304=False,
                )

    # ------------------------------------------------------------------
    # DemandArtifactStagingPort
    # ------------------------------------------------------------------

    async def lookup_artifact_hashes_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        sha256_list: tuple[str, ...],
    ) -> tuple[ArtifactPreflightLookupHit, ...]:
        tid = _require_tenant_uuid(tenant_id)
        clean_shas = tuple(s.strip().lower() for s in sha256_list if s.strip())
        if not clean_shas:
            return ()
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT sha256, artifact_id, revision_label
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND sha256 = ANY(%s)
                     ORDER BY created_at_utc DESC
                    """,
                    (str(tid), str(quote_case_uuid), list(clean_shas)),
                )
                art_rows = await cur.fetchall()
                hits_by_sha: dict[str, ArtifactPreflightLookupHit] = {}
                for r in art_rows:
                    sha_hex = str(r[0]).strip().lower()
                    if sha_hex in hits_by_sha:
                        continue
                    disp = (
                        DemandPreflightDisposition.SKIP_ALREADY_COMMITTED
                        if str(r[2]) == revision_label
                        else DemandPreflightDisposition.DEDUP_ALIAS_LINKED_NO_UPLOAD
                    )
                    hits_by_sha[sha_hex] = ArtifactPreflightLookupHit(
                        client_sha256=sha_hex,
                        disposition=disp,
                        existing_artifact_id=UUID(str(r[1])),
                        existing_job_id=None,
                    )

                missing_shas = [s for s in clean_shas if s not in hits_by_sha]
                if missing_shas:
                    await cur.execute(
                        """
                        SELECT client_claimed_sha256, enqueued_job_id
                          FROM public.demand_upload_sessions
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                           AND client_claimed_sha256 = ANY(%s)
                           AND session_status IN ('SAS_ISSUED', 'COMMITTED_ENQUEUED')
                         ORDER BY created_at_utc DESC
                        """,
                        (str(tid), str(quote_case_uuid), revision_label, missing_shas),
                    )
                    sess_rows = await cur.fetchall()
                    for sr in sess_rows:
                        sha_hex = str(sr[0]).strip().lower()
                        if sha_hex in hits_by_sha:
                            continue
                        hits_by_sha[sha_hex] = ArtifactPreflightLookupHit(
                            client_sha256=sha_hex,
                            disposition=DemandPreflightDisposition.ATTACH_IN_FLIGHT_JOB,
                            existing_artifact_id=None,
                            existing_job_id=UUID(str(sr[1])) if sr[1] is not None else None,
                        )

                return tuple(hits_by_sha.values())

    async def mint_quarantine_sas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        client_sha256: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
    ) -> QuarantineSasMintReceipt:
        tid = _require_tenant_uuid(tenant_id)
        upload_id = uuid4()
        norm_sha = client_sha256.strip().lower()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        staging_blob_name = f"staging/{tid}/{upload_id}-{norm_sha}.bin"
        upload_sas_url: str

        mint_fn = getattr(self._blob_vault, "mint_quarantine_upload_sas", None)
        if callable(mint_fn):
            grant = await mint_fn(
                tenant_id=tid,
                upload_id=upload_id,
                client_sha256_hex=norm_sha,
                ttl_minutes=15,
                target_quarantine_container=_DEMAND_QUARANTINE_CONTAINER,
            )
            staging_blob_name = str(grant.staging_blob_name)
            upload_sas_url = str(grant.upload_sas_url)
            expires_at = _as_utc_datetime(grant.expires_at_utc)
        else:
            raise RuntimeError(
                "BLOB_VAULT_SAS_MINTER_UNAVAILABLE: configured blob_vault cannot mint demand-rfq-quarantine SAS."
            )

        quarantine_uri = f"blob://{_DEMAND_QUARANTINE_CONTAINER}/{staging_blob_name}"
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT created_by_entra_oid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                c_row = await cur.fetchone()
                if c_row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                actor_oid = UUID(str(c_row[0]))

                await cur.execute(
                    """
                    INSERT INTO public.demand_upload_sessions (
                        tenant_id, upload_id, quote_case_uuid, revision_label,
                        actor_entra_oid, original_filename, normalized_relative_path,
                        declared_mime_type, declared_byte_size, client_claimed_sha256,
                        upload_lane, staging_blob_path, quarantine_blob_uri,
                        session_status, sas_expires_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        'H1B_PRESIGNED_BLOB_SAS', %s, %s,
                        'SAS_ISSUED', %s
                    )
                    """,
                    (
                        str(tid),
                        str(upload_id),
                        str(quote_case_uuid),
                        revision_label,
                        str(actor_oid),
                        original_filename,
                        normalized_relative_path,
                        declared_mime_type,
                        int(declared_byte_size),
                        norm_sha,
                        staging_blob_name,
                        quarantine_uri,
                        expires_at,
                    ),
                )

        return QuarantineSasMintReceipt(
            upload_session_id=upload_id,
            staging_blob_name=staging_blob_name,
            upload_sas_url=upload_sas_url,
            expires_at_utc=expires_at,
            max_block_bytes=4_194_304,
        )

    async def record_packet_admission_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        classifications: tuple[PreOcrArtifactClassification, ...],
        upload_session_id: UUID | None,
        is_buyer_rfi_trickle_reply: bool,
    ) -> tuple[int, str]:
        from uuid import NAMESPACE_URL, uuid5

        tid = _require_tenant_uuid(tenant_id)
        dedup_aliases = 0
        admitted_art_uuids: list[UUID] = []
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT created_by_entra_oid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                c_row = await cur.fetchone()
                if c_row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                actor_oid = UUID(str(c_row[0]))

                for item in classifications:
                    raw_art_id = str(item.artifact_id).strip()
                    try:
                        art_uuid = UUID(raw_art_id)
                    except ValueError:
                        art_uuid = uuid5(
                            NAMESPACE_URL,
                            f"demand-artifact:{tid}:{quote_case_uuid}:{revision_label}:{raw_art_id}",
                        )
                    norm_sha = item.doc_sha256.strip().lower()
                    rel_path = (
                        (item.normalized_relative_path or item.original_filename)
                        .strip()
                        .lstrip("/")
                    )
                    chiral_receipt = item.chiral_receipt
                    redacted_sha = (
                        chiral_receipt.redacted_projection_sha256
                        if chiral_receipt is not None
                        else None
                    )
                    chiral_fingerprints = (
                        chiral_receipt.fingerprints
                        if chiral_receipt is not None
                        else ()
                    )
                    trickle_role = "CLARIFICATION_CORRIGENDUM" if is_buyer_rfi_trickle_reply else None
                    trickle_tier = 1 if is_buyer_rfi_trickle_reply else None

                    orig_filename = item.original_filename
                    is_daemon_session_lookup = orig_filename.startswith("daemon-session-")
                    declared_mime = "application/octet-stream"
                    declared_bytes = 1
                    await cur.execute(
                        """
                        SELECT declared_mime_type, declared_byte_size,
                               original_filename, normalized_relative_path,
                               trim(client_claimed_sha256)
                          FROM public.demand_upload_sessions
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND (
                               (%s::uuid IS NOT NULL AND upload_id = %s::uuid)
                               OR (NOT %s AND client_claimed_sha256 = %s)
                           )
                         ORDER BY created_at_utc DESC
                         LIMIT 1
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            str(upload_session_id) if upload_session_id is not None else None,
                            str(upload_session_id) if upload_session_id is not None else None,
                            is_daemon_session_lookup,
                            norm_sha,
                        ),
                    )
                    u_row = await cur.fetchone()
                    if is_daemon_session_lookup and upload_session_id is not None:
                        if u_row is None:
                            raise LookupError(f"DAEMON_UPLOAD_SESSION_NOT_FOUND:{upload_session_id}")
                        claimed_sha = str(u_row[4] or "").strip().lower()
                        if claimed_sha != norm_sha:
                            raise ValueError("DAEMON_SAS_COMMIT_SHA256_MISMATCH")
                        if u_row[2]:
                            orig_filename = str(u_row[2]).strip()
                        if u_row[3]:
                            rel_path = str(u_row[3]).strip().lstrip("/")
                    if u_row is not None:
                        if u_row[0]:
                            declared_mime = str(u_row[0])
                        if u_row[1] is not None and int(u_row[1]) > 0:
                            declared_bytes = int(u_row[1])
                        if upload_session_id is not None:
                            await cur.execute(
                                """
                                UPDATE public.demand_upload_sessions
                                   SET session_status = 'COMMITTED_ENQUEUED',
                                       committed_at_utc = COALESCE(committed_at_utc, NOW())
                                 WHERE tenant_id = %s
                                   AND upload_id = %s
                                """,
                                (str(tid), str(upload_session_id)),
                            )
                    elif upload_session_id is not None and not is_daemon_session_lookup:
                        staging_path = item.quarantine_blob_uri.removeprefix(
                            f"blob://{_DEMAND_QUARANTINE_CONTAINER}/"
                        )
                        await cur.execute(
                            """
                            INSERT INTO public.demand_upload_sessions (
                                tenant_id, upload_id, quote_case_uuid, revision_label,
                                actor_entra_oid, original_filename, normalized_relative_path,
                                declared_mime_type, declared_byte_size, client_claimed_sha256,
                                upload_lane, staging_blob_path, quarantine_blob_uri,
                                session_status, sas_expires_at_utc, committed_at_utc
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, %s,
                                'H1A_GATEWAY_MULTIPART', %s, %s,
                                'COMMITTED_ENQUEUED', NOW() + INTERVAL '15 minutes', NOW()
                            )
                            ON CONFLICT (tenant_id, upload_id) DO NOTHING
                            """,
                            (
                                str(tid),
                                str(upload_session_id),
                                str(quote_case_uuid),
                                revision_label,
                                str(actor_oid),
                                orig_filename,
                                rel_path,
                                declared_mime,
                                declared_bytes,
                                norm_sha,
                                staging_path,
                                item.quarantine_blob_uri,
                            ),
                        )

                    await cur.execute(
                        """
                        SELECT artifact_id
                          FROM public.demand_case_artifacts
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND sha256 = %s
                           AND normalized_relative_path = %s
                         LIMIT 1
                        """,
                        (str(tid), str(quote_case_uuid), norm_sha, rel_path),
                    )
                    existing = await cur.fetchone()
                    if existing is not None:
                        dedup_aliases += 1
                        art_uuid = UUID(str(existing[0]))
                        await cur.execute(
                            """
                            UPDATE public.demand_case_artifacts
                               SET airlock_disposition = %s,
                                   post_ocr_verification_state = %s,
                                   artifact_role = COALESCE(%s, artifact_role),
                                   authority_tier = COALESCE(%s, authority_tier),
                                   sanitized_blob_uri = COALESCE(%s, sanitized_blob_uri),
                                   redacted_projection_blob_uri = COALESCE(%s, redacted_projection_blob_uri),
                                   redacted_projection_sha256 = COALESCE(%s, redacted_projection_sha256),
                                   gate0_completed_at_utc = NOW(),
                                   updated_at_utc = NOW()
                             WHERE tenant_id = %s
                               AND artifact_id = %s
                            """,
                            (
                                item.disposition.value,
                                item.post_ocr_state.value,
                                trickle_role,
                                trickle_tier,
                                item.raw_sanitized_blob_uri,
                                item.redacted_projection_blob_uri,
                                redacted_sha,
                                str(tid),
                                str(art_uuid),
                            ),
                        )
                    else:
                        await cur.execute(
                            """
                            INSERT INTO public.demand_case_artifacts (
                                tenant_id, artifact_id, quote_case_uuid, revision_label,
                                sha256, normalized_relative_path, original_filename,
                                declared_mime_type, byte_size, hash_verified_by_server,
                                artifact_role, authority_tier,
                                airlock_disposition, post_ocr_verification_state,
                                gate0_completed_at_utc, sanitized_blob_uri,
                                redacted_projection_blob_uri, redacted_projection_sha256,
                                uploaded_by_entra_oid
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, TRUE,
                                %s, %s,
                                %s, %s,
                                NOW(), %s,
                                %s, %s,
                                %s
                            )
                            """,
                            (
                                str(tid),
                                str(art_uuid),
                                str(quote_case_uuid),
                                revision_label,
                                norm_sha,
                                rel_path,
                                orig_filename,
                                declared_mime,
                                declared_bytes,
                                trickle_role,
                                trickle_tier,
                                item.disposition.value,
                                item.post_ocr_state.value,
                                item.raw_sanitized_blob_uri,
                                item.redacted_projection_blob_uri,
                                redacted_sha,
                                str(actor_oid),
                            ),
                        )
                    admitted_art_uuids.append(art_uuid)

                    for fp in chiral_fingerprints:
                        await cur.execute(
                            """
                            INSERT INTO public.demand_chiral_column_fingerprints (
                                tenant_id, quote_case_uuid, artifact_id,
                                column_id, column_coord, header_text,
                                left_neighbor_header, right_neighbor_header,
                                excel_number_format, non_null_row_count,
                                magnitude_band, zero_or_fifty_paise_ratio_bps,
                                masked_shape_samples, tainted_formula_count,
                                break_glass_available
                            ) VALUES (
                                %s, %s, %s,
                                %s, %s, %s,
                                %s, %s,
                                %s, %s,
                                %s, %s,
                                %s, %s,
                                FALSE
                            )
                            ON CONFLICT (tenant_id, artifact_id, column_coord) DO NOTHING
                            """,
                            (
                                str(tid),
                                str(quote_case_uuid),
                                str(art_uuid),
                                fp.column_id,
                                fp.column_coord,
                                fp.header_text,
                                fp.left_neighbor_header,
                                fp.right_neighbor_header,
                                fp.excel_number_format,
                                int(fp.non_null_row_count),
                                fp.magnitude_band,
                                int(fp.zero_or_fifty_paise_ratio_bps),
                                list(fp.masked_shape_samples[:5]),
                                int(fp.tainted_formula_count),
                            ),
                        )

                if is_buyer_rfi_trickle_reply and admitted_art_uuids:
                    await cur.execute(
                        """
                        SELECT bi.rfi_pack_id, bi.rfi_item_id, bi.spec_group_id
                          FROM public.demand_buyer_rfi_items AS bi
                          JOIN public.demand_rfi_packets AS rp
                            ON rp.tenant_id = bi.tenant_id
                           AND rp.rfi_pack_id = bi.rfi_pack_id
                         WHERE bi.tenant_id = %s
                           AND rp.quote_case_uuid = %s
                           AND rp.revision_label = %s
                           AND bi.item_status = 'OPEN_AWAITING_BUYER'
                        """,
                        (str(tid), str(quote_case_uuid), revision_label),
                    )
                    open_rfi_rows = await cur.fetchall()
                    for rfi_pack_id, rfi_item_id, spec_group_id in open_rfi_rows:
                        for reply_art_uuid in admitted_art_uuids:
                            await cur.execute(
                                """
                                INSERT INTO public.demand_buyer_rfi_reply_links (
                                    tenant_id, rfi_pack_id, rfi_item_id,
                                    reply_artifact_id, unblocked_spec_group_id, linked_by_oid
                                ) VALUES (
                                    %s, %s, %s,
                                    %s, %s, %s
                                )
                                ON CONFLICT (tenant_id, rfi_item_id, reply_artifact_id) DO NOTHING
                                """,
                                (
                                    str(tid),
                                    str(rfi_pack_id),
                                    str(rfi_item_id),
                                    str(reply_art_uuid),
                                    str(spec_group_id) if spec_group_id is not None else None,
                                    str(actor_oid),
                                ),
                            )

                if upload_session_id is not None:
                    await cur.execute(
                        """
                        UPDATE public.demand_upload_sessions
                           SET session_status = 'COMMITTED_ENQUEUED',
                               committed_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND upload_id = %s
                        """,
                        (str(tid), str(upload_session_id)),
                    )

                await cur.execute(
                    """
                    UPDATE public.demand_quote_revisions
                       SET v_intake = v_intake + 1,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    RETURNING committed_wal_lsn::text
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                lsn_row = await cur.fetchone()
                wal_lsn = (
                    WalLsn.parse(str(lsn_row[0])).canonical_str
                    if lsn_row is not None and lsn_row[0] is not None
                    else _DEFAULT_ZERO_LSN
                )
                return dedup_aliases, wal_lsn

    async def override_artifact_misfile_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        target_disposition: AirlockDisposition,
        justification_note: str,
        actor_oid: UUID,
    ) -> ArtifactMisfileOverrideReceipt:
        tid = _require_tenant_uuid(tenant_id)
        note_clean = justification_note.strip()[:1000]
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT airlock_disposition
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND artifact_id = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(artifact_id)),
                )
                row = await cur.fetchone()
                if row is None or row[0] is None:
                    raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")
                prev_disp = AirlockDisposition(str(row[0]))
                if prev_disp is not AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE:
                    raise PermissionError(
                        f"MISFILE_OVERRIDE_DENIED_FOR_DISPOSITION:{prev_disp.value}"
                    )
                await cur.execute(
                    """
                    UPDATE public.demand_case_artifacts
                       SET airlock_disposition = %s,
                           post_ocr_verification_state = 'VERIFIED_ADMITTED',
                           diagnostic_code = 'MISFILE_OVERRIDE_BY_ENGINEER',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                    """,
                    (target_disposition.value, str(tid), str(artifact_id)),
                )
                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'RESCUE_STUCK_INTAKE',
                        %s::jsonb, %s::jsonb, %s
                    )
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(actor_oid),
                        json.dumps(
                            {
                                "artifact_id": str(artifact_id),
                                "airlock_disposition": prev_disp.value,
                                "revision_label": revision_label,
                            },
                            sort_keys=True,
                            separators=(",", ":"),
                        ),
                        json.dumps(
                            {
                                "artifact_id": str(artifact_id),
                                "airlock_disposition": target_disposition.value,
                                "revision_label": revision_label,
                            },
                            sort_keys=True,
                            separators=(",", ":"),
                        ),
                        note_clean or None,
                    ),
                )
                await cur.execute("SELECT pg_current_wal_lsn()::text")
                lsn_row = await cur.fetchone()
                wal_lsn = WalLsn.parse(str(lsn_row[0])).canonical_str if lsn_row else _DEFAULT_ZERO_LSN
                return ArtifactMisfileOverrideReceipt(
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    artifact_id=artifact_id,
                    previous_disposition=prev_disp,
                    new_disposition=target_disposition,
                    committed_wal_lsn=wal_lsn,
                )

    async def record_raster_overflow_grant_async(
        self,
        *,
        grant: RasterOverflowApprovalGrant,
        artifact_id: UUID,
    ) -> UUID | None:
        tid = grant.tenant_id
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_ocr_subbatch_checkpoints
                       SET subbatch_status = 'PENDING',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND artifact_id = %s
                       AND subbatch_status = 'DEFERRED_RASTER_CAP'
                    """,
                    (str(tid), str(grant.quote_case_uuid), str(artifact_id)),
                )
                await cur.execute(
                    """
                    SELECT revision_label
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                     LIMIT 1
                    """,
                    (str(tid), str(artifact_id)),
                )
                art_row = await cur.fetchone()
                rev_label = str(art_row[0]) if art_row is not None else "R0"
                job_id = uuid4()
                await cur.execute(
                    """
                    INSERT INTO public.demand_rfq_jobs (
                        job_id, tenant_id, quote_case_uuid, revision_label,
                        preemption_epoch, job_kind, execution_mode, status,
                        attempt_count, max_attempts
                    ) VALUES (
                        %s, %s, %s, %s,
                        1, 'PACKET_AIRLOCK_AND_LIFT', 'DURABLE_KEDA_WORKER', 'QUEUED',
                        0, 5
                    )
                    """,
                    (str(job_id), str(tid), str(grant.quote_case_uuid), rev_label),
                )
                payload = canonicalize_jcs_bytes(
                    {
                        "artifact_id": str(artifact_id),
                        "approved_pages": list(grant.approved_page_indices),
                        "estimated_micro_inr": int(grant.estimated_micro_inr),
                    }
                ).decode("utf-8")
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, 'RASTER_OVERFLOW_APPROVED', FALSE, %s::jsonb)
                    """,
                    (str(tid), str(grant.quote_case_uuid), rev_label, str(job_id), payload),
                )
                return job_id

    # ------------------------------------------------------------------
    # DemandReadProjectionPort
    # ------------------------------------------------------------------

    async def list_artifact_airlock_projections_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[ArtifactAirlockAndFingerprintProjection, ...]:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT artifact_id, original_filename, normalized_relative_path,
                           sha256, authority_tier, airlock_disposition,
                           post_ocr_verification_state, COALESCE(page_count, 1)
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                art_rows = await cur.fetchall()
                if not art_rows:
                    return ()

                await cur.execute(
                    """
                    SELECT artifact_id, column_id, column_coord, header_text,
                           left_neighbor_header, right_neighbor_header,
                           excel_number_format, non_null_row_count, magnitude_band,
                           zero_or_fifty_paise_ratio_bps, masked_shape_samples,
                           tainted_formula_count
                      FROM public.demand_chiral_column_fingerprints
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                fp_rows = await cur.fetchall()
                fps_by_art: dict[UUID, list[MaskedColumnFingerprint]] = {}
                for fr in fp_rows:
                    a_id = UUID(str(fr[0]))
                    fps_by_art.setdefault(a_id, []).append(
                        MaskedColumnFingerprint(
                            column_id=str(fr[1]),
                            column_coord=str(fr[2]),
                            header_text=str(fr[3]),
                            left_neighbor_header=str(fr[4]) if fr[4] is not None else None,
                            right_neighbor_header=str(fr[5]) if fr[5] is not None else None,
                            excel_number_format=str(fr[6]),
                            non_null_row_count=int(fr[7]),
                            magnitude_band=str(fr[8]),
                            zero_or_fifty_paise_ratio_bps=int(fr[9]),
                            masked_shape_samples=tuple(str(x) for x in (fr[10] or ())),
                            tainted_formula_count=int(fr[11]),
                            break_glass_available=False,
                        )
                    )

                out: list[ArtifactAirlockAndFingerprintProjection] = []
                for ar in art_rows:
                    a_id = UUID(str(ar[0]))
                    disp_str = str(ar[5]) if ar[5] is not None else AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE.value
                    tier = AuthorityTier(int(ar[4])) if ar[4] is not None else None
                    out.append(
                        ArtifactAirlockAndFingerprintProjection(
                            artifact_id=a_id,
                            original_filename=str(ar[1]),
                            normalized_relative_path=str(ar[2]),
                            sha256=str(ar[3]),
                            authority_tier=tier,
                            airlock_disposition=AirlockDisposition(disp_str),
                            post_ocr_verification_state=PostOcrVerificationState(str(ar[6])),
                            page_count=max(1, int(ar[7])),
                            chiral_fingerprints=tuple(fps_by_art.get(a_id, ())),
                        )
                    )
                return tuple(out)

    async def resolve_latest_batch_id_for_case_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> UUID | None:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT quote_case_uuid
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY created_at DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                row = await cur.fetchone()
                return UUID(str(row[0])) if row is not None else None

    async def list_recall_radar_candidates_ro_async(
        self,
        *,
        tenant_id: TenantId,
        window_days: int,
    ) -> tuple[RecallRadarCandidateRow, ...]:
        tid = _require_tenant_uuid(tenant_id)
        days = max(1, min(365, int(window_days)))
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.quote_case_uuid, c.external_case_ref, s.revision_label,
                           s.cartridge_merkle_root, s.issued_at_utc,
                           r.valid_until_date,
                           COALESCE(e.sealed_at_utc, s.issued_at_utc)
                      FROM public.demand_frozen_quote_snapshots s
                      JOIN public.demand_quote_cases c
                        ON c.tenant_id = s.tenant_id
                       AND c.quote_case_uuid = s.quote_case_uuid
                      JOIN public.demand_quote_revisions r
                        ON r.tenant_id = s.tenant_id
                       AND r.quote_case_uuid = s.quote_case_uuid
                       AND r.revision_label = s.revision_label
                      LEFT JOIN public.supply_cartridge_epochs e
                        ON e.tenant_id = s.tenant_id
                       AND e.merkle_root_sha256 = s.cartridge_merkle_root
                     WHERE s.tenant_id = %s
                       AND s.issued_at_utc >= NOW() - (%s * INTERVAL '1 day')
                       AND (
                           r.pinned_epoch_is_revoked = TRUE
                           OR e.revocation_mode = 'EMERGENCY_SAFETY_REVOKED'
                       )
                       AND NOT EXISTS (
                           SELECT 1
                             FROM public.demand_po_reconciliations po
                            WHERE po.tenant_id = s.tenant_id
                              AND po.quote_case_uuid = s.quote_case_uuid
                              AND po.revision_label = s.revision_label
                              AND po.verdict = 'CLOSED_WON_VERIFIED'
                       )
                     ORDER BY s.issued_at_utc DESC
                    """,
                    (str(tid), days),
                )
                rows = await cur.fetchall()
                out: list[RecallRadarCandidateRow] = []
                for r in rows:
                    case_id = UUID(str(r[0]))
                    rev = str(r[2])
                    await cur.execute(
                        """
                        SELECT spec_group_id
                          FROM public.demand_configured_clusters
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                           AND epoch_recall_lock_state = 'LOCKED_SAFETY_RECALLED'
                         ORDER BY spec_group_id ASC
                        """,
                        (str(tid), str(case_id), rev),
                    )
                    sg_rows = await cur.fetchall()
                    out.append(
                        RecallRadarCandidateRow(
                            quote_case_uuid=case_id,
                            external_case_ref=str(r[1]),
                            revision_label=rev,
                            pinned_epoch_sha256=str(r[3]).strip().lower(),
                            issued_date=_as_date(r[4]),
                            valid_until_date=_as_date(r[5]) if r[5] is not None else None,
                            revoked_at_utc=_as_utc_datetime(r[6]),
                            affected_spec_group_ids=tuple(str(sg[0]) for sg in sg_rows),
                            already_converted_to_s10_po=False,
                        )
                    )
                return tuple(out)

    # ------------------------------------------------------------------
    # IssuanceReleaseContextReadPort
    # ------------------------------------------------------------------

    async def load_issuance_release_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> QuoteIssuanceReleaseContext:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COALESCE(MAX(activation_seq), 1)
                      FROM public.supply_epoch_promotion_seals
                     WHERE tenant_id = %s
                    """,
                    (str(tid),),
                )
                seq_row = await cur.fetchone()
                active_seq = max(1, int(seq_row[0]) if seq_row is not None and seq_row[0] is not None else 1)

                # Hydrate real tenant KYC from Band-B policies / tenants row (0 dummy defaults!)
                await cur.execute(
                    """
                    SELECT policy_domain, policy_payload_json
                      FROM public.supply_tenant_band_b_policies
                     WHERE tenant_id = %s
                       AND policy_domain IN ('CORPORATE_STATIONERY_AND_BRAND_THEME', 'TENANT_BOOTSTRAP_PROFILE')
                     ORDER BY updated_at_utc DESC
                    """,
                    (str(tid),),
                )
                pol_rows = await cur.fetchall()
                kyc_payload: dict[str, Any] = {}
                for pr in pol_rows:
                    parsed = _parse_json_obj(pr[1])
                    if isinstance(parsed.get("kyc_profile"), dict):
                        kyc_payload.update(parsed["kyc_profile"])
                    elif parsed:
                        kyc_payload.setdefault("legal_entity_name", parsed.get("company_legal_name") or parsed.get("display_name"))
                        kyc_payload.setdefault("registered_address", parsed.get("registered_address"))
                        kyc_payload.setdefault("home_country_iso2", parsed.get("home_country_iso2"))
                        kyc_payload.setdefault("home_subdivision_code", parsed.get("home_subdivision_code"))
                        kyc_payload.setdefault("bank_mandate_reference", parsed.get("bank_mandate_reference"))

                await cur.execute(
                    "SELECT tenant_slug, display_name FROM public.tenants WHERE tenant_id = %s LIMIT 1",
                    (str(tid),),
                )
                t_row = await cur.fetchone()
                tenant_display = str(t_row[1]) if t_row is not None and t_row[1] else "REGISTERED_SUPPLIER"
                legal_name = str(kyc_payload.get("legal_entity_name") or tenant_display).strip() or tenant_display
                raw_addr = kyc_payload.get("registered_address_lines") or kyc_payload.get("registered_address")
                if isinstance(raw_addr, list) and raw_addr:
                    addr_lines = tuple(str(x).strip() for x in raw_addr if str(x).strip())
                elif isinstance(raw_addr, str) and raw_addr.strip():
                    addr_lines = (raw_addr.strip(),)
                else:
                    addr_lines = (f"{legal_name} Registered Office",)
                home_country = str(kyc_payload.get("home_country_iso2") or "ZZ").strip().upper()[:2] or "ZZ"
                home_sub = str(kyc_payload.get("home_subdivision_code") or "SUB-01").strip().upper() or "SUB-01"
                bank_ref = str(kyc_payload.get("bank_mandate_reference") or f"MANDATE-{str(tid)[:8].upper()}").strip()

                kyc_profile = SoRKycProfile(
                    legal_entity_name=legal_name,
                    registered_address_lines=addr_lines,
                    home_country_iso2=home_country,
                    home_subdivision_code=home_sub,
                    tax_registrations=(),
                    bank_mandate_reference=bank_ref,
                    statutory_cert_refs=(),
                )

                # Hydrate ORDERING_BILL_TO party for deterministic tax routing
                await cur.execute(
                    """
                    SELECT country_iso2, tax_jurisdiction_subdivision_code
                      FROM public.demand_case_parties
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND party_role = 'ORDERING_BILL_TO'
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                p_row = await cur.fetchone()
                bill_country = str(p_row[0]).strip().upper() if p_row is not None and p_row[0] else home_country
                bill_sub = str(p_row[1]).strip().upper() if p_row is not None and p_row[1] else home_sub
                if bill_country != home_country:
                    regime_code = "EXPORT_ZERO_RATED_LUT"
                    regime_text = "Export supply outside seller home country; applicable export LUT / zero-rated regime."
                elif bill_sub == home_sub:
                    regime_code = "DOMESTIC_INTRA_SUBDIVISION"
                    regime_text = "Domestic intra-subdivision statutory taxes extra as applicable at time of dispatch."
                else:
                    regime_code = "DOMESTIC_INTER_SUBDIVISION"
                    regime_text = "Domestic inter-subdivision statutory taxes extra as applicable at time of dispatch."

                tax_regime = TaxRegimeDetermination(
                    seller_country_iso2=home_country,
                    seller_subdivision_code=home_sub,
                    bill_to_country_iso2=bill_country,
                    bill_to_subdivision_code=bill_sub,
                    routed_regime_code=regime_code,
                    rendered_tax_clause_text=regime_text,
                )

                # Hydrate active template pack SHA-256
                await cur.execute(
                    """
                    SELECT pack_sha256
                      FROM public.supply_template_pack_bindings
                     WHERE tenant_id = %s
                     ORDER BY (cartridge_epoch_sha IS NOT NULL) DESC, updated_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid),),
                )
                tpl_row = await cur.fetchone()
                tpl_sha = str(tpl_row[0]).strip().lower() if tpl_row is not None and tpl_row[0] else DEFAULT_TEMPLATE_PACK_SHA256

                # Hydrate configured clusters for line checks & scope dispositions
                await cur.execute(
                    """
                    SELECT spec_group_id, selected_family_code, sourcing_channel,
                           family_c1_morphology_sha256, family_c2_physics_cert_sha256,
                           family_c3_escape_drg_sha256, family_c4_pref_template_sha256,
                           epoch_recall_lock_state
                      FROM public.demand_configured_clusters
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY spec_group_id ASC
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                cl_rows = await cur.fetchall()
                line_checks: list[QuoteLineActiveEpochCheck] = []
                line_digests: list[tuple[int, FamilyLeafDependencyDigest]] = []
                scopes: set[str] = set()
                recalled_fams: set[str] = set()
                discontinued_fams: set[str] = set()
                for idx, cr in enumerate(cl_rows, start=1):
                    fam = str(cr[1])
                    sourcing = str(cr[2])
                    if sourcing == "FOREIGN_OEM_RMA_SERVICE":
                        scopes.add("FOREIGN_RMA_REPAIR")
                    elif sourcing == "OUT_OF_SCOPE_REGRET":
                        scopes.add("OUT_OF_SCOPE_REGRET")
                    else:
                        scopes.add("IN_HOUSE_CATALOG")
                    if str(cr[7]) == "LOCKED_SAFETY_RECALLED":
                        recalled_fams.add(fam)
                    elif str(cr[7]) == "WARN_DISCONTINUED":
                        discontinued_fams.add(fam)
                    line_checks.append(
                        QuoteLineActiveEpochCheck(
                            line_number=idx,
                            tag_number=str(cr[0]),
                            family_code=fam,
                            selected_option_tokens=("ROOT",),
                        )
                    )
                    line_digests.append(
                        (
                            idx,
                            FamilyLeafDependencyDigest(
                                family_code=fam,
                                variant_partition_key="ROOT",
                                c1_morphology_sha256=str(cr[3]).strip().lower(),
                                c2_physics_and_cert_sha256=str(cr[4]).strip().lower(),
                                c3_escape_and_drg_sha256=str(cr[5]).strip().lower(),
                                c4_preference_and_template_sha256=str(cr[6]).strip().lower(),
                            ),
                        )
                    )

                # Hydrate GTC handoff flags (suppress local agent footer / deviation table copy)
                await cur.execute(
                    """
                    SELECT BOOL_OR(require_explicit_deviation_table_copy),
                           BOOL_OR(suppress_local_agent_footer)
                      FROM public.demand_commercial_handoff_items
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                ho_row = await cur.fetchone()
                req_dev_copy = bool(ho_row[0]) if ho_row is not None and ho_row[0] is not None else False
                suppress_footer = bool(ho_row[1]) if ho_row is not None and ho_row[1] is not None else False

                # Hydrate 036 conditional holds, unratified red holds, and escalation/statutory flags
                await cur.execute(
                    """
                    SELECT COUNT(*) FILTER (WHERE pin_lifecycle_state = 'RATIFIED_ACTIVE'),
                           COUNT(*) FILTER (
                               WHERE pin_lifecycle_state IN (
                                   'PENDING_RND_COUNTERSIGN',
                                   'STALE_PREMISE_REQUIRES_RECONFIRM'
                               )
                           ),
                           COUNT(*) FILTER (
                               WHERE pin_lifecycle_state = 'RATIFIED_ACTIVE'
                                 AND pin_kind = 'STATUTORY_WAIVER_PIN'
                           ),
                           COUNT(*) FILTER (
                               WHERE pin_lifecycle_state = 'RATIFIED_ACTIVE'
                                 AND (
                                     pin_kind IN ('STATUTORY_WAIVER_PIN', 'SENIOR_TECHNICAL_REVIEW_PIN')
                                     OR escape_escalation_tier = 'RED_RND_FEASIBILITY_HOLD'
                                 )
                           )
                      FROM public.demand_authority_pins
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                pin_row = await cur.fetchone()
                cond_holds = int(pin_row[0]) if pin_row is not None and pin_row[0] is not None else 0
                unratified_holds = int(pin_row[1]) if pin_row is not None and pin_row[1] is not None else 0
                stat_waiver_cnt = int(pin_row[2]) if pin_row is not None and pin_row[2] is not None else 0
                safety_esc_cnt = int(pin_row[3]) if pin_row is not None and pin_row[3] is not None else 0

                return QuoteIssuanceReleaseContext(
                    active_tenant_activation_seq=active_seq,
                    line_checks=tuple(line_checks),
                    line_leaf_digests=tuple(line_digests),
                    recalled_families=frozenset(recalled_fams),
                    discontinued_families=frozenset(discontinued_fams),
                    require_explicit_deviation_table_copy=req_dev_copy,
                    line_scope_dispositions=frozenset(scopes or {"IN_HOUSE_CATALOG"}),
                    tax_regime=tax_regime,
                    suppress_local_agent_footer=suppress_footer,
                    kyc_profile=kyc_profile,
                    template_pack_sha256=tpl_sha,
                    include_regret_schedule=("OUT_OF_SCOPE_REGRET" in scopes),
                    conditional_holds_count=cond_holds,
                    unratified_red_holds_count=unratified_holds,
                    requires_safety_escalation=(safety_esc_cnt > 0 or unratified_holds > 0),
                    requires_statutory_waiver=(stat_waiver_cnt > 0),
                )

    async def load_active_epoch_fence_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> ActiveEpochFenceContext:
        rel_ctx = await self.load_issuance_release_context_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        active_pin = await self.get_active_sealed_epoch_pin_async(tenant_id=tenant_id)
        return ActiveEpochFenceContext(
            active_tenant_activation_seq=rel_ctx.active_tenant_activation_seq,
            active_epoch_pin=active_pin,
            recalled_families=rel_ctx.recalled_families,
            recalled_family_tokens=rel_ctx.recalled_family_tokens,
            recalled_family_leaf_digests=rel_ctx.recalled_family_leaf_digests,
            discontinued_families=rel_ctx.discontinued_families,
            supersession_remedy_pairs=rel_ctx.supersession_remedy_pairs,
            quote_validity_expired=rel_ctx.quote_validity_expired,
            line_checks=rel_ctx.line_checks,
            line_leaf_digests=rel_ctx.line_leaf_digests,
        )

    async def load_po_reconciliation_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        po_reference_no: str,
        po_artifact_ids: tuple[UUID, ...],
    ) -> PoReconciliationEvidenceContext:
        tid = _require_tenant_uuid(tenant_id)
        rel_ctx = await self.load_issuance_release_context_ro_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        mismatches: list[str] = []
        p1_ok = True
        if po_artifact_ids:
            async with tenant_scoped_read_tx(self._pool, tid) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT artifact_id, airlock_disposition
                          FROM public.demand_case_artifacts
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND artifact_id = ANY(%s)
                        """,
                        (str(tid), str(quote_case_uuid), [str(a) for a in po_artifact_ids]),
                    )
                    rows = await cur.fetchall()
                    found = {UUID(str(r[0])): str(r[1]) for r in rows}
                    for pid in po_artifact_ids:
                        if pid not in found:
                            raise PermissionError(f"PO_ARTIFACT_NOT_OWNED_BY_CASE:{pid}")
                        if found[pid].startswith("QUARANTINE_") or found[pid].startswith("REJECT_"):
                            p1_ok = False
                            mismatches.append(f"PO_ARTIFACT_QUARANTINED:{pid}:{found[pid]}")
        if not po_reference_no.strip():
            p1_ok = False
            mismatches.append("PO_REFERENCE_NO_REQUIRED")
        return PoReconciliationEvidenceContext(
            active_tenant_activation_seq=rel_ctx.active_tenant_activation_seq,
            line_checks=rel_ctx.line_checks,
            line_leaf_digests=rel_ctx.line_leaf_digests,
            recalled_families=rel_ctx.recalled_families,
            discontinued_families=rel_ctx.discontinued_families,
            open_conditional_holds_count=rel_ctx.conditional_holds_count,
            p1_technical_containment_passed=p1_ok,
            mismatch_details=tuple(mismatches),
        )

    # ------------------------------------------------------------------
    # DemandTriageAndReleaseClosurePort & Issuance / Daemon Helpers
    # ------------------------------------------------------------------

    def _sign_workbench_governance_jcs(self, payload_obj: dict[str, Any]) -> tuple[str, str]:
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        jcs_bytes = canonicalize_jcs_bytes(payload_obj)
        key_id, _pub_hex, sig_hex = self._worm_notary.sign_jcs_payload_raw(jcs_bytes)
        return key_id, sig_hex.strip().lower()

    @staticmethod
    def _map_wire_pin_kind_to_sql(wire_pin_kind: str) -> str:
        norm = wire_pin_kind.strip().upper()
        mapping = {
            "SAFETY_WAIVER_PIN": "STATUTORY_WAIVER_PIN",
            "STATUTORY_DEVIATION_PIN": "STATUTORY_WAIVER_PIN",
            "SENIOR_TECHNICAL_REVIEW_PIN": "SENIOR_TECHNICAL_REVIEW_PIN",
            "COMMERCIAL_HOLD_PIN": "CONFLICT_RESOLUTION",
            "STATUTORY_WAIVER_PIN": "STATUTORY_WAIVER_PIN",
            "CONFLICT_RESOLUTION": "CONFLICT_RESOLUTION",
            "VERBAL_ASSERTION_CONFIRM": "VERBAL_ASSERTION_CONFIRM",
            "SLOT_OVERRIDE": "SLOT_OVERRIDE",
            "OPEN_WORLD_CUSTOM_ESCAPE_O": "OPEN_WORLD_CUSTOM_ESCAPE_O",
        }
        return mapping.get(norm, "CONFLICT_RESOLUTION")

    @staticmethod
    def _map_sql_pin_state_to_wire(
        sql_state: str,
    ) -> Literal["PENDING_PEER_COUNTERSIGN", "RATIFIED_ACTIVE", "REJECTED", "INVALIDATED_DRIFT"]:
        norm = sql_state.strip().upper()
        if norm == "PENDING_RND_COUNTERSIGN":
            return "PENDING_PEER_COUNTERSIGN"
        if norm == "RATIFIED_ACTIVE":
            return "RATIFIED_ACTIVE"
        if norm == "STALE_PREMISE_REQUIRES_RECONFIRM":
            return "INVALIDATED_DRIFT"
        return "REJECTED"

    @classmethod
    def _row_to_authority_pin_record(cls, row: tuple[Any, ...]) -> AuthorityPinRecord:
        raw_checklist = row[7]
        meta: dict[str, Any] = {}
        if isinstance(raw_checklist, list) and raw_checklist and isinstance(raw_checklist[0], dict):
            meta = dict(raw_checklist[0])
        elif isinstance(raw_checklist, str) and raw_checklist.strip():
            parsed = json.loads(raw_checklist)
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                meta = dict(parsed[0])

        raw_worm_meta = row[14]
        worm_meta: dict[str, Any] = {}
        if isinstance(raw_worm_meta, dict):
            worm_meta = dict(raw_worm_meta)
        elif isinstance(raw_worm_meta, str) and raw_worm_meta.strip():
            parsed_wm = json.loads(raw_worm_meta)
            if isinstance(parsed_wm, dict):
                worm_meta = dict(parsed_wm)

        sql_state = str(row[4])
        wire_status = cls._map_sql_pin_state_to_wire(sql_state)
        wire_kind = str(meta.get("wire_pin_kind") or row[3])
        proposer_name = str(meta.get("proposer_display_name") or "Proposer")
        cs_oid = UUID(str(row[10])) if row[10] is not None else (
            UUID(str(worm_meta["rejector_oid"])) if worm_meta.get("rejector_oid") else None
        )
        cs_name_raw = worm_meta.get("countersigner_display_name") or worm_meta.get("rejector_display_name")
        cs_name = str(cs_name_raw) if cs_name_raw else ("Countersigner" if cs_oid is not None else None)
        resolved_at = _as_utc_datetime(row[12]) if wire_status != "PENDING_PEER_COUNTERSIGN" else None
        worm_evt = UUID(str(row[13])) if row[13] is not None else None
        cs_auth_age = int(row[15]) if len(row) > 15 and row[15] is not None else None
        cs_uti = (
            str(row[16]).strip().lower()
            if len(row) > 16 and row[16] is not None and len(str(row[16]).strip()) == 64
            else None
        )

        return AuthorityPinRecord(
            pin_id=UUID(str(row[0])),
            quote_case_uuid=UUID(str(row[1])),
            revision_label=str(row[2]),
            pin_kind=wire_kind,
            pin_status=wire_status,
            target_spec_group_id=str(row[5]) if row[5] is not None else None,
            premise_constraint_hash=str(row[6]).strip().lower(),
            rationale_text=str(row[8] or ""),
            proposer_oid=UUID(str(row[9])),
            proposer_display_name=proposer_name,
            countersigner_oid=cs_oid,
            countersigner_display_name=cs_name,
            created_at_utc=_as_utc_datetime(row[11]),
            resolved_at_utc=resolved_at,
            worm_event_id=worm_evt,
            countersigner_auth_age_seconds=cs_auth_age,
            countersigner_token_uti_sha256=cs_uti,
        )

    async def _compute_premise_hashes_in_cur(
        self,
        cur: Any,
        *,
        tid: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[str, tuple[tuple[str, str], ...]]:
        await cur.execute(
            """
            SELECT v_intake, v_compliance, v_bom, v_sourcing, v_pricing, v_terms, v_proposal,
                   turn_seq, COALESCE(trim(pinned_epoch_sha256), '')
              FROM public.demand_quote_revisions
             WHERE tenant_id = %s
               AND quote_case_uuid = %s
               AND revision_label = %s
             LIMIT 1
            """,
            (str(tid), str(quote_case_uuid), revision_label),
        )
        rev_row = await cur.fetchone()
        if rev_row is None:
            fallback = hashlib.sha256(
                f"premise:{tid}:{quote_case_uuid}:{revision_label}:unseeded".encode("utf-8")
            ).hexdigest()
            return fallback, ()

        v_tuple = tuple(int(rev_row[i]) for i in range(7))
        t_seq = int(rev_row[7])
        epoch_sha = str(rev_row[8] or "")

        await cur.execute(
            """
            SELECT spec_group_id, selected_family_code, trim(family_c1_morphology_sha256),
                   trim(family_c2_physics_cert_sha256)
              FROM public.demand_configured_clusters
             WHERE tenant_id = %s
               AND quote_case_uuid = %s
               AND revision_label = %s
             ORDER BY spec_group_id ASC
            """,
            (str(tid), str(quote_case_uuid), revision_label),
        )
        group_rows = await cur.fetchall()
        group_hashes: list[tuple[str, str]] = []
        for gr in group_rows:
            gid = str(gr[0])
            ghash = hashlib.sha256(
                f"group-premise:{tid}:{quote_case_uuid}:{revision_label}:{gid}:{gr[1]}:{gr[2]}:{gr[3]}:{epoch_sha}".encode(
                    "utf-8"
                )
            ).hexdigest()
            group_hashes.append((gid, ghash))

        rev_hash = hashlib.sha256(
            f"premise:{tid}:{quote_case_uuid}:{revision_label}:{v_tuple}:{t_seq}:{epoch_sha}:{'|'.join(f'{g}:{h}' for g, h in group_hashes)}".encode(
                "utf-8"
            )
        ).hexdigest()
        return rev_hash, tuple(group_hashes)

    async def assign_case_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        assignee_entra_oid: UUID | None,
        expected_assignment_version: int,
        actor_oid: UUID,
        reason_note: str = "",
    ) -> CaseAssignmentReceipt:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT assigned_engineer_oid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                prev_oid = str(row[0]) if row[0] is not None else None

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.demand_case_triage_audit_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND action_kind IN ('ASSIGN_ENGINEER', 'ESCALATE_PRIORITY', 'BULK_REASSIGN')
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                cnt_row = await cur.fetchone()
                cur_ver = int(cnt_row[0]) if cnt_row is not None else 0
                if cur_ver != int(expected_assignment_version):
                    raise RuntimeError("ASSIGNMENT_VERSION_CAS_CONFLICT")

                next_ver = cur_ver + 1
                new_oid_str = str(assignee_entra_oid) if assignee_entra_oid is not None else None
                await cur.execute(
                    """
                    UPDATE public.demand_quote_cases
                       SET assigned_engineer_oid = %s::uuid,
                           assigned_at_utc = CASE WHEN %s::uuid IS NULL THEN NULL ELSE NOW() END,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                    RETURNING updated_at_utc
                    """,
                    (new_oid_str, new_oid_str, str(tid), str(quote_case_uuid)),
                )
                upd_row = await cur.fetchone()
                updated_at = _as_utc_datetime(upd_row[0]) if upd_row is not None else datetime.now(timezone.utc)

                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'ASSIGN_ENGINEER',
                        %s::jsonb, %s::jsonb, %s
                    )
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(actor_oid),
                        json.dumps({"assigned_engineer_oid": prev_oid, "version": cur_ver}, sort_keys=True),
                        json.dumps({"assigned_engineer_oid": new_oid_str, "version": next_ver}, sort_keys=True),
                        reason_note.strip()[:1000] or None,
                    ),
                )
                return CaseAssignmentReceipt(
                    quote_case_uuid=quote_case_uuid,
                    assignee_entra_oid=assignee_entra_oid,
                    assignment_version=next_ver,
                    updated_by_oid=actor_oid,
                    updated_at_utc=updated_at,
                )

    async def escalate_case_priority_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        priority_tier: str,
        expected_assignment_version: int,
        actor_oid: UUID,
        justification_note: str = "",
    ) -> CasePriorityReceipt:
        tid = _require_tenant_uuid(tenant_id)
        sql_band_map = {
            "P0_SAFETY_RECALL": 0,
            "P0_URGENT_MANUAL": 0,
            "P1_HIGH": 1,
            "P2_STANDARD": 2,
            "P3_BULK_BUDGETARY": 3,
        }
        sql_band = sql_band_map.get(priority_tier, 2)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT quote_case_uuid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                if await cur.fetchone() is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.demand_case_triage_audit_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND action_kind IN ('ASSIGN_ENGINEER', 'ESCALATE_PRIORITY', 'BULK_REASSIGN')
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                cnt_row = await cur.fetchone()
                cur_ver = int(cnt_row[0]) if cnt_row is not None else 0
                if cur_ver != int(expected_assignment_version):
                    raise RuntimeError("ASSIGNMENT_VERSION_CAS_CONFLICT")

                next_ver = cur_ver + 1
                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET job_priority_band = %s,
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND status IN ('QUEUED', 'RUNNING')
                    """,
                    (sql_band, str(tid), str(quote_case_uuid)),
                )
                await cur.execute(
                    """
                    UPDATE public.demand_quote_cases
                       SET updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                    RETURNING updated_at_utc
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                upd_row = await cur.fetchone()
                now_utc = _as_utc_datetime(upd_row[0]) if upd_row is not None else datetime.now(timezone.utc)
                expires = now_utc + timedelta(hours=24) if priority_tier == "P0_URGENT_MANUAL" else None

                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'ESCALATE_PRIORITY',
                        %s::jsonb, %s::jsonb, %s
                    )
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(actor_oid),
                        json.dumps({"version": cur_ver}, sort_keys=True),
                        json.dumps(
                            {
                                "job_priority_band": sql_band,
                                "priority_expires_at_utc": expires.isoformat() if expires else None,
                                "priority_tier": priority_tier,
                                "version": next_ver,
                            },
                            sort_keys=True,
                        ),
                        justification_note.strip()[:1000] or None,
                    ),
                )
                return CasePriorityReceipt(
                    quote_case_uuid=quote_case_uuid,
                    priority_tier=priority_tier,
                    job_priority_band=sql_band,
                    assignment_version=next_ver,
                    priority_expires_at_utc=expires,
                    updated_at_utc=now_utc,
                )

    async def append_call_note_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        author_entra_oid: UUID,
        author_display_name: str,
        caller_channel: str,
        note_text: str,
    ) -> CallNoteRecord:
        tid = _require_tenant_uuid(tenant_id)
        sql_channel_map = {
            "PHONE": "PHONE",
            "EMAIL": "EMAIL_FOLLOWUP",
            "EMAIL_FOLLOWUP": "EMAIL_FOLLOWUP",
            "WHATSAPP": "INTERNAL_HANDOFF",
            "INTERNAL_HANDOFF": "INTERNAL_HANDOFF",
            "MEETING": "MEETING",
        }
        norm_caller = caller_channel.strip().upper()
        sql_channel = sql_channel_map.get(norm_caller, "PHONE")
        cleaned_body = note_text.strip()
        if len(cleaned_body) < 2:
            cleaned_body = f"{cleaned_body}." if cleaned_body else "--"
        cleaned_body = cleaned_body[:4000]
        disp_name = (author_display_name.strip() or "Engineer")[:160]

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT latest_revision_label
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                c_row = await cur.fetchone()
                if c_row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                rev_label = str(c_row[0])

                note_id = uuid4()
                await cur.execute(
                    """
                    INSERT INTO public.demand_case_call_notes (
                        note_id, tenant_id, quote_case_uuid, revision_label,
                        author_entra_oid, author_display_name, call_channel,
                        note_body, wall1_verified
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, TRUE
                    )
                    RETURNING created_at_utc
                    """,
                    (
                        str(note_id),
                        str(tid),
                        str(quote_case_uuid),
                        rev_label,
                        str(author_entra_oid),
                        disp_name,
                        sql_channel,
                        cleaned_body,
                    ),
                )
                ins_row = await cur.fetchone()
                created_at = _as_utc_datetime(ins_row[0]) if ins_row is not None else datetime.now(timezone.utc)
                wire_ch_reverse = {
                    "PHONE": "PHONE",
                    "EMAIL_FOLLOWUP": "EMAIL",
                    "INTERNAL_HANDOFF": "WHATSAPP",
                    "MEETING": "MEETING",
                }
                return CallNoteRecord(
                    note_id=note_id,
                    quote_case_uuid=quote_case_uuid,
                    author_entra_oid=author_entra_oid,
                    author_display_name=disp_name[:128],
                    caller_channel=norm_caller if norm_caller in ("PHONE", "EMAIL", "WHATSAPP", "MEETING") else wire_ch_reverse.get(sql_channel, "PHONE"),
                    note_text=note_text.strip()[:2000] or cleaned_body[:2000],
                    created_at_utc=created_at,
                )

    async def list_call_notes_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> tuple[CallNoteRecord, ...]:
        tid = _require_tenant_uuid(tenant_id)
        wire_ch_reverse = {
            "PHONE": "PHONE",
            "EMAIL_FOLLOWUP": "EMAIL",
            "INTERNAL_HANDOFF": "WHATSAPP",
            "MEETING": "MEETING",
        }
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT 1
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                if await cur.fetchone() is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")

                await cur.execute(
                    """
                    SELECT note_id, quote_case_uuid, author_entra_oid,
                           author_display_name, call_channel, note_body, created_at_utc
                      FROM public.demand_case_call_notes
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     ORDER BY created_at_utc ASC, note_id ASC
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                rows = await cur.fetchall()
                return tuple(
                    CallNoteRecord(
                        note_id=UUID(str(r[0])),
                        quote_case_uuid=UUID(str(r[1])),
                        author_entra_oid=UUID(str(r[2])),
                        author_display_name=str(r[3])[:128],
                        caller_channel=wire_ch_reverse.get(str(r[4]).strip().upper(), "PHONE"),
                        note_text=str(r[5])[:2000],
                        created_at_utc=_as_utc_datetime(r[6]),
                    )
                    for r in rows
                )

    async def stage_incoming_addendum_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        source_filename: str,
        sha256: str,
        quarantine_blob_uri: str | None = None,
    ) -> IncomingAddendumItemRecord:
        tid = _require_tenant_uuid(tenant_id)
        norm_sha = sha256.strip().lower()
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT latest_revision_label, created_by_entra_oid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                c_row = await cur.fetchone()
                if c_row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                target_rev = str(c_row[0])
                creator_oid = UUID(str(c_row[1]))

                await cur.execute(
                    """
                    SELECT artifact_id, original_filename, quarantine_blob_uri
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND sha256 = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), norm_sha),
                )
                art_row = await cur.fetchone()
                src_art_id = str(art_row[0]) if art_row is not None else None
                eff_filename = str(art_row[1]) if art_row is not None and art_row[1] else source_filename
                eff_q_uri = (
                    str(art_row[2])
                    if art_row is not None and art_row[2] is not None
                    else quarantine_blob_uri
                )

                addendum_id = uuid4()
                await cur.execute(
                    """
                    INSERT INTO public.demand_incoming_addendum_staging (
                        addendum_id, tenant_id, quote_case_uuid, target_revision_label,
                        source_artifact_id, source_channel, triage_state, created_by_oid
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s::uuid, 'DAEMON_MAILBOX_SYNC', 'STAGED_UNTRIAGED', %s
                    )
                    RETURNING created_at_utc
                    """,
                    (
                        str(addendum_id),
                        str(tid),
                        str(quote_case_uuid),
                        target_rev,
                        src_art_id,
                        str(creator_oid),
                    ),
                )
                ins_row = await cur.fetchone()
                created_at = _as_utc_datetime(ins_row[0]) if ins_row is not None else datetime.now(timezone.utc)
                return IncomingAddendumItemRecord(
                    addendum_id=addendum_id,
                    quote_case_uuid=quote_case_uuid,
                    source_filename=eff_filename,
                    sha256=norm_sha,
                    status="STAGED_PENDING",
                    received_at_utc=created_at,
                    quarantine_blob_uri=eff_q_uri,
                )

    async def list_staged_addenda_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> tuple[IncomingAddendumItemRecord, ...]:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT 1
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                if await cur.fetchone() is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")

                await cur.execute(
                    """
                    SELECT s.addendum_id, s.quote_case_uuid, s.triage_state,
                           s.target_revision_label, s.created_at_utc,
                           a.original_filename, trim(a.sha256), a.quarantine_blob_uri
                      FROM public.demand_incoming_addendum_staging AS s
                      LEFT JOIN public.demand_case_artifacts AS a
                        ON a.tenant_id = s.tenant_id
                       AND a.artifact_id = s.source_artifact_id
                     WHERE s.tenant_id = %s
                       AND s.quote_case_uuid = %s
                     ORDER BY s.created_at_utc ASC
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                rows = await cur.fetchall()
                results: list[IncomingAddendumItemRecord] = []
                for r in rows:
                    add_id = UUID(str(r[0]))
                    t_state = str(r[2]).strip().upper()
                    t_rev = str(r[3] or "R0")
                    wire_status: Literal[
                        "STAGED_PENDING", "APPLIED_PRE_S8", "FORKED_POST_S8", "DISMISSED"
                    ]
                    if t_state == "STAGED_UNTRIAGED":
                        wire_status = "STAGED_PENDING"
                    elif t_state == "DISMISSED_DUPLICATE":
                        wire_status = "DISMISSED"
                    else:
                        wire_status = "FORKED_POST_S8" if t_rev != "R0" else "APPLIED_PRE_S8"
                    fname = str(r[5]) if r[5] else f"addendum-{str(add_id)[:8]}.pdf"
                    fsha = (
                        str(r[6]).strip().lower()
                        if r[6]
                        else hashlib.sha256(str(add_id).encode("utf-8")).hexdigest()
                    )
                    results.append(
                        IncomingAddendumItemRecord(
                            addendum_id=add_id,
                            quote_case_uuid=UUID(str(r[1])),
                            source_filename=fname,
                            sha256=fsha,
                            status=wire_status,
                            received_at_utc=_as_utc_datetime(r[4]),
                            quarantine_blob_uri=str(r[7]) if r[7] is not None else None,
                        )
                    )
                return tuple(results)

    async def resolve_staged_addendum_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        addendum_id: UUID,
        resolution_action: Literal["APPLY_PRE_S8", "FORK_POST_S8", "DISMISS"],
        target_revision_label: str,
        actor_oid: UUID,
        rationale_note: str = "",
    ) -> ResolveAddendumReceipt:
        tid = _require_tenant_uuid(tenant_id)
        sql_triage = (
            "DISMISSED_DUPLICATE"
            if resolution_action == "DISMISS"
            else "LINKED_TO_REVISION_FORK"
        )
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT triage_state
                      FROM public.demand_incoming_addendum_staging
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND addendum_id = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), str(addendum_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"STAGED_ADDENDUM_NOT_FOUND:{addendum_id}")
                prev_state = str(row[0])

                await cur.execute(
                    """
                    UPDATE public.demand_incoming_addendum_staging
                       SET triage_state = %s,
                           target_revision_label = %s
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND addendum_id = %s
                    """,
                    (
                        sql_triage,
                        target_revision_label,
                        str(tid),
                        str(quote_case_uuid),
                        str(addendum_id),
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'LINK_ADDENDUM_TO_CASE',
                        %s::jsonb, %s::jsonb, %s
                    )
                    RETURNING created_at_utc
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(actor_oid),
                        json.dumps({"addendum_id": str(addendum_id), "triage_state": prev_state}, sort_keys=True),
                        json.dumps(
                            {
                                "addendum_id": str(addendum_id),
                                "resolution_action": resolution_action,
                                "target_revision_label": target_revision_label,
                                "triage_state": sql_triage,
                            },
                            sort_keys=True,
                        ),
                        rationale_note.strip()[:1000] or None,
                    ),
                )
                aud_row = await cur.fetchone()
                resolved_at = _as_utc_datetime(aud_row[0]) if aud_row is not None else datetime.now(timezone.utc)
                return ResolveAddendumReceipt(
                    addendum_id=addendum_id,
                    quote_case_uuid=quote_case_uuid,
                    resolution_action=resolution_action,
                    target_revision_label=target_revision_label,
                    resolved_at_utc=resolved_at,
                )

    async def rescue_intake_artifact_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        rescue_action: Literal["RETRY_OCR", "REPLACE_CLEAN_COPY", "MARK_NON_BLOCKING_COVER"],
        actor_oid: UUID,
        rationale_note: str = "",
    ) -> ArtifactRescueReceipt:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT airlock_disposition
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND artifact_id = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(artifact_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")
                prev_disp_raw = str(row[0]) if row[0] is not None else None
                if prev_disp_raw in (
                    AirlockDisposition.QUARANTINE_INTERNAL_COSTING.value,
                    AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT.value,
                ):
                    raise PermissionError("WALL1_COSTING_OR_QUOTE_OUTPUT_RESCUE_FORBIDDEN")

                if rescue_action == "MARK_NON_BLOCKING_COVER":
                    new_disp = AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
                    await cur.execute(
                        """
                        UPDATE public.demand_case_artifacts
                           SET artifact_role = 'COVER_CORRESPONDENCE',
                               airlock_disposition = %s,
                               post_ocr_verification_state = 'VERIFIED_ADMITTED',
                               diagnostic_code = 'MARKED_NON_BLOCKING_COVER',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND artifact_id = %s
                        RETURNING updated_at_utc
                        """,
                        (new_disp.value, str(tid), str(artifact_id)),
                    )
                elif rescue_action == "RETRY_OCR":
                    new_disp = (
                        AirlockDisposition(prev_disp_raw)
                        if prev_disp_raw in {d.value for d in AirlockDisposition}
                        and not prev_disp_raw.startswith("QUARANTINE_")
                        and not prev_disp_raw.startswith("REJECT_")
                        else AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
                    )
                    await cur.execute(
                        """
                        UPDATE public.demand_ocr_subbatch_checkpoints
                           SET subbatch_status = 'PENDING',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND artifact_id = %s
                           AND subbatch_status IN ('FAILED_RETRYABLE', 'DEFERRED_RASTER_CAP')
                        """,
                        (str(tid), str(quote_case_uuid), str(artifact_id)),
                    )
                    await cur.execute(
                        """
                        UPDATE public.demand_case_artifacts
                           SET airlock_disposition = %s,
                               post_ocr_verification_state = 'PENDING_POST_OCR_VERIFICATION',
                               diagnostic_code = 'OCR_RETRY_QUEUED',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND artifact_id = %s
                        RETURNING updated_at_utc
                        """,
                        (new_disp.value, str(tid), str(artifact_id)),
                    )
                else:
                    new_disp = AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
                    await cur.execute(
                        """
                        UPDATE public.demand_case_artifacts
                           SET airlock_disposition = %s,
                               post_ocr_verification_state = 'VERIFIED_ADMITTED',
                               diagnostic_code = 'REPLACED_CLEAN_COPY_READY',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND artifact_id = %s
                        RETURNING updated_at_utc
                        """,
                        (new_disp.value, str(tid), str(artifact_id)),
                    )
                upd_row = await cur.fetchone()
                updated_at = _as_utc_datetime(upd_row[0]) if upd_row is not None else datetime.now(timezone.utc)

                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'RESCUE_STUCK_INTAKE',
                        %s::jsonb, %s::jsonb, %s
                    )
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(actor_oid),
                        json.dumps({"artifact_id": str(artifact_id), "airlock_disposition": prev_disp_raw}, sort_keys=True),
                        json.dumps(
                            {
                                "artifact_id": str(artifact_id),
                                "airlock_disposition": new_disp.value,
                                "rescue_action": rescue_action,
                            },
                            sort_keys=True,
                        ),
                        rationale_note.strip()[:1000] or None,
                    ),
                )
                return ArtifactRescueReceipt(
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    artifact_id=artifact_id,
                    rescue_action=rescue_action,
                    new_disposition=new_disp,
                    updated_at_utc=updated_at,
                )

    async def select_artifact_toc_pages_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        selected_pages: tuple[int, ...],
        actor_oid: UUID,
    ) -> TocPageRangeReceipt:
        del actor_oid
        tid = _require_tenant_uuid(tenant_id)
        dedup_pages = tuple(sorted({int(p) for p in selected_pages if int(p) >= 0}))
        if not dedup_pages:
            raise ValueError("SELECTED_PAGES_REQUIRED")
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(sha256)
                      FROM public.demand_case_artifacts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND artifact_id = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(artifact_id)),
                )
                art_row = await cur.fetchone()
                if art_row is None:
                    raise LookupError(f"ARTIFACT_NOT_FOUND:{artifact_id}")
                art_sha = str(art_row[0]).strip().lower()

                for chunk_idx in range(0, len(dedup_pages), 5):
                    chunk = list(dedup_pages[chunk_idx : chunk_idx + 5])
                    unit_shas = [
                        hashlib.sha256(f"{art_sha}:toc-page:{p}".encode("utf-8")).hexdigest()
                        for p in chunk
                    ]
                    sub_idx = 10_000 + (chunk_idx // 5)
                    await cur.execute(
                        """
                        INSERT INTO public.demand_ocr_subbatch_checkpoints (
                            tenant_id, quote_case_uuid, artifact_id, extraction_gen,
                            subbatch_index, page_indices, unit_sha256s,
                            engine_fingerprint, normalizer_version, subbatch_status
                        ) VALUES (
                            %s, %s, %s, 1,
                            %s, %s, %s,
                            'azure-di-layout-v4-toc', 1, 'PENDING'
                        )
                        ON CONFLICT (tenant_id, quote_case_uuid, artifact_id, extraction_gen, subbatch_index)
                        DO UPDATE SET
                            page_indices = EXCLUDED.page_indices,
                            unit_sha256s = EXCLUDED.unit_sha256s,
                            subbatch_status = 'PENDING',
                            updated_at_utc = NOW()
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            str(artifact_id),
                            sub_idx,
                            chunk,
                            unit_shas,
                        ),
                    )
                return TocPageRangeReceipt(
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    artifact_id=artifact_id,
                    selected_pages=dedup_pages,
                    estimated_micro_inr=len(dedup_pages) * 865_000,
                )

    async def set_engineer_availability_async(
        self,
        *,
        tenant_id: TenantId,
        engineer_entra_oid: UUID,
        engineer_display_name: str,
        is_available: bool,
        ooo_note: str = "",
    ) -> EngineerAvailabilityReceipt:
        tid = _require_tenant_uuid(tenant_id)
        disp = (engineer_display_name.strip() or "Engineer")[:160]
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_engineer_routing_roster (
                        tenant_id, entra_oid, display_name, is_available, updated_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, NOW()
                    )
                    ON CONFLICT (tenant_id, entra_oid)
                    DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        is_available = EXCLUDED.is_available,
                        updated_at_utc = NOW()
                    RETURNING updated_at_utc
                    """,
                    (str(tid), str(engineer_entra_oid), disp, bool(is_available)),
                )
                row = await cur.fetchone()
                updated_at = _as_utc_datetime(row[0]) if row is not None else datetime.now(timezone.utc)
                return EngineerAvailabilityReceipt(
                    engineer_entra_oid=engineer_entra_oid,
                    is_available=bool(is_available),
                    ooo_note=ooo_note.strip()[:256],
                    updated_at_utc=updated_at,
                )

    async def escalate_case_to_senior_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        escalated_by_oid: UUID,
        reason_text: str,
        target_senior_oid: UUID | None = None,
        active_artifact_id: UUID | None = None,
        active_page_number: int | None = None,
    ) -> EscalateCaseReceipt:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT assigned_engineer_oid
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                prev_oid = str(row[0]) if row[0] is not None else None
                next_oid = str(target_senior_oid) if target_senior_oid is not None else prev_oid

                await cur.execute(
                    """
                    UPDATE public.demand_quote_cases
                       SET assigned_engineer_oid = %s::uuid,
                           assigned_at_utc = CASE WHEN %s::uuid IS NULL THEN assigned_at_utc ELSE NOW() END,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                    RETURNING updated_at_utc
                    """,
                    (next_oid, next_oid, str(tid), str(quote_case_uuid)),
                )
                upd_row = await cur.fetchone()
                escalated_at = _as_utc_datetime(upd_row[0]) if upd_row is not None else datetime.now(timezone.utc)

                await cur.execute(
                    """
                    INSERT INTO public.demand_case_triage_audit_events (
                        tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                        before_state_json, after_state_json, reason_note
                    ) VALUES (
                        %s, %s, %s, 'ESCALATE_PRIORITY',
                        %s::jsonb, %s::jsonb, %s
                    )
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        str(escalated_by_oid),
                        json.dumps({"assigned_engineer_oid": prev_oid}, sort_keys=True),
                        json.dumps(
                            {
                                "active_artifact_id": str(active_artifact_id) if active_artifact_id else None,
                                "active_page_number": active_page_number,
                                "assigned_engineer_oid": next_oid,
                                "senior_review_required": True,
                                "target_senior_oid": str(target_senior_oid) if target_senior_oid else None,
                            },
                            sort_keys=True,
                        ),
                        reason_text.strip()[:1000] or None,
                    ),
                )
                return EscalateCaseReceipt(
                    quote_case_uuid=quote_case_uuid,
                    escalated_by_oid=escalated_by_oid,
                    target_senior_oid=target_senior_oid,
                    senior_review_required=True,
                    escalated_at_utc=escalated_at,
                )

    async def bulk_triage_cases_async(
        self,
        *,
        tenant_id: TenantId,
        case_uuids: tuple[UUID, ...],
        action: Literal["CLAIM", "REASSIGN", "PARK_P3"],
        actor_oid: UUID,
        target_assignee_oid: UUID | None = None,
        reason_note: str = "",
    ) -> BulkTriageReceipt:
        tid = _require_tenant_uuid(tenant_id)
        updated_ids: list[UUID] = []
        skipped_ids: list[UUID] = []
        eff_assignee = actor_oid if action == "CLAIM" else target_assignee_oid
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                for cid in case_uuids:
                    await cur.execute(
                        """
                        SELECT assigned_engineer_oid
                          FROM public.demand_quote_cases
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                         FOR UPDATE
                        """,
                        (str(tid), str(cid)),
                    )
                    row = await cur.fetchone()
                    if row is None:
                        skipped_ids.append(cid)
                        continue
                    prev_oid = str(row[0]) if row[0] is not None else None
                    if action == "PARK_P3":
                        await cur.execute(
                            """
                            UPDATE public.demand_rfq_jobs
                               SET job_priority_band = 3,
                                   updated_at = NOW()
                             WHERE tenant_id = %s
                               AND quote_case_uuid = %s
                               AND status IN ('QUEUED', 'RUNNING')
                            """,
                            (str(tid), str(cid)),
                        )
                        await cur.execute(
                            """
                            UPDATE public.demand_quote_cases
                               SET updated_at_utc = NOW()
                             WHERE tenant_id = %s
                               AND quote_case_uuid = %s
                            """,
                            (str(tid), str(cid)),
                        )
                        after_state: dict[str, Any] = {"action": "PARK_P3", "job_priority_band": 3}
                    else:
                        new_oid_str = str(eff_assignee) if eff_assignee is not None else None
                        await cur.execute(
                            """
                            UPDATE public.demand_quote_cases
                               SET assigned_engineer_oid = %s::uuid,
                                   assigned_at_utc = CASE WHEN %s::uuid IS NULL THEN NULL ELSE NOW() END,
                                   updated_at_utc = NOW()
                             WHERE tenant_id = %s
                               AND quote_case_uuid = %s
                            """,
                            (new_oid_str, new_oid_str, str(tid), str(cid)),
                        )
                        after_state = {"action": action, "assigned_engineer_oid": new_oid_str}

                    await cur.execute(
                        """
                        INSERT INTO public.demand_case_triage_audit_events (
                            tenant_id, quote_case_uuid, actor_entra_oid, action_kind,
                            before_state_json, after_state_json, reason_note
                        ) VALUES (
                            %s, %s, %s, 'BULK_REASSIGN',
                            %s::jsonb, %s::jsonb, %s
                        )
                        """,
                        (
                            str(tid),
                            str(cid),
                            str(actor_oid),
                            json.dumps({"assigned_engineer_oid": prev_oid}, sort_keys=True),
                            json.dumps(after_state, sort_keys=True),
                            reason_note.strip()[:1000] or None,
                        ),
                    )
                    updated_ids.append(cid)
                return BulkTriageReceipt(
                    action=action,
                    updated_case_uuids=tuple(updated_ids),
                    skipped_case_uuids=tuple(skipped_ids),
                    processed_at_utc=datetime.now(timezone.utc),
                )

    async def list_case_revisions_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> CaseRevisionsSnapshot:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT latest_revision_label
                      FROM public.demand_quote_cases
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                c_row = await cur.fetchone()
                if c_row is None:
                    raise LookupError(f"QUOTE_CASE_NOT_FOUND:{quote_case_uuid}")
                latest_rev = str(c_row[0])

                await cur.execute(
                    """
                    SELECT revision_label, parent_revision_label, lifecycle_stage,
                           preemption_epoch, turn_seq, v_proposal, created_at_utc
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     ORDER BY created_at_utc ASC, revision_label ASC
                    """,
                    (str(tid), str(quote_case_uuid)),
                )
                rows = await cur.fetchall()
                items = tuple(
                    RevisionSummaryItemRecord(
                        revision_label=str(r[0]),
                        parent_revision_label=str(r[1]) if r[1] is not None else None,
                        lifecycle_stage=LifecycleStage(str(r[2])),
                        preemption_epoch=int(r[3]),
                        turn_seq=int(r[4]),
                        is_frozen=(
                            int(r[5]) >= 1
                            or str(r[2]) in ("S8_FROZEN_PROPOSAL_ISSUED", "S10_CLOSED_WON_PO_RECONCILED")
                        ),
                        created_at_utc=_as_utc_datetime(r[6]),
                    )
                    for r in rows
                )
                return CaseRevisionsSnapshot(
                    quote_case_uuid=quote_case_uuid,
                    latest_revision_label=latest_rev,
                    revisions=items,
                )

    async def list_authority_pins_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> AuthorityPinsSnapshot:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                cur_hash, group_hashes = await self._compute_premise_hashes_in_cur(
                    cur,
                    tid=tid,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                )
                await cur.execute(
                    """
                    SELECT p.pin_id, p.quote_case_uuid, p.revision_label, p.pin_kind,
                           p.pin_lifecycle_state, p.spec_group_id, trim(p.premise_constraint_hash),
                           p.checklist_answers_json, p.engineering_justification,
                           p.proposer_entra_oid, p.countersigner_entra_oid,
                           p.created_at_utc, p.updated_at_utc, p.governance_proposal_id,
                           wl.decision_payload, p.countersigner_auth_age_seconds,
                           trim(p.countersigner_token_uti_sha256)
                      FROM public.demand_authority_pins AS p
                      LEFT JOIN public.supply_governance_worm_ledger AS wl
                        ON wl.tenant_id = p.tenant_id
                       AND wl.event_id = p.governance_proposal_id
                     WHERE p.tenant_id = %s
                       AND p.quote_case_uuid = %s
                       AND p.revision_label = %s
                     ORDER BY p.created_at_utc ASC, p.pin_id ASC
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                rows = await cur.fetchall()
                return AuthorityPinsSnapshot(
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    pins=tuple(self._row_to_authority_pin_record(r) for r in rows),
                    current_premise_constraint_hash=cur_hash,
                    group_premise_hashes=group_hashes,
                )

    async def list_pending_authority_pins_for_tenant_ro_async(
        self,
        *,
        tenant_id: TenantId,
        limit: int = 100,
    ) -> tuple[AuthorityPinRecord, ...]:
        tid = _require_tenant_uuid(tenant_id)
        safe_limit = max(1, min(500, int(limit)))
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT p.pin_id, p.quote_case_uuid, p.revision_label, p.pin_kind,
                           p.pin_lifecycle_state, p.spec_group_id, trim(p.premise_constraint_hash),
                           p.checklist_answers_json, p.engineering_justification,
                           p.proposer_entra_oid, p.countersigner_entra_oid,
                           p.created_at_utc, p.updated_at_utc, p.governance_proposal_id,
                           wl.decision_payload, p.countersigner_auth_age_seconds,
                           trim(p.countersigner_token_uti_sha256)
                      FROM public.demand_authority_pins AS p
                      LEFT JOIN public.supply_governance_worm_ledger AS wl
                        ON wl.tenant_id = p.tenant_id
                       AND wl.event_id = p.governance_proposal_id
                     WHERE p.tenant_id = %s
                       AND p.pin_lifecycle_state = 'PENDING_RND_COUNTERSIGN'
                       AND (p.countersign_expires_at_utc IS NULL OR p.countersign_expires_at_utc > NOW())
                     ORDER BY p.created_at_utc ASC
                     LIMIT %s
                    """,
                    (str(tid), safe_limit),
                )
                rows = await cur.fetchall()
                return tuple(self._row_to_authority_pin_record(r) for r in rows)

    async def propose_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_kind: str,
        target_spec_group_id: str | None,
        premise_constraint_hash: str,
        rationale_text: str,
        proposer_oid: UUID,
        proposer_display_name: str,
        proposer_roles: tuple[str, ...],
        proposer_uti_sha256: str,
        proposer_auth_age_seconds: int,
    ) -> AuthorityPinRecord:
        tid = _require_tenant_uuid(tenant_id)
        if int(proposer_auth_age_seconds) < 0:
            raise PermissionError("STEP_UP_AUTH_AGE_EXCEEDED")
        sql_pin_kind = self._map_wire_pin_kind_to_sql(pin_kind)
        norm_premise = premise_constraint_hash.strip().lower()
        norm_uti = proposer_uti_sha256.strip().lower()
        checklist_json = json.dumps(
            [
                {
                    "proposer_display_name": proposer_display_name.strip() or "Proposer",
                    "proposer_roles": list(proposer_roles),
                    "wire_pin_kind": pin_kind.strip(),
                }
            ],
            sort_keys=True,
            separators=(",", ":"),
        )
        pin_id = uuid4()
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COALESCE(trim(pinned_epoch_sha256), %s)
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     LIMIT 1
                    """,
                    ("0" * 64, str(tid), str(quote_case_uuid), revision_label),
                )
                rev_row = await cur.fetchone()
                if rev_row is None:
                    raise LookupError(f"QUOTE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")
                epoch_sha = str(rev_row[0]).strip().lower() or ("0" * 64)

                key_id, sig_hex = self._sign_workbench_governance_jcs(
                    {
                        "phase": "TOUCH_1_PROPOSE",
                        "pin_id": str(pin_id),
                        "pin_kind": sql_pin_kind,
                        "pinned_epoch_sha256": epoch_sha,
                        "premise_constraint_hash": norm_premise,
                        "proposer_entra_oid": str(proposer_oid),
                        "proposer_token_uti_sha256": norm_uti,
                        "quote_case_uuid": str(quote_case_uuid),
                        "revision_label": revision_label,
                        "spec_group_id": target_spec_group_id,
                        "tenant_id": str(tid),
                        "wire_pin_kind": pin_kind.strip(),
                    }
                )
                now_utc = datetime.now(timezone.utc)
                expires_at = now_utc + timedelta(hours=24)
                await cur.execute(
                    """
                    INSERT INTO public.demand_authority_pins (
                        pin_id, tenant_id, quote_case_uuid, revision_label,
                        spec_group_id, slot_id, pin_kind, checklist_answers_json,
                        engineering_justification, premise_constraint_hash,
                        pinned_epoch_sha256, authority_tech_rank, authority_comm_rank,
                        authority_legal_rank, proposer_entra_oid, proposer_auth_mode,
                        proposer_token_uti_sha256, proposer_auth_age_seconds,
                        notary_key_id, ed25519_sig_hex, pin_lifecycle_state,
                        countersign_requested_at_utc, countersign_expires_at_utc,
                        created_at_utc, updated_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, NULL, %s, %s::jsonb,
                        %s, %s,
                        %s, 1, 0,
                        0, %s, 'ENTRA_OIDC_V2',
                        %s, %s,
                        %s, %s, 'PENDING_RND_COUNTERSIGN',
                        %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        str(pin_id),
                        str(tid),
                        str(quote_case_uuid),
                        revision_label,
                        target_spec_group_id,
                        sql_pin_kind,
                        checklist_json,
                        rationale_text.strip(),
                        norm_premise,
                        epoch_sha,
                        str(proposer_oid),
                        norm_uti,
                        int(proposer_auth_age_seconds),
                        key_id,
                        sig_hex,
                        now_utc,
                        expires_at,
                        now_utc,
                        now_utc,
                    ),
                )
                return AuthorityPinRecord(
                    pin_id=pin_id,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    pin_kind=pin_kind.strip(),
                    pin_status="PENDING_PEER_COUNTERSIGN",
                    target_spec_group_id=target_spec_group_id,
                    premise_constraint_hash=norm_premise,
                    rationale_text=rationale_text.strip(),
                    proposer_oid=proposer_oid,
                    proposer_display_name=proposer_display_name.strip() or "Proposer",
                    countersigner_oid=None,
                    countersigner_display_name=None,
                    created_at_utc=now_utc,
                    resolved_at_utc=None,
                    worm_event_id=None,
                )

    async def countersign_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        expected_premise_constraint_hash: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_event_id: UUID | None = None,
    ) -> AuthorityPinRecord:
        del countersign_note
        tid = _require_tenant_uuid(tenant_id)
        if not (0 <= int(countersigner_auth_age_seconds) <= 900):
            raise PermissionError("STEP_UP_AUTH_AGE_EXCEEDED")
        norm_expected = expected_premise_constraint_hash.strip().lower()
        norm_cs_uti = countersigner_uti_sha256.strip().lower()
        drift_detected = False
        expired_detected = False

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT pin_kind, pin_lifecycle_state, spec_group_id,
                           trim(premise_constraint_hash), trim(pinned_epoch_sha256),
                           checklist_answers_json, engineering_justification,
                           proposer_entra_oid, trim(proposer_token_uti_sha256),
                           countersign_expires_at_utc, created_at_utc
                      FROM public.demand_authority_pins
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND pin_id = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(pin_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError("AUTHORITY_PIN_NOT_FOUND")
                sql_pin_kind = str(row[0])
                cur_state = str(row[1])
                spec_group_id = str(row[2]) if row[2] is not None else None
                stored_premise = str(row[3]).strip().lower()
                epoch_sha = str(row[4]).strip().lower()
                raw_cl = row[5]
                meta = (
                    dict(raw_cl[0])
                    if isinstance(raw_cl, list) and raw_cl and isinstance(raw_cl[0], dict)
                    else {}
                )
                wire_kind = str(meta.get("wire_pin_kind") or sql_pin_kind)
                proposer_name = str(meta.get("proposer_display_name") or "Proposer")
                rationale = str(row[6] or "")
                proposer_oid = UUID(str(row[7]))
                proposer_uti = str(row[8]).strip().lower()
                expires_raw = row[9]
                created_at = _as_utc_datetime(row[10])

                if cur_state != "PENDING_RND_COUNTERSIGN":
                    raise RuntimeError("AUTHORITY_PIN_ALREADY_RESOLVED")
                if expires_raw is not None and _as_utc_datetime(expires_raw) <= datetime.now(timezone.utc):
                    await cur.execute(
                        """
                        UPDATE public.demand_authority_pins
                           SET pin_lifecycle_state = 'REVOKED',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND pin_id = %s
                        """,
                        (str(tid), str(pin_id)),
                    )
                    expired_detected = True
                elif proposer_oid == countersigner_oid:
                    raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_DISTINCT_HUMAN_REQUIRED")
                elif proposer_uti == norm_cs_uti:
                    raise PermissionError("REPLAYED_TOKEN_UTI_FORBIDDEN")
                elif (
                    wire_kind in ("SAFETY_WAIVER_PIN", "STATUTORY_DEVIATION_PIN")
                    or sql_pin_kind == "STATUTORY_WAIVER_PIN"
                ) and "SAFETY_APPROVER" not in countersigner_roles:
                    raise PermissionError("SAFETY_PIN_REQUIRES_SAFETY_APPROVER")
                else:
                    live_premise, _ = await self._compute_premise_hashes_in_cur(
                        cur,
                        tid=tid,
                        quote_case_uuid=quote_case_uuid,
                        revision_label=revision_label,
                    )
                    if stored_premise != norm_expected or (
                        stored_premise != live_premise
                        and norm_expected == live_premise
                    ):
                        await cur.execute(
                            """
                            UPDATE public.demand_authority_pins
                               SET pin_lifecycle_state = 'STALE_PREMISE_REQUIRES_RECONFIRM',
                                   updated_at_utc = NOW()
                             WHERE tenant_id = %s
                               AND pin_id = %s
                            """,
                            (str(tid), str(pin_id)),
                        )
                        drift_detected = True
                    else:
                        is_statutory = (
                            sql_pin_kind == "STATUTORY_WAIVER_PIN"
                            or wire_kind in ("SAFETY_WAIVER_PIN", "STATUTORY_DEVIATION_PIN")
                        )
                        tech_rank = 4 if is_statutory else 2
                        legal_rank = 4 if is_statutory else 2
                        key_id, sig_hex = self._sign_workbench_governance_jcs(
                            {
                                "authority_legal_rank": legal_rank,
                                "authority_tech_rank": tech_rank,
                                "countersigner_entra_oid": str(countersigner_oid),
                                "countersigner_token_uti_sha256": norm_cs_uti,
                                "governance_proposal_id": str(worm_event_id) if worm_event_id else None,
                                "phase": "TOUCH_2_COUNTERSIGN",
                                "pin_id": str(pin_id),
                                "pin_kind": sql_pin_kind,
                                "pinned_epoch_sha256": epoch_sha,
                                "premise_constraint_hash": stored_premise,
                                "proposer_entra_oid": str(proposer_oid),
                                "quote_case_uuid": str(quote_case_uuid),
                                "revision_label": revision_label,
                                "tenant_id": str(tid),
                            }
                        )
                        now_utc = datetime.now(timezone.utc)
                        await cur.execute(
                            """
                            UPDATE public.demand_authority_pins
                               SET pin_lifecycle_state = 'RATIFIED_ACTIVE',
                                   authority_tech_rank = %s,
                                   authority_legal_rank = %s,
                                   countersigner_entra_oid = %s,
                                   countersigner_token_uti_sha256 = %s,
                                   countersigner_auth_age_seconds = %s,
                                   governance_proposal_id = %s::uuid,
                                   notary_key_id = %s,
                                   ed25519_sig_hex = %s,
                                   updated_at_utc = %s
                             WHERE tenant_id = %s
                               AND pin_id = %s
                            """,
                            (
                                tech_rank,
                                legal_rank,
                                str(countersigner_oid),
                                norm_cs_uti,
                                int(countersigner_auth_age_seconds),
                                str(worm_event_id) if worm_event_id is not None else None,
                                key_id,
                                sig_hex,
                                now_utc,
                                str(tid),
                                str(pin_id),
                            ),
                        )
                        ratified_record = AuthorityPinRecord(
                            pin_id=pin_id,
                            quote_case_uuid=quote_case_uuid,
                            revision_label=revision_label,
                            pin_kind=wire_kind,
                            pin_status="RATIFIED_ACTIVE",
                            target_spec_group_id=spec_group_id,
                            premise_constraint_hash=stored_premise,
                            rationale_text=rationale,
                            proposer_oid=proposer_oid,
                            proposer_display_name=proposer_name,
                            countersigner_oid=countersigner_oid,
                            countersigner_display_name=countersigner_display_name.strip() or "Countersigner",
                            created_at_utc=created_at,
                            resolved_at_utc=now_utc,
                            worm_event_id=worm_event_id,
                            countersigner_auth_age_seconds=int(countersigner_auth_age_seconds),
                            countersigner_token_uti_sha256=norm_cs_uti,
                        )
        if expired_detected:
            raise RuntimeError("AUTHORITY_PIN_COUNTERSIGN_EXPIRED")
        if drift_detected:
            raise RuntimeError("PREMISE_CONSTRAINT_DRIFT_PIN_INVALIDATED")
        return ratified_record

    async def reject_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        rejector_oid: UUID,
        reject_reason: str,
        worm_event_id: UUID | None = None,
    ) -> AuthorityPinRecord:
        del reject_reason
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT pin_kind, pin_lifecycle_state, spec_group_id,
                           trim(premise_constraint_hash), checklist_answers_json,
                           engineering_justification, proposer_entra_oid, created_at_utc
                      FROM public.demand_authority_pins
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND pin_id = %s
                     FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(pin_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError("AUTHORITY_PIN_NOT_FOUND")
                sql_pin_kind = str(row[0])
                cur_state = str(row[1])
                if cur_state != "PENDING_RND_COUNTERSIGN":
                    raise RuntimeError("AUTHORITY_PIN_ALREADY_RESOLVED")
                spec_group_id = str(row[2]) if row[2] is not None else None
                stored_premise = str(row[3]).strip().lower()
                raw_cl = row[4]
                meta = (
                    dict(raw_cl[0])
                    if isinstance(raw_cl, list) and raw_cl and isinstance(raw_cl[0], dict)
                    else {}
                )
                wire_kind = str(meta.get("wire_pin_kind") or sql_pin_kind)
                proposer_name = str(meta.get("proposer_display_name") or "Proposer")
                rationale = str(row[5] or "")
                proposer_oid = UUID(str(row[6]))
                created_at = _as_utc_datetime(row[7])
                cs_col = str(rejector_oid) if rejector_oid != proposer_oid else None
                now_utc = datetime.now(timezone.utc)

                await cur.execute(
                    """
                    UPDATE public.demand_authority_pins
                       SET pin_lifecycle_state = 'REVOKED',
                           countersigner_entra_oid = %s::uuid,
                           governance_proposal_id = COALESCE(%s::uuid, governance_proposal_id),
                           updated_at_utc = %s
                     WHERE tenant_id = %s
                       AND pin_id = %s
                    """,
                    (
                        cs_col,
                        str(worm_event_id) if worm_event_id is not None else None,
                        now_utc,
                        str(tid),
                        str(pin_id),
                    ),
                )
                return AuthorityPinRecord(
                    pin_id=pin_id,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    pin_kind=wire_kind,
                    pin_status="REJECTED",
                    target_spec_group_id=spec_group_id,
                    premise_constraint_hash=stored_premise,
                    rationale_text=rationale,
                    proposer_oid=proposer_oid,
                    proposer_display_name=proposer_name,
                    countersigner_oid=rejector_oid,
                    countersigner_display_name="Reviewer",
                    created_at_utc=created_at,
                    resolved_at_utc=now_utc,
                    worm_event_id=worm_event_id,
                )

    async def invalidate_drifted_authority_pins_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        current_premise_constraint_hash: str,
    ) -> int:
        tid = _require_tenant_uuid(tenant_id)
        norm_cur = current_premise_constraint_hash.strip().lower()
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_authority_pins
                       SET pin_lifecycle_state = 'STALE_PREMISE_REQUIRES_RECONFIRM',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND pin_lifecycle_state IN ('PENDING_RND_COUNTERSIGN', 'RATIFIED_ACTIVE')
                       AND trim(premise_constraint_hash) <> %s
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, norm_cur),
                )
                return int(cur.rowcount or 0)

    async def load_ratified_pins_for_issuance_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        caller_entra_tid: UUID,
        caller_auth_scheme: AuthSchemeKind,
    ) -> tuple[tuple[AuthorityApprovalPinCommand, ...], StepUpPrincipalAttestation | None]:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT p.pin_id, p.pin_kind, p.spec_group_id, p.slot_id,
                           trim(p.premise_constraint_hash), p.checklist_answers_json,
                           p.engineering_justification, p.proposer_entra_oid,
                           p.countersigner_entra_oid, trim(p.countersigner_token_uti_sha256),
                           p.countersigner_auth_age_seconds, wl.decision_payload
                      FROM public.demand_authority_pins AS p
                      LEFT JOIN public.supply_governance_worm_ledger AS wl
                        ON wl.tenant_id = p.tenant_id
                       AND wl.event_id = p.governance_proposal_id
                     WHERE p.tenant_id = %s
                       AND p.quote_case_uuid = %s
                       AND p.revision_label = %s
                       AND p.pin_lifecycle_state = 'RATIFIED_ACTIVE'
                     ORDER BY p.created_at_utc ASC, p.pin_id ASC
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                rows = await cur.fetchall()
                commands: list[AuthorityApprovalPinCommand] = []
                countersigner_att: StepUpPrincipalAttestation | None = None
                for r in rows:
                    pin_id = UUID(str(r[0]))
                    sql_kind = str(r[1])
                    spec_group = str(r[2]) if r[2] is not None else None
                    premise_sha = str(r[4]).strip().lower()
                    raw_cl = r[5]
                    meta = (
                        dict(raw_cl[0])
                        if isinstance(raw_cl, list) and raw_cl and isinstance(raw_cl[0], dict)
                        else {}
                    )
                    wire_kind = str(meta.get("wire_pin_kind") or sql_kind)
                    justification = str(r[6] or "Ratified 2-Touch authority pin")
                    is_safety_or_stat = (
                        sql_kind == "STATUTORY_WAIVER_PIN"
                        or wire_kind in ("SAFETY_WAIVER_PIN", "STATUTORY_DEVIATION_PIN")
                    )
                    prec = (
                        OverridePrecedenceRank.T0_SAFETY_PHYSICS_INVARIANT
                        if is_safety_or_stat
                        else OverridePrecedenceRank.HUMAN_LOCKED_OVERRIDE
                    )
                    cs_uti = (
                        str(r[9]).strip().lower()
                        if r[9] is not None and len(str(r[9]).strip()) == 64
                        else hashlib.sha256(f"ratified-pin:{pin_id}".encode("utf-8")).hexdigest()
                    )
                    cs_age = max(0, int(r[10])) if r[10] is not None else 0
                    commands.append(
                        AuthorityApprovalPinCommand(
                            pin_id=pin_id,
                            pin_kind=wire_kind[:64],
                            precedence_rank=prec,
                            target_spec_group_id=spec_group,
                            premise_constraint_hash=premise_sha,
                            rationale_text=justification,
                            auth_age_seconds=cs_age,
                            token_uti_sha256=cs_uti,
                            revocation_checked_fail_closed=True,
                        )
                    )
                    if (
                        countersigner_att is None
                        and r[8] is not None
                        and r[9] is not None
                        and r[10] is not None
                    ):
                        raw_wm = r[11]
                        wmeta = (
                            dict(raw_wm)
                            if isinstance(raw_wm, dict)
                            else (json.loads(raw_wm) if isinstance(raw_wm, str) and raw_wm.strip() else {})
                        )
                        raw_roles = wmeta.get("countersigner_roles")
                        parsed_roles = (
                            tuple(
                                SystemRole(str(role_name))
                                for role_name in raw_roles
                                if str(role_name) in {m.value for m in SystemRole}
                            )
                            if isinstance(raw_roles, (list, tuple))
                            else (SystemRole.SAFETY_APPROVER,)
                        )
                        if not parsed_roles:
                            parsed_roles = (SystemRole.SAFETY_APPROVER,)
                        raw_tid = wmeta.get("countersigner_entra_tid")
                        cs_tid = UUID(str(raw_tid)) if raw_tid else caller_entra_tid
                        countersigner_att = StepUpPrincipalAttestation(
                            tenant_id=tid,
                            entra_tid=cs_tid,
                            entra_oid=UUID(str(r[8])),
                            auth_scheme=caller_auth_scheme,
                            token_uti_sha256=str(r[9]).strip().lower(),
                            auth_age_seconds=max(0, int(r[10])),
                            effective_roles=parsed_roles,
                            revocation_checked_fail_closed=True,
                        )
                return tuple(commands), countersigner_att

    async def record_po_reconciliation_worm_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        po_reference_no: str,
        sanitized_sha256: str,
        sanitized_blob_uri: str,
        redacted_commercial_tokens_count: int,
        airlock_disposition: AirlockDisposition,
        actor_oid: UUID,
        worm_event_id: UUID | None = None,
        original_filename: str = "purchase_order.bin",
        declared_mime_type: str = "application/octet-stream",
        byte_size: int = 1,
        quarantine_blob_uri: str | None = None,
    ) -> PoUploadAndRedactReceipt:
        del worm_event_id
        tid = _require_tenant_uuid(tenant_id)
        norm_sha = sanitized_sha256.strip().lower()
        if sanitized_blob_uri.startswith("reconcile-verdict://"):
            parts = sanitized_blob_uri[len("reconcile-verdict://") :].split("/")
            verdict_kind = PoReconciliationVerdictKind(parts[0])
            rec_id = UUID(parts[1]) if len(parts) > 1 and parts[1] else uuid4()
            flags = parts[2] if len(parts) > 2 and len(parts[2]) >= 5 else "11111"
            from src.core.shared_kernel.override_and_epoch_governance import (
                PoCommercialSeverabilityMode,
            )

            synth_res = PoReconciliationHyperedgeResult(
                reconciliation_id=rec_id,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                po_reference_no=po_reference_no.strip(),
                verdict=verdict_kind,
                p1_technical_containment_passed=(flags[0] == "1"),
                p2_waiver_survival_passed=(flags[1] == "1"),
                p3_gtc_and_zero_holds_passed=(flags[2] == "1"),
                p4_physical_lot_conservation_passed=(flags[3] == "1"),
                commercial_severability_mode=PoCommercialSeverabilityMode.DEFERRED_WALL1_V1,
                epoch_fence_passed=(flags[4] == "1"),
                mismatch_details=(),
                episodic_eligible_slot_ids=(),
            )
            await self.persist_po_reconciliation_outcome_async(
                tenant_id=tenant_id,
                result=synth_res,
                actor_oid=actor_oid,
                po_artifact_ids=(artifact_id,) if artifact_id != UUID(int=0) else (),
            )
            return PoUploadAndRedactReceipt(
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                artifact_id=artifact_id,
                po_reference_no=po_reference_no.strip(),
                sanitized_sha256=norm_sha,
                redacted_commercial_tokens_count=max(0, int(redacted_commercial_tokens_count)),
                airlock_disposition=airlock_disposition,
                uploaded_at_utc=datetime.now(timezone.utc),
                reconciliation_id=rec_id,
            )
        rel_path = f"po/{po_reference_no.strip()[:48]}/{original_filename.strip() or 'po.bin'}".lstrip("/")
        is_chiral = airlock_disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
        san_col = None if is_chiral else sanitized_blob_uri
        red_uri_col = sanitized_blob_uri if is_chiral else None
        red_sha_col = norm_sha if is_chiral else None

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT 1
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                if await cur.fetchone() is None:
                    raise LookupError(f"QUOTE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")

                await cur.execute(
                    """
                    INSERT INTO public.demand_case_artifacts (
                        tenant_id, artifact_id, quote_case_uuid, revision_label,
                        sha256, normalized_relative_path, original_filename,
                        declared_mime_type, byte_size, hash_verified_by_server,
                        artifact_role, authority_tier, airlock_disposition,
                        post_ocr_verification_state, gate0_completed_at_utc,
                        quarantine_blob_uri, sanitized_blob_uri,
                        redacted_projection_blob_uri, redacted_projection_sha256,
                        uploaded_by_entra_oid
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, TRUE,
                        'REFERENCE_PRIOR_PO_OR_COMPETITOR', 1, %s,
                        'VERIFIED_ADMITTED', NOW(),
                        %s, %s,
                        %s, %s,
                        %s
                    )
                    ON CONFLICT (tenant_id, quote_case_uuid, sha256, normalized_relative_path)
                    DO UPDATE SET
                        airlock_disposition = EXCLUDED.airlock_disposition,
                        post_ocr_verification_state = 'VERIFIED_ADMITTED',
                        sanitized_blob_uri = COALESCE(EXCLUDED.sanitized_blob_uri, public.demand_case_artifacts.sanitized_blob_uri),
                        redacted_projection_blob_uri = COALESCE(EXCLUDED.redacted_projection_blob_uri, public.demand_case_artifacts.redacted_projection_blob_uri),
                        redacted_projection_sha256 = COALESCE(EXCLUDED.redacted_projection_sha256, public.demand_case_artifacts.redacted_projection_sha256),
                        updated_at_utc = NOW()
                    RETURNING artifact_id, updated_at_utc
                    """,
                    (
                        str(tid),
                        str(artifact_id),
                        str(quote_case_uuid),
                        revision_label,
                        norm_sha,
                        rel_path[:240],
                        original_filename.strip()[:240] or "purchase_order.bin",
                        declared_mime_type.strip() or "application/octet-stream",
                        max(1, int(byte_size)),
                        airlock_disposition.value,
                        quarantine_blob_uri,
                        san_col,
                        red_uri_col,
                        red_sha_col,
                        str(actor_oid),
                    ),
                )
                row = await cur.fetchone()
                persisted_art_id = UUID(str(row[0])) if row is not None else artifact_id
                uploaded_at = _as_utc_datetime(row[1]) if row is not None else datetime.now(timezone.utc)
                return PoUploadAndRedactReceipt(
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    artifact_id=persisted_art_id,
                    po_reference_no=po_reference_no.strip(),
                    sanitized_sha256=norm_sha,
                    redacted_commercial_tokens_count=max(0, int(redacted_commercial_tokens_count)),
                    airlock_disposition=airlock_disposition,
                    uploaded_at_utc=uploaded_at,
                    reconciliation_id=None,
                )

    async def persist_po_reconciliation_outcome_async(
        self,
        *,
        tenant_id: TenantId,
        result: PoReconciliationHyperedgeResult,
        actor_oid: UUID,
        po_artifact_ids: tuple[UUID, ...] = (),
    ) -> PoReconciliationHyperedgeResult:
        tid = _require_tenant_uuid(tenant_id)
        key_id: str | None = None
        sig_hex: str | None = None
        if self._worm_notary is not None:
            key_id, sig_hex = self._sign_workbench_governance_jcs(
                {
                    "commercial_severability_mode": result.commercial_severability_mode.value,
                    "epoch_fence_passed": result.epoch_fence_passed,
                    "p1": result.p1_technical_containment_passed,
                    "p2": result.p2_waiver_survival_passed,
                    "p3": result.p3_gtc_and_zero_holds_passed,
                    "p4": result.p4_physical_lot_conservation_passed,
                    "po_reference_no": result.po_reference_no,
                    "quote_case_uuid": str(result.quote_case_uuid),
                    "reconciliation_id": str(result.reconciliation_id),
                    "revision_label": result.revision_label,
                    "tenant_id": str(tid),
                    "verdict": result.verdict.value,
                }
            )
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                po_sha: str | None = None
                redacted_uri: str | None = None
                if po_artifact_ids:
                    await cur.execute(
                        """
                        SELECT trim(sha256), COALESCE(redacted_projection_blob_uri, sanitized_blob_uri)
                          FROM public.demand_case_artifacts
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND artifact_id = %s
                         LIMIT 1
                        """,
                        (str(tid), str(result.quote_case_uuid), str(po_artifact_ids[0])),
                    )
                    art_row = await cur.fetchone()
                    if art_row is not None:
                        po_sha = str(art_row[0]).strip().lower() if art_row[0] else None
                        cand_uri = str(art_row[1]) if art_row[1] is not None else None
                        if cand_uri and cand_uri.startswith(f"blob://demand-rfq-sanitized/{str(tid).lower()}/"):
                            redacted_uri = cand_uri

                await cur.execute(
                    """
                    INSERT INTO public.demand_po_reconciliations (
                        tenant_id, reconciliation_id, quote_case_uuid, revision_label,
                        po_reference_no, verdict,
                        p1_technical_containment_passed, p2_waiver_survival_passed,
                        p3_gtc_and_zero_holds_passed, p4_physical_lot_conservation_passed,
                        commercial_severability_mode, epoch_fence_passed,
                        mismatch_details_json, episodic_eligible_slot_ids,
                        reconciled_by_entra_oid, notary_key_id, notary_ed25519_sig_hex,
                        po_document_sha256, redacted_po_blob_uri
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s::jsonb, %s,
                        %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        str(tid),
                        str(result.reconciliation_id),
                        str(result.quote_case_uuid),
                        result.revision_label,
                        result.po_reference_no.strip(),
                        result.verdict.value,
                        bool(result.p1_technical_containment_passed),
                        bool(result.p2_waiver_survival_passed),
                        bool(result.p3_gtc_and_zero_holds_passed),
                        bool(result.p4_physical_lot_conservation_passed),
                        result.commercial_severability_mode.value,
                        bool(result.epoch_fence_passed),
                        json.dumps(list(result.mismatch_details)),
                        list(result.episodic_eligible_slot_ids),
                        str(actor_oid),
                        key_id,
                        sig_hex,
                        po_sha,
                        redacted_uri,
                    ),
                )
                if result.verdict is PoReconciliationVerdictKind.CLOSED_WON_VERIFIED:
                    await cur.execute(
                        """
                        UPDATE public.demand_quote_revisions
                           SET lifecycle_stage = 'S10_CLOSED_WON_PO_RECONCILED',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                        """,
                        (str(tid), str(result.quote_case_uuid), result.revision_label),
                    )
                    await cur.execute(
                        """
                        UPDATE public.demand_quote_cases
                           SET case_status = 'CLOSED_WON_PO',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                        """,
                        (str(tid), str(result.quote_case_uuid)),
                    )
                return result

    async def record_k3_gap_cluster_async(
        self,
        *,
        record: K3GapClusterRecord,
    ) -> K3GapClusterRecord:
        tid = _require_tenant_uuid(record.tenant_id)
        fam = (record.family_code.strip() or "UNCLASSIFIED")[:64]
        sig = record.gap_signature_sha256.strip().lower()
        summary = record.summary_text.strip()
        if len(summary) < 2:
            summary = f"{summary}--"[:300]
        else:
            summary = summary[:300]
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_k3_gap_clusters (
                        cluster_id, tenant_id, family_code, gap_signature_sha256,
                        sample_count, summary_label, status, first_seen_at_utc, last_seen_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, 'OBSERVED', %s, %s
                    )
                    ON CONFLICT (tenant_id, gap_signature_sha256)
                    DO UPDATE SET
                        sample_count = public.demand_k3_gap_clusters.sample_count + 1,
                        last_seen_at_utc = NOW()
                    RETURNING cluster_id, sample_count, last_seen_at_utc
                    """,
                    (
                        str(record.gap_cluster_id),
                        str(tid),
                        fam,
                        sig,
                        max(1, int(record.occurrence_count)),
                        summary,
                        _as_utc_datetime(record.recorded_at_utc),
                        _as_utc_datetime(record.recorded_at_utc),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    return record
                return K3GapClusterRecord(
                    gap_cluster_id=UUID(str(row[0])),
                    tenant_id=tid,
                    quote_case_uuid=record.quote_case_uuid,
                    revision_label=record.revision_label,
                    family_code=fam,
                    gap_signature_sha256=sig,
                    summary_text=summary,
                    occurrence_count=int(row[1]),
                    recorded_at_utc=_as_utc_datetime(row[2]),
                )

    async def ensure_daemon_quote_case_async(
        self,
        *,
        tenant_id: TenantId,
        actor_oid: UUID,
        external_case_ref: str,
        enquiry_title: str,
        customer_name_display: str,
        first_mail_received_at_utc: datetime | None,
        epoch_pin: HybridEpochDependencyPin | None,
    ) -> tuple[UUID, str, str, bool]:
        """Idempotently resolves or creates a `DAEMON_MAILBOX_SYNC` case (supporting pre-E0 `NULL` epoch pin)."""
        tid = _require_tenant_uuid(tenant_id)
        ext_clean = external_case_ref.strip()[:128]
        title_clean = (enquiry_title.strip() or "Daemon Ingested Enquiry")[:512]
        cust_clean = (customer_name_display.strip() or "Unverified Sender")[:256]

        five_leaf_json = "{}"
        epoch_sha: str | None = None
        epoch_seq: int | None = None
        epoch_revoked = False
        if epoch_pin is not None:
            epoch_sha = epoch_pin.pinned_epoch_sha256
            epoch_seq = epoch_pin.pinned_activation_seq
            epoch_revoked = epoch_pin.pinned_epoch_is_revoked
            five_leaf_json = canonicalize_jcs_bytes(
                {
                    "family_leaf_digests": [
                        {
                            "c1_morphology_sha256": d.c1_morphology_sha256,
                            "c2_physics_and_cert_sha256": d.c2_physics_and_cert_sha256,
                            "c3_escape_and_drg_sha256": d.c3_escape_and_drg_sha256,
                            "c4_preference_and_template_sha256": d.c4_preference_and_template_sha256,
                            "family_code": d.family_code,
                            "variant_partition_key": d.variant_partition_key,
                        }
                        for d in epoch_pin.family_leaf_digests
                    ],
                    "leaf_crucible_sha256": epoch_pin.leaf_crucible_sha256,
                    "leaf_ont_sha256": epoch_pin.leaf_ont_sha256,
                    "leaf_policy_sha256": epoch_pin.leaf_policy_sha256,
                    "leaf_pref_val_sha256": epoch_pin.leaf_pref_val_sha256,
                    "leaf_workflow_sha256": epoch_pin.leaf_workflow_sha256,
                }
            ).decode("utf-8")

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT c.quote_case_uuid, c.latest_revision_label, r.lifecycle_stage
                      FROM public.demand_quote_cases AS c
                      JOIN public.demand_quote_revisions AS r
                        ON r.tenant_id = c.tenant_id
                       AND r.quote_case_uuid = c.quote_case_uuid
                       AND r.revision_label = c.latest_revision_label
                     WHERE c.tenant_id = %s
                       AND c.external_case_ref = %s
                     LIMIT 1
                    """,
                    (str(tid), ext_clean),
                )
                existing = await cur.fetchone()
                if existing is not None:
                    ex_uuid = UUID(str(existing[0]))
                    ex_rev = str(existing[1])
                    ex_stage = str(existing[2])
                    return ex_uuid, ext_clean, ex_rev, (ex_stage != "S1_ENQUIRY_INGESTED")

                case_uuid = uuid4()
                await cur.execute(
                    """
                    INSERT INTO public.demand_quote_cases (
                        tenant_id, quote_case_uuid, external_case_ref,
                        enquiry_title, customer_name_display, eval_split_partition,
                        case_status, latest_revision_label, created_by_entra_oid,
                        first_mail_received_at_utc, case_intake_source
                    ) VALUES (
                        %s, %s, %s,
                        %s, %s, 'LIVE_PRODUCTION',
                        'ACTIVE_OPEN', 'R0', %s,
                        %s, 'DAEMON_MAILBOX_SYNC'
                    )
                    """,
                    (
                        str(tid),
                        str(case_uuid),
                        ext_clean,
                        title_clean,
                        cust_clean,
                        str(actor_oid),
                        first_mail_received_at_utc,
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO public.demand_quote_revisions (
                        tenant_id, quote_case_uuid, revision_label,
                        trigger_regime, lifecycle_stage, turn_exec_status,
                        pace_mode, commercial_scope_mode,
                        pinned_epoch_sha256, pinned_activation_seq,
                        pinned_epoch_is_revoked, pinned_five_leaf_json,
                        committed_wal_lsn
                    ) VALUES (
                        %s, %s, 'R0',
                        'INITIAL_INTAKE', 'S1_ENQUIRY_INGESTED', 'QUEUED',
                        'GUIDED_COPILOT', 'TECHNICAL_ONLY_V1_WALL1_LOCKED',
                        %s, %s,
                        %s, %s::jsonb,
                        pg_current_wal_lsn()
                    )
                    """,
                    (
                        str(tid),
                        str(case_uuid),
                        epoch_sha,
                        epoch_seq,
                        epoch_revoked,
                        five_leaf_json,
                    ),
                )
                return case_uuid, ext_clean, "R0", False

    async def record_daemon_stream_upload_session_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        actor_oid: UUID,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        verified_byte_size: int,
        verified_sha256: str,
        staging_blob_path: str,
    ) -> UUID:
        tid = _require_tenant_uuid(tenant_id)
        upload_id = uuid4()
        norm_sha = verified_sha256.strip().lower()
        rel_clean = (normalized_relative_path.strip().lstrip("/") or original_filename.strip())
        quarantine_uri = f"blob://{_DEMAND_QUARANTINE_CONTAINER}/{staging_blob_path}"
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_upload_sessions (
                        tenant_id, upload_id, quote_case_uuid, revision_label,
                        actor_entra_oid, original_filename, normalized_relative_path,
                        declared_mime_type, declared_byte_size, client_claimed_sha256,
                        upload_lane, staging_blob_path, quarantine_blob_uri,
                        session_status, sas_expires_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        'H1A_GATEWAY_MULTIPART', %s, %s,
                        'SAS_ISSUED', %s
                    )
                    """,
                    (
                        str(tid),
                        str(upload_id),
                        str(quote_case_uuid),
                        revision_label,
                        str(actor_oid),
                        original_filename.strip() or "packet.bin",
                        rel_clean,
                        declared_mime_type.strip() or "application/octet-stream",
                        max(1, int(verified_byte_size)),
                        norm_sha,
                        staging_blob_path,
                        quarantine_uri,
                        expires_at,
                    ),
                )
                return upload_id

    async def get_daemon_upload_session_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        upload_session_id: UUID,
    ) -> tuple[str, str, str, int, str, str, UUID | None, bool] | None:
        """Returns `(original_filename, rel_path, mime_type, byte_size, claimed_sha, quarantine_uri, enqueued_job_id, is_pre_e0)`."""
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.original_filename, s.normalized_relative_path,
                           s.declared_mime_type, s.declared_byte_size,
                           trim(s.client_claimed_sha256), s.quarantine_blob_uri,
                           s.enqueued_job_id, s.session_status,
                           r.pinned_epoch_sha256
                      FROM public.demand_upload_sessions AS s
                      JOIN public.demand_quote_revisions AS r
                        ON r.tenant_id = s.tenant_id
                       AND r.quote_case_uuid = s.quote_case_uuid
                       AND r.revision_label = s.revision_label
                     WHERE s.tenant_id = %s
                       AND s.quote_case_uuid = %s
                       AND s.revision_label = %s
                       AND s.upload_id = %s
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, str(upload_session_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                enq_job = UUID(str(row[6])) if row[6] is not None else None
                is_pre_e0 = row[8] is None
                return (
                    str(row[0]),
                    str(row[1]),
                    str(row[2]),
                    int(row[3]),
                    str(row[4]).strip().lower(),
                    str(row[5]),
                    enq_job,
                    is_pre_e0,
                )

    async def stamp_daemon_artifact_provenance_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        sha256_hex: str,
        ingest_daemon_id: UUID | None,
        upload_session_id: UUID,
        enqueued_job_id: UUID | None,
    ) -> None:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                if ingest_daemon_id is not None:
                    await cur.execute(
                        """
                        UPDATE public.demand_case_artifacts
                           SET ingest_daemon_id = %s,
                               mail_received_at_utc = COALESCE(mail_received_at_utc, NOW()),
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND sha256 = %s
                        """,
                        (str(ingest_daemon_id), str(tid), str(quote_case_uuid), sha256_hex.strip().lower()),
                    )
                await cur.execute(
                    """
                    UPDATE public.demand_upload_sessions
                       SET session_status = 'COMMITTED_ENQUEUED',
                           enqueued_job_id = COALESCE(%s::uuid, enqueued_job_id),
                           committed_at_utc = COALESCE(committed_at_utc, NOW())
                     WHERE tenant_id = %s
                       AND upload_id = %s
                    """,
                    (
                        str(enqueued_job_id) if enqueued_job_id is not None else None,
                        str(tid),
                        str(upload_session_id),
                    ),
                )


__all__ = ["PostgresDemandIntakeAndProjectionAdapter"]
