"""Ring 0 Shared Kernel Canary Worker Real-Oracle Cutover & Vault Contracts (`Q-DS-53`).

Pure Python stdlib frozen value objects and guards (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from uuid import UUID

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_CANONICAL_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)

_WORM_004_BLOB_URI_RE = re.compile(r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{64}\Z", re.ASCII)

_WORM_004_CANARY_RECEIPT_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9_-]{1,62}/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/canary_receipts/[0-9a-f]{64}\.json\Z",
    re.ASCII,
)


class CanaryHoldoutVaultScope(StrEnum):
    """Canonical Azure Blob container allowlist reconciled across Bicep cDev55/cBlindHoldout and 018/060."""

    DEV_55_EVAL_VAULT = "eval-dev55-vault"
    SUPPLY_SANITIZED_LEGACY = "supply-sources-sanitized"
    BLIND_HOLDOUT_VAULT = "eval-blind-holdout-vault"


class CanaryWormAuthModeContinuity(StrEnum):
    """Unified 004 + 060 supply_governance_worm_ledger.auth_mode allowlist harmonized with Q-DS-50."""

    ENTRA_OIDC_V2 = "ENTRA_OIDC_V2"
    EPHEMERAL_OIDC_RS256 = "EPHEMERAL_OIDC_RS256"
    LOCAL_DEV_RS256_MOCK = "LOCAL_DEV_RS256_MOCK"
    WORKLOAD_IDENTITY_CANARY = "WORKLOAD_IDENTITY_CANARY"


def assert_vault_scope_matches_partition(
    eval_partition: str,
    vault_scope: CanaryHoldoutVaultScope,
) -> None:
    """Enforces 018 + 060 partition-to-container bijection fail-closed in Python core."""
    part = eval_partition.strip().upper()
    if part == "BLIND_HOLDOUT_30":
        if vault_scope is not CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT:
            raise PermissionError(
                f"HOLDOUT_VAULT_CONTAINER_MISMATCH: BLIND_HOLDOUT_30 requires eval-blind-holdout-vault, got {vault_scope.value}"
            )
        return
    if part in ("DEV_55", "UNPAIRED_ARCHIVE_15"):
        if vault_scope not in (
            CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT,
            CanaryHoldoutVaultScope.SUPPLY_SANITIZED_LEGACY,
        ):
            raise PermissionError(
                f"NON_HOLDOUT_VAULT_CONTAINER_MISMATCH: {part} cannot bind {vault_scope.value}"
            )
        return
    raise ValueError(f"UNKNOWN_EVAL_PARTITION:{eval_partition}")


def validate_canonical_canary_blob_uri(
    blob_uri: str,
    *,
    expected_scope: CanaryHoldoutVaultScope,
) -> str:
    """Rejects fabricated claim:// URIs, path traversal ('..'), and cross-container drift."""
    cleaned = blob_uri.strip()
    if cleaned.startswith("claim://"):
        raise ValueError("PHANTOM_CLAIM_SCHEME_URI_FORBIDDEN")
    if ".." in cleaned or not _CANONICAL_BLOB_URI_RE.fullmatch(cleaned):
        raise ValueError(f"INVALID_CANONICAL_BLOB_URI:{cleaned!r}")
    expected_prefix = f"blob://{expected_scope.value}/"
    if not cleaned.startswith(expected_prefix):
        raise PermissionError(f"BLOB_URI_CONTAINER_SCOPE_MISMATCH: expected {expected_prefix}")
    return cleaned


@dataclass(frozen=True, slots=True)
class RealOracleCanaryExecutionReceipt:
    """Cryptographic proof that canaryEvalJob executed MultiWarrantUATOracle (0 synthetic 9200/50 stubs)."""

    canary_execution_id: UUID
    tenant_id: UUID
    candidate_build_id: UUID
    oracle_engine_version: str
    dev55_vault_scope: CanaryHoldoutVaultScope
    holdout30_vault_scope: CanaryHoldoutVaultScope
    dev55_evaluated_case_count: int
    holdout30_evaluated_case_count: int
    dev55_weighted_3warrant_bps: int
    holdout30_weighted_3warrant_bps: int
    delta_gen_bps: int
    safety_violation_count: int
    synthetic_stub_used: bool
    worm_auth_mode: CanaryWormAuthModeContinuity
    worm_claim_check_uri: str | None
    receipt_jcs_sha256: str
    executed_at_utc: datetime
    dev55_case_summaries: tuple[Mapping[str, int | str], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.synthetic_stub_used, bool):
            raise TypeError("SYNTHETIC_STUB_USED_MUST_BE_BOOL")
        if self.synthetic_stub_used:
            raise PermissionError("SYNTHETIC_CANARY_STUB_FORBIDDEN_IN_ORACLE_RECEIPT")
        if not self.oracle_engine_version.strip():
            raise ValueError("EMPTY_ORACLE_ENGINE_VERSION")
        assert_vault_scope_matches_partition("DEV_55", self.dev55_vault_scope)
        assert_vault_scope_matches_partition("BLIND_HOLDOUT_30", self.holdout30_vault_scope)
        for label, int_val in (
            ("dev55_evaluated_case_count", self.dev55_evaluated_case_count),
            ("holdout30_evaluated_case_count", self.holdout30_evaluated_case_count),
            ("dev55_weighted_3warrant_bps", self.dev55_weighted_3warrant_bps),
            ("holdout30_weighted_3warrant_bps", self.holdout30_weighted_3warrant_bps),
            ("delta_gen_bps", self.delta_gen_bps),
            ("safety_violation_count", self.safety_violation_count),
        ):
            if isinstance(int_val, bool) or not isinstance(int_val, int):
                raise TypeError(f"STRICT_INT_REQUIRED:{label}")
        if self.dev55_evaluated_case_count < 1 or self.holdout30_evaluated_case_count < 1:
            raise ValueError("ZERO_EVALUATED_CASES_IN_CANARY_RECEIPT")
        for label, val in (
            ("dev55_weighted_3warrant_bps", self.dev55_weighted_3warrant_bps),
            ("holdout30_weighted_3warrant_bps", self.holdout30_weighted_3warrant_bps),
            ("delta_gen_bps", self.delta_gen_bps),
        ):
            if not (0 <= val <= 10_000):
                raise ValueError(f"CANARY_BPS_OUT_OF_RANGE:{label}={val}")
        expected_delta_gen_bps = max(
            0, self.dev55_weighted_3warrant_bps - self.holdout30_weighted_3warrant_bps
        )
        if self.delta_gen_bps != expected_delta_gen_bps:
            raise ValueError(
                f"INCONSISTENT_DELTA_GEN_BPS: expected {expected_delta_gen_bps}, got {self.delta_gen_bps}"
            )
        if self.safety_violation_count < 0:
            raise ValueError("NEGATIVE_SAFETY_VIOLATION_COUNT")
        if self.worm_claim_check_uri is not None:
            if ".." in self.worm_claim_check_uri or not (
                _WORM_004_BLOB_URI_RE.fullmatch(self.worm_claim_check_uri)
                or _WORM_004_CANARY_RECEIPT_BLOB_URI_RE.fullmatch(self.worm_claim_check_uri)
            ):
                raise ValueError("INVALID_OR_FORBIDDEN_004_WORM_CLAIM_CHECK_URI")
            if self.worm_claim_check_uri.startswith(
                f"blob://{CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT.value}/"
            ):
                raise PermissionError("HOLDOUT_VAULT_URI_FORBIDDEN_IN_004_WORM_LEDGER")
        if not _HEX_64_RE.fullmatch(self.receipt_jcs_sha256):
            raise ValueError("INVALID_RECEIPT_JCS_SHA256")
        if self.executed_at_utc.tzinfo is None or self.executed_at_utc.utcoffset() is None:
            raise ValueError("NAIVE_EXECUTED_AT_UTC_FORBIDDEN")
        if not isinstance(self.dev55_case_summaries, tuple):
            raise TypeError("DEV55_CASE_SUMMARIES_MUST_BE_TUPLE")
        for idx, summary in enumerate(self.dev55_case_summaries):
            if not isinstance(summary, Mapping):
                raise TypeError(f"DEV55_CASE_SUMMARY_MUST_BE_MAPPING:{idx}")
            for k, v in summary.items():
                if not isinstance(k, str):
                    raise TypeError(f"DEV55_CASE_SUMMARY_KEY_MUST_BE_STR:{idx}")
                if isinstance(v, bool) or not isinstance(v, (int, str)):
                    raise TypeError(f"DEV55_CASE_SUMMARY_VALUE_MUST_BE_INT_OR_STR:{idx}:{k}")


__all__: tuple[str, ...] = (
    "CanaryHoldoutVaultScope",
    "CanaryWormAuthModeContinuity",
    "RealOracleCanaryExecutionReceipt",
    "assert_vault_scope_matches_partition",
    "validate_canonical_canary_blob_uri",
)
