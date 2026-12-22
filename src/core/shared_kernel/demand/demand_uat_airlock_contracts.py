"""Ring 0 Shared Kernel Demand UAT Hardware-Airlocked Request & Aggregate Scorecard Contracts (`Q-DS-28`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from uuid import UUID

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_HEX_128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)

_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[\x21-\x7e]+\Z",
    re.ASCII,
)

ALLOWED_UAT_REQUEST_AUTH_MODES: frozenset[str] = frozenset(
    {"ENTRA_OIDC_V2", "EPHEMERAL_OIDC_RS256"}
)

ALLOWED_UAT_NOTARY_SCOPES: frozenset[str] = frozenset(
    {"CANARY_HOLDOUT_VERIFIER", "WORKBENCH_GOVERNANCE"}
)


def _require_strict_int(label: str, val: int, lo: int, hi: int | None = None) -> None:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"STRICT_INT_REQUIRED:{label}")
    if val < lo or (hi is not None and val > hi):
        raise ValueError(f"UAT_SCORECARD_INT_OUT_OF_RANGE:{label}={val}")


def _require_tz_aware(label: str, dt: datetime) -> None:
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"NAIVE_DATETIME_FORBIDDEN:{label}")


class DemandUatRunScope(StrEnum):
    """Execution scope separating DEV_55 dry-runs from hardware-airlocked BLIND_HOLDOUT_30 release gates."""

    DEV_55_DRY_RUN = "DEV_55_DRY_RUN"
    RELEASE_GATE_BLIND_HOLDOUT = "RELEASE_GATE_BLIND_HOLDOUT"


class DemandUatExecutionStatus(StrEnum):
    """Lifecycle status of a queued Demand UAT evaluation request in 042."""

    QUEUED_FOR_CANARY_JOB = "QUEUED_FOR_CANARY_JOB"
    RUNNING_IN_AIRLOCK = "RUNNING_IN_AIRLOCK"
    COMPLETED_PASS = "COMPLETED_PASS"
    COMPLETED_GATE_BLOCKED = "COMPLETED_GATE_BLOCKED"
    FAILED_AIRLOCK_ABORT = "FAILED_AIRLOCK_ABORT"


@dataclass(frozen=True, slots=True)
class DemandUatEvaluationRequest:
    """Tenant-scoped UAT job request inserted by workbenchGateway and claimed exclusively by canaryEvalJob."""

    request_id: UUID
    tenant_id: UUID
    run_scope: DemandUatRunScope
    cartridge_epoch_sha256: str
    calibration_map_sha256: str
    overlay_bundle_sha256: str
    requested_by_entra_oid: UUID
    requested_auth_mode: str
    status: DemandUatExecutionStatus
    azure_job_execution_name: str | None
    created_at_utc: datetime
    worker_execution_id: str | None = None
    updated_at_utc: datetime | None = None

    def __post_init__(self) -> None:
        for label, digest in (
            ("cartridge_epoch_sha256", self.cartridge_epoch_sha256),
            ("calibration_map_sha256", self.calibration_map_sha256),
            ("overlay_bundle_sha256", self.overlay_bundle_sha256),
        ):
            if not _HEX_64_RE.fullmatch(digest):
                raise ValueError(f"INVALID_UAT_REQUEST_DIGEST:{label}")
        if self.requested_auth_mode not in ALLOWED_UAT_REQUEST_AUTH_MODES:
            raise ValueError(f"INVALID_UAT_REQUEST_AUTH_MODE:{self.requested_auth_mode}")
        _require_tz_aware("created_at_utc", self.created_at_utc)
        if self.updated_at_utc is not None:
            _require_tz_aware("updated_at_utc", self.updated_at_utc)


@dataclass(frozen=True, slots=True)
class DemandUatAggregateScorecard:
    """Strictly aggregate WORM scorecard — 0 holdout case IDs, 0 holdout text, 0 per-case holdout detail."""

    uat_run_id: UUID
    request_id: UUID
    tenant_id: UUID
    run_scope: DemandUatRunScope
    cartridge_epoch_sha256: str
    calibration_map_sha256: str
    overlay_bundle_sha256: str
    dev55_case_count: int
    dev55_w_exact_bps: int
    dev55_w_cone_bps: int
    dev55_w_abstain_bps: int
    dev55_weighted_3warrant_bps: int
    holdout_case_count: int
    holdout_weighted_3warrant_bps: int | None
    delta_gen_bps: int
    i_safe_passed: bool
    i_prose_passed: bool
    ppi_prose_lcb95_bps: int
    pass_k_rate_bps: int
    calibration_ece_post_bps: int
    multiplicative_gate_passed: bool
    blocking_reason_codes: tuple[str, ...]
    dev55_scorecard_detail_blob_uri: str | None
    notary_key_id: str
    notary_key_role_scope: str
    notary_ed25519_sig_hex: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        for label, digest in (
            ("cartridge_epoch_sha256", self.cartridge_epoch_sha256),
            ("calibration_map_sha256", self.calibration_map_sha256),
            ("overlay_bundle_sha256", self.overlay_bundle_sha256),
        ):
            if not _HEX_64_RE.fullmatch(digest):
                raise ValueError(f"INVALID_UAT_SCORECARD_DIGEST:{label}")
        _require_strict_int("dev55_case_count", self.dev55_case_count, 1)
        _require_strict_int("holdout_case_count", self.holdout_case_count, 0)
        for label, bps in (
            ("dev55_w_exact_bps", self.dev55_w_exact_bps),
            ("dev55_w_cone_bps", self.dev55_w_cone_bps),
            ("dev55_w_abstain_bps", self.dev55_w_abstain_bps),
            ("dev55_weighted_3warrant_bps", self.dev55_weighted_3warrant_bps),
            ("delta_gen_bps", self.delta_gen_bps),
            ("ppi_prose_lcb95_bps", self.ppi_prose_lcb95_bps),
            ("pass_k_rate_bps", self.pass_k_rate_bps),
            ("calibration_ece_post_bps", self.calibration_ece_post_bps),
        ):
            _require_strict_int(label, bps, 0, 10_000)
        if (
            not isinstance(self.i_safe_passed, bool)
            or not isinstance(self.i_prose_passed, bool)
            or not isinstance(self.multiplicative_gate_passed, bool)
        ):
            raise ValueError("STRICT_BOOL_REQUIRED_FOR_GATE_FLAGS")
        expected_dev55_weighted_bps = (
            40 * self.dev55_w_exact_bps
            + 40 * self.dev55_w_cone_bps
            + 20 * self.dev55_w_abstain_bps
            + 50
        ) // 100
        if self.dev55_weighted_3warrant_bps != expected_dev55_weighted_bps:
            raise ValueError(
                f"INCONSISTENT_DEV55_WEIGHTED_3WARRANT_BPS:expected={expected_dev55_weighted_bps},got={self.dev55_weighted_3warrant_bps}"
            )
        if self.run_scope is DemandUatRunScope.DEV_55_DRY_RUN:
            if self.holdout_case_count != 0 or self.holdout_weighted_3warrant_bps is not None:
                raise ValueError("DEV55_DRY_RUN_MUST_HAVE_ZERO_HOLDOUT_METRICS")
            if self.delta_gen_bps != 0:
                raise ValueError("DEV55_DRY_RUN_REQUIRES_ZERO_DELTA_GEN_BPS")
        else:
            if self.holdout_case_count < 1 or self.holdout_weighted_3warrant_bps is None:
                raise ValueError("RELEASE_GATE_REQUIRES_AGGREGATE_HOLDOUT_METRICS")
            _require_strict_int(
                "holdout_weighted_3warrant_bps", self.holdout_weighted_3warrant_bps, 0, 10_000
            )
            expected_delta_gen_bps = max(
                0, self.dev55_weighted_3warrant_bps - self.holdout_weighted_3warrant_bps
            )
            if self.delta_gen_bps != expected_delta_gen_bps:
                raise ValueError(
                    f"INCONSISTENT_DELTA_GEN_BPS:expected={expected_delta_gen_bps},got={self.delta_gen_bps}"
                )
            if self.notary_key_role_scope != "CANARY_HOLDOUT_VERIFIER":
                raise PermissionError("RELEASE_GATE_SCORECARD_REQUIRES_CANARY_HOLDOUT_VERIFIER")
        if self.notary_key_role_scope not in ALLOWED_UAT_NOTARY_SCOPES:
            raise ValueError(f"INVALID_UAT_NOTARY_KEY_ROLE_SCOPE:{self.notary_key_role_scope}")
        if not self.notary_key_id.strip():
            raise ValueError("EMPTY_UAT_NOTARY_KEY_ID")
        if (
            not _HEX_128_RE.fullmatch(self.notary_ed25519_sig_hex)
            or self.notary_ed25519_sig_hex[:64] == self.notary_ed25519_sig_hex[64:]
        ):
            raise PermissionError("INVALID_OR_FORGED_UAT_ED25519_SIG_HEX")
        if self.dev55_scorecard_detail_blob_uri is not None:
            uri = self.dev55_scorecard_detail_blob_uri
            uri_parts = uri.split("/", 4)
            container_rel_key = uri.split("/", 3)[-1] if uri.count("/") >= 3 else ""
            if (
                len(uri) > 254
                or len(container_rel_key) > 221
                or ".." in uri
                or not _BLOB_URI_RE.fullmatch(uri)
                or len(uri_parts) < 5
                or uri_parts[3] != str(self.tenant_id).lower()
                or uri.startswith("blob://eval-blind-holdout-vault/")
            ):
                raise PermissionError("FORBIDDEN_DEV55_SCORECARD_BLOB_URI")
        _require_tz_aware("created_at_utc", self.created_at_utc)
        if self.i_prose_passed and self.ppi_prose_lcb95_bps < 9500:
            raise ValueError("I_PROSE_PASSED_REQUIRES_PPI_LCB95_GE_9500_BPS")
        if not isinstance(self.blocking_reason_codes, tuple) or len(self.blocking_reason_codes) > 32:
            raise ValueError("INVALID_BLOCKING_REASON_CODES_TUPLE")
        if any(not isinstance(code, str) or not code.strip() for code in self.blocking_reason_codes):
            raise ValueError("EMPTY_OR_NON_STRING_BLOCKING_REASON_CODE")
        if self.multiplicative_gate_passed:
            if len(self.blocking_reason_codes) != 0:
                raise ValueError("GATE_PASS_FORBIDS_BLOCKING_REASON_CODES")
            holdout_ok = (
                self.run_scope is DemandUatRunScope.DEV_55_DRY_RUN
                or (self.holdout_weighted_3warrant_bps is not None and self.holdout_weighted_3warrant_bps >= 8000)
            )
            if not (
                self.i_safe_passed
                and self.i_prose_passed
                and self.ppi_prose_lcb95_bps >= 9500
                and self.dev55_weighted_3warrant_bps >= 8000
                and self.delta_gen_bps <= 200
                and self.calibration_ece_post_bps <= 200
                and holdout_ok
            ):
                raise ValueError("INCONSISTENT_MULTIPLICATIVE_GATE_PASS_CLAIM")
        elif len(self.blocking_reason_codes) < 1:
            raise ValueError("GATE_BLOCKED_REQUIRES_AT_LEAST_ONE_REASON_CODE")


__all__: tuple[str, ...] = (
    "ALLOWED_UAT_NOTARY_SCOPES",
    "ALLOWED_UAT_REQUEST_AUTH_MODES",
    "DemandUatAggregateScorecard",
    "DemandUatEvaluationRequest",
    "DemandUatExecutionStatus",
    "DemandUatRunScope",
)
