"""PostgreSQL 16 & In-Memory Hash-Chained Ed25519 Governance WORM Notary (`Q-S1P-05` / `Q-S1P-16` / `Q-SS-32`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: PostgreSQL 16 Hash-Chained WORM Table + In-Process Ed25519 Signer]
- Is It a Sidecar?: NO (`0` network RPC sidecars; signs `RFC-8785` canonical JSON in-process using the
  Key-Vault-injected `NOTARY_ED25519_SEED_HEX` and serializes per-tenant chain links via
  `pg_advisory_xact_lock(88421004, hashtext(tenant_id::text))`).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from typing import Any, Mapping
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.ports.driven.demand_quote_case_repository_port import DemandWormReplayRepositoryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    FrozenSnapshotChainLink,
    GENESIS_CHAIN_SHA256,
    NotaryKeyLifecycleState,
    NotaryPublicKeyRecord,
    PostCommitRevokeNotice,
    WormChainVerificationReport,
    WormGovernanceLedgerRow,
    WormGovernancePinInput,
    build_signable_worm_envelope,
    canonicalize_jcs_bytes,
    compute_worm_row_chain_sha256,
    verify_worm_ledger_chain_and_signatures,
)

_WORM_CLAIM_CHECK_URI_RE = re.compile(
    r"\A(?:blob|claim)://[a-z0-9][a-z0-9_-]{1,62}/"
    r"(?:[0-9a-fA-F-]{36}/)?"
    r"(?:[A-Za-z0-9._-]+/)*"
    r"(?:[A-Za-z0-9_-]+-)?[0-9a-f]{64}(?:\.[a-z0-9]{1,8}){0,2}\Z",
    re.ASCII,
)

_ALLOWED_WORM_AUTH_MODES: frozenset[str] = frozenset(
    {
        "ENTRA_OIDC_V2",
        "LOCAL_DEV_RS256_MOCK",
        "EPHEMERAL_OIDC_RS256",
        "WORKLOAD_IDENTITY_CANARY",
    }
)

_NON_CLOUD_ONLY_WORM_AUTH_MODES: frozenset[str] = frozenset(
    {
        "LOCAL_DEV_RS256_MOCK",
        "EPHEMERAL_OIDC_RS256",
    }
)

_ALLOWED_READ_AUDIT_ACTIONS: frozenset[str] = frozenset(
    {
        "OFFER_EXPORT_DOWNLOADED",
        "REPLAY_AUDIT_VERIFIED",
        # Added by migration 072; the database rejects them until it has been applied.
        "PO_RECONCILIATION_RECORDED",
        "BUYER_EVIDENCE_PAGE_READ",
        "TURNAROUND_EXPORT_DOWNLOADED",
        "RFI_PACK_EXPORT_DOWNLOADED",
        "RECALL_RADAR_READ",
        "CONTROL_ROOM_OVERVIEW_READ",
        "UAT_RUNS_READ",
        "UAT_OVERLAY_READ",
        "CALIBRATION_MAP_READ",
        "DEV_RAW_PROMPT_READ",
    }
)

_CASE_OPTIONAL_READ_AUDIT_ACTIONS: frozenset[str] = frozenset(
    {
        "RECALL_RADAR_READ",
        "CONTROL_ROOM_OVERVIEW_READ",
        "UAT_RUNS_READ",
        "UAT_OVERLAY_READ",
        "CALIBRATION_MAP_READ",
        "DEV_RAW_PROMPT_READ",
    }
)

_HEX64_LOWER_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)


def _require_live_pool(pool: Any) -> Any:
    if pool is None:
        raise ValueError("PG_POOL_REQUIRED_FOR_SECURITY_ADAPTER")
    return pool


def _is_cloud_environment(app_env: str | None = None, *, env_map: Mapping[str, str] | None = None) -> bool:
    lookup = env_map if env_map is not None else os.environ
    return evaluate_is_cloud_environment(lookup, app_env_override=app_env)

WORM_CHAIN_ADVISORY_LOCK_NS: int = 88421004


class NotaryKeyCompromisedError(PermissionError):
    """Raised when attempting to sign with or validate a `COMPROMISED_REVOKED` notary key (`Q-SS-32`)."""


class DuplicateWormPrevChainForkError(ValueError):
    """Raised (`μ M6-FS2 #1`) when attempting a duplicate genesis (`0000...0000`) or fork on `(tenant_id, prev_chain_sha256)`."""


_EMAIL_PII_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
_PHONE_PII_KEYS: frozenset[str] = frozenset(
    {
        "phone",
        "mobile",
        "contact_phone",
        "buyer_phone",
        "personal_email",
        "buyer_email",
        "contact_email",
    }
)
WORM_LOCK_TIMEOUT_SQL: str = "SET LOCAL lock_timeout = '3000ms'"


def scrub_pii_from_worm_decision_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """`μ M6-FS2 #7`: Redacts emails & contact phone PII BEFORE `RFC-8785` JCS hashing into immutable 7-year WORM."""

    def _scrub_val(val: Any, key_hint: str = "") -> Any:
        if isinstance(val, str):
            if key_hint.lower() in _PHONE_PII_KEYS:
                return "[REDACTED_PII]"
            if "@" in val and _EMAIL_PII_RE.search(val):
                return _EMAIL_PII_RE.sub("[REDACTED_EMAIL]", val)
            return val
        if isinstance(val, Mapping):
            return {str(k): _scrub_val(v, str(k)) for k, v in val.items()}
        if isinstance(val, list):
            return [_scrub_val(x, key_hint) for x in val]
        if isinstance(val, tuple):
            return [_scrub_val(x, key_hint) for x in val]
        return val

    scrubbed = _scrub_val(dict(payload))
    return dict(scrubbed) if isinstance(scrubbed, Mapping) else {}


def ed25519_verify_raw_hex(public_key_hex: str, message_bytes: bytes, signature_hex: str) -> bool:
    """Pure cryptographic `Ed25519` verifier injected into `verify_worm_ledger_chain_and_signatures`."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex.strip()))
        sig = bytes.fromhex(signature_hex.strip())
        pub.verify(sig, message_bytes)
        return True
    except (ValueError, InvalidSignature):
        return False


def load_notary_ed25519_keypair_at_boot(
    seed_hex: str | None = None,
    *,
    app_env: str | None = None,
    env_map: dict[str, str] | None = None,
) -> tuple[Ed25519PrivateKey, str, str]:
    """Loads `(private_key, public_key_hex, key_id)`, failing closed if cloud seed is missing/invalid."""
    lookup = env_map if env_map is not None else os.environ
    raw_hex = (seed_hex if seed_hex is not None else lookup.get("NOTARY_ED25519_SEED_HEX", "")).strip()
    in_cloud = _is_cloud_environment(app_env, env_map=lookup)

    if raw_hex:
        try:
            seed_bytes = bytes.fromhex(raw_hex)
        except ValueError as exc:
            raise SystemExit("FATAL_NOTARY_BOOT_ERROR: NOTARY_ED25519_SEED_HEX is not valid hexadecimal.") from exc
        if len(seed_bytes) != 32:
            raise SystemExit(
                f"FATAL_NOTARY_BOOT_ERROR: NOTARY_ED25519_SEED_HEX must be 32 bytes (64 hex chars), got {len(seed_bytes)} bytes."
            )
    else:
        if in_cloud:
            raise SystemExit(
                "FATAL_SECURITY_FUSE: NOTARY_ED25519_SEED_HEX is missing in cloud runtime! "
                "Key Vault secret 'notary-ed25519-seed-hex' is mandatory in Stage 2+."
            )
        seed_bytes = os.urandom(32)

    priv = Ed25519PrivateKey.from_private_bytes(seed_bytes)
    pub_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    key_fingerprint = hashlib.sha256(bytes.fromhex(pub_hex)).hexdigest()[:12]
    key_id = f"notary-ed25519-{key_fingerprint}"
    return priv, pub_hex, key_id


class PostgresWormGovernanceNotaryAdapter(GovernanceWormNotaryPort):
    """PostgreSQL 16 hash-chained `supply_governance_worm_ledger` notary (`NOBYPASSRLS` + `pg_advisory_xact_lock`)."""

    def __init__(
        self,
        pool: Any,
        *,
        seed_hex: str | None = None,
        app_env: str | None = None,
        key_role_scope: str | None = None,
    ) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresWormGovernanceNotaryAdapter")
        self._last_wal_lsn: str | None = None
        self._app_env = app_env
        raw_scope = (key_role_scope or os.getenv("NOTARY_KEY_ROLE_SCOPE", "WORKBENCH_GOVERNANCE")).strip().upper()
        if raw_scope not in ("WORKBENCH_GOVERNANCE", "CANARY_HOLDOUT_VERIFIER"):
            raise ValueError(f"Invalid NOTARY_KEY_ROLE_SCOPE '{raw_scope}'.")
        self._key_role_scope = raw_scope
        self._db_role = (
            "quotation_canary_verifier"
            if self._key_role_scope == "CANARY_HOLDOUT_VERIFIER"
            else "quotation_app_runtime"
        )
        self._priv_key, self._pub_hex, self._key_id = load_notary_ed25519_keypair_at_boot(
            seed_hex,
            app_env=app_env,
        )

    @property
    def key_role_scope(self) -> str:
        return self._key_role_scope

    @property
    def active_key_id(self) -> str:
        return self._key_id

    @property
    def active_public_key_hex(self) -> str:
        return self._pub_hex

    def sign_jcs_payload_raw(self, payload_jcs_bytes: bytes) -> tuple[str, str, str]:
        """Signs canonical `RFC-8785` JCS bytes with the active `Ed25519` notary key.

        Returns `(notary_key_id, active_public_key_hex, ed25519_sig_hex)`.
        """
        sig_hex = self._priv_key.sign(payload_jcs_bytes).hex()
        return self._key_id, self._pub_hex, sig_hex

    async def append_signed_governance_pin_in_cur(
        self,
        cur: Any,
        pin_input: WormGovernancePinInput,
    ) -> WormGovernanceLedgerRow:
        """Appends a hash-chained `Ed25519` WORM governance pin inside a caller's existing `tenant_scoped_tx` cursor.

        Guarantees full ACID atomicity between domain mutations, transactional outbox inserts, and WORM ledger rows
        (`0` phantom WORM pins on rollback).
        """
        norm_auth_mode = str(pin_input.auth_mode or "").strip().upper()
        if norm_auth_mode not in _ALLOWED_WORM_AUTH_MODES:
            raise ValueError(
                f"PG16_060_CHECK_VIOLATION: invalid WORM auth_mode={pin_input.auth_mode!r}; "
                f"must be one of {sorted(_ALLOWED_WORM_AUTH_MODES)}."
            )
        if norm_auth_mode in _NON_CLOUD_ONLY_WORM_AUTH_MODES and _is_cloud_environment(self._app_env):
            raise PermissionError(
                f"CLOUD_FORBIDS_DEV_WORM_AUTH_MODE: auth_mode={norm_auth_mode!r} is forbidden in cloud runtime."
            )
        if pin_input.claim_check_uri is not None:
            if (
                len(pin_input.claim_check_uri) > 254
                or ".." in pin_input.claim_check_uri
                or _WORM_CLAIM_CHECK_URI_RE.fullmatch(pin_input.claim_check_uri) is None
            ):
                raise ValueError(
                    f"PG16_004_CHECK_VIOLATION: invalid WORM claim_check_uri={pin_input.claim_check_uri!r}."
                )
        scrubbed_payload = scrub_pii_from_worm_decision_payload(pin_input.decision_payload)
        payload_jcs_bytes = canonicalize_jcs_bytes(scrubbed_payload)
        payload_jcs_sha = hashlib.sha256(payload_jcs_bytes).hexdigest()
        roles_sorted = tuple(sorted(pin_input.roles_exercised))

        # 1. Enforce bounded 3000ms lock timeout (`μ M6-FS2 #3`) & serialize per-tenant hash-chain tail lookup
        await cur.execute(WORM_LOCK_TIMEOUT_SQL)
        await cur.execute(
            "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
            (WORM_CHAIN_ADVISORY_LOCK_NS, str(pin_input.tenant_id)),
        )

        # 2. Idempotently register active Ed25519 public key in `notary_public_keys` (with `056.sql` `key_role_scope` when present)
        await cur.execute(
            """
            SELECT EXISTS (
                SELECT 1
                  FROM information_schema.columns
                 WHERE table_schema = 'public'
                   AND table_name = 'notary_public_keys'
                   AND column_name = 'key_role_scope'
            )
            """
        )
        has_scope_col = bool((await cur.fetchone() or (False,))[0])
        if has_scope_col:
            await cur.execute(
                """
                INSERT INTO notary_public_keys (key_id, tenant_id, algorithm, public_key_hex, is_active, key_role_scope)
                VALUES (%s, %s, 'Ed25519', %s, TRUE, %s)
                ON CONFLICT (key_id) DO NOTHING
                """,
                (self._key_id, str(pin_input.tenant_id), self._pub_hex, self._key_role_scope),
            )
        else:
            await cur.execute(
                """
                INSERT INTO notary_public_keys (key_id, tenant_id, algorithm, public_key_hex, is_active)
                VALUES (%s, %s, 'Ed25519', %s, TRUE)
                ON CONFLICT (key_id) DO NOTHING
                """,
                (self._key_id, str(pin_input.tenant_id), self._pub_hex),
            )
        await cur.execute(
            """
            SELECT trim(public_key_hex), is_active, compromised_revoked_at_utc
            FROM notary_public_keys
            WHERE key_id = %s
            """,
            (self._key_id,),
        )
        key_row = await cur.fetchone()
        if key_row is None:
            raise PermissionError(
                f"Notary key_id '{self._key_id}' is missing or bound to a different tenant under RLS."
            )
        if key_row[2] is not None:
            raise NotaryKeyCompromisedError(
                f"NOTARY_KEY_COMPROMISED: key_id '{self._key_id}' was revoked at {key_row[2]}!"
            )

        # 3. Read current chain head for this tenant (or genesis `0000...0000`)
        await cur.execute(
            """
            SELECT trim(row_chain_sha256)
            FROM supply_governance_worm_ledger
            WHERE tenant_id = %s
            ORDER BY seq_id DESC
            LIMIT 1
            """,
            (str(pin_input.tenant_id),),
        )
        tail_row = await cur.fetchone()
        prev_sha = str(tail_row[0]).lower() if tail_row and tail_row[0] else GENESIS_CHAIN_SHA256

        signable_bytes = build_signable_worm_envelope(
            event_id=str(pin_input.event_id),
            tenant_id=str(pin_input.tenant_id),
            event_type=pin_input.event_type.value,
            file_sha256=pin_input.file_sha256.lower(),
            claim_check_uri=pin_input.claim_check_uri,
            artifact_id=str(pin_input.artifact_id) if pin_input.artifact_id else None,
            epoch_id=pin_input.epoch_id,
            entra_tid=str(pin_input.entra_tid),
            entra_oid=str(pin_input.entra_oid),
            roles_exercised=roles_sorted,
            token_uti=pin_input.token_uti,
            auth_mode=norm_auth_mode,
            reason_code=pin_input.reason_code,
            payload_jcs_sha256=payload_jcs_sha,
            prev_chain_sha256=prev_sha,
            notary_key_id=self._key_id,
        )
        sig_hex = self._priv_key.sign(signable_bytes).hex()
        row_sha = compute_worm_row_chain_sha256(
            prev_chain_sha256=prev_sha,
            signable_envelope_bytes=signable_bytes,
            notary_ed25519_sig_hex=sig_hex,
        )

        await cur.execute(
            """
            INSERT INTO supply_governance_worm_ledger (
                event_id, tenant_id, event_type,
                file_sha256, claim_check_uri, artifact_id, epoch_id,
                entra_tid, entra_oid, actor_display_snapshot, roles_exercised, token_uti, auth_mode,
                reason_code, decision_payload, payload_jcs_sha256,
                notary_key_id, notary_ed25519_sig_hex, prev_chain_sha256, row_chain_sha256
            )
            VALUES (
                %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s::jsonb, %s,
                %s, %s, %s, %s
            )
            RETURNING seq_id, recorded_at
            """,
            (
                str(pin_input.event_id),
                str(pin_input.tenant_id),
                pin_input.event_type.value,
                pin_input.file_sha256.lower(),
                pin_input.claim_check_uri,
                str(pin_input.artifact_id) if pin_input.artifact_id else None,
                pin_input.epoch_id,
                str(pin_input.entra_tid),
                str(pin_input.entra_oid),
                pin_input.actor_display_snapshot,
                list(roles_sorted),
                pin_input.token_uti,
                norm_auth_mode,
                pin_input.reason_code,
                payload_jcs_bytes.decode("utf-8"),
                payload_jcs_sha,
                self._key_id,
                sig_hex,
                prev_sha,
                row_sha,
            ),
        )
        inserted = await cur.fetchone()
        seq_id = int(inserted[0])
        rec_ts = inserted[1].isoformat() if hasattr(inserted[1], "isoformat") else str(inserted[1])

        return WormGovernanceLedgerRow(
            seq_id=seq_id,
            event_id=str(pin_input.event_id),
            tenant_id=str(pin_input.tenant_id),
            event_type=pin_input.event_type.value,
            file_sha256=pin_input.file_sha256.lower(),
            claim_check_uri=pin_input.claim_check_uri,
            artifact_id=str(pin_input.artifact_id) if pin_input.artifact_id else None,
            epoch_id=pin_input.epoch_id,
            entra_tid=str(pin_input.entra_tid),
            entra_oid=str(pin_input.entra_oid),
            actor_display_snapshot=pin_input.actor_display_snapshot,
            roles_exercised=roles_sorted,
            token_uti=pin_input.token_uti,
            auth_mode=norm_auth_mode,
            reason_code=pin_input.reason_code,
            decision_payload=dict(scrubbed_payload),
            payload_jcs_sha256=payload_jcs_sha,
            notary_key_id=self._key_id,
            notary_ed25519_sig_hex=sig_hex,
            prev_chain_sha256=prev_sha,
            row_chain_sha256=row_sha,
            recorded_at_utc=rec_ts,
            signature_verified=True,
        )

    async def append_signed_governance_pin(
        self,
        pin_input: WormGovernancePinInput,
    ) -> WormGovernanceLedgerRow:
        # `μ M6-FS2 #3`: Bounded 3-attempt exponential backoff on `lock_timeout` / `55P03` tail contention
        backoffs = (0.05, 0.15)
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                async with tenant_scoped_tx(self._pool, pin_input.tenant_id) as conn:
                    async with conn.cursor() as cur:
                        res_row = await self.append_signed_governance_pin_in_cur(cur, pin_input)
                        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                        lsn_row = await cur.fetchone()
                        self._last_wal_lsn = (
                            str(lsn_row[0]).strip().upper()
                            if lsn_row and lsn_row[0] is not None and str(lsn_row[0]).strip()
                            else None
                        )
                        return res_row
            except Exception as exc:
                sqlstate = str(getattr(exc, "sqlstate", "") or "")
                msg_low = str(exc).lower()
                is_lock_timeout = sqlstate == "55P03" or "lock timeout" in msg_low or "locknotavailable" in msg_low
                if is_lock_timeout and attempt < len(backoffs):
                    last_exc = exc
                    await asyncio.sleep(backoffs[attempt])
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _parse_worm_row(r: tuple[Any, ...], *, sig_verified: bool = True) -> WormGovernanceLedgerRow:
        raw_payload = r[15]
        payload_dict = json.loads(raw_payload) if isinstance(raw_payload, str) else dict(raw_payload or {})
        return WormGovernanceLedgerRow(
            seq_id=int(r[0]),
            event_id=str(r[1]),
            tenant_id=str(r[2]),
            event_type=str(r[3]),
            file_sha256=str(r[4]).lower(),
            claim_check_uri=str(r[5]) if r[5] is not None else None,
            artifact_id=str(r[6]) if r[6] is not None else None,
            epoch_id=str(r[7]) if r[7] is not None else None,
            entra_tid=str(r[8]),
            entra_oid=str(r[9]),
            actor_display_snapshot=str(r[10]),
            roles_exercised=tuple(str(x) for x in (r[11] or [])),
            token_uti=str(r[12]),
            auth_mode=str(r[13]),
            reason_code=str(r[14]),
            decision_payload=payload_dict,
            payload_jcs_sha256=str(r[16]).lower(),
            notary_key_id=str(r[17]),
            notary_ed25519_sig_hex=str(r[18]).lower(),
            prev_chain_sha256=str(r[19]).lower(),
            row_chain_sha256=str(r[20]).lower(),
            recorded_at_utc=r[21].isoformat() if hasattr(r[21], "isoformat") else str(r[21]),
            signature_verified=sig_verified,
        )

    async def list_and_verify_recent_pins(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        search_query: str | None = None,
    ) -> tuple[tuple[WormGovernanceLedgerRow, ...], WormChainVerificationReport]:
        tid_s = str(tenant_id)
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        norm_et = (event_type or "").strip().upper() or None
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None

        _WORM_COLS = """
            seq_id, event_id, tenant_id, event_type,
            trim(file_sha256), claim_check_uri, artifact_id, epoch_id,
            entra_tid, entra_oid, actor_display_snapshot, roles_exercised, token_uti, auth_mode,
            reason_code, decision_payload, trim(payload_jcs_sha256),
            notary_key_id, trim(notary_ed25519_sig_hex),
            trim(prev_chain_sha256), trim(row_chain_sha256), recorded_at
        """

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.supply_governance_worm_ledger') IS NOT NULL")
                exists_row = await cur.fetchone()
                if not exists_row or not exists_row[0]:
                    empty_rep = WormChainVerificationReport(
                        chain_valid=True,
                        checked_row_count=0,
                        head_chain_sha256=GENESIS_CHAIN_SHA256,
                        total_count=0,
                        filtered_count=0,
                    )
                    return (), empty_rep

                await cur.execute(
                    """
                    SELECT key_id, tenant_id, trim(public_key_hex), is_active,
                           activated_at_utc, retired_at_utc, compromised_revoked_at_utc
                    FROM notary_public_keys
                    WHERE tenant_id = %s
                    """,
                    (tid_s,),
                )
                key_rows = await cur.fetchall()
                keys_by_id: dict[str, NotaryPublicKeyRecord] = {
                    str(kr[0]): NotaryPublicKeyRecord(
                        key_id=str(kr[0]),
                        tenant_id=str(kr[1]),
                        public_key_hex=str(kr[2]),
                        is_active=bool(kr[3]),
                        activated_at_utc=kr[4].isoformat() if hasattr(kr[4], "isoformat") else str(kr[4]),
                        retired_at_utc=kr[5].isoformat() if (kr[5] and hasattr(kr[5], "isoformat")) else (str(kr[5]) if kr[5] else None),
                        compromised_revoked_at_utc=kr[6].isoformat() if (kr[6] and hasattr(kr[6], "isoformat")) else (str(kr[6]) if kr[6] else None),
                    )
                    for kr in key_rows
                }

                # 1. Total + filtered counts (`< 2 ms` via idx_supply_governance_worm_tenant_seq)
                await cur.execute(
                    """
                    SELECT COUNT(*),
                           COUNT(*) FILTER (
                               WHERE (%s::text IS NULL OR event_type = %s)
                                 AND (
                                     %s::text IS NULL
                                     OR reason_code ILIKE %s
                                     OR actor_display_snapshot ILIKE %s
                                     OR file_sha256 ILIKE %s
                                     OR event_id::text ILIKE %s
                                     OR event_type ILIKE %s
                                 )
                           )
                      FROM supply_governance_worm_ledger
                     WHERE tenant_id = %s
                    """,
                    (norm_et, norm_et, like_pat, like_pat, like_pat, like_pat, like_pat, like_pat, tid_s),
                )
                cnt_row = await cur.fetchone()
                total_count = int(cnt_row[0]) if cnt_row else 0
                filtered_count = int(cnt_row[1]) if cnt_row else 0

                # 2. Filtered & paginated page slice (`< 2 ms`)
                await cur.execute(
                    f"""
                    SELECT {_WORM_COLS}
                      FROM supply_governance_worm_ledger
                     WHERE tenant_id = %s
                       AND (%s::text IS NULL OR event_type = %s)
                       AND (
                           %s::text IS NULL
                           OR reason_code ILIKE %s
                           OR actor_display_snapshot ILIKE %s
                           OR file_sha256 ILIKE %s
                           OR event_id::text ILIKE %s
                           OR event_type ILIKE %s
                       )
                     ORDER BY seq_id DESC
                     LIMIT %s OFFSET %s
                    """,
                    (
                        tid_s,
                        norm_et,
                        norm_et,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        clamped_limit,
                        clamped_offset,
                    ),
                )
                page_raw_rows = await cur.fetchall()

                # 3. Direct Full-Chain Cryptographic Verification (`0` pod-RAM chain cache)
                await cur.execute(
                    f"""
                    SELECT {_WORM_COLS}
                      FROM supply_governance_worm_ledger
                     WHERE tenant_id = %s
                     ORDER BY seq_id ASC
                    """,
                    (tid_s,),
                )
                full_raw = await cur.fetchall()
                full_asc = tuple(self._parse_worm_row(r) for r in full_raw)
                f_rep = verify_worm_ledger_chain_and_signatures(
                    full_asc,
                    keys_by_id,
                    ed25519_verify_raw_hex,
                    expected_start_prev_sha256=GENESIS_CHAIN_SHA256,
                )
                report = WormChainVerificationReport(
                    chain_valid=f_rep.chain_valid,
                    checked_row_count=f_rep.checked_row_count,
                    head_chain_sha256=f_rep.head_chain_sha256,
                    failure_reason=f_rep.failure_reason,
                    total_count=total_count,
                    filtered_count=filtered_count,
                )

        verified_desc = tuple(
            self._parse_worm_row(r, sig_verified=report.chain_valid) for r in page_raw_rows
        )
        return verified_desc, report

    async def list_and_verify_pack_binding_pins_async(
        self,
        tenant_id: UUID,
    ) -> tuple[tuple[WormGovernanceLedgerRow, ...], WormChainVerificationReport]:
        """Predicate-pushdown WORM query for `Stratum-beta` pack bindings (`FR-06 CLAIM-FR06-01`, `0` `limit=100` eviction).

        Uses `idx_sgwl_tenant_reason_seq` (`071.sql`) and verifies RFC-8785 JCS SHA-256, `Ed25519` signature,
        and `row_chain_sha256` per returned row in `O(k_bindings)` independent of total WORM ledger depth.
        """
        tid_s = str(tenant_id)
        _WORM_COLS = """
            seq_id, event_id, tenant_id, event_type,
            trim(file_sha256), claim_check_uri, artifact_id, epoch_id,
            entra_tid, entra_oid, actor_display_snapshot, roles_exercised, token_uti, auth_mode,
            reason_code, decision_payload, trim(payload_jcs_sha256),
            notary_key_id, trim(notary_ed25519_sig_hex),
            trim(prev_chain_sha256), trim(row_chain_sha256), recorded_at
        """

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.supply_governance_worm_ledger') IS NOT NULL")
                exists_row = await cur.fetchone()
                if not exists_row or not exists_row[0]:
                    empty_rep = WormChainVerificationReport(
                        chain_valid=True,
                        checked_row_count=0,
                        head_chain_sha256=GENESIS_CHAIN_SHA256,
                        total_count=0,
                        filtered_count=0,
                    )
                    return (), empty_rep

                await cur.execute(
                    """
                    SELECT key_id, tenant_id, trim(public_key_hex), is_active,
                           activated_at_utc, retired_at_utc, compromised_revoked_at_utc
                    FROM notary_public_keys
                    WHERE tenant_id = %s
                    """,
                    (tid_s,),
                )
                key_rows = await cur.fetchall()
                keys_by_id: dict[str, NotaryPublicKeyRecord] = {
                    str(kr[0]): NotaryPublicKeyRecord(
                        key_id=str(kr[0]),
                        tenant_id=str(kr[1]),
                        public_key_hex=str(kr[2]),
                        is_active=bool(kr[3]),
                        activated_at_utc=kr[4].isoformat() if hasattr(kr[4], "isoformat") else str(kr[4]),
                        retired_at_utc=(
                            kr[5].isoformat()
                            if (kr[5] and hasattr(kr[5], "isoformat"))
                            else (str(kr[5]) if kr[5] else None)
                        ),
                        compromised_revoked_at_utc=(
                            kr[6].isoformat()
                            if (kr[6] and hasattr(kr[6], "isoformat"))
                            else (str(kr[6]) if kr[6] else None)
                        ),
                    )
                    for kr in key_rows
                }

                await cur.execute(
                    f"""
                    SELECT {_WORM_COLS}
                      FROM supply_governance_worm_ledger
                     WHERE tenant_id = %s
                       AND (
                           reason_code IN (
                               'STRATUM_BETA_PACK_RATIFIED',
                               'STRATUM_BETA_SAFETY_PACK_RATIFIED',
                               'BIND_VERTICAL_PACK_DUAL_KEY'
                           )
                           OR decision_payload->>'action' = 'BIND_VERTICAL_PACK_DUAL_KEY'
                       )
                     ORDER BY seq_id DESC
                    """,
                    (tid_s,),
                )
                raw_rows = await cur.fetchall()

        verified_rows: list[WormGovernanceLedgerRow] = []
        all_valid = True
        first_failure: str | None = None

        for raw_r in raw_rows:
            parsed = self._parse_worm_row(raw_r, sig_verified=False)
            row_ok = True
            fail_msg: str | None = None

            key_rec = keys_by_id.get(parsed.notary_key_id)
            if key_rec is None:
                row_ok = False
                fail_msg = f"UNKNOWN_NOTARY_KEY:{parsed.notary_key_id}"
            elif key_rec.compromised_revoked_at_utc is not None:
                row_ok = False
                fail_msg = f"COMPROMISED_NOTARY_KEY:{parsed.notary_key_id}"
            else:
                computed_jcs_sha = hashlib.sha256(
                    canonicalize_jcs_bytes(parsed.decision_payload)
                ).hexdigest()
                if computed_jcs_sha != parsed.payload_jcs_sha256:
                    row_ok = False
                    fail_msg = f"PAYLOAD_JCS_SHA256_MISMATCH:seq={parsed.seq_id}"
                else:
                    signable = build_signable_worm_envelope(
                        event_id=parsed.event_id,
                        tenant_id=parsed.tenant_id,
                        event_type=parsed.event_type,
                        file_sha256=parsed.file_sha256,
                        claim_check_uri=parsed.claim_check_uri,
                        artifact_id=parsed.artifact_id,
                        epoch_id=parsed.epoch_id,
                        entra_tid=parsed.entra_tid,
                        entra_oid=parsed.entra_oid,
                        roles_exercised=tuple(sorted(parsed.roles_exercised)),
                        token_uti=parsed.token_uti,
                        auth_mode=parsed.auth_mode,
                        reason_code=parsed.reason_code,
                        payload_jcs_sha256=parsed.payload_jcs_sha256,
                        prev_chain_sha256=parsed.prev_chain_sha256,
                        notary_key_id=parsed.notary_key_id,
                    )
                    if not ed25519_verify_raw_hex(
                        key_rec.public_key_hex,
                        signable,
                        parsed.notary_ed25519_sig_hex,
                    ):
                        row_ok = False
                        fail_msg = f"ED25519_SIGNATURE_INVALID:seq={parsed.seq_id}"
                    else:
                        expected_chain_sha = compute_worm_row_chain_sha256(
                            prev_chain_sha256=parsed.prev_chain_sha256,
                            signable_envelope_bytes=signable,
                            notary_ed25519_sig_hex=parsed.notary_ed25519_sig_hex,
                        )
                        if expected_chain_sha != parsed.row_chain_sha256:
                            row_ok = False
                            fail_msg = f"ROW_CHAIN_SHA256_MISMATCH:seq={parsed.seq_id}"

            if not row_ok:
                all_valid = False
                if first_failure is None:
                    first_failure = fail_msg
            else:
                verified_rows.append(self._parse_worm_row(raw_r, sig_verified=True))

        head_sha = verified_rows[0].row_chain_sha256 if verified_rows else GENESIS_CHAIN_SHA256
        report = WormChainVerificationReport(
            chain_valid=all_valid,
            checked_row_count=len(raw_rows),
            head_chain_sha256=head_sha,
            failure_reason=first_failure,
            total_count=len(raw_rows),
            filtered_count=len(verified_rows),
        )
        return tuple(verified_rows), report


class PostgresDemandWormReplayRepository(DemandWormReplayRepositoryPort):
    """Read-only PostgreSQL 16 repository hydrating `040` frozen 10-Tuple snapshots & Notary keys (`tenant_scoped_read_tx`)."""

    def __init__(self, pg_pool: Any) -> None:
        self._pool = _require_live_pool(pg_pool)

    async def load_frozen_snapshot_for_replay_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[
        CryptographicReproducibilityVector,
        str,
        NotaryPublicKeyRecord,
        tuple[PostCommitRevokeNotice, ...],
        FrozenSnapshotChainLink | None,
    ] | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_WORM_REPLAY")
        tid = tenant_id.value if isinstance(tenant_id, TenantId) else tenant_id
        clean_rev = str(revision_label or "").strip()
        if not clean_rev:
            raise ValueError("REVISION_LABEL_REQUIRED_FOR_WORM_REPLAY")

        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(s.kernel_git_sha),
                           trim(s.cartridge_merkle_root),
                           trim(s.demand_evidence_merkle_root),
                           trim(s.lifted_symbolic_envelope_merkle_root),
                           trim(s.calibration_map_sha256),
                           s.v_live_sealed,
                           trim(s.compliance_and_scope_envelope_sha256),
                           trim(s.authority_grant_chain_sha256),
                           trim(s.prev_worm_chain_sha256),
                           s.kleppmann_fencing_token,
                           trim(s.notary_ed25519_sig_hex),
                           s.notary_key_id,
                           s.notary_key_role_scope,
                           trim(k.public_key_hex),
                           k.is_active,
                           k.activated_at_utc,
                           k.retired_at_utc,
                           k.compromised_revoked_at_utc,
                           k.key_role_scope,
                           trim(s.worm_chain_sha256),
                           trim(s.snapshot_sha256)
                      FROM demand_frozen_quote_snapshots s
                      JOIN notary_public_keys k
                        ON k.key_id = s.notary_key_id
                       AND k.tenant_id = s.tenant_id
                     WHERE s.tenant_id = %s
                       AND s.quote_case_uuid = %s
                       AND s.revision_label = %s
                     LIMIT 1
                    """,
                    (tid, quote_case_uuid, clean_rev),
                )
                row = await cur.fetchone()
                if row is None:
                    return None

                key_scope = str(row[18] or row[12] or "").strip().upper()
                key_rec = NotaryPublicKeyRecord(
                    key_id=str(row[11]),
                    tenant_id=str(tid),
                    public_key_hex=str(row[13]).lower(),
                    is_active=bool(row[14]),
                    activated_at_utc=row[15].isoformat() if hasattr(row[15], "isoformat") else str(row[15]),
                    retired_at_utc=(
                        row[16].isoformat()
                        if (row[16] is not None and hasattr(row[16], "isoformat"))
                        else (str(row[16]) if row[16] is not None else None)
                    ),
                    compromised_revoked_at_utc=(
                        row[17].isoformat()
                        if (row[17] is not None and hasattr(row[17], "isoformat"))
                        else (str(row[17]) if row[17] is not None else None)
                    ),
                    key_role_scope=key_scope,
                )
                if key_rec.key_role_scope != "WORKBENCH_GOVERNANCE":
                    raise PermissionError("CHIRAL_KEY_ROLE_SCOPE_MISMATCH_IN_REPLAY")
                if key_rec.lifecycle_state == NotaryKeyLifecycleState.COMPROMISED_REVOKED:
                    raise PermissionError("COMPROMISED_NOTARY_KEY_REJECTED_IN_REPLAY")

                raw_v_live = tuple(int(slot) for slot in (row[5] or ()))
                if len(raw_v_live) != 7:
                    raise ValueError(f"INVALID_V_LIVE_SEALED_LENGTH:{len(raw_v_live)}")
                v_live_tuple = (
                    raw_v_live[0],
                    raw_v_live[1],
                    raw_v_live[2],
                    raw_v_live[3],
                    raw_v_live[4],
                    raw_v_live[5],
                    raw_v_live[6],
                )
                cartridge_root = str(row[1]).lower()
                vector = CryptographicReproducibilityVector(
                    kernel_git_sha=str(row[0]).lower(),
                    cartridge_merkle_root=cartridge_root,
                    demand_evidence_merkle_root=str(row[2]).lower(),
                    lifted_symbolic_envelope_merkle_root=str(row[3]).lower(),
                    calibration_map_sha256=str(row[4]).lower(),
                    v_live_sealed=v_live_tuple,
                    compliance_and_scope_envelope_sha256=str(row[6]).lower(),
                    authority_grant_chain_sha256=str(row[7]).lower(),
                    prev_worm_chain_sha256=str(row[8]).lower(),
                    kleppmann_fencing_token=int(row[9]),
                )
                sig_hex = str(row[10]).lower()

                # The predecessor must be the genesis value or a real ledger row of this case.
                predecessor_found = vector.prev_worm_chain_sha256 == GENESIS_CHAIN_SHA256
                if not predecessor_found:
                    await cur.execute(
                        """
                        SELECT 1
                          FROM demand_quote_worm_ledger
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND lower(trim(row_chain_sha256)) = %s
                         LIMIT 1
                        """,
                        (tid, quote_case_uuid, vector.prev_worm_chain_sha256),
                    )
                    predecessor_found = (await cur.fetchone()) is not None
                chain_link = FrozenSnapshotChainLink(
                    row_chain_sha256=str(row[19] or "").lower(),
                    snapshot_sha256=str(row[20] or "").lower(),
                    predecessor_found=predecessor_found,
                )

                await cur.execute(
                    """
                    SELECT trim(row_chain_sha256), created_at_utc, ledger_seq
                      FROM demand_quote_worm_ledger
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND entry_kind = 'POST_COMMIT_REVOKE_NOTICE'
                     ORDER BY ledger_seq ASC
                    """,
                    (tid, quote_case_uuid, clean_rev),
                )
                revoke_rows = await cur.fetchall()

        notices = tuple(
            PostCommitRevokeNotice(
                revoked_epoch_sha256=cartridge_root,
                revoked_at_utc=(
                    rr[1].isoformat() if hasattr(rr[1], "isoformat") else str(rr[1])
                ),
                affected_spec_group_ids=(),
                advisory_summary=(
                    f"Post-commit safety revoke notice at ledger_seq={int(rr[2])} "
                    f"(row_chain={str(rr[0]).lower()[:16]})"
                ),
            )
            for rr in revoke_rows
        )
        return (vector, sig_hex, key_rec, notices, chain_link)


class PostgresReadAuditEventAdapter(ReadAuditEventPort):
    """Independent append-only WORM read-audit writer for `039`/`060` `demand_read_audit_events`."""

    def __init__(self, pg_pool: Any) -> None:
        self._pool = _require_live_pool(pg_pool)

    async def append_read_audit_event_async(
        self,
        *,
        event: ReadAuditEventRecord,
    ) -> None:
        if event.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_READ_AUDIT")
        action = str(event.action_code or "").strip().upper()
        if action not in _ALLOWED_READ_AUDIT_ACTIONS:
            raise ValueError(f"INVALID_READ_AUDIT_ACTION:{event.action_code}")
        rev_label = (
            str(event.revision_label).strip()
            if event.revision_label is not None and str(event.revision_label).strip()
            else None
        )
        if action not in _CASE_OPTIONAL_READ_AUDIT_ACTIONS and (
            event.quote_case_uuid is None or rev_label is None
        ):
            raise ValueError("CASE_SCOPED_READ_AUDIT_REQUIRES_CASE_AND_REVISION")
        digest = str(event.resource_digest_sha256 or "").strip().lower()
        if _HEX64_LOWER_RE.fullmatch(digest) is None:
            raise ValueError("INVALID_READ_AUDIT_RESOURCE_DIGEST_SHA256")
        tid = event.tenant_id.value if isinstance(event.tenant_id, TenantId) else event.tenant_id

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO demand_read_audit_events (
                        event_id,
                        tenant_id,
                        actor_oid,
                        action_code,
                        quote_case_uuid,
                        revision_label,
                        resource_digest_sha256
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        event.event_id,
                        tid,
                        event.actor_oid,
                        action,
                        event.quote_case_uuid,
                        rev_label,
                        digest,
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                _ = await cur.fetchone()
