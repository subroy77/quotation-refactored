"""Single-Mode PostgreSQL 16 + Off-Tx Blob Sanitized State Handle Adapter (`035`, `C-11`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 4: Off-Heap Claim-Check Vault x Col 1: PG16 + Blob Adapter]
- Is It a Sidecar?: NO (persists C-11-sanitized cognitive projections to `demand-rfq-sanitized`
  before PG commits and expands `<= 400`-token excerpts strictly AFTER closing `tenant_scoped_read_tx`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
import re
from typing import Any
from uuid import UUID

import zstandard as zstd

from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    SanitizedStateHandlePort,
)
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    DEMAND_SANITIZED_CONTAINER,
    EXPAND_STATE_HANDLE_MAX_TOKENS,
    FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS,
    MAX_SAFE_BLOB_KEY_CHARS,
    ReversibleStateHandle,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.systems.skill_playbook_engine import estimate_deterministic_subword_tokens

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_SANITIZED_PROJ_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/sanitized_projections/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[0-9a-f]{64}\.json\.zst)\Z",
    re.ASCII,
)
_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
_MAX_DECOMPRESSED_PROJECTION_BYTES: int = 8 * 1024 * 1024
_ZSTD_DECOMPRESSOR = zstd.ZstdDecompressor()


def _require_tenant_uuid(tenant_id: TenantId | UUID | None) -> UUID:
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_STATE_HANDLE")
    if isinstance(tenant_id, TenantId):
        return tenant_id.value
    if isinstance(tenant_id, UUID):
        return tenant_id
    return UUID(str(tenant_id).strip())


def _decode_projection_text(raw_bytes: bytes) -> str:
    if raw_bytes.startswith(_ZSTD_MAGIC):
        with _ZSTD_DECOMPRESSOR.stream_reader(raw_bytes) as reader:
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = reader.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_DECOMPRESSED_PROJECTION_BYTES:
                    raise ValueError("SANITIZED_PROJECTION_DECOMPRESSION_LIMIT_EXCEEDED")
                chunks.append(chunk)
            plain_bytes = b"".join(chunks)
    else:
        plain_bytes = raw_bytes
    return plain_bytes.decode("utf-8", errors="replace")


def _assert_zero_c11_keys_recursive(obj: Any) -> None:
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            key_str = str(key)
            if key_str in FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS:
                raise ValueError(f"C11_FORBIDDEN_KEY_IN_PROJECTION:{key_str}")
            _assert_zero_c11_keys_recursive(value)
    elif isinstance(obj, Sequence) and not isinstance(obj, (str, bytes, bytearray)):
        for item in obj:
            _assert_zero_c11_keys_recursive(item)


def _assert_zero_c11_keys(text: str) -> Any | None:
    parsed: Any | None = None
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if parsed is not None:
        _assert_zero_c11_keys_recursive(parsed)
    for forbidden in sorted(FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS):
        if f'"{forbidden}"' in text:
            raise ValueError(f"C11_FORBIDDEN_KEY_IN_PROJECTION:{forbidden}")
    return parsed


def _apply_subgroup_filter(parsed: Any | None, raw_text: str, subgroup_filter: tuple[str, ...]) -> str:
    clean_filters = tuple(f.strip() for f in subgroup_filter if isinstance(f, str) and f.strip())
    if not clean_filters:
        return raw_text

    filter_set = set(clean_filters)
    if isinstance(parsed, Mapping):
        for collection_key in ("subgroups", "spec_groups", "clusters", "items"):
            block = parsed.get(collection_key)
            if isinstance(block, Mapping):
                matched = {k: v for k, v in block.items() if str(k) in filter_set}
                return json.dumps({collection_key: matched}, sort_keys=True, separators=(",", ":"))
            if isinstance(block, list):
                matched_items = [
                    item
                    for item in block
                    if isinstance(item, Mapping)
                    and (
                        str(item.get("spec_group_id", "")) in filter_set
                        or str(item.get("cluster_id", "")) in filter_set
                        or str(item.get("sub_cluster_id", "")) in filter_set
                        or str(item.get("id", "")) in filter_set
                    )
                ]
                return json.dumps({collection_key: matched_items}, sort_keys=True, separators=(",", ":"))
        matched_top = {k: v for k, v in parsed.items() if str(k) in filter_set}
        if matched_top:
            return json.dumps(matched_top, sort_keys=True, separators=(",", ":"))
    elif isinstance(parsed, list):
        matched_list = [
            item
            for item in parsed
            if isinstance(item, Mapping)
            and (
                str(item.get("spec_group_id", "")) in filter_set
                or str(item.get("cluster_id", "")) in filter_set
                or str(item.get("sub_cluster_id", "")) in filter_set
            )
        ]
        return json.dumps(matched_list, sort_keys=True, separators=(",", ":"))

    matched_lines = [line for line in raw_text.splitlines() if any(tok in line for tok in clean_filters)]
    return "\n".join(matched_lines) if matched_lines else raw_text


def _truncate_to_token_ceiling(text: str, max_tokens: int = EXPAND_STATE_HANDLE_MAX_TOKENS) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""
    if estimate_deterministic_subword_tokens(cleaned) <= max_tokens:
        return cleaned

    tokens = re.findall(r"\S+", cleaned)
    lo = 0
    hi = len(tokens)
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = " ".join(tokens[:mid])
        if estimate_deterministic_subword_tokens(candidate) <= max_tokens:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    if best:
        return best

    # Single giant whitespace-free JSON string fallback: binary search on characters.
    c_lo = 0
    c_hi = len(cleaned)
    c_best = ""
    while c_lo <= c_hi:
        c_mid = (c_lo + c_hi) // 2
        cand = cleaned[:c_mid]
        if estimate_deterministic_subword_tokens(cand) <= max_tokens:
            c_best = cand
            c_lo = c_mid + 1
        else:
            c_hi = c_mid - 1
    return c_best


class PostgresSanitizedStateHandleAdapter(SanitizedStateHandlePort):
    """Single-mode PG16 + Blob adapter enforcing `C-11` key ban, `INV-4.3` off-tx I/O & `<= 400`-tok cap."""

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

    async def persist_sanitized_projection_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        turn_seq: int,
        sanitized_json_zst_bytes: bytes,
        proj_sha256: str,
    ) -> ReversibleStateHandle:
        tid = _require_tenant_uuid(tenant_id)
        if isinstance(turn_seq, bool) or not isinstance(turn_seq, int) or turn_seq < 0:
            raise ValueError("turn_seq must be strict non-negative int")
        clean_sha = proj_sha256.strip().lower()
        if not _HEX_64_RE.fullmatch(clean_sha):
            raise ValueError("proj_sha256 must be 64 lower-hex")
        if hashlib.sha256(sanitized_json_zst_bytes).hexdigest() != clean_sha:
            raise ValueError("SANITIZED_PROJECTION_SHA256_MISMATCH")

        plain_text = _decode_projection_text(sanitized_json_zst_bytes)
        _assert_zero_c11_keys(plain_text)

        blob_key = f"{str(tid).lower()}/sanitized_projections/{str(quote_case_uuid).lower()}/{clean_sha}.json.zst"
        if len(blob_key) > MAX_SAFE_BLOB_KEY_CHARS or ".." in blob_key:
            raise ValueError("SANITIZED_PROJECTION_BLOB_KEY_INVALID")

        # Upload strictly pre-tx (zero open PG16 transaction during Blob I/O per `INV-4.3`).
        if isinstance(self._blob_vault, CatalogBlobVaultPort):
            await self._blob_vault.put_claim_check_blob(
                container_name=DEMAND_SANITIZED_CONTAINER,
                content_bytes=sanitized_json_zst_bytes,
                content_type="application/zstd",
                blob_name_override=blob_key,
                tenant_id=tid,
            )
        else:
            self._blob_vault.store_claim_check_artifact(blob_key, sanitized_json_zst_bytes)

        handle_id = f"sh_{clean_sha[:20]}"
        return ReversibleStateHandle(
            handle_id=handle_id,
            turn_seq=turn_seq,
            sanitized_projection_sha256=clean_sha,
            compact_wire_bytes_len=len(handle_id.encode("utf-8")),
        )

    async def expand_state_handle_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        handle: ReversibleStateHandle,
        subgroup_filter: tuple[str, ...],
    ) -> str:
        tid = _require_tenant_uuid(tenant_id)
        expected_sha = handle.sanitized_projection_sha256.strip().lower()

        blob_uri: str | None = None
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT sanitized_projection_blob_uri, trim(sanitized_projection_sha256)
                      FROM public.demand_quote_turn_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND turn_seq = %s
                       AND sanitized_projection_sha256 = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tid), str(quote_case_uuid), int(handle.turn_seq), expected_sha),
                )
                row = await cur.fetchone()
                if row is not None and row[0] is not None:
                    blob_uri = str(row[0]).strip()

        if blob_uri is None:
            raise KeyError("SANITIZED_STATE_HANDLE_NOT_FOUND")
        if ".." in blob_uri:
            raise ValueError("SANITIZED_STATE_HANDLE_URI_INVALID")
        match = _SANITIZED_PROJ_URI_RE.fullmatch(blob_uri)
        if not match:
            raise ValueError("SANITIZED_STATE_HANDLE_URI_INVALID")
        blob_name = match.group(1)
        if blob_name.split("/", 1)[0] != str(tid).lower():
            raise PermissionError("CROSS_TENANT_STATE_HANDLE_FORBIDDEN")

        # Read tx is CLOSED before downloading Blob bytes (`INV-4.3`).
        if isinstance(self._blob_vault, CatalogBlobVaultPort):
            raw_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=DEMAND_SANITIZED_CONTAINER,
                blob_name=blob_name,
                tenant_id=tid,
            )
        else:
            raw_bytes = self._blob_vault.resolve_claim_check_bytes(blob_uri)

        if hashlib.sha256(raw_bytes).hexdigest() != expected_sha:
            raise ValueError("SANITIZED_PROJECTION_SHA256_MISMATCH")

        plain_text = _decode_projection_text(raw_bytes)
        parsed_obj = _assert_zero_c11_keys(plain_text)
        filtered = _apply_subgroup_filter(parsed_obj, plain_text, subgroup_filter)
        excerpt = _truncate_to_token_ceiling(filtered, EXPAND_STATE_HANDLE_MAX_TOKENS)
        if estimate_deterministic_subword_tokens(excerpt) > EXPAND_STATE_HANDLE_MAX_TOKENS:
            raise ValueError("EXPAND_STATE_HANDLE_EXCEEDED_400_TOKEN_BUDGET")
        return excerpt


__all__ = ["PostgresSanitizedStateHandleAdapter"]
