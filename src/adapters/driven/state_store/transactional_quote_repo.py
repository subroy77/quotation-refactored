"""Single-Mode PostgreSQL 16 Verified Quote Turn Commit Adapter.

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: PostgreSQL 16 `FORCE RLS` + `SECURITY DEFINER` Commit Adapter]
- Is It a Sidecar?: NO (executes single-mode async commits against `public.commit_verified_quote_turn`
  and WAL-fenced reads over `public.demand_technical_quote_turns`).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
    wait_for_wal_lsn_fence,
)
from src.core.contexts.proposal_closure.aggregates import WholeQuoteAggregateState
from src.core.ports.driven.unit_of_work_and_security_ports import VerifiedQuoteTurnCommitPort
from src.core.shared_kernel.demand.demand_occ_contracts import (
    INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES,
    MAX_SAFE_BLOB_KEY_CHARS,
)
from src.core.shared_kernel.primitives import (
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    WalLsn,
)
from src.core.shared_kernel.worm_ledger import GENESIS_CHAIN_SHA256
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

_HEX_128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_CANONICAL_SANITIZED_CLAIM_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)
_MAX_SANITIZED_CLAIM_URI_CHARS: int = len("blob://demand-rfq-sanitized/") + MAX_SAFE_BLOB_KEY_CHARS


class OptimisticConcurrencyConflictError(RuntimeError):
    """Raised when 7-slot OCC compare-and-swap detects a concurrent write skew."""


class WormImmutabilityViolationError(RuntimeError):
    """Raised when an UPDATE or DELETE is attempted on an append-only WORM ledger."""


def compute_worm_chain_sha256(
    prev_worm_sha256: str,
    snapshot_sha256: str,
    notary_grant_sig_hex: str,
) -> str:
    """Computes continuous cryptographic SHA-256 WORM hash-chain digest."""
    joined = f"{prev_worm_sha256}||{snapshot_sha256}||{notary_grant_sig_hex}".encode("utf-8")
    return hashlib.sha256(joined).hexdigest()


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


class PostgresVerifiedQuoteTurnCommitAdapter(VerifiedQuoteTurnCommitPort):
    """Single-mode PostgreSQL 16 `commit_verified_quote_turn` + WAL LSN fence adapter."""

    # All I/O here is async; the sync `commit_verified_quote_turn` only validates and then raises.
    # Sync callers read this flag and seal through the synchronous state repository instead.
    supports_sync_commit: bool = False

    def __init__(
        self,
        pool: Any,
        *,
        default_tenant_id: UUID | None = None,
        commit_grant_verifier: Callable[[GuardrailCommitGrant], bool] | None = None,
    ) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool
        self._default_tenant_id = default_tenant_id
        # Verifies the notary's Ed25519 signature over the grant (for example
        # `Ed25519GuardrailNotarySidecar.verify_commit_grant_signature`). A grant-based commit
        # is refused when no verifier is bound: a well-formed hex string is not proof of a grant.
        self._commit_grant_verifier = commit_grant_verifier

    def _resolve_tenant_uuid(
        self,
        state: WholeQuoteAggregateState,
        tenant_id: UUID | None = None,
    ) -> UUID:
        if tenant_id is not None:
            return tenant_id
        if self._default_tenant_id is not None:
            return self._default_tenant_id
        raw_tid = str(state.enquiry_intake.tenant_id or "").strip()
        return UUID(raw_tid)

    async def commit_verified_quote_turn_async(
        self,
        state: WholeQuoteAggregateState,
        commit_grant: GuardrailCommitGrant | None = None,
        snapshot_payload_json: str = "",
        *,
        tenant_id: UUID | None = None,
        snapshot: FrozenQuoteSnapshot | None = None,
        state_summary_json: str | None = None,
        claim_check_blob_uri: str | None = None,
    ) -> Any:
        if commit_grant is None and snapshot is not None and state_summary_json is not None:
            from src.adapters.driven.state_store.rfq_turn_persistence_adapter import (
                persist_verified_rfq_turn_to_database,
            )

            # This path has no commit grant, so the snapshot's own notary signature is held to
            # the same format rule the grant path applies: 128 hex characters, not a doubled hash.
            legacy_sig_hex = (snapshot.notary_grant_sig_hex or "").strip().lower()
            if not _HEX_128_RE.fullmatch(legacy_sig_hex) or legacy_sig_hex[:64] == legacy_sig_hex[64:]:
                raise PermissionError(
                    "Cannot commit frozen snapshot without valid non-forged notary signature."
                )
            tid = self._resolve_tenant_uuid(state, tenant_id)
            summary_bytes = state_summary_json.encode("utf-8")
            parsed_summary = json.loads(state_summary_json)
            summary_doc = parsed_summary if isinstance(parsed_summary, dict) else {}
            v_list = [int(x) for x in snapshot.v_live_sealed]
            expected_v_prop = max(0, v_list[6] - 1)
            lsn = await persist_verified_rfq_turn_to_database(
                self._pool,
                tenant_id=tid,
                quote_case_id=state.canonical_case_id,
                revision_label=snapshot.revision_label or "R0",
                lifecycle_stage_value=state.lifecycle_stage.value,
                v_tuple=v_list,
                pinned_sha=snapshot.pinned_cartridge_sha256,
                snap_sha=snapshot.snapshot_sha256,
                notary_grant_id=f"GRANT-{snapshot.snapshot_id}",
                sig_hex=snapshot.notary_grant_sig_hex,
                summary_doc=summary_doc,
                summary_json_bytes=summary_bytes,
                expected_v_proposal=expected_v_prop,
                claim_check_blob_uri=claim_check_blob_uri,
            )
            if not lsn or str(lsn).strip() in ("", "0/0"):
                # No position came back, so nothing shows the turn was written.
                raise RuntimeError("VERIFIED_TURN_COMMIT_RETURNED_NO_WAL_LSN")
            return str(lsn)
        if commit_grant is None:
            raise ValueError("GUARDRAIL_COMMIT_GRANT_REQUIRED")
        sig_hex = (commit_grant.ed25519_signature_hex or "").strip().lower()
        if not _HEX_128_RE.fullmatch(sig_hex) or sig_hex[:64] == sig_hex[64:]:
            raise PermissionError(
                "Cannot commit frozen snapshot without valid non-forged GuardrailCommitGrant signature."
            )
        if self._commit_grant_verifier is None:
            raise PermissionError("COMMIT_GRANT_SIGNATURE_VERIFIER_NOT_CONFIGURED")
        if not self._commit_grant_verifier(commit_grant):
            raise PermissionError("COMMIT_GRANT_ED25519_SIGNATURE_INVALID")
        if state.v_live.as_tuple() != commit_grant.expected_v_live:
            raise OptimisticConcurrencyConflictError("OCC_VERSION_VECTOR_MISMATCH")
        tid = self._resolve_tenant_uuid(state, tenant_id)
        payload_bytes = snapshot_payload_json.encode("utf-8")
        computed_snap_sha = hashlib.sha256(payload_bytes).hexdigest()
        if computed_snap_sha != commit_grant.snapshot_sha256:
            raise ValueError(
                f"Snapshot SHA-256 mismatch: payload hash {computed_snap_sha} != grant hash {commit_grant.snapshot_sha256}"
            )

        validated_claim_uri: str | None = None
        if claim_check_blob_uri is not None:
            validated_claim_uri = _validate_sanitized_claim_uri(claim_check_blob_uri, tid)

        rev_label = commit_grant.revision_label or state.enquiry_intake.active_revision_label or "R0"
        next_v = [int(x) for x in commit_grant.next_v_live]
        if len(next_v) != 7:
            raise ValueError("INVALID_SEVEN_SLOT_NEXT_V_LIVE")
        expected_v_prop = int(commit_grant.expected_v_live[6])

        if len(payload_bytes) > INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES:
            if validated_claim_uri is None:
                raise ValueError("CLAIM_CHECK_BLOB_URI_REQUIRED_FOR_OVERFLOW")
            inline_summary = json.dumps(
                {
                    "canonical_case_id": state.canonical_case_id,
                    "revision_label": rev_label,
                    "quote_reference_no": state.proposal_artifact.quote_reference_no,
                    "snapshot_sha256": computed_snap_sha,
                    "claim_check_blob_uri": validated_claim_uri,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        else:
            inline_summary = snapshot_payload_json

        prev_worm_sha = GENESIS_CHAIN_SHA256
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(wl.row_chain_sha256)
                      FROM public.demand_quote_worm_ledger AS wl
                      JOIN public.demand_quote_cases AS c
                        ON c.tenant_id = wl.tenant_id
                       AND c.quote_case_uuid = wl.quote_case_uuid
                     WHERE wl.tenant_id = %s
                       AND (c.external_case_ref = %s OR c.quote_case_uuid::text = %s)
                       AND wl.revision_label = %s
                     ORDER BY wl.ledger_seq DESC
                     LIMIT 1
                    """,
                    (str(tid), state.canonical_case_id, state.canonical_case_id, rev_label),
                )
                tip_row = await cur.fetchone()
                if tip_row is not None and tip_row[0]:
                    prev_worm_sha = str(tip_row[0]).strip().lower()

                await cur.execute(
                    """
                    SELECT public.commit_verified_quote_turn(
                        %s::uuid, %s, %s, %s, %s, %s::integer[],
                        %s, %s, %s, %s, %s::jsonb, %s
                    )::text
                    """,
                    (
                        str(tid),
                        state.canonical_case_id,
                        rev_label,
                        LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED.value,
                        expected_v_prop,
                        next_v,
                        commit_grant.pinned_cartridge_sha256,
                        computed_snap_sha,
                        commit_grant.grant_id,
                        sig_hex,
                        inline_summary,
                        validated_claim_uri,
                    ),
                )
                row = await cur.fetchone()
                if row is None or not row[0]:
                    raise RuntimeError("COMMIT_VERIFIED_QUOTE_TURN_EMPTY_LSN")
                committed_lsn = WalLsn.parse(str(row[0])).canonical_str

        worm_chain_sha = compute_worm_chain_sha256(
            prev_worm_sha256=prev_worm_sha,
            snapshot_sha256=computed_snap_sha,
            notary_grant_sig_hex=sig_hex,
        )
        snapshot = FrozenQuoteSnapshot(
            snapshot_id=f"SNAP-{state.canonical_case_id}-{rev_label}-V{next_v[6]}",
            parent_snapshot_id=None,
            canonical_case_id=state.canonical_case_id,
            revision_label=rev_label,
            quote_reference_no=state.proposal_artifact.quote_reference_no,
            v_live_sealed=(
                next_v[0],
                next_v[1],
                next_v[2],
                next_v[3],
                next_v[4],
                next_v[5],
                next_v[6],
            ),
            pinned_cartridge_sha256=commit_grant.pinned_cartridge_sha256,
            conditional_holds_count=commit_grant.conditional_holds_count,
            snapshot_payload_json=snapshot_payload_json,
            snapshot_sha256=computed_snap_sha,
            prev_worm_sha256=prev_worm_sha,
            worm_chain_sha256=worm_chain_sha,
            notary_grant_sig_hex=sig_hex,
        )
        return snapshot, committed_lsn

    def commit_verified_quote_turn(
        self,
        state: WholeQuoteAggregateState,
        commit_grant: GuardrailCommitGrant,
        snapshot_payload_json: str,
    ) -> FrozenQuoteSnapshot:
        """Validates 7-slot OCC & notary grant synchronously; async pool I/O must await `commit_verified_quote_turn_async`."""
        if state.v_live.as_tuple() != commit_grant.expected_v_live:
            raise OptimisticConcurrencyConflictError("OCC_VERSION_VECTOR_MISMATCH")
        computed_sha = hashlib.sha256(snapshot_payload_json.encode("utf-8")).hexdigest()
        if computed_sha != commit_grant.snapshot_sha256:
            raise ValueError("FROZEN_SNAPSHOT_SHA256_MISMATCH")
        raise TypeError("ASYNC_PG_POOL_REQUIRES_AWAIT_COMMIT_VERIFIED_QUOTE_TURN_ASYNC")

    async def get_committed_quote_turn_fenced(
        self,
        *,
        tenant_id: UUID,
        quote_case_id: str,
        revision_label: str = "R0",
        min_wal_lsn: str | None = None,
    ) -> dict[str, Any] | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_QUOTE_TURN_READ")
        parsed_lsn = WalLsn.parse(min_wal_lsn).canonical_str if min_wal_lsn is not None else None
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            if parsed_lsn is not None:
                caught_up = await wait_for_wal_lsn_fence(conn, min_lsn=parsed_lsn)
                if not caught_up:
                    raise TimeoutError("REPLICA_WAL_LSN_FENCE_TIMEOUT")
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT quote_case_id, revision_label, lifecycle_stage,
                           v_intake, v_compliance, v_bom, v_sourcing, v_pricing, v_terms, v_proposal,
                           pinned_cartridge_sha256, snapshot_sha256, notary_grant_id,
                           ed25519_commit_sig_hex, committed_wal_lsn::text,
                           state_summary_json, claim_check_blob_uri, committed_at_utc
                      FROM public.demand_technical_quote_turns
                     WHERE tenant_id = %s
                       AND quote_case_id = %s
                       AND revision_label = %s
                    """,
                    (str(tenant_id), quote_case_id, revision_label),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                raw_summary = row[15]
                summary = (
                    json.loads(raw_summary)
                    if isinstance(raw_summary, str)
                    else dict(raw_summary or {})
                )
                return {
                    "quote_case_id": str(row[0]),
                    "revision_label": str(row[1]),
                    "lifecycle_stage": str(row[2]),
                    "v_live": [int(row[i]) for i in range(3, 10)],
                    "pinned_cartridge_sha256": str(row[10]).strip(),
                    "snapshot_sha256": str(row[11]).strip(),
                    "notary_grant_id": str(row[12]),
                    "ed25519_commit_sig_hex": str(row[13]).strip(),
                    "committed_wal_lsn": WalLsn.parse(str(row[14])).canonical_str,
                    "state_summary": summary,
                    "claim_check_blob_uri": str(row[16]) if row[16] is not None else None,
                    "committed_at_utc": (
                        row[17].isoformat() if hasattr(row[17], "isoformat") else str(row[17])
                    ),
                }


    async def get_committed_quote_turn_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_id: str,
        revision_label: str = "R0",
        min_wal_lsn: str | None = None,
    ) -> dict[str, Any] | None:
        return await self.get_committed_quote_turn_fenced(
            tenant_id=tenant_id,
            quote_case_id=quote_case_id,
            revision_label=revision_label,
            min_wal_lsn=min_wal_lsn,
        )


__all__ = [
    "OptimisticConcurrencyConflictError",
    "PostgresVerifiedQuoteTurnCommitAdapter",
    "WormImmutabilityViolationError",
    "compute_worm_chain_sha256",
]
