"""Ring 0 Shared Kernel Standard_B2s_v2 PostgreSQL Connection Pool Budget Contracts (`Q-DS-44`).

Pure Python stdlib frozen value objects and budget evaluators (`0` upward imports, `0` floats, `0` `Any`, `0` `os`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

B2SV2_STEADY_STATE_CONNECTION_CEILING: int = 64

B2SV2_KEDA_SCALER_CONNECTION_RESERVE: int = 3

B2SV2_AZURE_ADMIN_CONNECTION_RESERVE: int = 3

B2SV2_RUNTIME_POOL_SUBTOTAL_CEILING: int = (
    B2SV2_STEADY_STATE_CONNECTION_CEILING
    - B2SV2_KEDA_SCALER_CONNECTION_RESERVE
    - B2SV2_AZURE_ADMIN_CONNECTION_RESERVE
)  # 58

DEFAULT_PG_STATEMENT_TIMEOUT_MS: int = 30_000

DEFAULT_PG_LOCK_TIMEOUT_MS: int = 5_000

DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS: int = 15_000

MIN_PG_TIMEOUT_MS: int = 1_000


def _require_strict_int(field_name: str, value: int) -> None:
    """Rejects bool-as-int and non-int numeric values fail-closed (P-44)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"PG_POOL_NON_STRICT_INT:{field_name}:{type(value).__name__}")


class PgPoolWorkloadRole(StrEnum):
    """Canonical runtime workload roles bound to the Standard_B2s_v2 <= 64 connection budget."""

    WORKBENCH_GATEWAY = "workbench_gateway"
    DEMAND_RFQ_WORKER = "demand_rfq_worker"
    INGESTION_WORKER = "ingestion_worker"
    COMPILER_WORKER = "compiler_worker"
    CANARY_EVAL_WORKER = "canary_eval_worker"


@dataclass(frozen=True, slots=True)
class PgPoolCeilingSpec:
    """Per-role safe default and fail-closed hard ceiling (sum(max_pods * hard_max) == 58 <= 64)."""

    max_concurrent_pods: int
    default_min_size: int
    default_max_size: int
    hard_max_ceiling: int
    default_db_role: str

    def __post_init__(self) -> None:
        _require_strict_int("max_concurrent_pods", self.max_concurrent_pods)
        _require_strict_int("default_min_size", self.default_min_size)
        _require_strict_int("default_max_size", self.default_max_size)
        _require_strict_int("hard_max_ceiling", self.hard_max_ceiling)
        if self.max_concurrent_pods <= 0:
            raise ValueError("PG_POOL_MAX_PODS_MUST_BE_POSITIVE")
        if self.hard_max_ceiling <= 0:
            raise ValueError("PG_POOL_HARD_CEILING_MUST_BE_POSITIVE")
        if not (0 <= self.default_min_size <= self.default_max_size <= self.hard_max_ceiling):
            raise ValueError("PG_POOL_CEILING_SPEC_BOUNDS_INVALID")
        if self.default_db_role not in ("quotation_app_runtime", "quotation_canary_verifier"):
            raise ValueError(f"PG_POOL_INVALID_DEFAULT_DB_ROLE:{self.default_db_role}")


@dataclass(frozen=True, slots=True)
class PgPoolRuntimeConfig:
    """Resolved runtime pool bounds and PgBouncer-safe transaction-local timeout guards."""

    workload_role: PgPoolWorkloadRole
    min_size: int
    max_size: int
    default_db_role: str
    statement_timeout_ms: int = DEFAULT_PG_STATEMENT_TIMEOUT_MS
    lock_timeout_ms: int = DEFAULT_PG_LOCK_TIMEOUT_MS
    idle_in_transaction_timeout_ms: int = DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS

    def __post_init__(self) -> None:
        if not isinstance(self.workload_role, PgPoolWorkloadRole):
            raise ValueError(f"PG_POOL_INVALID_WORKLOAD_ROLE_TYPE:{type(self.workload_role).__name__}")
        _require_strict_int("min_size", self.min_size)
        _require_strict_int("max_size", self.max_size)
        _require_strict_int("statement_timeout_ms", self.statement_timeout_ms)
        _require_strict_int("lock_timeout_ms", self.lock_timeout_ms)
        _require_strict_int("idle_in_transaction_timeout_ms", self.idle_in_transaction_timeout_ms)
        spec = WORKLOAD_POOL_CEILINGS[self.workload_role]
        if self.max_size <= 0 or self.max_size > spec.hard_max_ceiling:
            raise ValueError(
                f"PG_POOL_MAX_SIZE_OUT_OF_BOUNDS:{self.workload_role.value}:{self.max_size}>{spec.hard_max_ceiling}"
            )
        if self.min_size < 0 or self.min_size > self.max_size:
            raise ValueError(
                f"PG_POOL_MIN_SIZE_OUT_OF_BOUNDS:{self.workload_role.value}:{self.min_size}:{self.max_size}"
            )
        if self.default_db_role != spec.default_db_role:
            raise ValueError(
                f"PG_POOL_ROLE_SCOPE_MISMATCH:{self.workload_role.value}:{self.default_db_role}"
            )
        if not (MIN_PG_TIMEOUT_MS <= self.statement_timeout_ms <= DEFAULT_PG_STATEMENT_TIMEOUT_MS):
            raise ValueError(f"PG_STATEMENT_TIMEOUT_MS_OUT_OF_BOUNDS:{self.statement_timeout_ms}")
        if not (MIN_PG_TIMEOUT_MS <= self.lock_timeout_ms <= DEFAULT_PG_LOCK_TIMEOUT_MS):
            raise ValueError(f"PG_LOCK_TIMEOUT_MS_OUT_OF_BOUNDS:{self.lock_timeout_ms}")
        if not (MIN_PG_TIMEOUT_MS <= self.idle_in_transaction_timeout_ms <= DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS):
            raise ValueError(
                f"PG_IDLE_IN_TX_TIMEOUT_MS_OUT_OF_BOUNDS:{self.idle_in_transaction_timeout_ms}"
            )


WORKLOAD_POOL_CEILINGS: Mapping[PgPoolWorkloadRole, PgPoolCeilingSpec] = MappingProxyType(
    {
        PgPoolWorkloadRole.WORKBENCH_GATEWAY: PgPoolCeilingSpec(
            max_concurrent_pods=3,
            default_min_size=1,
            default_max_size=6,
            hard_max_ceiling=6,
            default_db_role="quotation_app_runtime",
        ),
        PgPoolWorkloadRole.DEMAND_RFQ_WORKER: PgPoolCeilingSpec(
            max_concurrent_pods=4,
            default_min_size=0,
            default_max_size=3,
            hard_max_ceiling=3,
            default_db_role="quotation_app_runtime",
        ),
        PgPoolWorkloadRole.INGESTION_WORKER: PgPoolCeilingSpec(
            max_concurrent_pods=4,
            default_min_size=0,
            default_max_size=3,
            hard_max_ceiling=3,
            default_db_role="quotation_app_runtime",
        ),
        PgPoolWorkloadRole.COMPILER_WORKER: PgPoolCeilingSpec(
            max_concurrent_pods=4,
            default_min_size=0,
            default_max_size=3,
            hard_max_ceiling=3,
            default_db_role="quotation_app_runtime",
        ),
        PgPoolWorkloadRole.CANARY_EVAL_WORKER: PgPoolCeilingSpec(
            max_concurrent_pods=2,
            default_min_size=0,
            default_max_size=2,
            hard_max_ceiling=2,
            default_db_role="quotation_canary_verifier",
        ),
    }
)


def _parse_optional_env_int(env: Mapping[str, str], key: str, default_value: int) -> int:
    raw = str(env.get(key, "")).strip()
    if not raw:
        return default_value
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"PG_POOL_ENV_NOT_INTEGER:{key}={raw!r}") from exc


def resolve_pg_pool_runtime_config(
    role: str,
    *,
    env: Mapping[str, str],
) -> PgPoolRuntimeConfig:
    """Resolves bounded env-driven PG_POOL_MIN_SIZE / PG_POOL_MAX_SIZE with fail-closed ceiling checks."""
    try:
        wk_role = PgPoolWorkloadRole(role.strip())
    except ValueError as exc:
        raise ValueError(f"PG_POOL_UNKNOWN_WORKLOAD_ROLE:{role}") from exc
    spec = WORKLOAD_POOL_CEILINGS[wk_role]

    max_sz = _parse_optional_env_int(env, "PG_POOL_MAX_SIZE", spec.default_max_size)
    min_default = min(spec.default_min_size, max_sz) if max_sz > 0 else spec.default_min_size
    min_sz = _parse_optional_env_int(env, "PG_POOL_MIN_SIZE", min_default)
    stmt_ms = _parse_optional_env_int(env, "PG_STATEMENT_TIMEOUT_MS", DEFAULT_PG_STATEMENT_TIMEOUT_MS)
    lock_ms = _parse_optional_env_int(env, "PG_LOCK_TIMEOUT_MS", DEFAULT_PG_LOCK_TIMEOUT_MS)
    idle_ms = _parse_optional_env_int(env, "PG_IDLE_IN_TX_TIMEOUT_MS", DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS)

    return PgPoolRuntimeConfig(
        workload_role=wk_role,
        min_size=min_sz,
        max_size=max_sz,
        default_db_role=spec.default_db_role,
        statement_timeout_ms=stmt_ms,
        lock_timeout_ms=lock_ms,
        idle_in_transaction_timeout_ms=idle_ms,
    )


def verify_b2sv2_fleet_connection_ceiling(
    workload_allocations: tuple[tuple[PgPoolWorkloadRole, int, int], ...],
    *,
    keda_scaler_connections: int = B2SV2_KEDA_SCALER_CONNECTION_RESERVE,
    admin_reserved_connections: int = B2SV2_AZURE_ADMIN_CONNECTION_RESERVE,
    steady_state_ceiling: int = B2SV2_STEADY_STATE_CONNECTION_CEILING,
) -> int:
    """Verifies sum(max_pods * pg_pool_max_size) + keda + admin <= 64 and returns steady-state total."""
    _require_strict_int("keda_scaler_connections", keda_scaler_connections)
    _require_strict_int("admin_reserved_connections", admin_reserved_connections)
    _require_strict_int("steady_state_ceiling", steady_state_ceiling)
    if keda_scaler_connections < B2SV2_KEDA_SCALER_CONNECTION_RESERVE:
        raise ValueError(
            f"KEDA_RESERVE_BELOW_MINIMUM:{keda_scaler_connections}<{B2SV2_KEDA_SCALER_CONNECTION_RESERVE}"
        )
    if admin_reserved_connections < B2SV2_AZURE_ADMIN_CONNECTION_RESERVE:
        raise ValueError(
            f"ADMIN_RESERVE_BELOW_MINIMUM:{admin_reserved_connections}<{B2SV2_AZURE_ADMIN_CONNECTION_RESERVE}"
        )
    if not (0 < steady_state_ceiling <= B2SV2_STEADY_STATE_CONNECTION_CEILING):
        raise ValueError(
            f"STEADY_STATE_CEILING_OUT_OF_BOUNDS:{steady_state_ceiling}>{B2SV2_STEADY_STATE_CONNECTION_CEILING}"
        )

    seen: set[PgPoolWorkloadRole] = set()
    runtime_subtotal = 0
    for wk_role, max_pods, pool_max in workload_allocations:
        if not isinstance(wk_role, PgPoolWorkloadRole):
            raise ValueError(f"PG_POOL_INVALID_WORKLOAD_ROLE_TYPE:{type(wk_role).__name__}")
        _require_strict_int(f"max_pods:{wk_role.value}", max_pods)
        _require_strict_int(f"pool_max:{wk_role.value}", pool_max)
        if wk_role in seen:
            raise ValueError(f"DUPLICATE_FLEET_WORKLOAD_ROLE:{wk_role.value}")
        seen.add(wk_role)
        spec = WORKLOAD_POOL_CEILINGS[wk_role]
        if max_pods <= 0 or pool_max <= 0:
            raise ValueError(f"NON_POSITIVE_FLEET_ALLOCATION:{wk_role.value}")
        if pool_max > spec.hard_max_ceiling:
            raise ValueError(
                f"FLEET_POOL_EXCEEDS_ROLE_CEILING:{wk_role.value}:{pool_max}>{spec.hard_max_ceiling}"
            )
        runtime_subtotal += max_pods * pool_max

    missing_roles = set(PgPoolWorkloadRole) - seen
    if missing_roles:
        raise ValueError(f"INCOMPLETE_FLEET_WORKLOAD_SET:{sorted(r.value for r in missing_roles)}")

    total_steady = runtime_subtotal + keda_scaler_connections + admin_reserved_connections
    if runtime_subtotal > B2SV2_RUNTIME_POOL_SUBTOTAL_CEILING or total_steady > steady_state_ceiling:
        raise ValueError(
            f"B2SV2_CONNECTION_CEILING_EXCEEDED:runtime={runtime_subtotal},total={total_steady},cap={steady_state_ceiling}"
        )
    return total_steady


__all__: tuple[str, ...] = (
    "B2SV2_AZURE_ADMIN_CONNECTION_RESERVE",
    "B2SV2_KEDA_SCALER_CONNECTION_RESERVE",
    "B2SV2_RUNTIME_POOL_SUBTOTAL_CEILING",
    "B2SV2_STEADY_STATE_CONNECTION_CEILING",
    "DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS",
    "DEFAULT_PG_LOCK_TIMEOUT_MS",
    "DEFAULT_PG_STATEMENT_TIMEOUT_MS",
    "MIN_PG_TIMEOUT_MS",
    "PgPoolCeilingSpec",
    "PgPoolRuntimeConfig",
    "PgPoolWorkloadRole",
    "WORKLOAD_POOL_CEILINGS",
    "resolve_pg_pool_runtime_config",
    "verify_b2sv2_fleet_connection_ceiling",
)
