"""Single-Mode PostgreSQL 16 Demand Quote Case, Turn CAS, Frozen Issuance & Intake Dossier Repository.

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 2: WORM Audit Vault x Col 1: PostgreSQL 16 `FORCE RLS` + `SECURITY DEFINER`]
- Is It a Sidecar?: NO (executes 7-slot OCC commits via `public.commit_verified_copilot_turn`,
  WAL-fenced read-only hydration, off-tx zstd Claim-Check Blob I/O, Mode 5C draft lookups,
  and sole `v_intake` spatial anchor commits).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import re
from typing import Any
from uuid import UUID

import zstandard as zstd

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
    wait_for_wal_lsn_fence,
)
from src.core.ports.driven.demand_quote_case_repository_port import (
    CommittedTurnReceipt,
    DemandQuoteCaseRepositoryPort,
    FrozenQuoteIssuanceReceipt,
    LoadedQuoteTurnSnapshot,
    ManualSandboxDraftLookupPort,
    ManualSandboxDraftPromotionRef,
    ProposalRenderOutboxRequest,
    QuoteCaseCreationRecord,
    QuoteCaseHeadReceipt,
    QuoteRevisionSeedRecord,
    UpdatedQuoteSubAggregates,
)
from src.core.ports.driven.intake_extraction_ports import (
    ExtractedArtifactFragment,
    IntakeDossierCommitPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import ArtifactBlobVaultPort
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_copilot_enums import (
    AssistReasonKind,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_glassbox_models import (
    AppliedFeedbackAttribution,
    AttributionControlState,
    BlindSpotProbeCode,
    BlindSpotRadarItem,
    BlindSpotSeverity,
    EngineerAssistPromptCard,
    EvidenceSourceKind,
    FeedbackAttributionKind,
    PhysicsConstraintDomain,
    PhysicsProofWitness,
    ProseGateStatus,
    SpatialEvidenceCitation,
    TurnGlassboxEnvelope,
)
from src.core.shared_kernel.demand.demand_occ_contracts import (
    ClaimCheckOverflowReceipt,
    INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES,
    MAX_SAFE_BLOB_KEY_CHARS,
    build_turn_claim_check_blob_key,
)
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
)
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    DEMAND_SANITIZED_CONTAINER,
)
from src.core.shared_kernel.override_and_epoch_governance import OverlayCitationBadge
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    TenantId,
    WalLsn,
)
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    GENESIS_CHAIN_SHA256,
    canonicalize_jcs_bytes,
    compute_reproducibility_vector_jcs_sha256,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_LEXORANK_SAFE_RE = re.compile(r"\A[0-9A-Za-z][0-9A-Za-z._\-]{0,63}\Z", re.ASCII)
_CANONICAL_TURN_BLOB_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/turns/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[0-9a-f]{64}\.json\.zst\Z",
    re.ASCII,
)
_GENERAL_BLOB_URI_RE = re.compile(
    r"\Ablob://([a-z0-9][a-z0-9-]{2,62})/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+)\Z",
    re.ASCII,
)
_MAX_DECOMPRESSED_GLASSBOX_BYTES: int = 16 * 1024 * 1024
_ZSTD_COMPRESSOR = zstd.ZstdCompressor(level=3)
_ZSTD_DECOMPRESSOR = zstd.ZstdDecompressor()

_MODALITY_TO_ANCHOR_KIND: dict[str, str] = {
    "DOCUMENT_TEXT_OR_TABLE": "PDF_SPEC_TABLE",
    "HARDWARE_PHOTO_OR_CAD": "IMAGE_VISION_REGION",
    "PDF_ANNOTATION_OR_PUA": "PDF_ANNOTATION_OVERLAY",
}


def _require_tenant_uuid(tenant_id: TenantId | UUID | None) -> UUID:
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_QUOTE_CASE_REPO")
    if isinstance(tenant_id, TenantId):
        return tenant_id.value
    if isinstance(tenant_id, UUID):
        return tenant_id
    return UUID(str(tenant_id).strip())


def _require_strict_int(value: object, field_name: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field_name} must be strict int >= {minimum}")
    return value


def _ensure_utc_datetime(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=timezone.utc)
        return raw
    if isinstance(raw, str):
        parsed = datetime.fromisoformat(raw)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    return datetime.now(timezone.utc)


def _extract_pg_sqlstate(exc: BaseException) -> str | None:
    state = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    return str(state) if state else None


def _decompress_zstd_bounded(raw_bytes: bytes, max_bytes: int = _MAX_DECOMPRESSED_GLASSBOX_BYTES) -> bytes:
    with _ZSTD_DECOMPRESSOR.stream_reader(raw_bytes) as reader:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = reader.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("GLASSBOX_ZSTD_DECOMPRESSION_LIMIT_EXCEEDED")
            chunks.append(chunk)
        return b"".join(chunks)


def _sanitize_lexorank(raw_rank: str, fallback_index: int) -> str:
    cleaned = raw_rank.strip()
    if _LEXORANK_SAFE_RE.fullmatch(cleaned) and cleaned[-1] not in (".", "_", "-"):
        return cleaned
    alnum = re.sub(r"[^0-9A-Za-z._\-]", "", cleaned)[:56].strip("._-")
    if alnum and alnum[0].isalnum():
        return alnum
    return f"L{fallback_index:06d}"


def _serialize_bbox(bbox: NormalizedBBoxBps) -> dict[str, Any]:
    return {
        "x0_bps": bbox.x0_bps,
        "y0_bps": bbox.y0_bps,
        "x1_bps": bbox.x1_bps,
        "y1_bps": bbox.y1_bps,
        "poly8_bps": list(bbox.poly8_bps) if bbox.poly8_bps is not None else None,
    }


def _deserialize_bbox(doc: Mapping[str, Any]) -> NormalizedBBoxBps:
    raw_poly = doc.get("poly8_bps")
    poly8 = tuple(int(v) for v in raw_poly) if isinstance(raw_poly, list) and len(raw_poly) == 8 else None
    return NormalizedBBoxBps(
        x0_bps=int(doc["x0_bps"]),
        y0_bps=int(doc["y0_bps"]),
        x1_bps=int(doc["x1_bps"]),
        y1_bps=int(doc["y1_bps"]),
        poly8_bps=poly8,  # type: ignore[arg-type]
    )


def _serialize_citation(cit: SpatialEvidenceCitation) -> dict[str, Any]:
    return {
        "source_kind": cit.source_kind.value,
        "document_id": cit.document_id,
        "document_label": cit.document_label,
        "authority_tier": int(cit.authority_tier) if cit.authority_tier is not None else None,
        "page_number": cit.page_number,
        "bbox_bps": _serialize_bbox(cit.bbox_bps),
        "verbatim_excerpt": cit.verbatim_excerpt,
        "calibrated_conf_bps": cit.calibrated_conf_bps,
    }


def _deserialize_citation(doc: Mapping[str, Any]) -> SpatialEvidenceCitation:
    raw_tier = doc.get("authority_tier")
    return SpatialEvidenceCitation(
        source_kind=EvidenceSourceKind(str(doc["source_kind"])),
        document_id=str(doc["document_id"]),
        document_label=str(doc["document_label"]),
        authority_tier=AuthorityTier(int(raw_tier)) if raw_tier is not None else None,
        page_number=int(doc["page_number"]),
        bbox_bps=_deserialize_bbox(doc["bbox_bps"]),
        verbatim_excerpt=str(doc["verbatim_excerpt"]),
        calibrated_conf_bps=int(doc["calibrated_conf_bps"]),
    )


def _serialize_glassbox_envelope(envelope: TurnGlassboxEnvelope) -> dict[str, Any]:
    return {
        "quote_case_uuid": str(envelope.quote_case_uuid),
        "revision_label": envelope.revision_label,
        "turn_seq": envelope.turn_seq,
        "v_live": list(envelope.v_live.as_tuple()),
        "turn_status": envelope.turn_status.value,
        "what_agent_just_did": list(envelope.what_agent_just_did),
        "causal_citations": [_serialize_citation(c) for c in envelope.causal_citations],
        "physics_proofs": [
            {
                "rule_or_formula_id": p.rule_or_formula_id,
                "constraint_domain": p.constraint_domain.value,
                "lhs_expression": p.lhs_expression,
                "lhs_value": str(p.lhs_value),
                "comparator": p.comparator,
                "rhs_value": str(p.rhs_value),
                "satisfied": p.satisfied,
                "human_summary": p.human_summary,
            }
            for p in envelope.physics_proofs
        ],
        "applied_feedback_learnings": [
            {
                "attribution_kind": f.attribution_kind.value,
                "source_record_id": f.source_record_id,
                "digest_sha256": f.digest_sha256,
                "title": f.title,
                "effect_summary": f.effect_summary,
                "engineer_exclusion_allowed": f.engineer_exclusion_allowed,
                "control_state": f.control_state.value,
                "affected_spec_group_ids": list(f.affected_spec_group_ids),
                "overlay_badge": f.overlay_badge.to_dict() if f.overlay_badge is not None else None,
            }
            for f in envelope.applied_feedback_learnings
        ],
        "what_agent_plans_next": envelope.what_agent_plans_next,
        "prioritized_human_actions": [
            {
                "prompt_id": a.prompt_id,
                "spec_group_id": a.spec_group_id,
                "affected_tag_numbers": list(a.affected_tag_numbers),
                "unblocking_tag_count": a.unblocking_tag_count,
                "reason_kind": a.reason_kind.value,
                "question_headline": a.question_headline,
                "engineering_context": a.engineering_context,
                "candidate_choices": list(a.candidate_choices),
                "citations": [_serialize_citation(c) for c in a.citations],
                "allow_promote_to_buyer_rfi": a.allow_promote_to_buyer_rfi,
                "is_safety_or_conflict_blocker": a.is_safety_or_conflict_blocker,
                "confidence_deficit_bps": a.confidence_deficit_bps,
                "lexorank_order": a.lexorank_order,
            }
            for a in envelope.prioritized_human_actions
        ],
        "blind_spot_radar": [
            {
                "probe_code": b.probe_code.value,
                "severity": b.severity.value,
                "headline": b.headline,
                "detail": b.detail,
                "citations": [_serialize_citation(c) for c in b.citations],
                "affected_spec_group_ids": list(b.affected_spec_group_ids),
                "blocks_frozen_issuance": b.blocks_frozen_issuance,
            }
            for b in envelope.blind_spot_radar
        ],
        "committed_wal_lsn": envelope.committed_wal_lsn,
        "prose_gate_status": envelope.prose_gate_status.value,
        "ungrounded_tokens_rejected": list(envelope.ungrounded_tokens_rejected),
    }


def _deserialize_glassbox_envelope(doc: Mapping[str, Any]) -> TurnGlassboxEnvelope:
    feedback_items: list[AppliedFeedbackAttribution] = []
    for raw_f in doc.get("applied_feedback_learnings", ()):
        raw_badge = raw_f.get("overlay_badge")
        badge: OverlayCitationBadge | None = None
        if isinstance(raw_badge, Mapping):
            hover_id = raw_badge.get("brochure_hover_anchor_id")
            badge = OverlayCitationBadge(
                overlay_id=UUID(str(raw_badge["overlay_id"])),
                family_code=str(raw_badge["family_code"]),
                target_field_path=str(raw_badge["target_field_path"]),
                brochure_hover_anchor_id=UUID(str(hover_id)) if hover_id else None,
                steward_role_badge=str(raw_badge["steward_role_badge"]),
                rationale_summary=str(raw_badge["rationale_summary"]),
                ed25519_sig_prefix16=str(raw_badge["ed25519_sig_prefix16"]),
            )
        feedback_items.append(
            AppliedFeedbackAttribution(
                attribution_kind=FeedbackAttributionKind(str(raw_f["attribution_kind"])),
                source_record_id=str(raw_f["source_record_id"]),
                digest_sha256=str(raw_f["digest_sha256"]),
                title=str(raw_f["title"]),
                effect_summary=str(raw_f["effect_summary"]),
                engineer_exclusion_allowed=bool(raw_f["engineer_exclusion_allowed"]),
                control_state=AttributionControlState(
                    str(raw_f.get("control_state", AttributionControlState.KEPT_APPLIED.value))
                ),
                affected_spec_group_ids=tuple(str(x) for x in raw_f.get("affected_spec_group_ids", ())),
                overlay_badge=badge,
            )
        )

    return TurnGlassboxEnvelope(
        quote_case_uuid=UUID(str(doc["quote_case_uuid"])),
        revision_label=str(doc["revision_label"]),
        turn_seq=int(doc["turn_seq"]),
        v_live=CompositeVersionVector.from_tuple([int(x) for x in doc["v_live"]]),
        turn_status=TurnExecutionStatus(str(doc["turn_status"])),
        what_agent_just_did=tuple(str(x) for x in doc.get("what_agent_just_did", ())),
        causal_citations=tuple(_deserialize_citation(c) for c in doc.get("causal_citations", ())),
        physics_proofs=tuple(
            PhysicsProofWitness(
                rule_or_formula_id=str(p["rule_or_formula_id"]),
                constraint_domain=PhysicsConstraintDomain(str(p["constraint_domain"])),
                lhs_expression=str(p["lhs_expression"]),
                lhs_value=Decimal(str(p["lhs_value"])),
                comparator=str(p["comparator"]),
                rhs_value=Decimal(str(p["rhs_value"])),
                satisfied=bool(p["satisfied"]),
                human_summary=str(p["human_summary"]),
            )
            for p in doc.get("physics_proofs", ())
        ),
        applied_feedback_learnings=tuple(feedback_items),
        what_agent_plans_next=str(doc.get("what_agent_plans_next", "")),
        prioritized_human_actions=tuple(
            EngineerAssistPromptCard(
                prompt_id=str(a["prompt_id"]),
                spec_group_id=str(a["spec_group_id"]),
                affected_tag_numbers=tuple(str(t) for t in a.get("affected_tag_numbers", ())),
                unblocking_tag_count=int(a["unblocking_tag_count"]),
                reason_kind=AssistReasonKind(str(a["reason_kind"])),
                question_headline=str(a["question_headline"]),
                engineering_context=str(a["engineering_context"]),
                candidate_choices=tuple(str(c) for c in a.get("candidate_choices", ())),
                citations=tuple(_deserialize_citation(c) for c in a.get("citations", ())),
                allow_promote_to_buyer_rfi=bool(a["allow_promote_to_buyer_rfi"]),
                is_safety_or_conflict_blocker=bool(a.get("is_safety_or_conflict_blocker", False)),
                confidence_deficit_bps=int(a.get("confidence_deficit_bps", 0)),
                lexorank_order=str(a.get("lexorank_order", "0|hzzzzz:")),
            )
            for a in doc.get("prioritized_human_actions", ())
        ),
        blind_spot_radar=tuple(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode(str(b["probe_code"])),
                severity=BlindSpotSeverity(str(b["severity"])),
                headline=str(b["headline"]),
                detail=str(b["detail"]),
                citations=tuple(_deserialize_citation(c) for c in b.get("citations", ())),
                affected_spec_group_ids=tuple(str(x) for x in b.get("affected_spec_group_ids", ())),
                blocks_frozen_issuance=bool(b.get("blocks_frozen_issuance", False)),
            )
            for b in doc.get("blind_spot_radar", ())
        ),
        committed_wal_lsn=(
            WalLsn.parse(str(doc["committed_wal_lsn"])).canonical_str
            if doc.get("committed_wal_lsn") is not None
            else None
        ),
        prose_gate_status=ProseGateStatus(
            str(doc.get("prose_gate_status", ProseGateStatus.DETERMINISTIC_TEMPLATE_ONLY.value))
        ),
        ungrounded_tokens_rejected=tuple(str(x) for x in doc.get("ungrounded_tokens_rejected", ())),
    )


def _reconstruct_epoch_pin(
    pinned_epoch_sha256: str,
    pinned_activation_seq: int,
    pinned_epoch_is_revoked: bool,
    pinned_five_leaf_json: Any,
) -> HybridEpochDependencyPin:
    raw_doc = (
        json.loads(pinned_five_leaf_json)
        if isinstance(pinned_five_leaf_json, str)
        else dict(pinned_five_leaf_json or {})
    )
    epoch_sha = pinned_epoch_sha256.strip().lower()
    fallback_sha = epoch_sha if _HEX_64_RE.fullmatch(epoch_sha) else GENESIS_CHAIN_SHA256
    fam_digests: list[FamilyLeafDependencyDigest] = []
    for raw_d in raw_doc.get("family_leaf_digests", ()):
        if isinstance(raw_d, Mapping):
            fam_digests.append(
                FamilyLeafDependencyDigest(
                    family_code=str(raw_d["family_code"]),
                    variant_partition_key=str(raw_d["variant_partition_key"]),
                    c1_morphology_sha256=str(raw_d["c1_morphology_sha256"]).strip().lower(),
                    c2_physics_and_cert_sha256=str(raw_d["c2_physics_and_cert_sha256"]).strip().lower(),
                    c3_escape_and_drg_sha256=str(raw_d["c3_escape_and_drg_sha256"]).strip().lower(),
                    c4_preference_and_template_sha256=str(
                        raw_d["c4_preference_and_template_sha256"]
                    ).strip().lower(),
                )
            )
    return HybridEpochDependencyPin(
        pinned_epoch_sha256=fallback_sha,
        pinned_activation_seq=max(1, int(pinned_activation_seq)),
        pinned_epoch_is_revoked=bool(pinned_epoch_is_revoked),
        leaf_ont_sha256=str(raw_doc.get("leaf_ont_sha256", fallback_sha)).strip().lower(),
        leaf_policy_sha256=str(raw_doc.get("leaf_policy_sha256", fallback_sha)).strip().lower(),
        leaf_workflow_sha256=str(raw_doc.get("leaf_workflow_sha256", fallback_sha)).strip().lower(),
        leaf_pref_val_sha256=str(raw_doc.get("leaf_pref_val_sha256", fallback_sha)).strip().lower(),
        leaf_crucible_sha256=str(raw_doc.get("leaf_crucible_sha256", fallback_sha)).strip().lower(),
        family_leaf_digests=tuple(fam_digests),
    )


class PostgresQuoteCaseRepositoryAdapter(
    DemandQuoteCaseRepositoryPort,
    ManualSandboxDraftLookupPort,
    IntakeDossierCommitPort,
):
    """Single-mode PG16 Demand quote case, 7-slot CAS turn, WORM issuance & intake commit repository."""

    def __init__(
        self,
        pool: Any,
        blob_vault: CatalogBlobVaultPort | ArtifactBlobVaultPort,
    ) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        if blob_vault is None:
            raise RuntimeError("BLOB_VAULT_REQUIRED_SINGLE_MODE")
        self._pool = pool
        self._blob_vault = blob_vault

    async def _put_zstd_blob_async(
        self,
        *,
        tenant_id: UUID,
        container_name: str,
        blob_key: str,
        zst_bytes: bytes,
    ) -> str:
        if isinstance(self._blob_vault, CatalogBlobVaultPort):
            receipt = await self._blob_vault.put_claim_check_blob(
                container_name=container_name,
                content_bytes=zst_bytes,
                content_type="application/zstd",
                blob_name_override=blob_key,
                tenant_id=tenant_id,
            )
            return receipt.claim_check_uri
        uri, _sha = self._blob_vault.store_claim_check_artifact(blob_key, zst_bytes)
        return uri

    async def _get_zstd_blob_async(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
    ) -> bytes:
        cleaned = blob_uri.strip()
        if ".." in cleaned:
            raise ValueError("INVALID_BLOB_URI_PATH_TRAVERSAL")
        match = _GENERAL_BLOB_URI_RE.fullmatch(cleaned)
        if not match:
            raise ValueError("INVALID_CANONICAL_BLOB_URI")
        container_name = match.group(1)
        blob_name = match.group(2)
        if blob_name.split("/", 1)[0] != str(tenant_id).lower():
            raise PermissionError("CROSS_TENANT_BLOB_URI_FORBIDDEN")
        if isinstance(self._blob_vault, CatalogBlobVaultPort):
            return await self._blob_vault.get_claim_check_bytes(
                container_name=container_name,
                blob_name=blob_name,
                tenant_id=tenant_id,
            )
        return self._blob_vault.resolve_claim_check_bytes(cleaned)

    async def _prepare_glassbox_storage_pre_tx_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        glassbox_envelope: TurnGlassboxEnvelope,
        provided_overflow: ClaimCheckOverflowReceipt | None,
    ) -> tuple[str | None, str | None, str | None, ClaimCheckOverflowReceipt | None]:
        """Serializes Glassbox & uploads zstd Claim-Check strictly BEFORE opening PG16 tx (`INV-4.3`)."""
        if provided_overflow is not None:
            if provided_overflow.tenant_id != tenant_id:
                raise PermissionError("CROSS_TENANT_CLAIM_CHECK_OVERFLOW_FORBIDDEN")
            if provided_overflow.container_name != DEMAND_SANITIZED_CONTAINER:
                raise ValueError("INVALID_CLAIM_CHECK_CONTAINER")
            if len(provided_overflow.blob_key) > MAX_SAFE_BLOB_KEY_CHARS or ".." in provided_overflow.blob_key:
                raise ValueError("INVALID_CLAIM_CHECK_BLOB_KEY")
            uri = f"blob://{provided_overflow.container_name}/{provided_overflow.blob_key}"
            if not _CANONICAL_TURN_BLOB_URI_RE.fullmatch(uri):
                raise ValueError("INVALID_TURN_CLAIM_CHECK_BLOB_URI")
            return None, uri, provided_overflow.compressed_sha256, provided_overflow

        jcs_bytes = canonicalize_jcs_bytes(_serialize_glassbox_envelope(glassbox_envelope))
        if len(jcs_bytes) <= INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES:
            return jcs_bytes.decode("utf-8"), None, None, None

        zst_bytes = _ZSTD_COMPRESSOR.compress(jcs_bytes)
        comp_sha = hashlib.sha256(zst_bytes).hexdigest()
        blob_key = build_turn_claim_check_blob_key(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            compressed_sha256=comp_sha,
        )
        uploaded_uri = await self._put_zstd_blob_async(
            tenant_id=tenant_id,
            container_name=DEMAND_SANITIZED_CONTAINER,
            blob_key=blob_key,
            zst_bytes=zst_bytes,
        )
        if not _CANONICAL_TURN_BLOB_URI_RE.fullmatch(uploaded_uri):
            uploaded_uri = f"blob://{DEMAND_SANITIZED_CONTAINER}/{blob_key}"
        receipt = ClaimCheckOverflowReceipt(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            container_name=DEMAND_SANITIZED_CONTAINER,
            blob_key=blob_key,
            compressed_sha256=comp_sha,
            uncompressed_byte_length=len(jcs_bytes),
            compressed_byte_length=len(zst_bytes),
        )
        return None, uploaded_uri, comp_sha, receipt

    async def create_or_import_case_async(
        self,
        *,
        tenant_id: TenantId,
        case_record: QuoteCaseCreationRecord,
        initial_revision: QuoteRevisionSeedRecord,
    ) -> QuoteCaseHeadReceipt:
        tid = _require_tenant_uuid(tenant_id)
        v0 = CompositeVersionVector()
        if initial_revision.epoch_pin is not None:
            five_leaf_payload = canonicalize_jcs_bytes(
                {
                    "leaf_ont_sha256": initial_revision.epoch_pin.leaf_ont_sha256,
                    "leaf_policy_sha256": initial_revision.epoch_pin.leaf_policy_sha256,
                    "leaf_workflow_sha256": initial_revision.epoch_pin.leaf_workflow_sha256,
                    "leaf_pref_val_sha256": initial_revision.epoch_pin.leaf_pref_val_sha256,
                    "leaf_crucible_sha256": initial_revision.epoch_pin.leaf_crucible_sha256,
                    "family_leaf_digests": [
                        {
                            "family_code": d.family_code,
                            "variant_partition_key": d.variant_partition_key,
                            "c1_morphology_sha256": d.c1_morphology_sha256,
                            "c2_physics_and_cert_sha256": d.c2_physics_and_cert_sha256,
                            "c3_escape_and_drg_sha256": d.c3_escape_and_drg_sha256,
                            "c4_preference_and_template_sha256": d.c4_preference_and_template_sha256,
                        }
                        for d in initial_revision.epoch_pin.family_leaf_digests
                    ],
                }
            ).decode("utf-8")
            pinned_epoch_sha: str | None = initial_revision.epoch_pin.pinned_epoch_sha256
            pinned_act_seq: int | None = int(initial_revision.epoch_pin.pinned_activation_seq)
            pinned_is_revoked = bool(initial_revision.epoch_pin.pinned_epoch_is_revoked)
        else:
            five_leaf_payload = "{}"
            pinned_epoch_sha = None
            pinned_act_seq = None
            pinned_is_revoked = False

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_quote_cases (
                        tenant_id, quote_case_uuid, external_case_ref,
                        enquiry_title, customer_name_display, eval_split_partition,
                        latest_revision_label, created_by_entra_oid
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, quote_case_uuid) DO NOTHING
                    """,
                    (
                        str(tid),
                        str(case_record.quote_case_uuid),
                        case_record.external_case_ref,
                        case_record.enquiry_title,
                        case_record.customer_name_display,
                        case_record.eval_split_partition,
                        initial_revision.revision_label,
                        str(case_record.created_by_entra_oid),
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO public.demand_quote_revisions (
                        tenant_id, quote_case_uuid, revision_label,
                        parent_revision_label, trigger_regime,
                        lifecycle_stage, turn_exec_status, pace_mode,
                        v_intake, v_compliance, v_bom, v_sourcing,
                        v_pricing, v_terms, v_proposal,
                        turn_seq, preemption_epoch,
                        pinned_epoch_sha256, pinned_activation_seq,
                        pinned_epoch_is_revoked, valid_until_date,
                        pinned_five_leaf_json, market_channel_lens_code,
                        buyer_account_id, consultant_profile_id,
                        source_sandbox_draft_id, committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s,
                        %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        0, 1,
                        %s, %s,
                        %s, %s,
                        %s::jsonb, %s,
                        %s, %s,
                        %s, pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, quote_case_uuid, revision_label) DO NOTHING
                    """,
                    (
                        str(tid),
                        str(case_record.quote_case_uuid),
                        initial_revision.revision_label,
                        initial_revision.parent_revision_label,
                        initial_revision.trigger_regime,
                        LifecycleStage.S1_ENQUIRY_INGESTED.value,
                        TurnExecutionStatus.QUEUED.value,
                        initial_revision.pace_mode.value,
                        v0.v_intake,
                        v0.v_compliance,
                        v0.v_bom,
                        v0.v_sourcing,
                        v0.v_pricing,
                        v0.v_terms,
                        v0.v_proposal,
                        pinned_epoch_sha,
                        pinned_act_seq,
                        pinned_is_revoked,
                        initial_revision.valid_until_date,
                        five_leaf_payload,
                        initial_revision.market_channel_lens_code,
                        str(initial_revision.buyer_account_id) if initial_revision.buyer_account_id else None,
                        str(initial_revision.consultant_profile_id)
                        if initial_revision.consultant_profile_id
                        else None,
                        str(case_record.source_sandbox_draft_id)
                        if case_record.source_sandbox_draft_id
                        else None,
                    ),
                )
                await cur.execute(
                    """
                    SELECT c.external_case_ref,
                           r.v_intake, r.v_compliance, r.v_bom, r.v_sourcing,
                           r.v_pricing, r.v_terms, r.v_proposal,
                           r.turn_seq, r.preemption_epoch, r.created_at_utc,
                           pg_current_wal_lsn()::text
                      FROM public.demand_quote_revisions AS r
                      JOIN public.demand_quote_cases AS c
                        ON c.tenant_id = r.tenant_id
                       AND c.quote_case_uuid = r.quote_case_uuid
                     WHERE r.tenant_id = %s
                       AND r.quote_case_uuid = %s
                       AND r.revision_label = %s
                    """,
                    (str(tid), str(case_record.quote_case_uuid), initial_revision.revision_label),
                )
                row = await cur.fetchone()
                if row is None:
                    raise KeyError("QUOTE_CASE_CREATION_FAILED")
                live_v = CompositeVersionVector(
                    v_intake=int(row[1]),
                    v_compliance=int(row[2]),
                    v_bom=int(row[3]),
                    v_sourcing=int(row[4]),
                    v_pricing=int(row[5]),
                    v_terms=int(row[6]),
                    v_proposal=int(row[7]),
                )
                committed_lsn = WalLsn.parse(str(row[11])).canonical_str
                return QuoteCaseHeadReceipt(
                    tenant_id=TenantId.from_any(tid),
                    quote_case_uuid=case_record.quote_case_uuid,
                    external_case_ref=str(row[0]),
                    revision_label=initial_revision.revision_label,
                    v_live=live_v,
                    turn_seq=int(row[8]),
                    preemption_epoch=int(row[9]),
                    committed_wal_lsn=committed_lsn,
                    created_at_utc=_ensure_utc_datetime(row[10]),
                )

    async def load_case_for_turn_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        min_wal_lsn: str | None = None,
    ) -> LoadedQuoteTurnSnapshot | None:
        tid = _require_tenant_uuid(tenant_id)
        parsed_min_lsn = WalLsn.parse(min_wal_lsn).canonical_str if min_wal_lsn is not None else None

        inline_glassbox_raw: Any = None
        overflow_uri: str | None = None
        overflow_sha: str | None = None

        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            if parsed_min_lsn is not None:
                caught_up = await wait_for_wal_lsn_fence(conn, min_lsn=parsed_min_lsn)
                if not caught_up:
                    raise RuntimeError("WAL_LSN_REPLICA_FENCE_NOT_REACHED")
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT c.external_case_ref,
                           r.lifecycle_stage, r.turn_exec_status,
                           r.v_intake, r.v_compliance, r.v_bom, r.v_sourcing,
                           r.v_pricing, r.v_terms, r.v_proposal,
                           r.turn_seq, r.preemption_epoch,
                           trim(r.pinned_epoch_sha256), r.pinned_activation_seq,
                           r.pinned_epoch_is_revoked, r.pinned_five_leaf_json,
                           COALESCE(r.committed_wal_lsn::text, '0/0')
                      FROM public.demand_quote_revisions AS r
                      JOIN public.demand_quote_cases AS c
                        ON c.tenant_id = r.tenant_id
                       AND c.quote_case_uuid = r.quote_case_uuid
                     WHERE r.tenant_id = %s
                       AND r.quote_case_uuid = %s
                       AND r.revision_label = %s
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                rev_row = await cur.fetchone()
                if rev_row is None:
                    return None

                await cur.execute(
                    """
                    SELECT trim(row_chain_sha256)
                      FROM public.demand_quote_worm_ledger
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY ledger_seq DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                worm_row = await cur.fetchone()
                latest_worm_sha = (
                    str(worm_row[0]).strip().lower()
                    if worm_row is not None and worm_row[0]
                    else GENESIS_CHAIN_SHA256
                )

                await cur.execute(
                    """
                    SELECT inline_glassbox_json, overflow_claim_blob_uri, trim(overflow_claim_sha256)
                      FROM public.demand_quote_turn_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY turn_seq DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                turn_row = await cur.fetchone()
                if turn_row is not None:
                    inline_glassbox_raw = turn_row[0]
                    overflow_uri = str(turn_row[1]) if turn_row[1] is not None else None
                    overflow_sha = str(turn_row[2]).strip().lower() if turn_row[2] is not None else None

                await cur.execute(
                    """
                    SELECT assist_prompt_id
                      FROM public.demand_engineer_assist_prompts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND prompt_status = 'OPEN'
                     ORDER BY lexorank_order ASC
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                prompt_rows = await cur.fetchall()
                open_prompt_ids = tuple(UUID(str(p[0])) for p in prompt_rows)

        # Read transaction is now closed before any Claim-Check Blob I/O (`INV-4.3`).
        latest_envelope: TurnGlassboxEnvelope | None = None
        if inline_glassbox_raw is not None:
            parsed_doc = (
                json.loads(inline_glassbox_raw)
                if isinstance(inline_glassbox_raw, str)
                else dict(inline_glassbox_raw)
            )
            latest_envelope = _deserialize_glassbox_envelope(parsed_doc)
        elif overflow_uri is not None:
            zst_bytes = await self._get_zstd_blob_async(tenant_id=tid, blob_uri=overflow_uri)
            actual_sha = hashlib.sha256(zst_bytes).hexdigest()
            if overflow_sha is not None and actual_sha != overflow_sha:
                raise ValueError("CLAIM_CHECK_GLASSBOX_SHA256_MISMATCH")
            raw_json_bytes = _decompress_zstd_bounded(zst_bytes)
            latest_envelope = _deserialize_glassbox_envelope(json.loads(raw_json_bytes.decode("utf-8")))

        if rev_row[12] is None or rev_row[13] is None:
            epoch_pin: HybridEpochDependencyPin | None = None
        else:
            epoch_pin = _reconstruct_epoch_pin(
                pinned_epoch_sha256=str(rev_row[12]),
                pinned_activation_seq=int(rev_row[13]),
                pinned_epoch_is_revoked=bool(rev_row[14]),
                pinned_five_leaf_json=rev_row[15],
            )
        return LoadedQuoteTurnSnapshot(
            tenant_id=TenantId.from_any(tid),
            quote_case_uuid=quote_case_uuid,
            external_case_ref=str(rev_row[0]),
            revision_label=revision_label,
            lifecycle_stage=LifecycleStage(str(rev_row[1])),
            turn_exec_status=TurnExecutionStatus(str(rev_row[2])),
            v_live=CompositeVersionVector(
                v_intake=int(rev_row[3]),
                v_compliance=int(rev_row[4]),
                v_bom=int(rev_row[5]),
                v_sourcing=int(rev_row[6]),
                v_pricing=int(rev_row[7]),
                v_terms=int(rev_row[8]),
                v_proposal=int(rev_row[9]),
            ),
            turn_seq=int(rev_row[10]),
            preemption_epoch=int(rev_row[11]),
            epoch_pin=epoch_pin,
            committed_wal_lsn=WalLsn.parse(str(rev_row[16])).canonical_str,
            latest_worm_chain_sha256=latest_worm_sha,
            latest_glassbox_envelope=latest_envelope,
            open_assist_prompt_ids=open_prompt_ids,
        )

    async def commit_copilot_turn_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        lease_token: int,
        updated_sub_aggregates: UpdatedQuoteSubAggregates,
        glassbox_envelope: TurnGlassboxEnvelope,
        idempotency_key: str,
    ) -> CommittedTurnReceipt:
        tid = _require_tenant_uuid(tenant_id)
        _require_strict_int(expected_turn_seq, "expected_turn_seq", 0)
        _require_strict_int(lease_token, "lease_token", 0)

        worm_kind = updated_sub_aggregates.worm_entry_kind
        if worm_kind == "FROZEN_QUOTE_ISSUED":
            raise ValueError("INVALID_NON_FROZEN_WORM_ENTRY_KIND")
        if worm_kind == "POST_COMMIT_REVOKE_NOTICE":
            if updated_sub_aggregates.next_turn_status != TurnExecutionStatus.ISSUED_FROZEN:
                raise ValueError("POST_COMMIT_REVOKE_NOTICE_REQUIRES_ISSUED_FROZEN_STATUS")
        else:
            if updated_sub_aggregates.next_turn_status == TurnExecutionStatus.ISSUED_FROZEN:
                raise ValueError("INVALID_NON_FROZEN_TURN_STATUS")
            if updated_sub_aggregates.next_lifecycle_stage == LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
                raise ValueError("NON_ISSUANCE_TURN_CANNOT_ENTER_S8_FROZEN")

        norm_idem = idempotency_key.strip() if isinstance(idempotency_key, str) else ""

        inline_json_str, overflow_uri, overflow_sha, overflow_receipt = (
            await self._prepare_glassbox_storage_pre_tx_async(
                tenant_id=tid,
                quote_case_uuid=quote_case_uuid,
                glassbox_envelope=glassbox_envelope,
                provided_overflow=updated_sub_aggregates.claim_check_overflow,
            )
        )

        # Marshal internal envelope keys (`next_lifecycle_stage`, optional `cognitive_frame_pin`)
        # stripped atomically by 060 commit_verified_copilot_turn before outbox insert.
        outbox_obj: dict[str, Any] = {}
        if updated_sub_aggregates.outbox_payload_jcs_json:
            parsed_outbox = json.loads(updated_sub_aggregates.outbox_payload_jcs_json)
            if not isinstance(parsed_outbox, dict):
                raise ValueError("OUTBOX_PAYLOAD_MUST_BE_JSON_OBJECT")
            outbox_obj.update(parsed_outbox)
        outbox_obj["next_lifecycle_stage"] = updated_sub_aggregates.next_lifecycle_stage.value
        if updated_sub_aggregates.cognitive_frame_pin_jcs_json is not None:
            parsed_pin = json.loads(updated_sub_aggregates.cognitive_frame_pin_jcs_json)
            if not isinstance(parsed_pin, dict):
                raise ValueError("COGNITIVE_FRAME_PIN_MUST_BE_JSON_OBJECT")
            outbox_obj["cognitive_frame_pin"] = parsed_pin
        outbox_payload_str = canonicalize_jcs_bytes(outbox_obj).decode("utf-8")

        try:
            async with tenant_scoped_tx(self._pool, tid) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT committed, conflict_code, committed_turn_seq, committed_wal_lsn
                          FROM public.commit_verified_copilot_turn(
                              %s::uuid, %s::uuid, %s::text, %s::integer[], %s::bigint, %s::integer,
                              %s::integer[], %s::text, %s::text, %s::boolean, %s::pg_lsn, %s::text[],
                              %s::jsonb, %s::text, %s, %s, %s::integer, %s::text,
                              %s::text, %s::text, %s, %s, %s::jsonb, %s::text,
                              %s::jsonb, %s::text, %s::text, %s, %s::bigint
                          )
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            revision_label,
                            list(expected_v_live.as_tuple()),
                            int(expected_turn_seq),
                            int(updated_sub_aggregates.expected_preemption_epoch),
                            list(updated_sub_aggregates.next_v_live.as_tuple()),
                            updated_sub_aggregates.next_turn_status.value,
                            glassbox_envelope.prose_gate_status.value,
                            False,
                            None,
                            list(updated_sub_aggregates.mutated_spec_group_ids),
                            inline_json_str,
                            overflow_uri,
                            overflow_sha,
                            updated_sub_aggregates.sub_aggregate_digest_sha256,
                            int(updated_sub_aggregates.saga_generation),
                            worm_kind,
                            updated_sub_aggregates.proposer_auth_mode,
                            updated_sub_aggregates.notary_key_id,
                            updated_sub_aggregates.notary_ed25519_sig_hex,
                            updated_sub_aggregates.expected_prev_worm_sha256,
                            None,
                            updated_sub_aggregates.outbox_event_type,
                            outbox_payload_str,
                            norm_idem or None,
                            updated_sub_aggregates.event_archive_blob_uri,
                            updated_sub_aggregates.event_archive_sha256,
                            updated_sub_aggregates.last_processed_signal_seq,
                        ),
                    )
                    res_row = await cur.fetchone()
                    if res_row is None:
                        raise RuntimeError("COMMIT_VERIFIED_COPILOT_TURN_EMPTY_RESULT")
                    committed = bool(res_row[0])
                    conflict_code = str(res_row[1]) if res_row[1] is not None else None
                    committed_turn_seq = int(res_row[2])
                    raw_lsn = str(res_row[3]) if res_row[3] is not None else None

                    await cur.execute(
                        """
                        SELECT v_intake, v_compliance, v_bom, v_sourcing,
                               v_pricing, v_terms, v_proposal, turn_exec_status,
                               committed_wal_lsn::text
                          FROM public.demand_quote_revisions
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                        """,
                        (str(tid), str(quote_case_uuid), revision_label),
                    )
                    rev_row = await cur.fetchone()
                    if rev_row is None:
                        raise KeyError("QUOTE_REVISION_NOT_FOUND")
                    live_v = CompositeVersionVector(
                        v_intake=int(rev_row[0]),
                        v_compliance=int(rev_row[1]),
                        v_bom=int(rev_row[2]),
                        v_sourcing=int(rev_row[3]),
                        v_pricing=int(rev_row[4]),
                        v_terms=int(rev_row[5]),
                        v_proposal=int(rev_row[6]),
                    )
                    live_status = TurnExecutionStatus(str(rev_row[7]))
                    resolved_lsn_raw = raw_lsn or (str(rev_row[8]) if rev_row[8] is not None else None)
                    resolved_lsn = (
                        WalLsn.parse(resolved_lsn_raw).canonical_str
                        if resolved_lsn_raw is not None
                        else None
                    )

                    await cur.execute(
                        """
                        SELECT trim(row_chain_sha256)
                          FROM public.demand_quote_worm_ledger
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                         ORDER BY ledger_seq DESC
                         LIMIT 1
                        """,
                        (str(tid), str(quote_case_uuid), revision_label),
                    )
                    worm_row = await cur.fetchone()
                    worm_tip = (
                        str(worm_row[0]).strip().lower()
                        if worm_row is not None and worm_row[0]
                        else (GENESIS_CHAIN_SHA256 if committed else None)
                    )
        except Exception as exc:
            sqlstate = _extract_pg_sqlstate(exc)
            if sqlstate == "P0002":
                raise KeyError("QUOTE_REVISION_NOT_FOUND") from exc
            if sqlstate in ("22023", "22001"):
                raise ValueError(str(exc)) from exc
            if sqlstate == "42501":
                raise PermissionError(str(exc)) from exc
            raise

        return CommittedTurnReceipt(
            committed=committed,
            conflict_code=conflict_code,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            committed_turn_seq=committed_turn_seq,
            v_live=live_v,
            turn_status=live_status,
            committed_wal_lsn=resolved_lsn,
            worm_row_chain_sha256=worm_tip,
            idempotent_replay=(conflict_code == "IDEMPOTENT_REPLAY"),
            claim_check_overflow=overflow_receipt if committed else None,
        )

    async def commit_frozen_quote_issuance_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        expected_preemption_epoch: int,
        client_view_lsn: str,
        notary_grant: GuardrailCommitGrant,
        notary_key_id: str,
        frozen_snapshot: FrozenQuoteSnapshot,
        reproducibility_vector: CryptographicReproducibilityVector,
        pinned_activation_seq: int,
        glassbox_envelope: TurnGlassboxEnvelope,
        outbox_render_request: ProposalRenderOutboxRequest,
        idempotency_key: str,
        claim_check_overflow: ClaimCheckOverflowReceipt | None = None,
    ) -> FrozenQuoteIssuanceReceipt:
        tid = _require_tenant_uuid(tenant_id)
        _require_strict_int(expected_turn_seq, "expected_turn_seq", 0)
        _require_strict_int(expected_preemption_epoch, "expected_preemption_epoch", 1)
        _require_strict_int(pinned_activation_seq, "pinned_activation_seq", 1)
        if not notary_key_id.strip():
            raise ValueError("notary_key_id must be non-blank")
        norm_idem = idempotency_key.strip() if isinstance(idempotency_key, str) else ""
        if not norm_idem:
            raise ValueError("idempotency_key must be non-blank")
        parsed_view_lsn = WalLsn.parse(client_view_lsn).canonical_str

        grant_v_live = (
            notary_grant.expected_v_live.as_tuple()
            if isinstance(notary_grant.expected_v_live, CompositeVersionVector)
            else tuple(notary_grant.expected_v_live)
        )
        if (
            notary_grant.revision_label != revision_label
            or frozen_snapshot.revision_label != revision_label
            or grant_v_live != expected_v_live.as_tuple()
            or notary_grant.snapshot_sha256 != frozen_snapshot.snapshot_sha256
        ):
            raise PermissionError("NOTARY_GRANT_BINDING_MISMATCH")

        repro_sha = compute_reproducibility_vector_jcs_sha256(reproducibility_vector)
        next_v = expected_v_live.bump_slot("v_proposal")

        frozen_10tuple_payload = canonicalize_jcs_bytes(
            {
                "kernel_git_sha": reproducibility_vector.kernel_git_sha,
                "cartridge_merkle_root": reproducibility_vector.cartridge_merkle_root,
                "demand_evidence_merkle_root": reproducibility_vector.demand_evidence_merkle_root,
                "lifted_symbolic_envelope_merkle_root": (
                    reproducibility_vector.lifted_symbolic_envelope_merkle_root
                ),
                "calibration_map_sha256": reproducibility_vector.calibration_map_sha256,
                "compliance_and_scope_envelope_sha256": (
                    reproducibility_vector.compliance_and_scope_envelope_sha256
                ),
                "authority_grant_chain_sha256": reproducibility_vector.authority_grant_chain_sha256,
                "reproducibility_vector_sha256": repro_sha,
                "snapshot_sha256": frozen_snapshot.snapshot_sha256,
                "pinned_activation_seq": int(pinned_activation_seq),
                "validity_expires_at_utc": outbox_render_request.validity_expires_at_utc.isoformat(),
                "lifted_envelope_claim_blob_uri": outbox_render_request.lifted_envelope_claim_blob_uri,
            }
        ).decode("utf-8")

        outbox_payload_str = canonicalize_jcs_bytes(
            {
                "snapshot_id": str(frozen_snapshot.snapshot_id),
                "channel_binding_code": outbox_render_request.channel_binding_code,
                "template_pack_sha256": outbox_render_request.template_pack_sha256,
                "quote_reference_no": outbox_render_request.quote_reference_no,
                "lifted_envelope_claim_blob_uri": outbox_render_request.lifted_envelope_claim_blob_uri,
                "staged_lifted_envelope_blob_uri": outbox_render_request.staged_lifted_envelope_blob_uri,
                "lifted_envelope_sha256": outbox_render_request.lifted_envelope_sha256,
                "validity_expires_at_utc": outbox_render_request.validity_expires_at_utc.isoformat(),
                "include_qap_annexure": outbox_render_request.include_qap_annexure,
                "include_regret_schedule": outbox_render_request.include_regret_schedule,
                "next_lifecycle_stage": LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED.value,
            }
        ).decode("utf-8")

        inline_json_str, overflow_uri, overflow_sha, _overflow_receipt = (
            await self._prepare_glassbox_storage_pre_tx_async(
                tenant_id=tid,
                quote_case_uuid=quote_case_uuid,
                glassbox_envelope=glassbox_envelope,
                provided_overflow=claim_check_overflow,
            )
        )

        try:
            async with tenant_scoped_tx(self._pool, tid) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT committed, conflict_code, committed_turn_seq, committed_wal_lsn
                          FROM public.commit_verified_copilot_turn(
                              %s::uuid, %s::uuid, %s::text, %s::integer[], %s::bigint, %s::integer,
                              %s::integer[], %s::text, %s::text, %s::boolean, %s::pg_lsn, %s::text[],
                              %s::jsonb, %s::text, %s, %s, %s::integer, %s::text,
                              %s::text, %s::text, %s, %s, %s::jsonb, %s::text,
                              %s::jsonb, %s::text, %s::text, %s, %s::bigint
                          )
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            revision_label,
                            list(expected_v_live.as_tuple()),
                            int(expected_turn_seq),
                            int(expected_preemption_epoch),
                            list(next_v.as_tuple()),
                            TurnExecutionStatus.ISSUED_FROZEN.value,
                            glassbox_envelope.prose_gate_status.value,
                            True,
                            parsed_view_lsn,
                            [],
                            inline_json_str,
                            overflow_uri,
                            overflow_sha,
                            frozen_snapshot.snapshot_sha256,
                            1,
                            "FROZEN_QUOTE_ISSUED",
                            "ENTRA_OIDC_V2",
                            notary_key_id,
                            notary_grant.ed25519_signature_hex,
                            None,
                            frozen_10tuple_payload,
                            outbox_render_request.event_type,
                            outbox_payload_str,
                            norm_idem,
                            None,
                            None,
                            None,
                        ),
                    )
                    res_row = await cur.fetchone()
                    if res_row is None:
                        raise RuntimeError("COMMIT_FROZEN_ISSUANCE_EMPTY_RESULT")
                    committed = bool(res_row[0])
                    conflict_code = str(res_row[1]) if res_row[1] is not None else None
                    committed_turn_seq = int(res_row[2])
                    raw_lsn = str(res_row[3]) if res_row[3] is not None else None

                    if not committed:
                        if conflict_code == "REVISION_ALREADY_FROZEN":
                            raise PermissionError("REVISION_ALREADY_FROZEN")
                        raise RuntimeError(conflict_code or "FROZEN_ISSUANCE_CONFLICT")

                    await cur.execute(
                        """
                        SELECT snapshot_id, v_live_sealed,
                               trim(reproducibility_vector_sha256),
                               trim(worm_chain_sha256),
                               notary_key_id, issued_at_utc, committed_wal_lsn::text
                          FROM public.demand_frozen_quote_snapshots
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                        """,
                        (str(tid), str(quote_case_uuid), revision_label),
                    )
                    snap_row = await cur.fetchone()
                    if snap_row is None:
                        raise RuntimeError("FROZEN_SNAPSHOT_NOT_FOUND_AFTER_COMMIT")

                    await cur.execute(
                        """
                        SELECT event_id
                          FROM public.demand_transactional_outbox
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                           AND event_type = %s
                         ORDER BY outbox_seq DESC
                         LIMIT 1
                        """,
                        (str(tid), str(quote_case_uuid), revision_label, outbox_render_request.event_type),
                    )
                    outbox_row = await cur.fetchone()
                    if outbox_row is None:
                        raise RuntimeError("FROZEN_ISSUANCE_OUTBOX_EVENT_MISSING")

                    final_lsn = WalLsn.parse(raw_lsn or str(snap_row[6])).canonical_str
                    return FrozenQuoteIssuanceReceipt(
                        snapshot_id=UUID(str(snap_row[0])),
                        quote_case_uuid=quote_case_uuid,
                        revision_label=revision_label,
                        committed_turn_seq=committed_turn_seq,
                        v_live_sealed=CompositeVersionVector.from_tuple([int(x) for x in snap_row[1]]),
                        reproducibility_vector_sha256=str(snap_row[2]).strip().lower(),
                        worm_chain_sha256=str(snap_row[3]).strip().lower(),
                        notary_key_id=str(snap_row[4]),
                        committed_wal_lsn=final_lsn,
                        outbox_event_id=UUID(str(outbox_row[0])),
                        issued_at_utc=_ensure_utc_datetime(snap_row[5]),
                    )
        except Exception as exc:
            sqlstate = _extract_pg_sqlstate(exc)
            if sqlstate == "P0002":
                raise KeyError("QUOTE_REVISION_NOT_FOUND") from exc
            if sqlstate in ("22023", "22001"):
                raise ValueError(str(exc)) from exc
            if sqlstate == "42501":
                raise PermissionError(str(exc)) from exc
            raise

    async def load_frozen_quote_issuance_receipt_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        committed_turn_seq: int,
        outbox_event_type: str,
    ) -> FrozenQuoteIssuanceReceipt | None:
        """Rebuilds the issuance receipt from the frozen snapshot and its render outbox event.

        These are the same two reads `commit_frozen_quote_issuance_async` makes after a commit.
        """
        tid = TenantId.from_any(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT snapshot_id, v_live_sealed,
                           trim(reproducibility_vector_sha256),
                           trim(worm_chain_sha256),
                           notary_key_id, issued_at_utc, committed_wal_lsn::text
                      FROM public.demand_frozen_quote_snapshots
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                snap_row = await cur.fetchone()
                if snap_row is None:
                    return None
                await cur.execute(
                    """
                    SELECT event_id
                      FROM public.demand_transactional_outbox
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND event_type = %s
                     ORDER BY outbox_seq DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), revision_label, outbox_event_type),
                )
                outbox_row = await cur.fetchone()
        if outbox_row is None:
            return None
        return FrozenQuoteIssuanceReceipt(
            snapshot_id=UUID(str(snap_row[0])),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            committed_turn_seq=int(committed_turn_seq),
            v_live_sealed=CompositeVersionVector.from_tuple([int(x) for x in snap_row[1]]),
            reproducibility_vector_sha256=str(snap_row[2]).strip().lower(),
            worm_chain_sha256=str(snap_row[3]).strip().lower(),
            notary_key_id=str(snap_row[4]),
            committed_wal_lsn=WalLsn.parse(str(snap_row[6])).canonical_str,
            outbox_event_id=UUID(str(outbox_row[0])),
            issued_at_utc=_ensure_utc_datetime(snap_row[5]),
        )

    async def load_manual_sandbox_draft_for_promotion_async(
        self,
        *,
        tenant_id: TenantId,
        source_sandbox_draft_id: UUID,
    ) -> ManualSandboxDraftPromotionRef | None:
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT draft_quote_id,
                           trim(pinned_epoch_sha256),
                           pinned_activation_seq,
                           market_channel_code,
                           consultant_profile_id,
                           buyer_account_profile_id,
                           line_items_claim_check_blob_uri,
                           offer_deviation_clauses
                      FROM public.supply_manual_and_sandbox_quote_drafts
                     WHERE tenant_id = %s
                       AND draft_quote_id = %s
                    """,
                    (str(tid), str(source_sandbox_draft_id)),
                )
                row = await cur.fetchone()
        if row is None:
            return None

        # Read tx closed before validating/hydrating any Claim-Check URI (`INV-4.3`).
        claim_uri = str(row[6]).strip() if row[6] is not None else None
        if claim_uri is not None:
            if ".." in claim_uri or not _GENERAL_BLOB_URI_RE.fullmatch(claim_uri):
                raise ValueError("INVALID_SANDBOX_DRAFT_CLAIM_CHECK_URI")
            if claim_uri.split("/", 4)[3] != str(tid).lower():
                raise PermissionError("CROSS_TENANT_SANDBOX_DRAFT_CLAIM_URI_FORBIDDEN")

        raw_clauses = row[7] if row[7] is not None else ()
        return ManualSandboxDraftPromotionRef(
            source_sandbox_draft_id=UUID(str(row[0])),
            pinned_epoch_sha256=str(row[1]).strip().lower(),
            pinned_activation_seq=int(row[2]),
            market_channel_code=str(row[3]),
            consultant_profile_id=UUID(str(row[4])) if row[4] is not None else None,
            buyer_account_profile_id=UUID(str(row[5])) if row[5] is not None else None,
            line_items_claim_check_blob_uri=claim_uri,
            offer_deviation_clauses=tuple(str(c) for c in raw_clauses),
        )

    async def commit_intake_dossier_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_intake: int,
        fragments: tuple[ExtractedArtifactFragment, ...],
    ) -> int:
        tid = _require_tenant_uuid(tenant_id)
        _require_strict_int(expected_v_intake, "expected_v_intake", 0)

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT v_intake
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       FOR UPDATE
                    """,
                    (str(tid), str(quote_case_uuid), revision_label),
                )
                rev_row = await cur.fetchone()
                if rev_row is None:
                    raise KeyError("QUOTE_REVISION_NOT_FOUND")
                live_v_intake = int(rev_row[0])
                if live_v_intake != expected_v_intake:
                    raise RuntimeError("OCC_V_INTAKE_CONFLICT")

                artifact_cache: dict[str, UUID] = {}
                for idx, frag in enumerate(fragments, start=1):
                    sha_norm = frag.source_doc_sha256.strip().lower()
                    artifact_uuid = artifact_cache.get(sha_norm)
                    if artifact_uuid is None:
                        await cur.execute(
                            """
                            SELECT artifact_id
                              FROM public.demand_case_artifacts
                             WHERE tenant_id = %s
                               AND quote_case_uuid = %s
                               AND sha256 = %s
                             ORDER BY created_at_utc ASC
                             LIMIT 1
                            """,
                            (str(tid), str(quote_case_uuid), sha_norm),
                        )
                        art_row = await cur.fetchone()
                        if art_row is None:
                            raise KeyError(f"INTAKE_ARTIFACT_NOT_FOUND_FOR_SHA256:{sha_norm}")
                        artifact_uuid = UUID(str(art_row[0]))
                        artifact_cache[sha_norm] = artifact_uuid

                    anchor_kind = _MODALITY_TO_ANCHOR_KIND.get(frag.modality_kind, "PDF_PROSE_BLOCK")
                    lexorank = _sanitize_lexorank(frag.lexo_rank, idx)
                    unit_idx = max(0, int(frag.page_num) - 1)
                    unit_sha = hashlib.sha256(
                        f"{sha_norm}:{unit_idx}:{frag.relative_path}".encode("utf-8")
                    ).hexdigest()
                    coord_payload = canonicalize_jcs_bytes(
                        {
                            "fragment_id": frag.fragment_id,
                            "relative_path": frag.relative_path,
                            "verbatim_text": frag.verbatim_text[:2048],
                            "parent_artifact_sha256": frag.parent_artifact_sha256,
                        }
                    ).decode("utf-8")
                    poly8 = list(frag.bbox.poly8_bps) if frag.bbox.poly8_bps is not None else None
                    await cur.execute(
                        """
                        INSERT INTO public.demand_spatial_anchors (
                            tenant_id, quote_case_uuid, artifact_id,
                            extraction_gen, unit_index, unit_sha256,
                            block_lexorank, anchor_kind,
                            x0_bps, y0_bps, x1_bps, y1_bps, poly8_bps,
                            optical_conf_bps, is_active_anchor, coord_payload
                        ) VALUES (
                            %s, %s, %s,
                            1, %s, %s,
                            %s, %s,
                            %s, %s, %s, %s, %s::smallint[],
                            %s, TRUE, %s::jsonb
                        )
                        ON CONFLICT (tenant_id, artifact_id, extraction_gen, unit_index, block_lexorank)
                        DO UPDATE SET
                            x0_bps = EXCLUDED.x0_bps,
                            y0_bps = EXCLUDED.y0_bps,
                            x1_bps = EXCLUDED.x1_bps,
                            y1_bps = EXCLUDED.y1_bps,
                            poly8_bps = EXCLUDED.poly8_bps,
                            optical_conf_bps = EXCLUDED.optical_conf_bps,
                            is_active_anchor = TRUE,
                            coord_payload = EXCLUDED.coord_payload
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            str(artifact_uuid),
                            unit_idx,
                            unit_sha,
                            lexorank,
                            anchor_kind,
                            int(frag.bbox.x0_bps),
                            int(frag.bbox.y0_bps),
                            int(frag.bbox.x1_bps),
                            int(frag.bbox.y1_bps),
                            poly8,
                            int(frag.optical_conf_bps),
                            coord_payload,
                        ),
                    )

                next_v_intake = live_v_intake + 1
                await cur.execute(
                    """
                    UPDATE public.demand_quote_revisions
                       SET v_intake = %s,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (next_v_intake, str(tid), str(quote_case_uuid), revision_label),
                )
                return next_v_intake

    async def upsert_configured_cluster_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        cluster_uuid: UUID,
        spec_group_id: str,
        selected_family_code: str,
        synthesized_model_code: str | None,
        warrant_classification: str,
        family_c1_morphology_sha256: str,
        family_c2_physics_cert_sha256: str,
        family_c3_escape_drg_sha256: str,
        family_c4_pref_template_sha256: str,
        preference_rank_tuple: Sequence[int] = (0, 0, 0),
        epoch_recall_lock_state: str = "CLEAR",
        cegar_cycles_executed: int = 0,
        optical_construction_scope: str = "NON_OPTICAL_INSTRUMENT",
        sourcing_channel: str = "IN_HOUSE_MANUFACTURED",
        governing_lead_time_tier: str = "STD_2_4_WKS",
        governing_min_weeks: int = 2,
        governing_max_weeks: int = 4,
        statutory_witness_adder_weeks: int = 0,
        oem_origin_iso2: str | None = None,
        oem_cert_expiry_warning: str | None = None,
        rma_rtb_notice: str | None = None,
        mandatory_barrier_codes: Sequence[str] = (),
        matched_subvendor_artifact_ids: Sequence[UUID] = (),
        v2_pricing_hook_bundle: Mapping[str, Any] | None = None,
    ) -> UUID:
        """Upserts a configured cluster row in 034 `demand_configured_clusters` (0 DELETE; Wall-1 NULL prices)."""
        tid = _require_tenant_uuid(tenant_id)
        hook_json = canonicalize_jcs_bytes(dict(v2_pricing_hook_bundle or {})).decode("utf-8")
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_configured_clusters (
                        tenant_id, quote_case_uuid, revision_label, cluster_uuid,
                        spec_group_id, selected_family_code, synthesized_model_code,
                        warrant_classification, preference_rank_tuple,
                        family_c1_morphology_sha256, family_c2_physics_cert_sha256,
                        family_c3_escape_drg_sha256, family_c4_pref_template_sha256,
                        epoch_recall_lock_state, cegar_cycles_executed,
                        optical_construction_scope, sourcing_channel,
                        governing_lead_time_tier, governing_min_weeks, governing_max_weeks,
                        statutory_witness_adder_weeks, oem_origin_iso2,
                        oem_cert_expiry_warning, rma_rtb_notice,
                        mandatory_barrier_codes, matched_subvendor_artifact_ids,
                        commercial_scope_mode, unit_price_inr, extended_price_inr,
                        v2_pricing_hook_bundle_json
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s::integer[],
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s::text[], %s::uuid[],
                        'TECHNICAL_ONLY_QUOTED_SEPARATELY', NULL, NULL,
                        %s::jsonb
                    )
                    ON CONFLICT (tenant_id, quote_case_uuid, revision_label, cluster_uuid)
                    DO UPDATE SET
                        selected_family_code = EXCLUDED.selected_family_code,
                        synthesized_model_code = EXCLUDED.synthesized_model_code,
                        warrant_classification = EXCLUDED.warrant_classification,
                        preference_rank_tuple = EXCLUDED.preference_rank_tuple,
                        epoch_recall_lock_state = EXCLUDED.epoch_recall_lock_state,
                        cegar_cycles_executed = EXCLUDED.cegar_cycles_executed,
                        sourcing_channel = EXCLUDED.sourcing_channel,
                        governing_lead_time_tier = EXCLUDED.governing_lead_time_tier,
                        governing_min_weeks = EXCLUDED.governing_min_weeks,
                        governing_max_weeks = EXCLUDED.governing_max_weeks,
                        statutory_witness_adder_weeks = EXCLUDED.statutory_witness_adder_weeks,
                        oem_origin_iso2 = EXCLUDED.oem_origin_iso2,
                        oem_cert_expiry_warning = EXCLUDED.oem_cert_expiry_warning,
                        rma_rtb_notice = EXCLUDED.rma_rtb_notice,
                        mandatory_barrier_codes = EXCLUDED.mandatory_barrier_codes,
                        matched_subvendor_artifact_ids = EXCLUDED.matched_subvendor_artifact_ids,
                        v2_pricing_hook_bundle_json = EXCLUDED.v2_pricing_hook_bundle_json,
                        updated_at_utc = NOW()
                    RETURNING configured_cluster_id
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        revision_label,
                        str(cluster_uuid),
                        spec_group_id,
                        selected_family_code,
                        synthesized_model_code,
                        warrant_classification,
                        [int(x) for x in preference_rank_tuple],
                        family_c1_morphology_sha256,
                        family_c2_physics_cert_sha256,
                        family_c3_escape_drg_sha256,
                        family_c4_pref_template_sha256,
                        epoch_recall_lock_state,
                        int(cegar_cycles_executed),
                        optical_construction_scope,
                        sourcing_channel,
                        governing_lead_time_tier,
                        int(governing_min_weeks),
                        int(governing_max_weeks),
                        int(statutory_witness_adder_weeks),
                        oem_origin_iso2,
                        oem_cert_expiry_warning,
                        rma_rtb_notice,
                        list(mandatory_barrier_codes),
                        [str(a) for a in matched_subvendor_artifact_ids],
                        hook_json,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("CONFIGURED_CLUSTER_UPSERT_FAILED")
                return UUID(str(row[0]))

    async def record_negative_tombstone_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        spec_group_id: str,
        candidate_signature_sha256: str,
        rule_or_loop_code: str,
        loop_origin: str,
        c_fuel_remaining: int,
        prior_lyapunov_tuple: Sequence[int],
    ) -> None:
        """Records a cross-loop negative tombstone in 034 `demand_negative_tombstones`."""
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_negative_tombstones (
                        tenant_id, quote_case_uuid, revision_label, spec_group_id,
                        candidate_signature_sha256, rule_or_loop_code, loop_origin,
                        c_fuel_remaining, prior_lyapunov_tuple
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::integer[])
                    ON CONFLICT (
                        tenant_id, quote_case_uuid, revision_label, spec_group_id,
                        candidate_signature_sha256, rule_or_loop_code
                    ) DO NOTHING
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        revision_label,
                        spec_group_id,
                        candidate_signature_sha256.strip().lower(),
                        rule_or_loop_code,
                        loop_origin,
                        int(c_fuel_remaining),
                        [int(x) for x in prior_lyapunov_tuple],
                    ),
                )

    async def soft_invalidate_negative_tombstones_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        spec_group_id: str,
        invalidated_reason: str,
    ) -> int:
        """Soft-invalidates active tombstones in 034 (0 DELETE — preserves full CEGAR provenance)."""
        tid = _require_tenant_uuid(tenant_id)
        if not invalidated_reason.strip():
            raise ValueError("TOMBSTONE_INVALIDATION_REASON_REQUIRED")
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_negative_tombstones
                       SET invalidated_at_utc = NOW(),
                           invalidated_reason = %s
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND spec_group_id = %s
                       AND invalidated_at_utc IS NULL
                    RETURNING candidate_signature_sha256
                    """,
                    (invalidated_reason.strip(), str(tid), str(quote_case_uuid), revision_label, spec_group_id),
                )
                rows = await cur.fetchall()
                return len(rows)

    async def upsert_assist_prompt_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        turn_seq: int,
        spec_group_id: str,
        reason_kind: AssistReasonKind,
        is_safety_or_conflict_blocker: bool,
        unblocking_tag_count: int,
        confidence_deficit_bps: int,
        lexorank_order: str,
        assist_prompt_id: UUID | None = None,
        prompt_status: str = "OPEN",
        resolution_payload: Mapping[str, Any] | None = None,
        resolved_by_oid: UUID | None = None,
    ) -> UUID:
        """Persists or resolves an engineer assist card in 035 `demand_engineer_assist_prompts`."""
        tid = _require_tenant_uuid(tenant_id)
        clean_rank = _sanitize_lexorank(lexorank_order, max(1, int(turn_seq)))
        res_json = (
            canonicalize_jcs_bytes(dict(resolution_payload)).decode("utf-8")
            if resolution_payload is not None
            else None
        )
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                if assist_prompt_id is not None:
                    await cur.execute(
                        """
                        INSERT INTO public.demand_engineer_assist_prompts (
                            tenant_id, assist_prompt_id, quote_case_uuid, revision_label,
                            turn_seq, spec_group_id, reason_kind,
                            is_safety_or_conflict_blocker, unblocking_tag_count,
                            confidence_deficit_bps, lexorank_order, prompt_status,
                            resolution_payload_json, resolved_by_oid, resolved_at_utc
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s::jsonb, %s, CASE WHEN %s <> 'OPEN' THEN NOW() ELSE NULL END
                        )
                        ON CONFLICT (tenant_id, assist_prompt_id) DO UPDATE SET
                            prompt_status = EXCLUDED.prompt_status,
                            resolution_payload_json = EXCLUDED.resolution_payload_json,
                            resolved_by_oid = EXCLUDED.resolved_by_oid,
                            resolved_at_utc = EXCLUDED.resolved_at_utc
                        RETURNING assist_prompt_id
                        """,
                        (
                            str(tid),
                            str(assist_prompt_id),
                            str(quote_case_uuid),
                            revision_label,
                            int(turn_seq),
                            spec_group_id,
                            reason_kind.value,
                            bool(is_safety_or_conflict_blocker),
                            int(unblocking_tag_count),
                            int(confidence_deficit_bps),
                            clean_rank,
                            prompt_status,
                            res_json,
                            str(resolved_by_oid) if resolved_by_oid else None,
                            prompt_status,
                        ),
                    )
                else:
                    await cur.execute(
                        """
                        INSERT INTO public.demand_engineer_assist_prompts (
                            tenant_id, quote_case_uuid, revision_label,
                            turn_seq, spec_group_id, reason_kind,
                            is_safety_or_conflict_blocker, unblocking_tag_count,
                            confidence_deficit_bps, lexorank_order, prompt_status,
                            resolution_payload_json, resolved_by_oid
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                        RETURNING assist_prompt_id
                        """,
                        (
                            str(tid),
                            str(quote_case_uuid),
                            revision_label,
                            int(turn_seq),
                            spec_group_id,
                            reason_kind.value,
                            bool(is_safety_or_conflict_blocker),
                            int(unblocking_tag_count),
                            int(confidence_deficit_bps),
                            clean_rank,
                            prompt_status,
                            res_json,
                            str(resolved_by_oid) if resolved_by_oid else None,
                        ),
                    )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("ASSIST_PROMPT_PERSIST_FAILED")
                return UUID(str(row[0]))

    async def set_precedent_exclusion_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        attribution_kind: FeedbackAttributionKind,
        source_record_id: str,
        control_state: AttributionControlState,
        excluded_by_oid: UUID,
    ) -> None:
        """Persists a non-mutating per-enquiry precedent exclusion toggle in 035."""
        tid = _require_tenant_uuid(tenant_id)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_enquiry_precedent_exclusions (
                        tenant_id, quote_case_uuid, revision_label,
                        attribution_kind, source_record_id, control_state,
                        excluded_by_oid, updated_at_utc
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (tenant_id, quote_case_uuid, revision_label, attribution_kind, source_record_id)
                    DO UPDATE SET
                        control_state = EXCLUDED.control_state,
                        excluded_by_oid = EXCLUDED.excluded_by_oid,
                        updated_at_utc = NOW()
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        revision_label,
                        attribution_kind.value,
                        source_record_id,
                        control_state.value,
                        str(excluded_by_oid),
                    ),
                )

    async def append_signal_inbox_event_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        signal_kind: str,
        payload: Mapping[str, Any],
        issued_by_oid: UUID,
    ) -> int:
        """Appends a steering, addendum, or RFI signal event to 035 `demand_signal_inbox`."""
        tid = _require_tenant_uuid(tenant_id)
        payload_bytes = canonicalize_jcs_bytes(dict(payload))
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_signal_inbox (
                        tenant_id, quote_case_uuid, revision_label,
                        signal_kind, payload_json, payload_sha256, issued_by_oid
                    ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s)
                    RETURNING signal_seq
                    """,
                    (
                        str(tid),
                        str(quote_case_uuid),
                        revision_label,
                        signal_kind,
                        payload_bytes.decode("utf-8"),
                        payload_sha,
                        str(issued_by_oid),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("SIGNAL_INBOX_APPEND_FAILED")
                return int(row[0])

    async def transition_authority_pin_lifecycle_async(
        self,
        *,
        tenant_id: TenantId,
        pin_id: UUID,
        next_lifecycle_state: str,
    ) -> bool:
        """Transitions a 036 authority pin lifecycle state without mutating signed columns (P-55 split trigger)."""
        tid = _require_tenant_uuid(tenant_id)
        if next_lifecycle_state not in (
            "STALE_PREMISE_REQUIRES_RECONFIRM",
            "SUPERSEDED",
            "REVOKED",
        ):
            raise ValueError(f"INVALID_PIN_LIFECYCLE_TRANSITION:{next_lifecycle_state}")
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_authority_pins
                       SET pin_lifecycle_state = %s,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND pin_id = %s
                    RETURNING pin_id
                    """,
                    (next_lifecycle_state, str(tid), str(pin_id)),
                )
                row = await cur.fetchone()
                return row is not None


PostgresQuoteCaseRepository = PostgresQuoteCaseRepositoryAdapter

__all__ = [
    "PostgresQuoteCaseRepository",
    "PostgresQuoteCaseRepositoryAdapter",
]
