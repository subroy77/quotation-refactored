"""Off-Heap Claim-Check Artifact Vault Tombstone & Delegator (`LM-03` / `INV-D07-09`).

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 5: Fail-Closed Delegator to Azure Blob Storage (`CatalogBlobVaultPort`)]
- Is It a Sidecar?: NO (`0` local disk reads/writes, `0` in-memory byte dicts, `0` corpus paths).
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
from typing import Any
from uuid import UUID

from src.core.ports.driven.quotation_driven_ports import ArtifactBlobVaultPort

MAX_CLAIM_CHECK_URI_BYTES: int = 160
_RETIRED_VAULT_ERROR = (
    "LOCAL_CLAIM_CHECK_VAULT_RETIRED: use AzureBlobVaultAdapter (CatalogBlobVaultPort)"
)


def sanitize_artifact_filename(raw_filename: str, max_len: int = 180) -> str:
    """Sanitizes untrusted filename via os.path.basename and blocks '../' path traversal."""
    if not raw_filename:
        return "unnamed_artifact.bin"
    normalized = raw_filename.replace("\\", "/")
    base = os.path.basename(normalized).strip()
    base = base.replace("..", "_")
    base = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]+", "_", base)
    base = re.sub(r"\s+", "_", base).strip("._ ")
    if not base:
        base = "unnamed_artifact.bin"
    if len(base) > max_len:
        stem, ext = os.path.splitext(base)
        ext = ext[:16]
        base = f"{stem[: max_len - len(ext)]}{ext}"
    return base


def _run_coro_outside_event_loop(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    coro.close()
    raise RuntimeError(
        "SYNC_CLAIM_CHECK_VAULT_IN_EVENT_LOOP: await CatalogBlobVaultPort directly inside async routines"
    )


class ClaimCheckArtifactVaultAdapter(ArtifactBlobVaultPort):
    """Zero-disk, zero-RAM fail-closed tombstone/delegator retiring local claim-check storage (`LM-03`)."""

    def __init__(
        self,
        *,
        blob_vault: Any | None = None,
        container_name: str = "demand-rfq-sanitized",
        tenant_id: UUID | None = None,
    ) -> None:
        self._blob_vault = blob_vault
        self._container_name = container_name
        self._tenant_id = tenant_id

    def store_claim_check_artifact(self, filename: str, content_bytes: bytes) -> tuple[str, str]:
        """Delegates to an injected `CatalogBlobVaultPort` or fails closed when unconfigured.

        Returns `(claim_check_uri, sha256_hex)` on every path.
        """
        if self._blob_vault is None:
            raise RuntimeError(_RETIRED_VAULT_ERROR)
        if not isinstance(content_bytes, (bytes, bytearray, memoryview)):
            raise TypeError("content_bytes must be a bytes-like object.")
        raw_bytes = bytes(content_bytes)
        if hasattr(self._blob_vault, "store_claim_check_artifact"):
            return self._blob_vault.store_claim_check_artifact(filename, raw_bytes)
        doc_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        safe_name = sanitize_artifact_filename(filename, max_len=48)
        blob_name_override = (
            f"{self._tenant_id}/{doc_sha256}-{safe_name}"
            if self._tenant_id is not None
            else f"{doc_sha256}-{safe_name}"
        )
        receipt = _run_coro_outside_event_loop(
            self._blob_vault.put_claim_check_blob(
                container_name=self._container_name,
                content_bytes=raw_bytes,
                blob_name_override=blob_name_override,
                tenant_id=self._tenant_id,
            )
        )
        if len(receipt.claim_check_uri.encode("utf-8")) > MAX_CLAIM_CHECK_URI_BYTES:
            raise ValueError(
                f"Claim-Check URI exceeds {MAX_CLAIM_CHECK_URI_BYTES} bytes ceiling."
            )
        return receipt.claim_check_uri, receipt.sha256_hex

    def resolve_claim_check_bytes(self, claim_check_uri: str) -> bytes:
        """Resolves bytes strictly via injected `CatalogBlobVaultPort`; never reads local disk."""
        if self._blob_vault is None:
            raise RuntimeError(_RETIRED_VAULT_ERROR)
        if hasattr(self._blob_vault, "resolve_claim_check_bytes"):
            return self._blob_vault.resolve_claim_check_bytes(claim_check_uri)
        uri = claim_check_uri.strip()
        if not uri.startswith("blob://"):
            raise ValueError(f"Malformed Claim-Check URI (must use blob://): {claim_check_uri!r}")
        container_name, sep, blob_name = uri[len("blob://") :].partition("/")
        if not sep or not container_name or not blob_name:
            raise ValueError(f"Malformed Claim-Check URI: {claim_check_uri!r}")
        return _run_coro_outside_event_loop(
            self._blob_vault.get_claim_check_bytes(
                container_name=container_name,
                blob_name=blob_name,
                tenant_id=self._tenant_id,
            )
        )


LocalClaimCheckBlobVaultAdapter = ClaimCheckArtifactVaultAdapter

__all__ = [
    "ClaimCheckArtifactVaultAdapter",
    "LocalClaimCheckBlobVaultAdapter",
    "MAX_CLAIM_CHECK_URI_BYTES",
    "sanitize_artifact_filename",
]
