"""Ring-0 Shared-Kernel Supply Port Typed-DTO Detox, Reflective-Bypass Purge,
Async Blocking-I/O Purity, and Read-Only Compatibility Fence Contracts.

Single-owner Layer-0 leaf module (`src/core/shared_kernel/supply/supply_port_detox_contracts.py`).
Pure Python 3.12 stdlib only: zero upward imports, zero typing.Any, zero float/math,
zero getattr/hasattr/setattr, zero bare assert, and zero mutable dataclass fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from typing import TypeVar
from uuid import UUID

PG_BIGINT_MIN: int = -9_223_372_036_854_775_808
PG_BIGINT_MAX: int = 9_223_372_036_854_775_807
SUPPLY_PORT_TOTAL_FILES: int = 45
SUPPLY_SHARED_PORT_MODULES: int = 20
SUPPLY_FLAGGED_PORT_METHODS_TOTAL: int = 141
SUPPLY_TRACK1_DETOX_METHODS_COUNT: int = 76
SUPPLY_TRACK2_COEXIST_METHODS_COUNT: int = 65
SUPPLY_UNFROZEN_PORT_DATACLASS_COUNT: int = 4
SUPPLY_MUTABLE_LIST_PORT_RETURN_COUNT: int = 4
SUPPLY_INTERIOR_ANY_REFS_COUNT: int = 184
SUPPLY_USE_CASE_GETATTR_COUNT: int = 62
SUPPLY_ROUTER_GETATTR_COUNT: int = 107
SUPPLY_LIVE_PG16_SILENT_BYPASS_METHOD_COUNT: int = 15
SUPPLY_LEGACY_PORT_ALIAS_TOTAL: int = 43
SUPPLY_LEGACY_PORT_ALIAS_DEAD_COUNT: int = 29
SUPPLY_PRESERVED_EPHEMERAL_SECRET_WIPE_COUNT: int = 4
SUPPLY_PARAM_DROP_DELETE_COUNT: int = 12
FINOPS_BASIS_POINTS_SCALE: int = 10_000
FINOPS_MAX_UTILIZATION_BPS: int = 100_000
MAX_PORT_LINE_NUMBER: int = 200_000
MAX_EXTERNAL_CALLER_COUNT: int = 100_000
MAX_PAGE_INDEX: int = 100_000
MAX_DOMAIN_CARDINALITY: int = 50_000
MAX_BINDING_COUNT: int = 256

_FORBIDDEN_TEXT_CHARS_RE: re.Pattern[str] = re.compile(
    r"[\x00-\x1f\x7f\u0085\u00a0\u2028\u2029\ufeff]"
)
_SHA256_HEX_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_WAL_LSN_RE: re.Pattern[str] = re.compile(
    r"\A(?:0|[1-9A-F][0-9A-F]{0,7})/(?:0|[1-9A-F][0-9A-F]{0,7})\Z",
    re.ASCII,
)
_BILLING_PERIOD_RE: re.Pattern[str] = re.compile(
    r"\A20[2-9][0-9](?:0[1-9]|1[0-2])\Z",
    re.ASCII,
)
_ISO_UTC_RE: re.Pattern[str] = re.compile(
    r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z\Z",
    re.ASCII,
)
_REL_PATH_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z0-9_./-]{3,220}\Z",
    re.ASCII,
)
_SHARD_RE: re.Pattern[str] = re.compile(r"\ASW-[0-6]\Z", re.ASCII)
_IDENTIFIER_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z0-9_.:/-]{1,160}\Z",
    re.ASCII,
)
_PY_SYMBOL_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z",
    re.ASCII,
)
_LANE_CODE_VALUES: frozenset[str] = frozenset(
    {"LANE_1_PRODUCTION", "LANE_2_STAGING_CANARY", "LANE_3_SHADOW_DRAFT"}
)
_HTTP_ROLLBACK_STATUS_CODES: frozenset[int] = frozenset({200, 403, 404, 409, 422, 503})
_REQUIRED_SP38_COMPAT_METHODS: frozenset[tuple[str, str]] = frozenset(
    {
        ("CorpusTriageRepositoryPort", "read_family_epochs_unlocked"),
        ("NormativeStandardsPackPort", "load_physics_and_lexicon_pack"),
        ("TenantGovernanceRepositoryPort", "get_finops_budget_state"),
        ("CatalogModelSlotRouterPort", "resolve_verified_slot_binding"),
        ("OpenXmlTemplateSanitizerPort", "sanitize_and_coalesce_template"),
        ("CatalogSliceExtractorPort", "extract_slice_domain_ir"),
    }
)
_REQUIRED_SP38_PRESERVED_ALIASES: frozenset[str] = frozenset(
    {
        "SupplySliceExtractorPort",
        "SupplyBuildNotFoundError",
        "ClaimCheckBlobVaultPort",
    }
)

_EnumT = TypeVar("_EnumT", bound=StrEnum)


class SupplyPortDetoxError(ValueError):
    """Base Ring-0 validation error for Supply port DTO detox & purity contracts."""


class SupplyPortDetoxIntegerError(SupplyPortDetoxError):
    """Raised on boolean-as-int, non-int, or out-of-range PG_BIGINT integer inputs."""


class SupplyReflectiveBypassViolationError(SupplyPortDetoxError):
    """Raised when prohibited getattr/hasattr/_maybe_await/del or live PG16 bypasses persist."""


class SupplyAsyncBlockingIoViolationError(SupplyPortDetoxError):
    """Raised when unoffloaded blocking sync I/O or concrete Path leaks persist in async paths."""


class SupplyPortDetoxTrackKind(StrEnum):
    """Zero-breakage wave detox track partitioning all 141 flagged Supply+Shared port methods."""

    TRACK_1_IMMEDIATE_TYPED_DTO = "TRACK_1_IMMEDIATE_TYPED_DTO"
    TRACK_2_SP38_COMPAT_COEXISTENCE = "TRACK_2_SP38_COMPAT_COEXISTENCE"
    TRACK_3_BARREL_AND_ALIAS_HYGIENE = "TRACK_3_BARREL_AND_ALIAS_HYGIENE"


class PortDataclassFreezeDefectKind(StrEnum):
    """Immutability or Stratum-leak defect class inside Supply port dataclasses or returns."""

    UNFROZEN_MAPPING_FIELD = "UNFROZEN_MAPPING_FIELD"
    EMBEDDED_JSON_OBJECT_FIELD = "EMBEDDED_JSON_OBJECT_FIELD"
    MUTABLE_LIST_PORT_RETURN = "MUTABLE_LIST_PORT_RETURN"
    STRATUM_BETA_VERTICAL_FIELD_LEAK = "STRATUM_BETA_VERTICAL_FIELD_LEAK"


class ReflectiveBypassKind(StrEnum):
    """Closed classification of reflective dispatch and delete statements across Supply."""

    FAKE_ONLY_LIVE_PG16_BYPASS = "FAKE_ONLY_LIVE_PG16_BYPASS"
    ADAPTER_METHOD_TYPO_NOOP = "ADAPTER_METHOD_TYPO_NOOP"
    UNDECLARED_PROTOCOL_METHOD = "UNDECLARED_PROTOCOL_METHOD"
    SYNC_IN_ASYNC_REFLECTIVE_CALL = "SYNC_IN_ASYNC_REFLECTIVE_CALL"
    ROUTER_MAYBE_AWAIT_SHIM = "ROUTER_MAYBE_AWAIT_SHIM"
    ROUTER_UNTYPED_APP_STATE_HOOK = "ROUTER_UNTYPED_APP_STATE_HOOK"
    ENUM_HASATTR_VALUE_PROBE = "ENUM_HASATTR_VALUE_PROBE"
    PARAM_DROP_DELETE_STATEMENT = "PARAM_DROP_DELETE_STATEMENT"
    PRESERVED_EPHEMERAL_SECRET_WIPE = "PRESERVED_EPHEMERAL_SECRET_WIPE"


class AsyncBlockingIoKind(StrEnum):
    """Closed classification of blocking synchronous operations inside async routines & ports."""

    SYNC_DISK_IO_DIRECT_OR_1HOP = "SYNC_DISK_IO_DIRECT_OR_1HOP"
    SYNC_NETWORK_OR_ARM_HTTP = "SYNC_NETWORK_OR_ARM_HTTP"
    SYNC_CPU_COMPRESSION_OR_XML = "SYNC_CPU_COMPRESSION_OR_XML"
    SYNC_STATIONERY_PREVIEW_OR_DOCX = "SYNC_STATIONERY_PREVIEW_OR_DOCX"
    UNBOUNDED_GATEWAY_CREATE_TASK = "UNBOUNDED_GATEWAY_CREATE_TASK"
    CONCRETE_PATH_PORT_LEAK = "CONCRETE_PATH_PORT_LEAK"
    SYNC_IN_ASYNC_PORT_CALL = "SYNC_IN_ASYNC_PORT_CALL"


class AsyncOffloadRemediationMode(StrEnum):
    """Lawful non-blocking remediation strategy preserving read-only fitness compatibility."""

    ASYNC_NATIVE_PORT_METHOD = "ASYNC_NATIVE_PORT_METHOD"
    ASYNCIO_TO_THREAD_WRAPPER = "ASYNCIO_TO_THREAD_WRAPPER"
    DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP = "DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP"
    EXTRACT_BEHIND_DRIVEN_PORT = "EXTRACT_BEHIND_DRIVEN_PORT"
    KEEP_SYNC_FOR_SP38_WRAP_CALLERS = "KEEP_SYNC_FOR_SP38_WRAP_CALLERS"


class LegacyPortAliasDisposition(StrEnum):
    """Disposition of legacy port symbol aliases across Supply, Shared, and Demand barrels."""

    PRUNE_ZERO_CALLER_DEAD_ALIAS = "PRUNE_ZERO_CALLER_DEAD_ALIAS"
    PRESERVE_SP38_FITNESS_OR_DEMAND_ALIAS = "PRESERVE_SP38_FITNESS_OR_DEMAND_ALIAS"
    MIGRATE_LIVE_SUPPLY_CALLERS_THEN_PRUNE = "MIGRATE_LIVE_SUPPLY_CALLERS_THEN_PRUNE"


ALL_DETOX_TRACK_KINDS: frozenset[SupplyPortDetoxTrackKind] = frozenset(
    SupplyPortDetoxTrackKind
)
ALL_FREEZE_DEFECT_KINDS: frozenset[PortDataclassFreezeDefectKind] = frozenset(
    PortDataclassFreezeDefectKind
)
ALL_REFLECTIVE_BYPASS_KINDS: frozenset[ReflectiveBypassKind] = frozenset(
    ReflectiveBypassKind
)
ALL_ASYNC_BLOCKING_KINDS: frozenset[AsyncBlockingIoKind] = frozenset(
    AsyncBlockingIoKind
)
ALL_ASYNC_REMEDIATION_MODES: frozenset[AsyncOffloadRemediationMode] = frozenset(
    AsyncOffloadRemediationMode
)
ALL_LEGACY_ALIAS_DISPOSITIONS: frozenset[LegacyPortAliasDisposition] = frozenset(
    LegacyPortAliasDisposition
)


def _require_field_name(field_name: object) -> str:
    if type(field_name) is not str or not field_name or field_name != field_name.strip():
        raise SupplyPortDetoxError("field_name must be a non-empty trimmed str")
    if _FORBIDDEN_TEXT_CHARS_RE.search(field_name) is not None:
        raise SupplyPortDetoxError(
            "field_name contains forbidden control or separator character"
        )
    return field_name


def validate_detox_non_bool_int(
    value: object,
    *,
    field_name: str,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    """Validate strict non-bool int inside [min_value, max_value] within PG_BIGINT bounds."""
    fname = _require_field_name(field_name)
    if isinstance(min_value, bool) or not isinstance(min_value, int):
        raise SupplyPortDetoxIntegerError("min_value must be a non-bool int")
    if isinstance(max_value, bool) or not isinstance(max_value, int):
        raise SupplyPortDetoxIntegerError("max_value must be a non-bool int")
    if min_value < PG_BIGINT_MIN or min_value > max_value or max_value > PG_BIGINT_MAX:
        raise SupplyPortDetoxIntegerError(
            f"Invalid integer bounds [{min_value}, {max_value}] for {fname}"
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplyPortDetoxIntegerError(
            f"{fname} must be a non-bool int; got {type(value).__name__}"
        )
    if value < min_value or value > max_value:
        raise SupplyPortDetoxIntegerError(
            f"{fname}={value} outside [{min_value}, {max_value}]"
        )
    return value


def validate_detox_strict_bool(value: object, *, field_name: str) -> bool:
    """Validate strict Python bool (rejecting 0/1 ints and strings)."""
    fname = _require_field_name(field_name)
    if not isinstance(value, bool):
        raise SupplyPortDetoxError(
            f"{fname} must be a strict bool; got {type(value).__name__}"
        )
    return value


def validate_detox_clean_text(
    value: object,
    *,
    field_name: str,
    min_len: int = 1,
    max_len: int = 256,
) -> str:
    """Validate non-blank trimmed text rejecting C0/DEL, NEL, BOM, and Unicode separators."""
    fname = _require_field_name(field_name)
    validate_detox_non_bool_int(min_len, field_name="min_len", min_value=0, max_value=4096)
    validate_detox_non_bool_int(max_len, field_name="max_len", min_value=min_len, max_value=4096)
    if type(value) is not str:
        raise SupplyPortDetoxError(
            f"{fname} must be a plain str; got {type(value).__name__}"
        )
    if _FORBIDDEN_TEXT_CHARS_RE.search(value) is not None:
        raise SupplyPortDetoxError(
            f"{fname} contains forbidden control or separator character"
        )
    if value != value.strip():
        raise SupplyPortDetoxError(
            f"{fname} must not have leading or trailing whitespace"
        )
    if min_len > 0 and not value:
        raise SupplyPortDetoxError(f"{fname} must be non-empty")
    if len(value) < min_len or len(value) > max_len:
        raise SupplyPortDetoxError(
            f"{fname} length {len(value)} outside [{min_len}, {max_len}]"
        )
    return value


def validate_detox_uuid_str(value: object, *, field_name: str) -> str:
    """Validate canonical lowercase hyphenated UUID string, wrapping stdlib ValueError."""
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=36, max_len=36)
    if raw != raw.lower():
        raise SupplyPortDetoxError(f"{field_name} must be lowercase canonical UUID")
    try:
        parsed = UUID(raw)
    except (ValueError, TypeError) as exc:
        raise SupplyPortDetoxError(f"{field_name} invalid UUID: {raw!r}") from exc
    if str(parsed) != raw:
        raise SupplyPortDetoxError(f"{field_name} must be canonical hyphenated UUID")
    return raw


def validate_detox_sha256_hex(value: object, *, field_name: str) -> str:
    """Validate canonical 64-char lowercase hexadecimal SHA-256 digest."""
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=64, max_len=64)
    if _SHA256_HEX_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} must be 64 lowercase hex chars")
    return raw


def validate_detox_wal_lsn_or_none(value: object, *, field_name: str) -> str | None:
    """Validate optional canonical uppercase PostgreSQL WAL-LSN string or None."""
    fname = _require_field_name(field_name)
    if value is None:
        return None
    raw = validate_detox_clean_text(value, field_name=fname, min_len=3, max_len=17)
    if _WAL_LSN_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{fname} must be canonical uppercase WAL-LSN")
    return raw


def validate_detox_str_tuple(
    values: object,
    *,
    field_name: str,
    min_items: int = 0,
    max_items: int = 256,
    item_max_len: int = 160,
    require_unique: bool = False,
) -> tuple[str, ...]:
    """Validate strict tuple of clean strings (sequence-before-loop, element-before-set)."""
    fname = _require_field_name(field_name)
    validate_detox_non_bool_int(min_items, field_name="min_items", min_value=0, max_value=MAX_DOMAIN_CARDINALITY)
    validate_detox_non_bool_int(max_items, field_name="max_items", min_value=min_items, max_value=MAX_DOMAIN_CARDINALITY)
    validate_detox_non_bool_int(item_max_len, field_name="item_max_len", min_value=1, max_value=1024)
    validate_detox_strict_bool(require_unique, field_name="require_unique")
    if not isinstance(values, tuple):
        raise SupplyPortDetoxError(
            f"{fname} must be a strict tuple of strings; got {type(values).__name__}"
        )
    if len(values) < min_items or len(values) > max_items:
        raise SupplyPortDetoxError(
            f"{fname} count {len(values)} outside [{min_items}, {max_items}]"
        )
    cleaned: list[str] = []
    for idx, item in enumerate(values):
        cleaned.append(
            validate_detox_clean_text(
                item,
                field_name=f"{fname}[{idx}]",
                min_len=1,
                max_len=item_max_len,
            )
        )
    if require_unique and len(set(cleaned)) != len(cleaned):
        raise SupplyPortDetoxError(f"{fname} contains duplicate elements")
    return tuple(cleaned)


def _require_enum(
    value: object,
    enum_cls: type[_EnumT],
    allowed: frozenset[_EnumT],
    *,
    field_name: str,
) -> _EnumT:
    fname = _require_field_name(field_name)
    if not isinstance(value, enum_cls) or value not in allowed:
        raise SupplyPortDetoxError(
            f"{fname} must be an allowed {enum_cls.__name__} member; got {value!r}"
        )
    return value


def _validate_rel_path(value: object, *, field_name: str) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=3, max_len=220)
    segments = raw.split("/")
    if (
        _REL_PATH_RE.fullmatch(raw) is None
        or raw.startswith("/")
        or raw.endswith("/")
        or "//" in raw
        or ".." in raw
        or "." in segments
    ):
        raise SupplyPortDetoxError(f"{field_name} must be a canonical repo-relative POSIX path")
    return raw


def _validate_shard(value: object, *, field_name: str) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=4, max_len=4)
    if _SHARD_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} must match SW-0..SW-6")
    return raw


def _validate_identifier(value: object, *, field_name: str, min_len: int = 1) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=min_len, max_len=160)
    if min_len == 0 and raw == "":
        return raw
    if _IDENTIFIER_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} contains illegal identifier characters")
    return raw


def _validate_py_symbol(value: object, *, field_name: str) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=1, max_len=160)
    if _PY_SYMBOL_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} must be a valid Python symbol identifier")
    return raw


def _validate_iso_utc(value: object, *, field_name: str) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=20, max_len=27)
    if _ISO_UTC_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} must be canonical ISO-8601 UTC Z timestamp")
    try:
        datetime.fromisoformat(raw)
    except ValueError as exc:
        raise SupplyPortDetoxError(
            f"{field_name} is not a calendar-valid ISO-8601 UTC timestamp: {raw!r}"
        ) from exc
    return raw


def _validate_billing_period(value: object, *, field_name: str) -> str:
    raw = validate_detox_clean_text(value, field_name=field_name, min_len=6, max_len=6)
    if _BILLING_PERIOD_RE.fullmatch(raw) is None:
        raise SupplyPortDetoxError(f"{field_name} must match YYYYMM (202001..209912)")
    return raw


@dataclass(frozen=True, slots=True)
class SupplyPortDetoxMethodSpec:
    """Frozen governance specification for one flagged Supply or Shared port method."""

    port_rel_path: str
    protocol_name: str
    method_name: str
    line_number: int
    detox_track: SupplyPortDetoxTrackKind
    is_async_contract: bool
    preserves_sp38_compat: bool
    replaces_json_object: bool
    target_dto_name: str
    owning_shard: str

    def __post_init__(self) -> None:
        _validate_rel_path(self.port_rel_path, field_name="port_rel_path")
        _validate_py_symbol(self.protocol_name, field_name="protocol_name")
        _validate_py_symbol(self.method_name, field_name="method_name")
        validate_detox_non_bool_int(
            self.line_number, field_name="line_number", min_value=1, max_value=MAX_PORT_LINE_NUMBER
        )
        track = _require_enum(
            self.detox_track,
            SupplyPortDetoxTrackKind,
            ALL_DETOX_TRACK_KINDS,
            field_name="detox_track",
        )
        validate_detox_strict_bool(self.is_async_contract, field_name="is_async_contract")
        preserves = validate_detox_strict_bool(
            self.preserves_sp38_compat, field_name="preserves_sp38_compat"
        )
        replaces = validate_detox_strict_bool(
            self.replaces_json_object, field_name="replaces_json_object"
        )
        _validate_py_symbol(self.target_dto_name, field_name="target_dto_name")
        _validate_shard(self.owning_shard, field_name="owning_shard")

        if track is SupplyPortDetoxTrackKind.TRACK_1_IMMEDIATE_TYPED_DTO:
            if preserves or not replaces:
                raise SupplyPortDetoxError(
                    "TRACK_1_IMMEDIATE_TYPED_DTO requires preserves_sp38_compat=False and replaces_json_object=True"
                )
        elif track is SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE:
            if not preserves:
                raise SupplyPortDetoxError(
                    "TRACK_2_SP38_COMPAT_COEXISTENCE requires preserves_sp38_compat=True"
                )
        elif track is SupplyPortDetoxTrackKind.TRACK_3_BARREL_AND_ALIAS_HYGIENE:
            if replaces:
                raise SupplyPortDetoxError(
                    "TRACK_3_BARREL_AND_ALIAS_HYGIENE must set replaces_json_object=False"
                )
        else:
            raise SupplyPortDetoxError(f"Unhandled detox_track: {track!r}")


@dataclass(frozen=True, slots=True)
class PortDataclassFreezeAuditRecord:
    """Frozen audit record for unfrozen port dataclasses and mutable list returns."""

    port_rel_path: str
    symbol_name: str
    line_number: int
    defect_kind: PortDataclassFreezeDefectKind
    requires_mapping_proxy_post_init: bool
    replaces_embedded_json_object: bool
    target_typed_field_type: str
    owning_shard: str

    def __post_init__(self) -> None:
        _validate_rel_path(self.port_rel_path, field_name="port_rel_path")
        _validate_py_symbol(self.symbol_name, field_name="symbol_name")
        validate_detox_non_bool_int(
            self.line_number, field_name="line_number", min_value=1, max_value=MAX_PORT_LINE_NUMBER
        )
        defect = _require_enum(
            self.defect_kind,
            PortDataclassFreezeDefectKind,
            ALL_FREEZE_DEFECT_KINDS,
            field_name="defect_kind",
        )
        req_proxy = validate_detox_strict_bool(
            self.requires_mapping_proxy_post_init,
            field_name="requires_mapping_proxy_post_init",
        )
        rep_jo = validate_detox_strict_bool(
            self.replaces_embedded_json_object,
            field_name="replaces_embedded_json_object",
        )
        validate_detox_clean_text(
            self.target_typed_field_type,
            field_name="target_typed_field_type",
            min_len=1,
            max_len=160,
        )
        _validate_shard(self.owning_shard, field_name="owning_shard")

        if defect is PortDataclassFreezeDefectKind.UNFROZEN_MAPPING_FIELD:
            if not req_proxy:
                raise SupplyPortDetoxError(
                    "UNFROZEN_MAPPING_FIELD requires requires_mapping_proxy_post_init=True"
                )
        elif defect is PortDataclassFreezeDefectKind.EMBEDDED_JSON_OBJECT_FIELD:
            if not rep_jo:
                raise SupplyPortDetoxError(
                    "EMBEDDED_JSON_OBJECT_FIELD requires replaces_embedded_json_object=True"
                )
        elif defect is PortDataclassFreezeDefectKind.MUTABLE_LIST_PORT_RETURN:
            if req_proxy or not rep_jo:
                raise SupplyPortDetoxError(
                    "MUTABLE_LIST_PORT_RETURN requires requires_mapping_proxy_post_init=False and replaces_embedded_json_object=True"
                )
        elif defect is PortDataclassFreezeDefectKind.STRATUM_BETA_VERTICAL_FIELD_LEAK:
            if req_proxy:
                raise SupplyPortDetoxError(
                    "STRATUM_BETA_VERTICAL_FIELD_LEAK does not use MappingProxyType remediation"
                )
        else:
            raise SupplyPortDetoxError(f"Unhandled defect_kind: {defect!r}")


@dataclass(frozen=True, slots=True)
class ReflectiveBypassAuditRecord:
    """Frozen audit record for reflective getattr/hasattr/_maybe_await/del sites."""

    source_rel_path: str
    enclosing_symbol: str
    line_number: int
    bypass_kind: ReflectiveBypassKind
    probed_attribute_name: str
    causes_live_pg16_silent_bypass: bool
    permitted_to_retain: bool
    canonical_port_replacement: str
    owning_shard: str

    def __post_init__(self) -> None:
        _validate_rel_path(self.source_rel_path, field_name="source_rel_path")
        _validate_py_symbol(self.enclosing_symbol, field_name="enclosing_symbol")
        validate_detox_non_bool_int(
            self.line_number, field_name="line_number", min_value=1, max_value=MAX_PORT_LINE_NUMBER
        )
        kind = _require_enum(
            self.bypass_kind,
            ReflectiveBypassKind,
            ALL_REFLECTIVE_BYPASS_KINDS,
            field_name="bypass_kind",
        )
        _validate_py_symbol(self.probed_attribute_name, field_name="probed_attribute_name")
        silent = validate_detox_strict_bool(
            self.causes_live_pg16_silent_bypass,
            field_name="causes_live_pg16_silent_bypass",
        )
        retain = validate_detox_strict_bool(
            self.permitted_to_retain, field_name="permitted_to_retain"
        )
        validate_detox_clean_text(
            self.canonical_port_replacement,
            field_name="canonical_port_replacement",
            min_len=1,
            max_len=200,
        )
        _validate_shard(self.owning_shard, field_name="owning_shard")

        if kind is ReflectiveBypassKind.PRESERVED_EPHEMERAL_SECRET_WIPE:
            if not retain or silent:
                raise SupplyReflectiveBypassViolationError(
                    "PRESERVED_EPHEMERAL_SECRET_WIPE requires permitted_to_retain=True and causes_live_pg16_silent_bypass=False"
                )
        elif kind in (
            ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            ReflectiveBypassKind.ADAPTER_METHOD_TYPO_NOOP,
        ):
            if retain or not silent:
                raise SupplyReflectiveBypassViolationError(
                    f"{kind.value} requires permitted_to_retain=False and causes_live_pg16_silent_bypass=True"
                )
        elif kind in (
            ReflectiveBypassKind.UNDECLARED_PROTOCOL_METHOD,
            ReflectiveBypassKind.SYNC_IN_ASYNC_REFLECTIVE_CALL,
            ReflectiveBypassKind.ROUTER_MAYBE_AWAIT_SHIM,
            ReflectiveBypassKind.ROUTER_UNTYPED_APP_STATE_HOOK,
            ReflectiveBypassKind.ENUM_HASATTR_VALUE_PROBE,
            ReflectiveBypassKind.PARAM_DROP_DELETE_STATEMENT,
        ):
            if retain:
                raise SupplyReflectiveBypassViolationError(
                    f"{kind.value} must never set permitted_to_retain=True"
                )
        else:
            raise SupplyReflectiveBypassViolationError(f"Unhandled bypass_kind: {kind!r}")


@dataclass(frozen=True, slots=True)
class AsyncBlockingIoAuditRecord:
    """Frozen audit record for blocking synchronous operations in async def & port Path leaks."""

    source_rel_path: str
    enclosing_async_symbol: str
    line_number: int
    blocking_kind: AsyncBlockingIoKind
    remediation_mode: AsyncOffloadRemediationMode
    preserves_sync_port_for_sp38: bool
    offloaded_or_async_verified: bool
    owning_shard: str

    def __post_init__(self) -> None:
        _validate_rel_path(self.source_rel_path, field_name="source_rel_path")
        _validate_py_symbol(
            self.enclosing_async_symbol, field_name="enclosing_async_symbol"
        )
        validate_detox_non_bool_int(
            self.line_number, field_name="line_number", min_value=1, max_value=MAX_PORT_LINE_NUMBER
        )
        b_kind = _require_enum(
            self.blocking_kind,
            AsyncBlockingIoKind,
            ALL_ASYNC_BLOCKING_KINDS,
            field_name="blocking_kind",
        )
        r_mode = _require_enum(
            self.remediation_mode,
            AsyncOffloadRemediationMode,
            ALL_ASYNC_REMEDIATION_MODES,
            field_name="remediation_mode",
        )
        preserves_sync = validate_detox_strict_bool(
            self.preserves_sync_port_for_sp38,
            field_name="preserves_sync_port_for_sp38",
        )
        validate_detox_strict_bool(
            self.offloaded_or_async_verified,
            field_name="offloaded_or_async_verified",
        )
        _validate_shard(self.owning_shard, field_name="owning_shard")

        if r_mode is AsyncOffloadRemediationMode.KEEP_SYNC_FOR_SP38_WRAP_CALLERS:
            if not preserves_sync:
                raise SupplyAsyncBlockingIoViolationError(
                    "KEEP_SYNC_FOR_SP38_WRAP_CALLERS requires preserves_sync_port_for_sp38=True"
                )
        elif r_mode in (
            AsyncOffloadRemediationMode.ASYNC_NATIVE_PORT_METHOD,
            AsyncOffloadRemediationMode.ASYNCIO_TO_THREAD_WRAPPER,
            AsyncOffloadRemediationMode.DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP,
            AsyncOffloadRemediationMode.EXTRACT_BEHIND_DRIVEN_PORT,
        ):
            if preserves_sync:
                raise SupplyAsyncBlockingIoViolationError(
                    f"{r_mode.value} requires preserves_sync_port_for_sp38=False"
                )
        else:
            raise SupplyAsyncBlockingIoViolationError(
                f"Unhandled remediation_mode: {r_mode!r}"
            )

        if b_kind is AsyncBlockingIoKind.UNBOUNDED_GATEWAY_CREATE_TASK:
            if r_mode is not AsyncOffloadRemediationMode.DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP:
                raise SupplyAsyncBlockingIoViolationError(
                    "UNBOUNDED_GATEWAY_CREATE_TASK must remediate via DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP"
                )
        elif b_kind is AsyncBlockingIoKind.SYNC_NETWORK_OR_ARM_HTTP:
            if r_mode not in (
                AsyncOffloadRemediationMode.ASYNC_NATIVE_PORT_METHOD,
                AsyncOffloadRemediationMode.ASYNCIO_TO_THREAD_WRAPPER,
            ):
                raise SupplyAsyncBlockingIoViolationError(
                    "SYNC_NETWORK_OR_ARM_HTTP requires ASYNC_NATIVE_PORT_METHOD or ASYNCIO_TO_THREAD_WRAPPER"
                )
        elif b_kind is AsyncBlockingIoKind.CONCRETE_PATH_PORT_LEAK:
            if r_mode not in (
                AsyncOffloadRemediationMode.EXTRACT_BEHIND_DRIVEN_PORT,
                AsyncOffloadRemediationMode.KEEP_SYNC_FOR_SP38_WRAP_CALLERS,
            ):
                raise SupplyAsyncBlockingIoViolationError(
                    "CONCRETE_PATH_PORT_LEAK requires EXTRACT_BEHIND_DRIVEN_PORT or KEEP_SYNC_FOR_SP38_WRAP_CALLERS"
                )
        elif b_kind in (
            AsyncBlockingIoKind.SYNC_DISK_IO_DIRECT_OR_1HOP,
            AsyncBlockingIoKind.SYNC_CPU_COMPRESSION_OR_XML,
            AsyncBlockingIoKind.SYNC_STATIONERY_PREVIEW_OR_DOCX,
            AsyncBlockingIoKind.SYNC_IN_ASYNC_PORT_CALL,
        ):
            if r_mode is AsyncOffloadRemediationMode.DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP:
                raise SupplyAsyncBlockingIoViolationError(
                    f"{b_kind.value} cannot use DURABLE_PG_QUEUE_PLUS_ARM_WAKEUP"
                )
        else:
            raise SupplyAsyncBlockingIoViolationError(
                f"Unhandled blocking_kind: {b_kind!r}"
            )


@dataclass(frozen=True, slots=True)
class LegacyPortAliasAuditRecord:
    """Frozen audit record governing pruning vs. SP-38 preservation of legacy port aliases."""

    port_rel_path: str
    alias_name: str
    canonical_symbol_name: str
    external_caller_count: int
    disposition: LegacyPortAliasDisposition
    referenced_by_readonly_fitness_or_demand: bool
    owning_shard: str

    def __post_init__(self) -> None:
        _validate_rel_path(self.port_rel_path, field_name="port_rel_path")
        alias = _validate_py_symbol(self.alias_name, field_name="alias_name")
        canon = _validate_py_symbol(
            self.canonical_symbol_name, field_name="canonical_symbol_name"
        )
        if alias == canon:
            raise SupplyPortDetoxError("alias_name must differ from canonical_symbol_name")
        callers = validate_detox_non_bool_int(
            self.external_caller_count,
            field_name="external_caller_count",
            min_value=0,
            max_value=MAX_EXTERNAL_CALLER_COUNT,
        )
        disp = _require_enum(
            self.disposition,
            LegacyPortAliasDisposition,
            ALL_LEGACY_ALIAS_DISPOSITIONS,
            field_name="disposition",
        )
        ro_ref = validate_detox_strict_bool(
            self.referenced_by_readonly_fitness_or_demand,
            field_name="referenced_by_readonly_fitness_or_demand",
        )
        _validate_shard(self.owning_shard, field_name="owning_shard")

        if disp is LegacyPortAliasDisposition.PRUNE_ZERO_CALLER_DEAD_ALIAS:
            if callers != 0 or ro_ref:
                raise SupplyPortDetoxError(
                    "PRUNE_ZERO_CALLER_DEAD_ALIAS requires external_caller_count=0 and referenced_by_readonly_fitness_or_demand=False"
                )
        elif disp is LegacyPortAliasDisposition.PRESERVE_SP38_FITNESS_OR_DEMAND_ALIAS:
            if callers < 1 or not ro_ref:
                raise SupplyPortDetoxError(
                    "PRESERVE_SP38_FITNESS_OR_DEMAND_ALIAS requires external_caller_count>=1 and referenced_by_readonly_fitness_or_demand=True"
                )
        elif disp is LegacyPortAliasDisposition.MIGRATE_LIVE_SUPPLY_CALLERS_THEN_PRUNE:
            if callers < 1 or ro_ref:
                raise SupplyPortDetoxError(
                    "MIGRATE_LIVE_SUPPLY_CALLERS_THEN_PRUNE requires external_caller_count>=1 and referenced_by_readonly_fitness_or_demand=False"
                )
        else:
            raise SupplyPortDetoxError(f"Unhandled legacy alias disposition: {disp!r}")


@dataclass(frozen=True, slots=True)
class FinOpsBudgetStateDto:
    """Typed frozen FinOps budget state replacing JsonObject on TenantGovernanceRepositoryPort."""

    tenant_id: str
    billing_period_yyyymm: str
    monthly_ceiling_micro_inr: int
    mtd_settled_spend_micro_inr: int
    remaining_budget_micro_inr: int
    utilization_bps: int
    soft_warn_threshold_bps: int
    soft_warn_reached: bool
    hard_ceiling_breached: bool
    is_topup_required: bool
    captured_at_utc: str

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        _validate_billing_period(
            self.billing_period_yyyymm, field_name="billing_period_yyyymm"
        )
        ceiling = validate_detox_non_bool_int(
            self.monthly_ceiling_micro_inr,
            field_name="monthly_ceiling_micro_inr",
            min_value=1,
            max_value=PG_BIGINT_MAX,
        )
        spend = validate_detox_non_bool_int(
            self.mtd_settled_spend_micro_inr,
            field_name="mtd_settled_spend_micro_inr",
            min_value=0,
            max_value=PG_BIGINT_MAX,
        )
        remaining = validate_detox_non_bool_int(
            self.remaining_budget_micro_inr,
            field_name="remaining_budget_micro_inr",
            min_value=0,
            max_value=PG_BIGINT_MAX,
        )
        util_bps = validate_detox_non_bool_int(
            self.utilization_bps,
            field_name="utilization_bps",
            min_value=0,
            max_value=FINOPS_MAX_UTILIZATION_BPS,
        )
        warn_bps = validate_detox_non_bool_int(
            self.soft_warn_threshold_bps,
            field_name="soft_warn_threshold_bps",
            min_value=1,
            max_value=FINOPS_BASIS_POINTS_SCALE,
        )
        soft_warn = validate_detox_strict_bool(
            self.soft_warn_reached, field_name="soft_warn_reached"
        )
        hard_breach = validate_detox_strict_bool(
            self.hard_ceiling_breached, field_name="hard_ceiling_breached"
        )
        topup_req = validate_detox_strict_bool(
            self.is_topup_required, field_name="is_topup_required"
        )
        _validate_iso_utc(self.captured_at_utc, field_name="captured_at_utc")

        expected_remaining = ceiling - spend if ceiling > spend else 0
        if remaining != expected_remaining:
            raise SupplyPortDetoxError(
                f"remaining_budget_micro_inr={remaining} != expected {expected_remaining}"
            )
        expected_bps = min(
            (spend * FINOPS_BASIS_POINTS_SCALE) // ceiling,
            FINOPS_MAX_UTILIZATION_BPS,
        )
        if util_bps != expected_bps:
            raise SupplyPortDetoxError(
                f"utilization_bps={util_bps} != expected {expected_bps}"
            )
        if soft_warn != (util_bps >= warn_bps):
            raise SupplyPortDetoxError("soft_warn_reached disagrees with utilization_bps")
        if hard_breach != (spend >= ceiling):
            raise SupplyPortDetoxError(
                "hard_ceiling_breached disagrees with mtd_settled_spend_micro_inr >= monthly_ceiling_micro_inr"
            )
        if topup_req != hard_breach:
            raise SupplyPortDetoxError(
                "is_topup_required must strictly equal hard_ceiling_breached"
            )


@dataclass(frozen=True, slots=True)
class FinOpsTopupReceiptDto:
    """Typed frozen FinOps ceiling top-up receipt replacing JsonObject."""

    tenant_id: str
    billing_period_yyyymm: str
    previous_ceiling_micro_inr: int
    new_monthly_ceiling_micro_inr: int
    delta_micro_inr: int
    actor_oid: str
    worm_event_id: str
    reason: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        _validate_billing_period(
            self.billing_period_yyyymm, field_name="billing_period_yyyymm"
        )
        prev_c = validate_detox_non_bool_int(
            self.previous_ceiling_micro_inr,
            field_name="previous_ceiling_micro_inr",
            min_value=0,
            max_value=PG_BIGINT_MAX - 1,
        )
        new_c = validate_detox_non_bool_int(
            self.new_monthly_ceiling_micro_inr,
            field_name="new_monthly_ceiling_micro_inr",
            min_value=1,
            max_value=PG_BIGINT_MAX,
        )
        delta = validate_detox_non_bool_int(
            self.delta_micro_inr,
            field_name="delta_micro_inr",
            min_value=1,
            max_value=PG_BIGINT_MAX,
        )
        if new_c <= prev_c or delta != (new_c - prev_c):
            raise SupplyPortDetoxError(
                "new_monthly_ceiling_micro_inr must exceed previous_ceiling_micro_inr by exact delta_micro_inr"
            )
        validate_detox_uuid_str(self.actor_oid, field_name="actor_oid")
        validate_detox_uuid_str(self.worm_event_id, field_name="worm_event_id")
        validate_detox_clean_text(self.reason, field_name="reason", min_len=3, max_len=300)
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class FinOpsRetailCalibrationReceiptDto:
    """Typed frozen FinOps retail-meter calibration receipt replacing JsonObject."""

    tenant_id: str
    billing_period_yyyymm: str
    version_number: int
    calibrated_meter_count: int
    calibration_payload_sha256: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        _validate_billing_period(
            self.billing_period_yyyymm, field_name="billing_period_yyyymm"
        )
        validate_detox_non_bool_int(
            self.version_number, field_name="version_number", min_value=1, max_value=1_000_000
        )
        validate_detox_non_bool_int(
            self.calibrated_meter_count,
            field_name="calibrated_meter_count",
            min_value=1,
            max_value=10_000,
        )
        validate_detox_sha256_hex(
            self.calibration_payload_sha256, field_name="calibration_payload_sha256"
        )
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class StudioOverviewDto:
    """Typed frozen Catalog Studio overview replacing JsonObject on studio ports."""

    tenant_id: str
    active_epoch_code: str | None
    compiled_family_count: int
    pending_overlay_count: int
    pending_safety_countersign_count: int
    open_feedback_note_count: int
    manual_quote_draft_count: int
    roster_member_count: int
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        if self.active_epoch_code is not None:
            _validate_identifier(self.active_epoch_code, field_name="active_epoch_code")
        for fname, val in (
            ("compiled_family_count", self.compiled_family_count),
            ("pending_overlay_count", self.pending_overlay_count),
            ("pending_safety_countersign_count", self.pending_safety_countersign_count),
            ("open_feedback_note_count", self.open_feedback_note_count),
            ("manual_quote_draft_count", self.manual_quote_draft_count),
            ("roster_member_count", self.roster_member_count),
        ):
            validate_detox_non_bool_int(val, field_name=fname, min_value=0, max_value=PG_BIGINT_MAX)
        if self.pending_safety_countersign_count > self.pending_overlay_count:
            raise SupplyPortDetoxError(
                "pending_safety_countersign_count cannot exceed pending_overlay_count"
            )
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class ThreeLaneEpochTransitionReceiptDto:
    """Typed frozen three-lane epoch promotion or emergency-brake receipt."""

    tenant_id: str
    transition_id: str
    lane_code: str
    from_epoch_code: str | None
    to_epoch_code: str
    emergency_brake_engaged: bool
    actor_oid: str
    worm_event_id: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        validate_detox_uuid_str(self.transition_id, field_name="transition_id")
        lane = validate_detox_clean_text(self.lane_code, field_name="lane_code", min_len=1, max_len=64)
        if lane not in _LANE_CODE_VALUES:
            raise SupplyPortDetoxError(f"Unsupported lane_code: {lane!r}")
        if self.from_epoch_code is not None:
            _validate_identifier(self.from_epoch_code, field_name="from_epoch_code")
        _validate_identifier(self.to_epoch_code, field_name="to_epoch_code")
        if self.from_epoch_code is not None and self.from_epoch_code == self.to_epoch_code:
            raise SupplyPortDetoxError(
                "from_epoch_code must differ from to_epoch_code"
            )
        validate_detox_strict_bool(
            self.emergency_brake_engaged, field_name="emergency_brake_engaged"
        )
        validate_detox_uuid_str(self.actor_oid, field_name="actor_oid")
        validate_detox_uuid_str(self.worm_event_id, field_name="worm_event_id")
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class WarmRingRollbackOutcomeDto:
    """Typed frozen warm-ring epoch rollback outcome replacing tuple[int, JsonObject]."""

    tenant_id: str
    target_epoch_id: str
    http_status_code: int
    rollback_applied: bool
    emergency_safety_brake: bool
    actor_oid: str
    reason: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        _validate_identifier(self.target_epoch_id, field_name="target_epoch_id")
        code = validate_detox_non_bool_int(
            self.http_status_code, field_name="http_status_code", min_value=200, max_value=599
        )
        if code not in _HTTP_ROLLBACK_STATUS_CODES:
            raise SupplyPortDetoxError(f"Unsupported rollback http_status_code: {code}")
        applied = validate_detox_strict_bool(
            self.rollback_applied, field_name="rollback_applied"
        )
        if applied != (code == 200):
            raise SupplyPortDetoxError(
                "rollback_applied must be True iff http_status_code == 200"
            )
        validate_detox_strict_bool(
            self.emergency_safety_brake, field_name="emergency_safety_brake"
        )
        validate_detox_uuid_str(self.actor_oid, field_name="actor_oid")
        validate_detox_clean_text(self.reason, field_name="reason", min_len=3, max_len=300)
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class OpenValidityRecallQuoteDto:
    """Typed frozen element DTO replacing mutable list[JsonObject] on recall radar port."""

    tenant_id: str
    quote_id: str
    family_code: str
    sealed_epoch_code: str
    recalled_epoch_code: str
    quote_valid_until_utc: str
    requires_immediate_recall_notice: bool

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        validate_detox_uuid_str(self.quote_id, field_name="quote_id")
        _validate_identifier(self.family_code, field_name="family_code")
        _validate_identifier(self.sealed_epoch_code, field_name="sealed_epoch_code")
        _validate_identifier(self.recalled_epoch_code, field_name="recalled_epoch_code")
        _validate_iso_utc(self.quote_valid_until_utc, field_name="quote_valid_until_utc")
        validate_detox_strict_bool(
            self.requires_immediate_recall_notice,
            field_name="requires_immediate_recall_notice",
        )


@dataclass(frozen=True, slots=True)
class ReducedDomainProjectionDto:
    """Typed frozen slot-domain projection replacing JsonObject on CompiledFamilyExplorerDetail."""

    slot_key: str
    canonical_value_tokens: tuple[str, ...]
    domain_cardinality: int
    is_closed_enumeration: bool
    primary_anchor_sha256: str | None = None

    def __post_init__(self) -> None:
        _validate_identifier(self.slot_key, field_name="slot_key")
        tokens = validate_detox_str_tuple(
            self.canonical_value_tokens,
            field_name="canonical_value_tokens",
            min_items=0,
            max_items=MAX_DOMAIN_CARDINALITY,
            require_unique=True,
        )
        card = validate_detox_non_bool_int(
            self.domain_cardinality,
            field_name="domain_cardinality",
            min_value=0,
            max_value=MAX_DOMAIN_CARDINALITY,
        )
        if card != len(tokens):
            raise SupplyPortDetoxError(
                f"domain_cardinality={card} != len(canonical_value_tokens)={len(tokens)}"
            )
        closed = validate_detox_strict_bool(
            self.is_closed_enumeration, field_name="is_closed_enumeration"
        )
        if closed and card == 0:
            raise SupplyPortDetoxError(
                "Closed enumeration slot must have domain_cardinality >= 1"
            )
        if self.primary_anchor_sha256 is not None:
            validate_detox_sha256_hex(
                self.primary_anchor_sha256, field_name="primary_anchor_sha256"
            )


@dataclass(frozen=True, slots=True)
class SourceSliceRefDto:
    """Typed frozen slice reference replacing tuple[JsonObject, ...] on CompiledFamilyExplorerDetail."""

    slice_id: str
    artifact_id: str
    family_code: str
    variant_partition_key: str
    page_start_index: int
    page_end_index: int
    bundle_sha256: str

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.slice_id, field_name="slice_id")
        validate_detox_uuid_str(self.artifact_id, field_name="artifact_id")
        _validate_identifier(self.family_code, field_name="family_code")
        _validate_identifier(self.variant_partition_key, field_name="variant_partition_key")
        p_start = validate_detox_non_bool_int(
            self.page_start_index, field_name="page_start_index", min_value=1, max_value=MAX_PAGE_INDEX
        )
        p_end = validate_detox_non_bool_int(
            self.page_end_index, field_name="page_end_index", min_value=1, max_value=MAX_PAGE_INDEX
        )
        if p_end < p_start:
            raise SupplyPortDetoxError(
                f"page_end_index={p_end} < page_start_index={p_start}"
            )
        validate_detox_sha256_hex(self.bundle_sha256, field_name="bundle_sha256")


@dataclass(frozen=True, slots=True)
class TenantOnboardingReceiptDto:
    """Typed frozen tenant onboarding receipt replacing JsonObject on TenantGovernance ports."""

    tenant_id: str
    tenant_slug: str
    bound_vertical_pack_count: int
    initial_epoch_code: str
    active_notary_key_id: str
    is_new_tenant: bool
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        _validate_identifier(self.tenant_slug, field_name="tenant_slug")
        validate_detox_non_bool_int(
            self.bound_vertical_pack_count,
            field_name="bound_vertical_pack_count",
            min_value=1,
            max_value=100,
        )
        _validate_identifier(self.initial_epoch_code, field_name="initial_epoch_code")
        _validate_identifier(self.active_notary_key_id, field_name="active_notary_key_id")
        validate_detox_strict_bool(self.is_new_tenant, field_name="is_new_tenant")
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class BandBPolicyUpsertReceiptDto:
    """Typed frozen Band-B policy upsert receipt replacing JsonObject."""

    tenant_id: str
    policy_id: str
    policy_domain: str
    policy_version: int
    payload_sha256: str
    actor_oid: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        validate_detox_uuid_str(self.policy_id, field_name="policy_id")
        _validate_identifier(self.policy_domain, field_name="policy_domain")
        validate_detox_non_bool_int(
            self.policy_version, field_name="policy_version", min_value=1, max_value=1_000_000
        )
        validate_detox_sha256_hex(self.payload_sha256, field_name="payload_sha256")
        validate_detox_uuid_str(self.actor_oid, field_name="actor_oid")
        validate_detox_wal_lsn_or_none(
            self.committed_wal_lsn, field_name="committed_wal_lsn"
        )


@dataclass(frozen=True, slots=True)
class ModelResidencyBulkheadSelfTestDto:
    """Typed frozen self-test outcome for companion CatalogModelResidencyInspectionPort."""

    tenant_id: str
    passed: bool
    global_standard_confidential_blocked: bool
    global_block_reason: str
    supply_touching_demand_75pct_pool_blocked: bool
    demand_touching_supply_25pct_pool_blocked: bool
    critic_diversity_tier: str
    demand_critic_diversity_tier: str
    demand_live_verified_slots: tuple[str, ...]
    sealed_embedding_space_id: str
    all_india_regional_standard: bool
    binding_count: int

    def __post_init__(self) -> None:
        validate_detox_uuid_str(self.tenant_id, field_name="tenant_id")
        passed_flag = validate_detox_strict_bool(self.passed, field_name="passed")
        glob_blk = validate_detox_strict_bool(
            self.global_standard_confidential_blocked,
            field_name="global_standard_confidential_blocked",
        )
        block_reason = validate_detox_clean_text(
            self.global_block_reason,
            field_name="global_block_reason",
            min_len=0,
            max_len=300,
        )
        if glob_blk != bool(block_reason):
            raise SupplyPortDetoxError(
                "global_block_reason must be non-empty iff global_standard_confidential_blocked=True"
            )
        sup_blk = validate_detox_strict_bool(
            self.supply_touching_demand_75pct_pool_blocked,
            field_name="supply_touching_demand_75pct_pool_blocked",
        )
        dem_blk = validate_detox_strict_bool(
            self.demand_touching_supply_25pct_pool_blocked,
            field_name="demand_touching_supply_25pct_pool_blocked",
        )
        _validate_identifier(self.critic_diversity_tier, field_name="critic_diversity_tier")
        _validate_identifier(
            self.demand_critic_diversity_tier, field_name="demand_critic_diversity_tier"
        )
        slots = validate_detox_str_tuple(
            self.demand_live_verified_slots,
            field_name="demand_live_verified_slots",
            min_items=1,
            max_items=64,
            require_unique=True,
        )
        _validate_identifier(
            self.sealed_embedding_space_id, field_name="sealed_embedding_space_id"
        )
        india_ok = validate_detox_strict_bool(
            self.all_india_regional_standard,
            field_name="all_india_regional_standard",
        )
        b_count = validate_detox_non_bool_int(
            self.binding_count, field_name="binding_count", min_value=1, max_value=MAX_BINDING_COUNT
        )
        if b_count < len(slots):
            raise SupplyPortDetoxError(
                f"binding_count={b_count} cannot be less than len(demand_live_verified_slots)={len(slots)}"
            )
        expected_passed = glob_blk and sup_blk and dem_blk and india_ok
        if passed_flag != expected_passed:
            raise SupplyPortDetoxError(
                "passed must strictly equal conjunction of all 4 residency and pool bulkhead guards"
            )


def validate_port_detox_method_spec(
    spec: SupplyPortDetoxMethodSpec,
) -> SupplyPortDetoxMethodSpec:
    """Entrypoint validator confirming a valid SupplyPortDetoxMethodSpec instance."""
    if not isinstance(spec, SupplyPortDetoxMethodSpec):
        raise SupplyPortDetoxError(
            f"Expected SupplyPortDetoxMethodSpec; got {type(spec).__name__}"
        )
    return spec


def compute_finops_budget_state(
    *,
    tenant_id: str,
    billing_period_yyyymm: str,
    monthly_ceiling_micro_inr: int,
    mtd_settled_spend_micro_inr: int,
    captured_at_utc: str,
    soft_warn_threshold_bps: int = 8000,
) -> FinOpsBudgetStateDto:
    """Compute exact integer micro-INR FinOps budget state with zero binary float."""
    validate_detox_uuid_str(tenant_id, field_name="tenant_id")
    _validate_billing_period(billing_period_yyyymm, field_name="billing_period_yyyymm")
    ceiling = validate_detox_non_bool_int(
        monthly_ceiling_micro_inr,
        field_name="monthly_ceiling_micro_inr",
        min_value=1,
        max_value=PG_BIGINT_MAX,
    )
    spend = validate_detox_non_bool_int(
        mtd_settled_spend_micro_inr,
        field_name="mtd_settled_spend_micro_inr",
        min_value=0,
        max_value=PG_BIGINT_MAX,
    )
    warn_bps = validate_detox_non_bool_int(
        soft_warn_threshold_bps,
        field_name="soft_warn_threshold_bps",
        min_value=1,
        max_value=FINOPS_BASIS_POINTS_SCALE,
    )
    _validate_iso_utc(captured_at_utc, field_name="captured_at_utc")

    remaining = ceiling - spend if ceiling > spend else 0
    util_bps = min(
        (spend * FINOPS_BASIS_POINTS_SCALE) // ceiling,
        FINOPS_MAX_UTILIZATION_BPS,
    )
    hard_breached = spend >= ceiling
    return FinOpsBudgetStateDto(
        tenant_id=tenant_id,
        billing_period_yyyymm=billing_period_yyyymm,
        monthly_ceiling_micro_inr=ceiling,
        mtd_settled_spend_micro_inr=spend,
        remaining_budget_micro_inr=remaining,
        utilization_bps=util_bps,
        soft_warn_threshold_bps=warn_bps,
        soft_warn_reached=util_bps >= warn_bps,
        hard_ceiling_breached=hard_breached,
        is_topup_required=hard_breached,
        captured_at_utc=captured_at_utc,
    )


def assert_zero_prohibited_reflective_bypasses(
    records: tuple[ReflectiveBypassAuditRecord, ...],
) -> tuple[ReflectiveBypassAuditRecord, ...]:
    """Verify non-empty audited reflective/del records are strictly authorized secret wipes."""
    if not isinstance(records, tuple):
        raise SupplyReflectiveBypassViolationError(
            f"records must be a tuple; got {type(records).__name__}"
        )
    if not records:
        raise SupplyReflectiveBypassViolationError(
            "records must be non-empty (zero vacuous PASS)"
        )
    for idx, rec in enumerate(records):
        if not isinstance(rec, ReflectiveBypassAuditRecord):
            raise SupplyReflectiveBypassViolationError(
                f"records[{idx}] must be ReflectiveBypassAuditRecord"
            )
    offenders = tuple(rec for rec in records if not rec.permitted_to_retain)
    if offenders:
        first = offenders[0]
        raise SupplyReflectiveBypassViolationError(
            f"Prohibited reflective bypass at {first.source_rel_path}:{first.line_number} "
            f"({first.bypass_kind.value} -> {first.probed_attribute_name})"
        )
    return records


def assert_zero_unoffloaded_async_blocking_io(
    records: tuple[AsyncBlockingIoAuditRecord, ...],
) -> tuple[AsyncBlockingIoAuditRecord, ...]:
    """Verify non-empty audited async blocking-I/O and Path-leak sites are 100% remediated."""
    if not isinstance(records, tuple):
        raise SupplyAsyncBlockingIoViolationError(
            f"records must be a tuple; got {type(records).__name__}"
        )
    if not records:
        raise SupplyAsyncBlockingIoViolationError(
            "records must be non-empty (zero vacuous PASS)"
        )
    for idx, rec in enumerate(records):
        if not isinstance(rec, AsyncBlockingIoAuditRecord):
            raise SupplyAsyncBlockingIoViolationError(
                f"records[{idx}] must be AsyncBlockingIoAuditRecord"
            )
    unremediated = tuple(
        rec for rec in records if not rec.offloaded_or_async_verified
    )
    if unremediated:
        first = unremediated[0]
        raise SupplyAsyncBlockingIoViolationError(
            f"Unoffloaded blocking call at {first.source_rel_path}:{first.line_number} "
            f"({first.blocking_kind.value})"
        )
    return records


def assert_sp38_compatibility_fence_preserved(
    specs: tuple[SupplyPortDetoxMethodSpec, ...],
    aliases: tuple[LegacyPortAliasAuditRecord, ...],
) -> None:
    """Verify all 6 read-only fitness and Demand compatibility fences stay intact with zero duplicates."""
    if not isinstance(specs, tuple):
        raise SupplyPortDetoxError(f"specs must be tuple; got {type(specs).__name__}")
    for idx, spec in enumerate(specs):
        if not isinstance(spec, SupplyPortDetoxMethodSpec):
            raise SupplyPortDetoxError(
                f"specs[{idx}] must be SupplyPortDetoxMethodSpec"
            )
    if not isinstance(aliases, tuple):
        raise SupplyPortDetoxError(f"aliases must be tuple; got {type(aliases).__name__}")
    for idx, alias in enumerate(aliases):
        if not isinstance(alias, LegacyPortAliasAuditRecord):
            raise SupplyPortDetoxError(
                f"aliases[{idx}] must be LegacyPortAliasAuditRecord"
            )

    seen_spec_keys: set[tuple[str, str]] = set()
    protected_seen: set[tuple[str, str]] = set()
    for spec in specs:
        key = (spec.protocol_name, spec.method_name)
        if key in seen_spec_keys:
            raise SupplyPortDetoxError(
                f"Duplicate method spec for {spec.protocol_name}.{spec.method_name}"
            )
        seen_spec_keys.add(key)
        if key in _REQUIRED_SP38_COMPAT_METHODS:
            if not spec.preserves_sp38_compat:
                raise SupplyPortDetoxError(
                    f"Compatibility fence breached on {spec.protocol_name}.{spec.method_name}"
                )
            protected_seen.add(key)

    missing_methods = _REQUIRED_SP38_COMPAT_METHODS - protected_seen
    if missing_methods:
        raise SupplyPortDetoxError(
            f"Missing protected compatibility method specs: {sorted(missing_methods)}"
        )

    seen_alias_names: set[str] = set()
    preserved_aliases: set[str] = set()
    for alias in aliases:
        if alias.alias_name in seen_alias_names:
            raise SupplyPortDetoxError(
                f"Duplicate legacy alias audit record: {alias.alias_name}"
            )
        seen_alias_names.add(alias.alias_name)
        if alias.alias_name in _REQUIRED_SP38_PRESERVED_ALIASES:
            if alias.disposition is not LegacyPortAliasDisposition.PRESERVE_SP38_FITNESS_OR_DEMAND_ALIAS:
                raise SupplyPortDetoxError(
                    f"Required read-only/Demand alias must be preserved: {alias.alias_name}"
                )
            preserved_aliases.add(alias.alias_name)

    missing_aliases = _REQUIRED_SP38_PRESERVED_ALIASES - preserved_aliases
    if missing_aliases:
        raise SupplyPortDetoxError(
            f"Missing preserved read-only/Demand aliases: {sorted(missing_aliases)}"
        )


def build_canonical_sp38_fence_method_specs() -> tuple[SupplyPortDetoxMethodSpec, ...]:
    """Return canonical frozen specs for all 6 read-only fitness & Demand method fences.

    Note: `src/core/ports/driven/pdf_sandbox_ports.py` is additionally locked whole-file
    byte-stable under Fence #6 (`test_ca05`) and therefore carries zero method mutations.
    """
    return (
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/corpus_triage_ports.py",
            protocol_name="CorpusTriageRepositoryPort",
            method_name="read_family_epochs_unlocked",
            line_number=110,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=True,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="MappingProxyType_str_int",
            owning_shard="SW-0",
        ),
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/unit_of_work_and_security_ports.py",
            protocol_name="NormativeStandardsPackPort",
            method_name="load_physics_and_lexicon_pack",
            line_number=109,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=False,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="SignedVerticalPackEnvelope",
            owning_shard="SW-0",
        ),
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/catalog_domain_repository_ports.py",
            protocol_name="TenantGovernanceRepositoryPort",
            method_name="get_finops_budget_state",
            line_number=377,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=True,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="FinOpsBudgetStateDto",
            owning_shard="SW-0",
        ),
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/guild_specialist_ports.py",
            protocol_name="CatalogModelSlotRouterPort",
            method_name="resolve_verified_slot_binding",
            line_number=74,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=True,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="CatalogModelResidencyInspectionPort",
            owning_shard="SW-0",
        ),
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/proposal_template_ports.py",
            protocol_name="OpenXmlTemplateSanitizerPort",
            method_name="sanitize_and_coalesce_template",
            line_number=65,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=False,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="TemplateSanitizationVerdict",
            owning_shard="SW-0",
        ),
        SupplyPortDetoxMethodSpec(
            port_rel_path="src/core/ports/driven/slice_extractor_ports.py",
            protocol_name="CatalogSliceExtractorPort",
            method_name="extract_slice_domain_ir",
            line_number=145,
            detox_track=SupplyPortDetoxTrackKind.TRACK_2_SP38_COMPAT_COEXISTENCE,
            is_async_contract=True,
            preserves_sp38_compat=True,
            replaces_json_object=False,
            target_dto_name="ExtractedSliceDomainBundle",
            owning_shard="SW-0",
        ),
    )


def build_canonical_unfrozen_dataclass_audit_records() -> tuple[PortDataclassFreezeAuditRecord, ...]:
    """Return canonical audit records for the 4 unfrozen Supply port dataclasses."""
    return (
        PortDataclassFreezeAuditRecord(
            port_rel_path="src/core/ports/driven/guild_specialist_ports.py",
            symbol_name="UnifiedSliceCompilationOutput",
            line_number=53,
            defect_kind=PortDataclassFreezeDefectKind.UNFROZEN_MAPPING_FIELD,
            requires_mapping_proxy_post_init=True,
            replaces_embedded_json_object=False,
            target_typed_field_type="MappingProxyType[str, EscapeRuleMetadata]",
            owning_shard="SW-0",
        ),
        PortDataclassFreezeAuditRecord(
            port_rel_path="src/core/ports/driven/slice_extractor_ports.py",
            symbol_name="CompiledFamilyExplorerDetail",
            line_number=246,
            defect_kind=PortDataclassFreezeDefectKind.UNFROZEN_MAPPING_FIELD,
            requires_mapping_proxy_post_init=True,
            replaces_embedded_json_object=True,
            target_typed_field_type="MappingProxyType[str, ReducedDomainProjectionDto]",
            owning_shard="SW-0",
        ),
        PortDataclassFreezeAuditRecord(
            port_rel_path="src/core/ports/driven/slice_extractor_ports.py",
            symbol_name="ExtractedSliceDomainBundle",
            line_number=82,
            defect_kind=PortDataclassFreezeDefectKind.EMBEDDED_JSON_OBJECT_FIELD,
            requires_mapping_proxy_post_init=False,
            replaces_embedded_json_object=True,
            target_typed_field_type="tuple[CompiledSafetyDrgBundle, ...]",
            owning_shard="SW-0",
        ),
        PortDataclassFreezeAuditRecord(
            port_rel_path="src/core/ports/driven/catalog_domain_repository_ports.py",
            symbol_name="HydrotestDivisorQueueItem",
            line_number=37,
            defect_kind=PortDataclassFreezeDefectKind.EMBEDDED_JSON_OBJECT_FIELD,
            requires_mapping_proxy_post_init=False,
            replaces_embedded_json_object=True,
            target_typed_field_type="SpatialProvenanceRef | None",
            owning_shard="SW-0",
        ),
    )


def build_canonical_live_pg16_bypass_audit_records() -> tuple[ReflectiveBypassAuditRecord, ...]:
    """Return canonical audit records for all 15 unimplemented live PG16 / adapter bypass attrs (16 sites)."""
    return (
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.transition_notary_key_state",
            line_number=1009,
            bypass_kind=ReflectiveBypassKind.ADAPTER_METHOD_TYPO_NOOP,
            probed_attribute_name="transition_key_state",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="CartridgeBundleArchivePort.transition_notary_key_state_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/epoch_release_use_case.py",
            enclosing_symbol="EpochReleaseUseCase.seal_baseline_epoch",
            line_number=1311,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="rotate_new_copy_on_write_build",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="CatalogCompilerRepositoryPort.rotate_new_copy_on_write_build_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase._prepare_onboarding_artifacts",
            line_number=316,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="expected_issuer_id",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="CartridgeBundleArchivePort.expected_issuer_id",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.onboard_tenant",
            line_number=484,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="has_tenant_initialized_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.get_tenant_profile_typed_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.onboard_tenant",
            line_number=505,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="cache_tenant_onboarding_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.persist_tenant_onboarding_typed_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.list_open_validity_recall_radar_quotes",
            line_number=958,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="list_open_validity_quotes_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.list_open_validity_recall_quotes_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.trigger_safety_recall_on_family",
            line_number=996,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="record_family_safety_recall_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.record_family_safety_recall_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.evaluate_draft_commit_fence",
            line_number=1218,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_recalled_families_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.list_recalled_family_codes_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.evaluate_draft_commit_fence",
            line_number=1219,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_discontinued_families_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.list_discontinued_family_codes_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.query_hybrid_retrieval",
            line_number=1284,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_market_lens_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.get_tenant_market_lens_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py",
            enclosing_symbol="TenantGovernanceAndFinOpsUseCase.estimate_and_check_batch_finops",
            line_number=1537,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_finops_budget_state_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="TenantGovernanceRepositoryPort.get_finops_budget_state_typed_async",
            owning_shard="SW-1",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/guild_compilation_use_case.py",
            enclosing_symbol="GuildCompilationUseCase.evaluate_workbench_quote_sandbox",
            line_number=801,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_family_escape_envelope_meta_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="GuildCheckpointRepositoryPort.get_family_escape_envelope_meta_async",
            owning_shard="SW-2",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/guild_compilation_use_case.py",
            enclosing_symbol="GuildCompilationUseCase.evaluate_workbench_quote_sandbox",
            line_number=881,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="has_custom_engineering_signoff_sync",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="GuildCheckpointRepositoryPort.has_custom_engineering_signoff_async",
            owning_shard="SW-2",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/catalog_studio_use_case.py",
            enclosing_symbol="CatalogStudioUseCase._get_sync_catalog_projection",
            line_number=381,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="get_cached_studio_catalog_projection",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="CatalogStudioRepositoryPort.load_studio_governance_snapshot",
            owning_shard="SW-2",
        ),
        ReflectiveBypassAuditRecord(
            source_rel_path="src/core/use_cases/catalog_stewardship/safety_standards_use_case.py",
            enclosing_symbol="SafetyStandardsUseCase.upsert_statutory_certificate",
            line_number=661,
            bypass_kind=ReflectiveBypassKind.FAKE_ONLY_LIVE_PG16_BYPASS,
            probed_attribute_name="upsert_certificate",
            causes_live_pg16_silent_bypass=True,
            permitted_to_retain=False,
            canonical_port_replacement="CPQRuleGraphPort.upsert_statutory_certificate_async",
            owning_shard="SW-1",
        ),
    )


__all__: tuple[str, ...] = (
    "ALL_ASYNC_BLOCKING_KINDS",
    "ALL_ASYNC_REMEDIATION_MODES",
    "ALL_DETOX_TRACK_KINDS",
    "ALL_FREEZE_DEFECT_KINDS",
    "ALL_LEGACY_ALIAS_DISPOSITIONS",
    "ALL_REFLECTIVE_BYPASS_KINDS",
    "AsyncBlockingIoAuditRecord",
    "AsyncBlockingIoKind",
    "AsyncOffloadRemediationMode",
    "BandBPolicyUpsertReceiptDto",
    "FINOPS_BASIS_POINTS_SCALE",
    "FINOPS_MAX_UTILIZATION_BPS",
    "FinOpsBudgetStateDto",
    "FinOpsRetailCalibrationReceiptDto",
    "FinOpsTopupReceiptDto",
    "LegacyPortAliasAuditRecord",
    "LegacyPortAliasDisposition",
    "MAX_BINDING_COUNT",
    "MAX_DOMAIN_CARDINALITY",
    "MAX_EXTERNAL_CALLER_COUNT",
    "MAX_PAGE_INDEX",
    "MAX_PORT_LINE_NUMBER",
    "ModelResidencyBulkheadSelfTestDto",
    "OpenValidityRecallQuoteDto",
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "PortDataclassFreezeAuditRecord",
    "PortDataclassFreezeDefectKind",
    "ReducedDomainProjectionDto",
    "ReflectiveBypassAuditRecord",
    "ReflectiveBypassKind",
    "SUPPLY_FLAGGED_PORT_METHODS_TOTAL",
    "SUPPLY_INTERIOR_ANY_REFS_COUNT",
    "SUPPLY_LEGACY_PORT_ALIAS_DEAD_COUNT",
    "SUPPLY_LEGACY_PORT_ALIAS_TOTAL",
    "SUPPLY_LIVE_PG16_SILENT_BYPASS_METHOD_COUNT",
    "SUPPLY_MUTABLE_LIST_PORT_RETURN_COUNT",
    "SUPPLY_PARAM_DROP_DELETE_COUNT",
    "SUPPLY_PORT_TOTAL_FILES",
    "SUPPLY_PRESERVED_EPHEMERAL_SECRET_WIPE_COUNT",
    "SUPPLY_ROUTER_GETATTR_COUNT",
    "SUPPLY_SHARED_PORT_MODULES",
    "SUPPLY_TRACK1_DETOX_METHODS_COUNT",
    "SUPPLY_TRACK2_COEXIST_METHODS_COUNT",
    "SUPPLY_UNFROZEN_PORT_DATACLASS_COUNT",
    "SUPPLY_USE_CASE_GETATTR_COUNT",
    "SourceSliceRefDto",
    "StudioOverviewDto",
    "SupplyAsyncBlockingIoViolationError",
    "SupplyPortDetoxError",
    "SupplyPortDetoxIntegerError",
    "SupplyPortDetoxMethodSpec",
    "SupplyPortDetoxTrackKind",
    "SupplyReflectiveBypassViolationError",
    "TenantOnboardingReceiptDto",
    "ThreeLaneEpochTransitionReceiptDto",
    "WarmRingRollbackOutcomeDto",
    "assert_sp38_compatibility_fence_preserved",
    "assert_zero_prohibited_reflective_bypasses",
    "assert_zero_unoffloaded_async_blocking_io",
    "build_canonical_live_pg16_bypass_audit_records",
    "build_canonical_sp38_fence_method_specs",
    "build_canonical_unfrozen_dataclass_audit_records",
    "compute_finops_budget_state",
    "validate_detox_clean_text",
    "validate_detox_non_bool_int",
    "validate_detox_sha256_hex",
    "validate_detox_str_tuple",
    "validate_detox_strict_bool",
    "validate_detox_uuid_str",
    "validate_detox_wal_lsn_or_none",
    "validate_port_detox_method_spec",
)
