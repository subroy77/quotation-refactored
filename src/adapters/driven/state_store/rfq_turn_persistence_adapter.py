"""Single-Mode PostgreSQL 16 RFQ Turn Persistence & WAL-Fenced Read Adapter.

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: PostgreSQL 16 `FORCE RLS` + `SECURITY DEFINER` Commit Adapter]
- Is It a Sidecar?: NO (commits verified RFQ turns via `public.commit_verified_quote_turn` and
  serves WAL-LSN-fenced read-only snapshots under `SET LOCAL TRANSACTION READ ONLY`).
"""

from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
    wait_for_wal_lsn_fence,
)
from src.core.shared_kernel.constitutional_walls import WALL_1_COMMERCIAL_SCOPE_NOTICE
from src.core.shared_kernel.demand.demand_occ_contracts import (
    INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES,
    MAX_SAFE_BLOB_KEY_CHARS,
)
from src.core.shared_kernel.primitives import WalLsn

_CANONICAL_SANITIZED_CLAIM_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)
_MAX_SANITIZED_CLAIM_URI_CHARS: int = len("blob://demand-rfq-sanitized/") + MAX_SAFE_BLOB_KEY_CHARS


def _validate_sanitized_claim_uri(uri: str, tenant_id: UUID) -> str:
    cleaned = uri.strip()
    if (
        len(cleaned) > _MAX_SANITIZED_CLAIM_URI_CHARS
        or ".." in cleaned
        or not _CANONICAL_SANITIZED_CLAIM_URI_RE.fullmatch(cleaned)
        or cleaned.split("/", 4)[3] != str(tenant_id).lower()
    ):
        raise ValueError("INVALID_SANITIZED_CLAIM_CHECK_BLOB_URI")
    return cleaned


async def persist_verified_rfq_turn_to_database(
    db_handle: Any,
    *,
    tenant_id: UUID,
    quote_case_id: str,
    revision_label: str,
    lifecycle_stage_value: str,
    v_tuple: list[int],
    pinned_sha: str,
    snap_sha: str,
    notary_grant_id: str,
    sig_hex: str,
    summary_doc: dict[str, Any],
    summary_json_bytes: bytes,
    expected_v_proposal: int = 0,
    claim_check_blob_uri: str | None = None,
) -> str | None:
    """Persists a verified RFQ turn into `demand_technical_quote_turns` via PG16 SECURITY DEFINER."""
    if db_handle is None:
        raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_RFQ_TURN_PERSISTENCE")
    if (
        isinstance(expected_v_proposal, bool)
        or not isinstance(expected_v_proposal, int)
        or expected_v_proposal < 0
    ):
        raise ValueError("INVALID_EXPECTED_V_PROPOSAL")

    validated_claim_uri: str | None = None
    if claim_check_blob_uri is not None:
        validated_claim_uri = _validate_sanitized_claim_uri(claim_check_blob_uri, tenant_id)

    requires_overflow = len(summary_json_bytes) > INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES
    if requires_overflow:
        if validated_claim_uri is None:
            raise ValueError("CLAIM_CHECK_BLOB_URI_REQUIRED_FOR_OVERFLOW")
        inline_summary: dict[str, Any] = {
            "quote_case_id": quote_case_id,
            "lifecycle_stage": lifecycle_stage_value,
            "commercial_scope_notice": WALL_1_COMMERCIAL_SCOPE_NOTICE,
            "line_count": len(summary_doc.get("lines") or ()),
            "claim_check_blob_uri": validated_claim_uri,
        }
    else:
        inline_summary = dict(summary_doc)

    async with tenant_scoped_tx(db_handle, tenant_id) as conn:
        lsn_cur = await conn.execute(
            """
            SELECT public.commit_verified_quote_turn(
                %s, %s, %s, %s, %s, %s::integer[], %s, %s, %s, %s, %s::jsonb, %s
            )::text
            """,
            (
                tenant_id,
                quote_case_id,
                revision_label,
                lifecycle_stage_value,
                expected_v_proposal,
                v_tuple,
                pinned_sha,
                snap_sha,
                notary_grant_id,
                sig_hex,
                json.dumps(inline_summary, sort_keys=True, separators=(",", ":")),
                validated_claim_uri,
            ),
        )
        lsn_row = await lsn_cur.fetchone()
        if lsn_row is None or not lsn_row[0]:
            return None
        return WalLsn.parse(str(lsn_row[0])).canonical_str


async def read_persisted_rfq_turn_from_database(
    db_handle: Any,
    *,
    tenant_id: UUID,
    quote_case_id: str,
    revision_label: str,
    min_lsn: str | None = None,
) -> dict[str, Any] | None:
    """Reads a persisted RFQ turn under `tenant_scoped_read_tx` with optional WAL LSN fence."""
    if db_handle is None:
        raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_RFQ_TURN_READ")

    parsed_lsn = WalLsn.parse(min_lsn).canonical_str if min_lsn is not None else None

    async with tenant_scoped_read_tx(db_handle, tenant_id) as conn:
        if parsed_lsn is not None:
            caught_up = await wait_for_wal_lsn_fence(conn, min_lsn=parsed_lsn)
            if not caught_up:
                raise TimeoutError("REPLICA_WAL_LSN_FENCE_TIMEOUT")
        cur = await conn.execute(
            """
            SELECT lifecycle_stage, v_intake, v_compliance, v_bom, v_sourcing,
                   v_pricing, v_terms, v_proposal, pinned_cartridge_sha256,
                   snapshot_sha256, notary_grant_id, ed25519_commit_sig_hex,
                   committed_wal_lsn::text, state_summary_json, claim_check_blob_uri
              FROM public.demand_technical_quote_turns
             WHERE tenant_id = %s AND quote_case_id = %s AND revision_label = %s
            """,
            (tenant_id, quote_case_id, revision_label),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        state_json = dict(row[13]) if isinstance(row[13], dict) else {}
        return state_json | {
            "quote_case_id": quote_case_id,
            "tenant_id": str(tenant_id),
            "revision_label": revision_label,
            "lifecycle_stage": str(row[0]),
            "v_live": [int(row[i]) for i in range(1, 8)],
            "pinned_cartridge_sha256": str(row[8]).strip(),
            "snapshot_sha256": str(row[9]).strip(),
            "notary_grant_id": str(row[10]),
            "ed25519_commit_sig_hex": str(row[11]).strip(),
            "committed_wal_lsn": WalLsn.parse(str(row[12])).canonical_str,
            "claim_check_blob_uri": row[14],
            "commercial_scope_notice": WALL_1_COMMERCIAL_SCOPE_NOTICE,
        }


__all__ = [
    "WALL_1_COMMERCIAL_SCOPE_NOTICE",
    "persist_verified_rfq_turn_to_database",
    "read_persisted_rfq_turn_from_database",
]
