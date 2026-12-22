"""Driven Adapter: Azure Foundry `1536d` Batch Embedding Provider & Isolated IEEE-754 Wire Codec (`Q-SS-51`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 7: Infrastructure Plumbing x Col 2: Outbound HTTP Adapter]
- Is It a Sidecar?: NO (`httpx.AsyncClient` outbound REST adapter; exact `Decimal` L2 norm + isolated wire codec).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import inspect
import json
import struct
from uuid import UUID

import httpx

from src.core.ports.driven.bundle_and_retrieval_ports import (
    EmbeddingBatchProviderPort,
    EmbeddingRateLimitError,
    EmbeddingTransportUnavailableError,
)
from src.core.shared_kernel.primitives import is_binary_float_value
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    CANONICAL_EMBEDDING_DIMENSIONS,
    EmbeddingSpaceContract,
)

_NORM_BPS_MIN: int = 9_999
_NORM_BPS_MAX: int = 10_001


def compute_sealed_embedding_space_id(
    *,
    provider_model_name: str,
    embedding_dimensions: int = CANONICAL_EMBEDDING_DIMENSIONS,
    quantization_scale_factor: int = 10_000,
) -> str:
    """Computes deterministic 64-hex `embedding_space_id` (`!= '0'*64`) locked to model & dimension."""
    clean_model = (provider_model_name or "").strip()
    if not clean_model:
        raise ValueError("EMBEDDING_PROVIDER_MODEL_NAME_REQUIRED")
    if isinstance(embedding_dimensions, bool) or embedding_dimensions != CANONICAL_EMBEDDING_DIMENSIONS:
        raise ValueError(f"EMBEDDING_DIMENSIONS_MUST_BE_{CANONICAL_EMBEDDING_DIMENSIONS}")
    if isinstance(quantization_scale_factor, bool) or quantization_scale_factor < 1000:
        raise ValueError("INVALID_QUANTIZATION_SCALE_FACTOR")
    canonical = json.dumps(
        {
            "embedding_dimensions": embedding_dimensions,
            "provider_model_name": clean_model,
            "quantization_scale_factor": quantization_scale_factor,
            "vector_binary_encoding": "IEEE754_FP32_LITTLE_ENDIAN",
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _to_finite_decimal(val: Decimal | int | str, idx: int) -> Decimal:
    if isinstance(val, bool) or is_binary_float_value(val):
        raise ValueError(f"EMBEDDING_NON_DECIMAL_VALUE_AT_INDEX_{idx}")
    dec = val if isinstance(val, Decimal) else Decimal(str(val))
    if not dec.is_finite():
        raise ValueError(f"EMBEDDING_NON_FINITE_DECIMAL_AT_INDEX_{idx}")
    return dec


def normalize_decimal_vector_l2(
    raw_values: Sequence[Decimal | int | str],
    *,
    dimensions: int = CANONICAL_EMBEDDING_DIMENSIONS,
    quantization_scale_factor: int = 10_000,
) -> tuple[Decimal, ...]:
    """Performs exact `Decimal` L2 normalization (`ROUND_HALF_UP`) and verifies quantized bps norm checksum."""
    if len(raw_values) != dimensions:
        raise ValueError(
            f"EMBEDDING_DIMENSION_MISMATCH: expected {dimensions}, got {len(raw_values)}"
        )
    decs = [_to_finite_decimal(v, idx) for idx, v in enumerate(raw_values)]
    sq_sum = sum(d * d for d in decs)
    if sq_sum <= Decimal(0):
        raise ValueError("EMBEDDING_ZERO_NORM_VECTOR_FORBIDDEN")
    norm = sq_sum.sqrt()
    quant = Decimal("0.00000001")
    normalized = tuple((d / norm).quantize(quant, rounding=ROUND_HALF_UP) for d in decs)
    norm_after = sum(v * v for v in normalized).sqrt()
    norm_bps = int((norm_after * Decimal(quantization_scale_factor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    lo = (_NORM_BPS_MIN * quantization_scale_factor) // 10_000
    hi = (_NORM_BPS_MAX * quantization_scale_factor) // 10_000
    if not (lo <= norm_bps <= hi):
        raise ValueError(f"EMBEDDING_L2_NORM_CHECKSUM_FAILED: norm_bps={norm_bps} not in [{lo}, {hi}]")
    return normalized


def pack_decimal_vectors_to_fp32_le_wire(
    vectors: Sequence[Sequence[Decimal]],
    *,
    dimension: int = CANONICAL_EMBEDDING_DIMENSIONS,
) -> bytes:
    """Isolated binary IEEE-754 little-endian wire codec for `vectors_fp32.bin` and PGVector SQL."""
    if isinstance(dimension, bool) or dimension <= 0:
        raise ValueError("INVALID_VECTOR_DIMENSION")
    chunks: list[bytes] = []
    fmt = f"<{dimension}f"
    for vec in vectors:
        if len(vec) != dimension:
            raise ValueError(f"VECTOR_DIM_MISMATCH: {len(vec)} != {dimension}")
        fp_vals: list[float] = []
        for idx, item in enumerate(vec):
            dec = _to_finite_decimal(item, idx)
            fp_vals.append(float(dec))
        chunks.append(struct.pack(fmt, *fp_vals))
    return b"".join(chunks)


def unpack_fp32_le_wire_to_decimals(
    raw_bytes: bytes,
    *,
    dimension: int = CANONICAL_EMBEDDING_DIMENSIONS,
) -> tuple[tuple[Decimal, ...], ...]:
    """Decodes IEEE-754 little-endian `vectors_fp32.bin` into exact finite `Decimal` vectors."""
    if isinstance(dimension, bool) or dimension <= 0:
        raise ValueError("INVALID_VECTOR_DIMENSION")
    stride = dimension * 4
    if len(raw_bytes) % stride != 0:
        raise ValueError(f"VECTOR_WIRE_BYTE_LENGTH_INVALID: {len(raw_bytes)} not divisible by {stride}")
    if not raw_bytes:
        return ()
    fmt = f"<{dimension}f"
    vec_count = len(raw_bytes) // stride
    out: list[tuple[Decimal, ...]] = []
    for i in range(vec_count):
        segment = raw_bytes[i * stride : (i + 1) * stride]
        unpacked = struct.unpack(fmt, segment)
        out.append(tuple(Decimal(str(val)) for val in unpacked))
    return tuple(out)


class AzureFoundryEmbeddingBatchAdapter(EmbeddingBatchProviderPort):
    """Fail-closed `1536d` Azure AI Foundry / Azure OpenAI batch embedding adapter (`0` `os.getenv`)."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient,
        endpoint_url: str,
        api_key: str | None = None,
        bearer_token_provider: Callable[[], Awaitable[str] | str] | None = None,
        contract: EmbeddingSpaceContract,
    ) -> None:
        clean_url = (endpoint_url or "").strip()
        if not clean_url or not (clean_url.startswith("https://") or clean_url.startswith("http://")):
            raise ValueError("AZURE_FOUNDRY_EMBEDDING_ENDPOINT_REQUIRED")
        clean_key = (api_key or "").strip()
        if not clean_key and bearer_token_provider is None:
            raise ValueError("AZURE_FOUNDRY_EMBEDDING_API_KEY_REQUIRED")
        if bearer_token_provider is not None and not callable(bearer_token_provider):
            raise TypeError("bearer_token_provider must be callable.")
        if not isinstance(contract, EmbeddingSpaceContract):
            raise TypeError("contract must be EmbeddingSpaceContract.")
        self._client = http_client
        self._endpoint_url = clean_url
        self._api_key = clean_key
        self._bearer_token_provider = bearer_token_provider
        self._contract = contract

    @property
    def embedding_space_id(self) -> str:
        return self._contract.embedding_space_id

    @property
    def embedding_dimensions(self) -> int:
        return self._contract.embedding_dimensions

    def get_embedding_space_contract(self) -> EmbeddingSpaceContract:
        return self._contract

    async def _resolve_auth_headers(self) -> dict[str, str]:
        if self._api_key:
            return {"api-key": self._api_key}
        assert self._bearer_token_provider is not None
        raw_token = self._bearer_token_provider()
        if inspect.isawaitable(raw_token):
            token = str(await raw_token).strip()
        else:
            token = str(raw_token).strip()
        if not token:
            raise RuntimeError("AZURE_FOUNDRY_EMBEDDING_EMPTY_BEARER_TOKEN")
        return {"Authorization": f"Bearer {token}"}

    async def embed_texts_batch(
        self,
        *,
        tenant_id: UUID,
        texts: Sequence[str],
    ) -> tuple[tuple[Decimal, ...], ...]:
        if not texts:
            return ()
        payload = {
            "model": self._contract.provider_model_name,
            "input": [str(t) for t in texts],
            "dimensions": self._contract.embedding_dimensions,
        }
        auth_headers = await self._resolve_auth_headers()
        headers = {
            **auth_headers,
            "Content-Type": "application/json",
            "x-tenant-id": str(tenant_id),
        }
        # Rate limits and transient outages are reported with their own error types so that
        # retrieval can fall back to lexical-only search. Other failures (for example 401 or
        # 404) stay loud: they mean a configuration problem, not a busy service.
        try:
            response = await self._client.post(
                self._endpoint_url,
                headers=headers,
                content=json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
            )
        except httpx.TransportError as exc:
            raise EmbeddingTransportUnavailableError(
                f"AZURE_FOUNDRY_EMBEDDING_TRANSPORT_ERROR:{type(exc).__name__}"
            ) from exc
        if response.status_code == 429:
            raise EmbeddingRateLimitError("AZURE_FOUNDRY_EMBEDDING_HTTP_ERROR:429")
        if response.status_code in (500, 502, 503, 504):
            raise EmbeddingTransportUnavailableError(
                f"AZURE_FOUNDRY_EMBEDDING_HTTP_ERROR:{response.status_code}"
            )
        if response.status_code != 200:
            raise RuntimeError(
                f"AZURE_FOUNDRY_EMBEDDING_HTTP_ERROR:{response.status_code}"
            )
        parsed = json.loads(response.text, parse_float=Decimal, parse_int=Decimal)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("data"), list):
            raise ValueError("AZURE_FOUNDRY_EMBEDDING_INVALID_RESPONSE_PAYLOAD")
        rows = list(parsed["data"])
        if len(rows) != len(texts):
            raise ValueError(
                f"AZURE_FOUNDRY_EMBEDDING_COUNT_MISMATCH: {len(rows)} != {len(texts)}"
            )
        rows.sort(key=lambda r: int(r.get("index", 0)))
        vectors: list[tuple[Decimal, ...]] = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("embedding"), list):
                raise ValueError("AZURE_FOUNDRY_EMBEDDING_ROW_INVALID")
            raw_vec = row["embedding"]
            vectors.append(
                normalize_decimal_vector_l2(
                    raw_vec,
                    dimensions=self._contract.embedding_dimensions,
                    quantization_scale_factor=self._contract.quantization_scale_factor,
                )
            )
        return tuple(vectors)


__all__: tuple[str, ...] = (
    "AzureFoundryEmbeddingBatchAdapter",
    "compute_sealed_embedding_space_id",
    "normalize_decimal_vector_l2",
    "pack_decimal_vectors_to_fp32_le_wire",
    "unpack_fp32_le_wire_to_decimals",
)
