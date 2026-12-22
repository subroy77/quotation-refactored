"""Single-owner SW-0 Ring-0 Module #13: Supply PG16 SQL Closure, RO TX Fencing,
Chiral Canary Grants, WORM/Search-Path Hardening, KEDA Counter & Frame 2B WAL-LSN Contracts.

Target Path: src/core/shared_kernel/supply/supply_sql_closure_contracts.py [NEW]
Governance Anchor: Q-SS-54 (Turn S3 — SLM-14/16/29/36/53/54/59/60/61/62/63).
Layer: Layer 0 shared_kernel leaf (pure Python 3.12 stdlib; 0 Any, 0 float, 0 I/O, 0 getattr/hasattr).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from uuid import UUID

# ---------------------------------------------------------------------------
# 1. Exact Arithmetic Bounds & Strict Compiled Regular Expressions
# ---------------------------------------------------------------------------

PG_BIGINT_MAX: int = (1 << 63) - 1  # 9_223_372_036_854_775_807
SUPPLY_WAL_LSN_MAX_UINT64: int = (1 << 64) - 1
SUPPLY_RO_TX_MIGRATION_TARGET_COUNT: int = 36
SUPPLY_PLATFORM_ROLE_SCOPED_RO_COUNT: int = 4
SUPPLY_RO_TX_TOTAL_AUDITED_COUNT: int = 40
SUPPLY_PG_ADAPTER_POOL_GUARD_MISSING_COUNT: int = 19
SUPPLY_CANARY_PRE_061_MISSED_TABLE_COUNT: int = 40
SUPPLY_CANARY_NEW_061_064_TABLE_COUNT: int = 9
SUPPLY_CANARY_TOTAL_CLOSURE_TABLE_COUNT: int = 49
SUPPLY_CANARY_MISSED_VIEW_COUNT: int = 2
SUPPLY_CHIRAL_CANARY_WRITE_TABLE_COUNT: int = 6
SUPPLY_PRE_054_WORM_TRUNCATE_TABLE_COUNT: int = 16
SUPPLY_UNPINNED_SEARCH_PATH_FUNCTION_COUNT: int = 13
SUPPLY_INLINE_RLS_POLICY_NORMALIZATION_COUNT: int = 10
SUPPLY_UPDATABLE_VIEW_LOCKDOWN_COUNT: int = 3
SUPPLY_PRE_039_SEQUENCE_PUBLIC_REVOKE_COUNT: int = 5
SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGET_COUNT: int = 4

_UUID_LOWER_RE = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
# Strict canonical PG16 pg_lsn::text format: uppercase hex only, no leading zeros (except single '0'),
# zero leading/trailing whitespace, zero CR/LF/NUL control characters.
_CANONICAL_WAL_LSN_RE = re.compile(
    r"\A(?:0|[1-9A-F][0-9A-F]{0,7})/(?:0|[1-9A-F][0-9A-F]{0,7})\Z",
    re.ASCII,
)
_ADAPTER_REL_PATH_RE = re.compile(
    r"\Asrc/adapters/driven/[a-z0-9_]+(?:/[a-z0-9_]+)*\.py\Z",
    re.ASCII,
)
_SYMBOL_NAME_RE = re.compile(
    r"\A[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?\Z",
    re.ASCII,
)
_PG_IDENT_RE = re.compile(r"\A[a-z_][a-z0-9_]{0,62}\Z", re.ASCII)
_PG_FN_SIG_RE = re.compile(
    r"\Apublic\.[a-z_][a-z0-9_]{0,62}\((?:[A-Za-z0-9_\[\]]+(?:\([0-9]+\))?(?:,\s*[A-Za-z0-9_\[\]]+(?:\([0-9]+\))?)*)?\)\Z",
    re.ASCII,
)
_NON_WHITESPACE_RE = re.compile(r"\S")
_FORBIDDEN_TEXT_CONTROL_RE = re.compile(r"[\r\n\x00\u2028\u2029]")


# ---------------------------------------------------------------------------
# 2. Domain Exceptions (Pure ValueError Hierarchy)
# ---------------------------------------------------------------------------


class SupplySqlClosureError(ValueError):
    """Base domain error for Q-SS-54 PG16 SQL closure contracts."""


class SupplySqlClosureIntegerError(SupplySqlClosureError):
    """Raised on bool-as-int, non-int, or out-of-range PG_BIGINT_MAX violations."""


class SupplyRoTxFenceViolationError(SupplySqlClosureError):
    """Raised on invalid RO TX helper pairing, invalid chiral role, or missing pool guard."""


class SupplyCanaryGrantDisjointnessError(SupplySqlClosureError):
    """Raised if canary RO sweep intersects chiral write tables or misses closure relations."""


class SupplyWalLsnFormatError(SupplySqlClosureError):
    """Raised on lowercase hex, leading-zero, whitespace, or control-char WAL-LSN inputs."""


class SupplyKedaCounterContractError(SupplySqlClosureError):
    """Raised on phantom KEDA functions, missing 3VL lease guard, or broken WITH INHERIT FALSE."""


# ---------------------------------------------------------------------------
# 3. Closed Canonical StrEnums (Pure Ubiquitous Language, 0 Coordinate Warts)
# ---------------------------------------------------------------------------


class SupplyChiralDbRole(StrEnum):
    """Closed PostgreSQL 16 chiral role vocabulary (`056` / `Q-SS-54`)."""

    QUOTATION_APP_RUNTIME = "quotation_app_runtime"
    QUOTATION_CANARY_VERIFIER = "quotation_canary_verifier"
    QUOTATION_KEDA_COUNTER_OWNER = "quotation_keda_counter_owner"
    QUOTATION_ADMIN = "quotation_admin"


class SupplyRoTxSiteKind(StrEnum):
    """Classification of audited read-only SQL transaction call sites."""

    PURE_RO_METHOD = "PURE_RO_METHOD"
    MIXED_METHOD_RO_BLOCK = "MIXED_METHOD_RO_BLOCK"
    PLATFORM_ROLE_SCOPED_RO = "PLATFORM_ROLE_SCOPED_RO"


class SupplyRoTxHelperTarget(StrEnum):
    """Target pg_pool.py read-only transaction helper enforcing SET LOCAL TRANSACTION READ ONLY."""

    TENANT_SCOPED_READ_TX = "tenant_scoped_read_tx"
    ROLE_SCOPED_READ_TX = "role_scoped_read_tx"


class SupplyCanaryGrantMode(StrEnum):
    """Disjoint privilege modes for chiral role quotation_canary_verifier."""

    READ_ONLY_SELECT = "READ_ONLY_SELECT"
    CHIRAL_PROTECTED_WRITE = "CHIRAL_PROTECTED_WRITE"


class SupplyWormHardeningAction(StrEnum):
    """Exact 6-part SQL hardening taxonomy executed in migrations/064..065."""

    ADD_BEFORE_TRUNCATE_AND_REVOKE = "ADD_BEFORE_TRUNCATE_AND_REVOKE"
    REVOKE_DEFAULT_PRIVILEGE_ESCALATION = "REVOKE_DEFAULT_PRIVILEGE_ESCALATION"
    PIN_FUNCTION_SEARCH_PATH = "PIN_FUNCTION_SEARCH_PATH"
    NORMALIZE_RLS_TO_BOUND_TENANT_HELPER = "NORMALIZE_RLS_TO_BOUND_TENANT_HELPER"
    REVOKE_PUBLIC_SEQUENCE_PRIVILEGES = "REVOKE_PUBLIC_SEQUENCE_PRIVILEGES"
    TENANT_SCOPE_UNIQUENESS_INVARIANT = "TENANT_SCOPE_UNIQUENESS_INVARIANT"


class SupplyKedaCounterFunctionKind(StrEnum):
    """Exact live Supply KEDA scale-to-zero SQL counter functions (0 phantom functions)."""

    RUNNABLE_INGESTION_WORK_ITEMS = "count_runnable_ingestion_work_items"
    RUNNABLE_COMPILER_OUTBOX_EVENTS = "count_runnable_compiler_outbox_events"


class SupplyWalLsnResolutionSource(StrEnum):
    """Origin of the effective causal read-your-writes WAL-LSN watermark."""

    NONE = "NONE"
    QUERY_PARAM_ONLY = "QUERY_PARAM_ONLY"
    HEADER_ONLY = "HEADER_ONLY"
    MAX_OF_QUERY_AND_HEADER = "MAX_OF_QUERY_AND_HEADER"


class SupplyWalLsnFenceOutcome(StrEnum):
    """Deterministic Frame 2B WAL-LSN fence decision outcomes."""

    NO_FENCE_REQUESTED = "NO_FENCE_REQUESTED"
    CAUGHT_UP_PRIMARY = "CAUGHT_UP_PRIMARY"
    CAUGHT_UP_REPLICA = "CAUGHT_UP_REPLICA"
    PRIMARY_FORGED_FUTURE_LSN_REJECTED = "PRIMARY_FORGED_FUTURE_LSN_REJECTED"
    REPLICA_FENCE_TIMEOUT_503 = "REPLICA_FENCE_TIMEOUT_503"


# ---------------------------------------------------------------------------
# 4. Authoritative Frozen Closure Registries (Primary-Disk Verified on HEAD 6fe74c1)
# ---------------------------------------------------------------------------

_ALL_CHIRAL_DB_ROLES: frozenset[SupplyChiralDbRole] = frozenset(SupplyChiralDbRole)
_ALL_RO_TX_SITE_KINDS: frozenset[SupplyRoTxSiteKind] = frozenset(SupplyRoTxSiteKind)
_ALL_RO_TX_HELPER_TARGETS: frozenset[SupplyRoTxHelperTarget] = frozenset(
    SupplyRoTxHelperTarget
)
_ALL_WORM_HARDENING_ACTIONS: frozenset[SupplyWormHardeningAction] = frozenset(
    SupplyWormHardeningAction
)
_ALL_KEDA_COUNTER_KINDS: frozenset[SupplyKedaCounterFunctionKind] = frozenset(
    SupplyKedaCounterFunctionKind
)
_ALL_WAL_LSN_RESOLUTION_SOURCES: frozenset[SupplyWalLsnResolutionSource] = frozenset(
    SupplyWalLsnResolutionSource
)
_ALL_WAL_LSN_FENCE_OUTCOMES: frozenset[SupplyWalLsnFenceOutcome] = frozenset(
    SupplyWalLsnFenceOutcome
)

SUPPLY_ALLOWED_RUNTIME_ROLES: frozenset[SupplyChiralDbRole] = frozenset(
    {
        SupplyChiralDbRole.QUOTATION_APP_RUNTIME,
        SupplyChiralDbRole.QUOTATION_CANARY_VERIFIER,
    }
)

SUPPLY_CANARY_RO_PRE_061_TABLES: frozenset[str] = frozenset(
    {
        "platform_fenced_jobs",
        "platform_job_batches",
        "supply_anchor_shift_rebase_receipts",
        "supply_brochure_fluid_ir_claims",
        "supply_catalog_feedback_notes",
        "supply_compiled_cad_fabrication_asts",
        "supply_compiled_family_constraint_drgs",
        "supply_connector_sync_cursors",
        "supply_consumer_inbox",
        "supply_counterfactual_safety_probes",
        "supply_cross_slice_dependency_edges",
        "supply_discovered_external_candidates",
        "supply_family_cad_fabrication_irs",
        "supply_family_fact_bucketers",
        "supply_family_insertion_envelopes",
        "supply_family_parametric_guards",
        "supply_family_safety_envelope_approvals",
        "supply_family_wetted_role_maps",
        "supply_glass_pad_module_catalog",
        "supply_guarded_material_upgrade_edges",
        "supply_invited_custom_features",
        "supply_normative_isocorrosion_bands",
        "supply_normative_pipe_schedules",
        "supply_normative_thread_specs",
        "supply_operator_synthesis_handoffs",
        "supply_overlay_rebase_receipts",
        "supply_page_extraction_cache",
        "supply_precedent_mining_runs",
        "supply_safety_consensus_receipts",
        "supply_slice_guild_runs",
        "supply_slice_guild_step_checkpoints",
        "supply_slice_visual_perceptions",
        "supply_steward_rule_authoring_receipts",
        "supply_steward_triage_pins",
        "supply_unparseable_clause_tickets",
        "supply_upload_batches",
        "supply_upload_sessions",
        "supply_vision_region_cache",
        "user_role_grants",
        "users",
    }
)

SUPPLY_CANARY_RO_NEW_061_064_TABLES: frozenset[str] = frozenset(
    {
        "platform_pack_signing_keys",
        "normative_vertical_packs",
        "tenant_vertical_pack_bindings",
        "supply_triage_reanalysis_runs",
        "supply_triage_reanalysis_candidates",
        "supply_triage_calibration_outcomes",
        "supply_join_revocation_log",
        "supply_compiler_diagnostic_proposals",
        "supply_advisory_audit_events",
    }
)

SUPPLY_CANARY_RO_CLOSURE_TABLES: frozenset[str] = (
    SUPPLY_CANARY_RO_PRE_061_TABLES | SUPPLY_CANARY_RO_NEW_061_064_TABLES
)

SUPPLY_CANARY_RO_CLOSURE_VIEWS: frozenset[str] = frozenset(
    {
        "v_supply_corrosion_steward_overlays",
        "v_active_physics_divisor_and_bound_overlays",
    }
)

SUPPLY_UPDATABLE_VIEWS_LOCKDOWN: frozenset[str] = frozenset(
    {
        "v_supply_physics_steward_overlays",
        "v_supply_corrosion_steward_overlays",
        "v_active_physics_divisor_and_bound_overlays",
    }
)

SUPPLY_CHIRAL_CANARY_WRITE_TABLES: frozenset[str] = frozenset(
    {
        "supply_canary_promotion_receipts",
        "notary_public_keys",
        "supply_governance_worm_ledger",
        "supply_canary_eval_requests",
        "demand_uat_evaluation_requests",
        "demand_uat_evaluation_runs",
    }
)

SUPPLY_PRE_054_WORM_TRUNCATE_TABLES: frozenset[str] = frozenset(
    {
        "notary_public_keys",
        "supply_consumer_inbox",
        "finops_rate_cards",
        "finops_usage_ledger",
        "supply_governance_worm_ledger",
        "supply_steward_triage_pins",
        "supply_batch_manifest_pins",
        "supply_cartridge_epochs",
        "supply_output_template_assets",
        "supply_template_pack_bindings",
        "supply_precedent_mining_runs",
        "supply_canary_promotion_receipts",
        "supply_anchor_shift_rebase_receipts",
        "supply_family_safety_envelope_approvals",
        "supply_epoch_promotion_seals",
        "supply_coordinate_anchors",
    }
)

SUPPLY_UNPINNED_SEARCH_PATH_FUNCTIONS: tuple[str, ...] = (
    "public.trg_forbid_worm_mutation()",
    "public.current_bound_tenant_uuid()",
    "public.trg_guard_notary_public_key_immutability()",
    "public.supply_is_strictly_increasing_smallint_array(SMALLINT[])",
    "public.trg_guard_supply_cartridge_epochs_immutability()",
    "public.trg_forbid_sealed_template_pack_mutation()",
    "public.trg_guard_supply_precedent_mining_runs_worm()",
    "public.trg_guard_supply_canary_receipts_worm()",
    "public.trg_guard_supply_anchor_shift_rebase_worm()",
    "public.stage_detached_regime6_epoch_tables(CHAR(64))",
    "public.finalize_detached_regime6_epoch_tables(CHAR(64))",
    "public.attach_regime6_epoch_partition(CHAR(64))",
    "public.acquire_supply_page_lexorank_split_lock(UUID, UUID, SMALLINT, SMALLINT)",
)

SUPPLY_INLINE_RLS_POLICIES_TO_NORMALIZE: tuple[tuple[str, str], ...] = (
    ("supply_finops_invoice_calibrations", "rls_finops_invoice_calibrations_tenant"),
    ("supply_tenant_band_b_policies", "rls_supply_band_b_policies_tenant"),
    ("supply_skill_playbooks", "rls_supply_skill_playbooks_tenant"),
    ("supply_skill_reference_slices", "rls_supply_skill_reference_slices_tenant"),
    ("supply_verified_formula_expressions", "rls_supply_verified_formulas_tenant"),
    ("supply_operator_synthesis_handoffs", "rls_supply_operator_handoffs_tenant"),
    ("auth_revoked_jwt_tokens", "rls_auth_revoked_jwt_tokens"),
    ("supply_epoch_safety_cosigns", "rls_supply_epoch_safety_cosigns"),
    ("supply_pending_lane2_epoch_proposals", "rls_supply_pending_lane2_proposals"),
    ("demand_technical_quote_turns", "rls_demand_technical_quote_turns"),
)

SUPPLY_PRE_039_PUBLIC_REVOKE_SEQUENCES: frozenset[str] = frozenset(
    {
        "supply_job_progress_seq",
        "supply_governance_worm_ledger_seq_id_seq",
        "supply_outbox_lease_token_seq",
        "supply_transactional_outbox_outbox_seq_seq",
        "supply_epoch_promotion_seals_activation_seq_seq",
    }
)

SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGETS: frozenset[str] = frozenset(
    {
        "auth_revoked_jwt_tokens",
        "finops_usage_ledger",
        "supply_transactional_outbox",
        "notary_public_keys",
    }
)

SUPPLY_PHANTOM_KEDA_FUNCTION_DENYSET: frozenset[str] = frozenset(
    {
        "count_runnable_supply_triage_and_guild_jobs",
    }
)

SUPPLY_COMPILER_OUTBOX_COUNTED_EVENTS: frozenset[str] = frozenset(
    {
        "SupplySliceRegisteredV1",
        "SLICE_REGISTERED",
        "TEMPLATE_ASSET_STAGED",
        "STATUTORY_CERT_CHANGED",
        "NORMATIVE_PACK_RATIFIED",
        "STEWARD_POLICY_OR_OVERLAY_PINNED",
    }
)


# ---------------------------------------------------------------------------
# 5. Strict Primitive & Collection Validators
# ---------------------------------------------------------------------------


def validate_supply_strict_non_bool_int(
    raw_value: object,
    *,
    field_name: str,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    """Rejects bool, non-int, and values outside [min_value, max_value]."""
    if isinstance(raw_value, bool) or not isinstance(raw_value, int):
        raise SupplySqlClosureIntegerError(
            f"STRICT_NON_BOOL_INT_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    if raw_value < min_value or raw_value > max_value:
        raise SupplySqlClosureIntegerError(
            f"STRICT_INT_OUT_OF_RANGE:{field_name}:{raw_value}:bounds=[{min_value},{max_value}]"
        )
    return raw_value


def validate_supply_strict_bool(raw_value: object, *, field_name: str) -> bool:
    """Rejects int (0/1), str, and None — requires exact Python bool."""
    if type(raw_value) is not bool:
        raise SupplySqlClosureError(
            f"STRICT_BOOL_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    return raw_value


def validate_supply_chiral_role_frozenset(
    raw_roles: object,
    *,
    field_name: str,
    allowed_subset: frozenset[SupplyChiralDbRole] = SUPPLY_ALLOWED_RUNTIME_ROLES,
) -> frozenset[SupplyChiralDbRole]:
    """Enforces non-empty frozenset[SupplyChiralDbRole] contained in allowed_subset (`SP-35`)."""
    if not isinstance(raw_roles, frozenset) or len(raw_roles) == 0:
        raise SupplyRoTxFenceViolationError(
            f"NON_EMPTY_FROZENSET_ENUM_REQUIRED:{field_name}"
        )
    for role in raw_roles:
        if (
            not isinstance(role, SupplyChiralDbRole)
            or role not in _ALL_CHIRAL_DB_ROLES
            or role not in allowed_subset
        ):
            raise SupplyRoTxFenceViolationError(
                f"INVALID_CHIRAL_ROLE_MEMBER:{field_name}:got={role!r}"
            )
    return raw_roles


def validate_supply_hardening_action_frozenset(
    raw_actions: object,
    *,
    field_name: str,
) -> frozenset[SupplyWormHardeningAction]:
    """Enforces non-empty frozenset[SupplyWormHardeningAction] containing only enum members (`SP-35`)."""
    if not isinstance(raw_actions, frozenset) or len(raw_actions) == 0:
        raise SupplySqlClosureError(
            f"NON_EMPTY_HARDENING_ACTION_FROZENSET_REQUIRED:{field_name}"
        )
    for act in raw_actions:
        if (
            not isinstance(act, SupplyWormHardeningAction)
            or act not in _ALL_WORM_HARDENING_ACTIONS
        ):
            raise SupplySqlClosureError(
                f"INVALID_HARDENING_ACTION_MEMBER:{field_name}:got={act!r}"
            )
    return raw_actions


def _require_canonical_uuid(value: object, *, field_name: str) -> str:
    if type(value) is not str or not _UUID_LOWER_RE.fullmatch(value):
        raise SupplySqlClosureError(f"INVALID_CANONICAL_UUID:{field_name}:{value!r}")
    try:
        UUID(value)
    except ValueError as exc:
        raise SupplySqlClosureError(
            f"INVALID_CANONICAL_UUID:{field_name}:{value!r}"
        ) from exc
    return value


def _require_non_blank_text(
    value: object,
    *,
    field_name: str,
    min_len: int,
    max_len: int,
) -> str:
    if type(value) is not str:
        raise SupplySqlClosureError(f"STRING_REQUIRED:{field_name}")
    if len(value) < min_len or len(value) > max_len:
        raise SupplySqlClosureError(
            f"STRING_LENGTH_OUT_OF_RANGE:{field_name}:len={len(value)}:bounds=[{min_len},{max_len}]"
        )
    if _FORBIDDEN_TEXT_CONTROL_RE.search(value) is not None:
        raise SupplySqlClosureError(f"FORBIDDEN_CONTROL_CHAR:{field_name}")
    if _NON_WHITESPACE_RE.search(value) is None:
        raise SupplySqlClosureError(f"NON_WHITESPACE_CHAR_REQUIRED:{field_name}")
    return value


def _require_pg_ident_tuple(
    items: object,
    *,
    field_name: str,
    expected_len: int,
) -> tuple[str, ...]:
    if not isinstance(items, tuple):
        raise SupplySqlClosureError(
            f"IMMUTABLE_TUPLE_REQUIRED:{field_name}:got={type(items).__name__}"
        )
    if len(items) != expected_len:
        raise SupplySqlClosureError(
            f"TUPLE_LEN_MISMATCH:{field_name}:got={len(items)}:expected={expected_len}"
        )
    seen: set[str] = set()
    for idx, ident in enumerate(items):
        if not isinstance(ident, str) or not _PG_IDENT_RE.fullmatch(ident):
            raise SupplySqlClosureError(
                f"INVALID_PG_IDENTIFIER:{field_name}[{idx}]:{ident!r}"
            )
        if ident in seen:
            raise SupplySqlClosureError(
                f"DUPLICATE_PG_IDENTIFIER:{field_name}:{ident!r}"
            )
        seen.add(ident)
    return items


# ---------------------------------------------------------------------------
# 6. Deeply Immutable Frozen Ring-0 Value Records (0 float, 0 Any, 0 mutable fields)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyWalLsnWatermark:
    """Strict canonical 64-bit PG16 WAL-LSN value object (`0` lowercase/whitespace/control bypass)."""

    canonical_str: str
    uint64_value: int

    def __post_init__(self) -> None:
        validate_supply_strict_non_bool_int(
            self.uint64_value,
            field_name="uint64_value",
            min_value=0,
            max_value=SUPPLY_WAL_LSN_MAX_UINT64,
        )
        if not isinstance(self.canonical_str, str) or not _CANONICAL_WAL_LSN_RE.fullmatch(
            self.canonical_str
        ):
            raise SupplyWalLsnFormatError(
                f"NON_CANONICAL_SUPPLY_WAL_LSN:{self.canonical_str!r}"
            )
        hi = (self.uint64_value >> 32) & 0xFFFFFFFF
        lo = self.uint64_value & 0xFFFFFFFF
        expected = f"{hi:X}/{lo:X}"
        if self.canonical_str != expected:
            raise SupplyWalLsnFormatError(
                f"WAL_LSN_STR_UINT64_MISMATCH:str={self.canonical_str!r}:expected={expected!r}"
            )

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SupplyWalLsnWatermark):
            return NotImplemented
        return self.uint64_value < other.uint64_value

    def __le__(self, other: object) -> bool:
        if not isinstance(other, SupplyWalLsnWatermark):
            return NotImplemented
        return self.uint64_value <= other.uint64_value

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, SupplyWalLsnWatermark):
            return NotImplemented
        return self.uint64_value > other.uint64_value

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, SupplyWalLsnWatermark):
            return NotImplemented
        return self.uint64_value >= other.uint64_value


def parse_canonical_supply_wal_lsn(raw_lsn: object) -> SupplyWalLsnWatermark:
    """Strictly parses canonical uppercase PG16 pg_lsn BEFORE any SQL cast or WalLsn.parse().

    Rejects lowercase hex (`0/1a`), leading zeros (`00/1`), spaces (` 0/1`), CR/LF (`0/1\\n`),
    NUL bytes, non-strings, and out-of-range segments.
    """
    if not isinstance(raw_lsn, str):
        raise SupplyWalLsnFormatError(f"WAL_LSN_STRING_REQUIRED:got={type(raw_lsn).__name__}")
    if not _CANONICAL_WAL_LSN_RE.fullmatch(raw_lsn):
        raise SupplyWalLsnFormatError(f"INVALID_CANONICAL_SUPPLY_WAL_LSN:{raw_lsn!r}")
    hi_hex, lo_hex = raw_lsn.split("/")
    hi = int(hi_hex, 16)
    lo = int(lo_hex, 16)
    return SupplyWalLsnWatermark(canonical_str=raw_lsn, uint64_value=(hi << 32) | lo)


def resolve_effective_supply_min_wal_lsn(
    *,
    query_min_wal_lsn: str | None = None,
    header_min_wal_lsn: str | None = None,
) -> tuple[SupplyWalLsnWatermark | None, SupplyWalLsnResolutionSource]:
    """Resolves max(min_wal_lsn query, X-Min-Wal-Lsn header) deterministically (`ARB-04.11`)."""
    parsed_q = (
        parse_canonical_supply_wal_lsn(query_min_wal_lsn)
        if query_min_wal_lsn is not None
        else None
    )
    parsed_h = (
        parse_canonical_supply_wal_lsn(header_min_wal_lsn)
        if header_min_wal_lsn is not None
        else None
    )
    if parsed_q is None and parsed_h is None:
        return (None, SupplyWalLsnResolutionSource.NONE)
    if parsed_q is not None and parsed_h is None:
        return (parsed_q, SupplyWalLsnResolutionSource.QUERY_PARAM_ONLY)
    if parsed_q is None and parsed_h is not None:
        return (parsed_h, SupplyWalLsnResolutionSource.HEADER_ONLY)
    if parsed_q is not None and parsed_h is not None:
        effective = parsed_q if parsed_q >= parsed_h else parsed_h
        return (effective, SupplyWalLsnResolutionSource.MAX_OF_QUERY_AND_HEADER)
    raise SupplyWalLsnFormatError("UNREACHABLE_WAL_LSN_RESOLUTION_STATE")


@dataclass(frozen=True, slots=True)
class SupplyRoTxFenceAuditRecord:
    """Wire-JSON-bijective audit record for every RO TX site (`36` tenant + `4` platform)."""

    site_index: int
    adapter_rel_path: str
    symbol_name: str
    def_line: int
    tx_line: int
    site_kind: SupplyRoTxSiteKind
    target_helper: SupplyRoTxHelperTarget
    requires_tenant_guc: bool
    enforces_set_local_read_only: bool
    bound_db_role: SupplyChiralDbRole
    remediation_note: str

    def __post_init__(self) -> None:
        validate_supply_strict_non_bool_int(
            self.site_index,
            field_name="site_index",
            min_value=1,
            max_value=SUPPLY_RO_TX_TOTAL_AUDITED_COUNT,
        )
        if (
            not isinstance(self.adapter_rel_path, str)
            or not (24 <= len(self.adapter_rel_path) <= 160)
            or not _ADAPTER_REL_PATH_RE.fullmatch(self.adapter_rel_path)
        ):
            raise SupplyRoTxFenceViolationError(
                f"INVALID_ADAPTER_REL_PATH:{self.adapter_rel_path!r}"
            )
        if (
            not isinstance(self.symbol_name, str)
            or not (3 <= len(self.symbol_name) <= 128)
            or not _SYMBOL_NAME_RE.fullmatch(self.symbol_name)
        ):
            raise SupplyRoTxFenceViolationError(
                f"INVALID_SYMBOL_NAME:{self.symbol_name!r}"
            )
        def_l = validate_supply_strict_non_bool_int(
            self.def_line, field_name="def_line", min_value=1, max_value=PG_BIGINT_MAX
        )
        tx_l = validate_supply_strict_non_bool_int(
            self.tx_line, field_name="tx_line", min_value=1, max_value=PG_BIGINT_MAX
        )
        if tx_l < def_l:
            raise SupplyRoTxFenceViolationError(
                f"TX_LINE_BEFORE_DEF_LINE:tx_line={tx_l}<def_line={def_l}"
            )
        if isinstance(self.site_kind, SupplyRoTxSiteKind):
            kind = self.site_kind
        elif type(self.site_kind) is str:
            try:
                kind = SupplyRoTxSiteKind(self.site_kind)
            except ValueError as exc:
                raise SupplyRoTxFenceViolationError(f"INVALID_SITE_KIND:{exc}") from exc
        else:
            raise SupplyRoTxFenceViolationError(
                f"INVALID_SITE_KIND_TYPE:got={type(self.site_kind).__name__}"
            )
        if not isinstance(kind, SupplyRoTxSiteKind) or kind not in _ALL_RO_TX_SITE_KINDS:
            raise SupplyRoTxFenceViolationError(f"INVALID_SITE_KIND:{kind!r}")

        if isinstance(self.target_helper, SupplyRoTxHelperTarget):
            helper = self.target_helper
        elif type(self.target_helper) is str:
            try:
                helper = SupplyRoTxHelperTarget(self.target_helper)
            except ValueError as exc:
                raise SupplyRoTxFenceViolationError(f"INVALID_TARGET_HELPER:{exc}") from exc
        else:
            raise SupplyRoTxFenceViolationError(
                f"INVALID_TARGET_HELPER_TYPE:got={type(self.target_helper).__name__}"
            )
        if not isinstance(helper, SupplyRoTxHelperTarget) or helper not in _ALL_RO_TX_HELPER_TARGETS:
            raise SupplyRoTxFenceViolationError(f"INVALID_TARGET_HELPER:{helper!r}")

        if isinstance(self.bound_db_role, SupplyChiralDbRole):
            role = self.bound_db_role
        elif type(self.bound_db_role) is str:
            try:
                role = SupplyChiralDbRole(self.bound_db_role)
            except ValueError as exc:
                raise SupplyRoTxFenceViolationError(f"INVALID_BOUND_DB_ROLE:{exc}") from exc
        else:
            raise SupplyRoTxFenceViolationError(
                f"INVALID_BOUND_DB_ROLE_TYPE:got={type(self.bound_db_role).__name__}"
            )
        if (
            not isinstance(role, SupplyChiralDbRole)
            or role not in _ALL_CHIRAL_DB_ROLES
            or role not in SUPPLY_ALLOWED_RUNTIME_ROLES
        ):
            raise SupplyRoTxFenceViolationError(
                f"DISALLOWED_RO_TX_DB_ROLE:{role!r}"
            )

        if type(self.site_kind) is not SupplyRoTxSiteKind:
            object.__setattr__(self, "site_kind", kind)
        if type(self.target_helper) is not SupplyRoTxHelperTarget:
            object.__setattr__(self, "target_helper", helper)
        if type(self.bound_db_role) is not SupplyChiralDbRole:
            object.__setattr__(self, "bound_db_role", role)
        req_guc = validate_supply_strict_bool(
            self.requires_tenant_guc, field_name="requires_tenant_guc"
        )
        enforces_ro = validate_supply_strict_bool(
            self.enforces_set_local_read_only, field_name="enforces_set_local_read_only"
        )
        if not enforces_ro:
            raise SupplyRoTxFenceViolationError(
                "RO_TX_MUST_ENFORCE_SET_LOCAL_TRANSACTION_READ_ONLY"
            )
        # Bidirectional invariant (`SP-35` fail-closed dispatch):
        #   target_helper is TENANT_SCOPED_READ_TX <=> requires_tenant_guc is True
        #   <=> site_kind in {PURE_RO_METHOD, MIXED_METHOD_RO_BLOCK}
        if helper is SupplyRoTxHelperTarget.TENANT_SCOPED_READ_TX:
            is_tenant_helper = True
        elif helper is SupplyRoTxHelperTarget.ROLE_SCOPED_READ_TX:
            is_tenant_helper = False
        else:
            raise SupplyRoTxFenceViolationError(f"UNHANDLED_RO_TX_HELPER:{helper!r}")

        if kind in (
            SupplyRoTxSiteKind.PURE_RO_METHOD,
            SupplyRoTxSiteKind.MIXED_METHOD_RO_BLOCK,
        ):
            is_platform_site = False
        elif kind is SupplyRoTxSiteKind.PLATFORM_ROLE_SCOPED_RO:
            is_platform_site = True
        else:
            raise SupplyRoTxFenceViolationError(f"UNHANDLED_RO_TX_SITE_KIND:{kind!r}")

        if is_tenant_helper != req_guc:
            raise SupplyRoTxFenceViolationError(
                f"HELPER_GUC_MISMATCH:helper={helper.value}:requires_tenant_guc={req_guc}"
            )
        if is_platform_site == is_tenant_helper:
            raise SupplyRoTxFenceViolationError(
                f"SITE_KIND_HELPER_MISMATCH:site_kind={kind.value}:helper={helper.value}"
            )
        _require_non_blank_text(
            self.remediation_note,
            field_name="remediation_note",
            min_len=8,
            max_len=512,
        )


@dataclass(frozen=True, slots=True)
class SupplyCanaryGrantClosureManifest:
    """Deeply immutable 49-table + 2-view chiral canary closure manifest (`RO_49 & CHIRAL_6 == empty`)."""

    ro_pre_061_tables: tuple[str, ...]
    ro_new_061_064_tables: tuple[str, ...]
    ro_views: tuple[str, ...]
    chiral_write_tables: tuple[str, ...]
    enforced_canary_roles: frozenset[SupplyChiralDbRole]
    revoke_all_before_grant_select: bool = True

    def __post_init__(self) -> None:
        pre = _require_pg_ident_tuple(
            self.ro_pre_061_tables,
            field_name="ro_pre_061_tables",
            expected_len=SUPPLY_CANARY_PRE_061_MISSED_TABLE_COUNT,
        )
        new_t = _require_pg_ident_tuple(
            self.ro_new_061_064_tables,
            field_name="ro_new_061_064_tables",
            expected_len=SUPPLY_CANARY_NEW_061_064_TABLE_COUNT,
        )
        views = _require_pg_ident_tuple(
            self.ro_views,
            field_name="ro_views",
            expected_len=SUPPLY_CANARY_MISSED_VIEW_COUNT,
        )
        chiral = _require_pg_ident_tuple(
            self.chiral_write_tables,
            field_name="chiral_write_tables",
            expected_len=SUPPLY_CHIRAL_CANARY_WRITE_TABLE_COUNT,
        )
        validate_supply_chiral_role_frozenset(
            self.enforced_canary_roles,
            field_name="enforced_canary_roles",
            allowed_subset=frozenset({SupplyChiralDbRole.QUOTATION_CANARY_VERIFIER}),
        )
        revoke_first = validate_supply_strict_bool(
            self.revoke_all_before_grant_select,
            field_name="revoke_all_before_grant_select",
        )
        if not revoke_first:
            raise SupplyCanaryGrantDisjointnessError(
                "P49_REVOKE_ALL_BEFORE_GRANT_SELECT_REQUIRED"
            )
        pre_set = frozenset(pre)
        new_set = frozenset(new_t)
        if pre_set & new_set:
            raise SupplyCanaryGrantDisjointnessError(
                f"DUPLICATE_PRE_AND_NEW_TABLES:{sorted(pre_set & new_set)}"
            )
        ro_all = pre_set | new_set
        chiral_set = frozenset(chiral)
        overlap = ro_all & chiral_set
        if overlap:
            raise SupplyCanaryGrantDisjointnessError(
                f"CHIRAL_CANARY_WRITE_CONTAMINATION:{sorted(overlap)}"
            )
        if pre_set != SUPPLY_CANARY_RO_PRE_061_TABLES:
            raise SupplyCanaryGrantDisjointnessError(
                "PRE_061_CANARY_SET_DRIFT_FROM_HEAD_TRUTH"
            )
        if new_set != SUPPLY_CANARY_RO_NEW_061_064_TABLES:
            raise SupplyCanaryGrantDisjointnessError(
                "NEW_061_064_CANARY_SET_DRIFT"
            )
        if frozenset(views) != SUPPLY_CANARY_RO_CLOSURE_VIEWS:
            raise SupplyCanaryGrantDisjointnessError(
                "MISSED_VIEW_CLOSURE_SET_DRIFT"
            )
        if chiral_set != SUPPLY_CHIRAL_CANARY_WRITE_TABLES:
            raise SupplyCanaryGrantDisjointnessError(
                "CHIRAL_WRITE_TABLE_SET_DRIFT"
            )


@dataclass(frozen=True, slots=True)
class SupplyWormHardeningManifest:
    """Deeply immutable manifest locking SLM-53/54/63 SQL hardening counts and actions."""

    pre_054_worm_truncate_tables: tuple[str, ...]
    unpinned_search_path_functions: tuple[str, ...]
    inline_rls_policies: tuple[tuple[str, str], ...]
    updatable_views_lockdown: tuple[str, ...]
    pre_039_public_revoke_sequences: tuple[str, ...]
    tenant_scoped_uniqueness_tables: tuple[str, ...]
    required_actions: frozenset[SupplyWormHardeningAction]

    def __post_init__(self) -> None:
        worm_t = _require_pg_ident_tuple(
            self.pre_054_worm_truncate_tables,
            field_name="pre_054_worm_truncate_tables",
            expected_len=SUPPLY_PRE_054_WORM_TRUNCATE_TABLE_COUNT,
        )
        if frozenset(worm_t) != SUPPLY_PRE_054_WORM_TRUNCATE_TABLES:
            raise SupplySqlClosureError("WORM_TRUNCATE_TABLE_SET_DRIFT")
        if (
            not isinstance(self.unpinned_search_path_functions, tuple)
            or len(self.unpinned_search_path_functions)
            != SUPPLY_UNPINNED_SEARCH_PATH_FUNCTION_COUNT
        ):
            raise SupplySqlClosureError("UNPINNED_SEARCH_PATH_FN_COUNT_MISMATCH")
        seen_fns: set[str] = set()
        for idx, sig in enumerate(self.unpinned_search_path_functions):
            if type(sig) is not str or not _PG_FN_SIG_RE.fullmatch(sig):
                raise SupplySqlClosureError(
                    f"INVALID_FUNCTION_SIGNATURE:{idx}:{sig!r}"
                )
            if sig in seen_fns:
                raise SupplySqlClosureError(
                    f"DUPLICATE_UNPINNED_SEARCH_PATH_FN:{sig!r}"
                )
            seen_fns.add(sig)
        if frozenset(seen_fns) != frozenset(SUPPLY_UNPINNED_SEARCH_PATH_FUNCTIONS):
            raise SupplySqlClosureError("UNPINNED_SEARCH_PATH_FN_SET_DRIFT")
        if (
            not isinstance(self.inline_rls_policies, tuple)
            or len(self.inline_rls_policies)
            != SUPPLY_INLINE_RLS_POLICY_NORMALIZATION_COUNT
        ):
            raise SupplySqlClosureError("INLINE_RLS_POLICY_COUNT_MISMATCH")
        seen_rls: set[tuple[str, str]] = set()
        for idx, pair in enumerate(self.inline_rls_policies):
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise SupplySqlClosureError(f"INVALID_RLS_POLICY_PAIR:{idx}")
            tbl, pol = pair
            if (
                type(tbl) is not str
                or not _PG_IDENT_RE.fullmatch(tbl)
                or type(pol) is not str
                or not _PG_IDENT_RE.fullmatch(pol)
            ):
                raise SupplySqlClosureError(f"INVALID_RLS_IDENT:{idx}:{pair!r}")
            canon_pair = (tbl, pol)
            if canon_pair in seen_rls:
                raise SupplySqlClosureError(
                    f"DUPLICATE_INLINE_RLS_POLICY:{canon_pair!r}"
                )
            seen_rls.add(canon_pair)
        if frozenset(seen_rls) != frozenset(SUPPLY_INLINE_RLS_POLICIES_TO_NORMALIZE):
            raise SupplySqlClosureError("INLINE_RLS_POLICY_SET_DRIFT")
        views = _require_pg_ident_tuple(
            self.updatable_views_lockdown,
            field_name="updatable_views_lockdown",
            expected_len=SUPPLY_UPDATABLE_VIEW_LOCKDOWN_COUNT,
        )
        if frozenset(views) != SUPPLY_UPDATABLE_VIEWS_LOCKDOWN:
            raise SupplySqlClosureError("UPDATABLE_VIEWS_LOCKDOWN_SET_DRIFT")
        seqs = _require_pg_ident_tuple(
            self.pre_039_public_revoke_sequences,
            field_name="pre_039_public_revoke_sequences",
            expected_len=SUPPLY_PRE_039_SEQUENCE_PUBLIC_REVOKE_COUNT,
        )
        if frozenset(seqs) != SUPPLY_PRE_039_PUBLIC_REVOKE_SEQUENCES:
            raise SupplySqlClosureError("PRE_039_SEQUENCE_SET_DRIFT")
        uniq_t = _require_pg_ident_tuple(
            self.tenant_scoped_uniqueness_tables,
            field_name="tenant_scoped_uniqueness_tables",
            expected_len=SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGET_COUNT,
        )
        if frozenset(uniq_t) != SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGETS:
            raise SupplySqlClosureError("UNIQUENESS_TARGET_SET_DRIFT")
        actions = validate_supply_hardening_action_frozenset(
            self.required_actions, field_name="required_actions"
        )
        if actions != _ALL_WORM_HARDENING_ACTIONS:
            raise SupplySqlClosureError("INCOMPLETE_WORM_HARDENING_ACTIONS")


@dataclass(frozen=True, slots=True)
class SupplyKedaCounterSpecRecord:
    """Deeply immutable contract for 065 KEDA WITH INHERIT FALSE counter ownership dance."""

    function_kind: SupplyKedaCounterFunctionKind
    owner_role: SupplyChiralDbRole
    grant_set_true_before_ddl: bool
    reset_role_after_ddl: bool
    restore_set_false_after_ddl: bool
    null_lease_3vl_guarded: bool
    counts_triage_reanalysis_runs: bool
    counts_template_asset_staged: bool
    max_runnable_count_ceiling: int

    def __post_init__(self) -> None:
        if isinstance(self.function_kind, SupplyKedaCounterFunctionKind):
            fn_kind = self.function_kind
        elif type(self.function_kind) is str:
            try:
                fn_kind = SupplyKedaCounterFunctionKind(self.function_kind)
            except ValueError as exc:
                raise SupplyKedaCounterContractError(f"INVALID_KEDA_FN_KIND:{exc}") from exc
        else:
            raise SupplyKedaCounterContractError(
                f"INVALID_KEDA_FN_KIND_TYPE:got={type(self.function_kind).__name__}"
            )
        if (
            not isinstance(fn_kind, SupplyKedaCounterFunctionKind)
            or fn_kind not in _ALL_KEDA_COUNTER_KINDS
        ):
            raise SupplyKedaCounterContractError(f"INVALID_KEDA_FN_KIND:{fn_kind!r}")

        if isinstance(self.owner_role, SupplyChiralDbRole):
            owner = self.owner_role
        elif type(self.owner_role) is str:
            try:
                owner = SupplyChiralDbRole(self.owner_role)
            except ValueError as exc:
                raise SupplyKedaCounterContractError(f"INVALID_KEDA_OWNER:{exc}") from exc
        else:
            raise SupplyKedaCounterContractError(
                f"INVALID_KEDA_OWNER_TYPE:got={type(self.owner_role).__name__}"
            )
        if (
            not isinstance(owner, SupplyChiralDbRole)
            or owner not in _ALL_CHIRAL_DB_ROLES
            or owner is not SupplyChiralDbRole.QUOTATION_KEDA_COUNTER_OWNER
        ):
            raise SupplyKedaCounterContractError(
                f"KEDA_COUNTER_OWNER_MISMATCH:{owner!r}"
            )

        if type(self.function_kind) is not SupplyKedaCounterFunctionKind:
            object.__setattr__(self, "function_kind", fn_kind)
        if type(self.owner_role) is not SupplyChiralDbRole:
            object.__setattr__(self, "owner_role", owner)
        set_true = validate_supply_strict_bool(
            self.grant_set_true_before_ddl, field_name="grant_set_true_before_ddl"
        )
        reset_r = validate_supply_strict_bool(
            self.reset_role_after_ddl, field_name="reset_role_after_ddl"
        )
        set_false = validate_supply_strict_bool(
            self.restore_set_false_after_ddl, field_name="restore_set_false_after_ddl"
        )
        null_3vl = validate_supply_strict_bool(
            self.null_lease_3vl_guarded, field_name="null_lease_3vl_guarded"
        )
        if not (set_true and reset_r and set_false and null_3vl):
            raise SupplyKedaCounterContractError(
                "KEDA_WITH_INHERIT_FALSE_DANCE_AND_3VL_GUARD_MANDATORY"
            )
        c_triage = validate_supply_strict_bool(
            self.counts_triage_reanalysis_runs,
            field_name="counts_triage_reanalysis_runs",
        )
        c_tmpl = validate_supply_strict_bool(
            self.counts_template_asset_staged,
            field_name="counts_template_asset_staged",
        )
        if fn_kind is SupplyKedaCounterFunctionKind.RUNNABLE_INGESTION_WORK_ITEMS:
            if not c_triage or c_tmpl:
                raise SupplyKedaCounterContractError(
                    "INGESTION_COUNTER_SCOPE_MISMATCH"
                )
        elif fn_kind is SupplyKedaCounterFunctionKind.RUNNABLE_COMPILER_OUTBOX_EVENTS:
            if c_triage or not c_tmpl:
                raise SupplyKedaCounterContractError(
                    "COMPILER_COUNTER_SCOPE_MISMATCH"
                )
        else:
            raise SupplyKedaCounterContractError(
                f"UNHANDLED_KEDA_COUNTER_KIND:{fn_kind!r}"
            )
        validate_supply_strict_non_bool_int(
            self.max_runnable_count_ceiling,
            field_name="max_runnable_count_ceiling",
            min_value=1,
            max_value=PG_BIGINT_MAX,
        )


@dataclass(frozen=True, slots=True)
class SupplyWalLsnFenceEvaluationRecord:
    """Wire-JSON-bijective Frame 2B WAL-LSN causal fence evaluation record."""

    tenant_id: str
    query_min_wal_lsn: str | None
    header_min_wal_lsn: str | None
    effective_min_wal_lsn: str | None
    observed_server_wal_lsn: str
    resolution_source: SupplyWalLsnResolutionSource
    server_in_recovery: bool
    sleep_iterations_executed: int
    timeout_budget_ms: int
    fence_passed: bool
    outcome: SupplyWalLsnFenceOutcome
    http_status_code: int
    evaluated_by_note: str

    def __post_init__(self) -> None:
        _require_canonical_uuid(self.tenant_id, field_name="tenant_id")
        observed = parse_canonical_supply_wal_lsn(self.observed_server_wal_lsn)
        expected_eff, expected_src = resolve_effective_supply_min_wal_lsn(
            query_min_wal_lsn=self.query_min_wal_lsn,
            header_min_wal_lsn=self.header_min_wal_lsn,
        )
        if isinstance(self.resolution_source, SupplyWalLsnResolutionSource):
            src = self.resolution_source
        elif type(self.resolution_source) is str:
            try:
                src = SupplyWalLsnResolutionSource(self.resolution_source)
            except ValueError as exc:
                raise SupplyWalLsnFormatError(
                    f"INVALID_WAL_LSN_RESOLUTION_SOURCE:{exc}"
                ) from exc
        else:
            raise SupplyWalLsnFormatError(
                f"INVALID_WAL_LSN_RESOLUTION_SOURCE_TYPE:got={type(self.resolution_source).__name__}"
            )
        if (
            not isinstance(src, SupplyWalLsnResolutionSource)
            or src not in _ALL_WAL_LSN_RESOLUTION_SOURCES
        ):
            raise SupplyWalLsnFormatError(f"INVALID_WAL_LSN_RESOLUTION_SOURCE:{src!r}")

        if isinstance(self.outcome, SupplyWalLsnFenceOutcome):
            out = self.outcome
        elif type(self.outcome) is str:
            try:
                out = SupplyWalLsnFenceOutcome(self.outcome)
            except ValueError as exc:
                raise SupplyWalLsnFormatError(f"INVALID_WAL_LSN_OUTCOME:{exc}") from exc
        else:
            raise SupplyWalLsnFormatError(
                f"INVALID_WAL_LSN_OUTCOME_TYPE:got={type(self.outcome).__name__}"
            )
        if (
            not isinstance(out, SupplyWalLsnFenceOutcome)
            or out not in _ALL_WAL_LSN_FENCE_OUTCOMES
        ):
            raise SupplyWalLsnFormatError(f"INVALID_WAL_LSN_OUTCOME:{out!r}")

        if type(self.resolution_source) is not SupplyWalLsnResolutionSource:
            object.__setattr__(self, "resolution_source", src)
        if type(self.outcome) is not SupplyWalLsnFenceOutcome:
            object.__setattr__(self, "outcome", out)
        if src != expected_src:
            raise SupplyWalLsnFormatError(
                f"RESOLUTION_SOURCE_MISMATCH:got={src.value}:expected={expected_src.value}"
            )
        expected_eff_str = expected_eff.canonical_str if expected_eff is not None else None
        if self.effective_min_wal_lsn != expected_eff_str:
            raise SupplyWalLsnFormatError(
                f"EFFECTIVE_WAL_LSN_MISMATCH:got={self.effective_min_wal_lsn!r}:expected={expected_eff_str!r}"
            )
        in_rec = validate_supply_strict_bool(
            self.server_in_recovery, field_name="server_in_recovery"
        )
        sleeps = validate_supply_strict_non_bool_int(
            self.sleep_iterations_executed,
            field_name="sleep_iterations_executed",
            min_value=0,
            max_value=1000,
        )
        validate_supply_strict_non_bool_int(
            self.timeout_budget_ms,
            field_name="timeout_budget_ms",
            min_value=50,
            max_value=10000,
        )
        passed = validate_supply_strict_bool(
            self.fence_passed, field_name="fence_passed"
        )
        status = validate_supply_strict_non_bool_int(
            self.http_status_code,
            field_name="http_status_code",
            min_value=200,
            max_value=503,
        )
        if status not in (200, 503):
            raise SupplyWalLsnFormatError(
                f"INVALID_WAL_LSN_HTTP_STATUS:{status}"
            )
        if passed and status != 200:
            raise SupplyWalLsnFormatError("PASSED_FENCE_REQUIRES_HTTP_200")
        if (not passed) and status != 503:
            raise SupplyWalLsnFormatError("FAILED_FENCE_REQUIRES_HTTP_503")
        if (not in_rec) and sleeps != 0:
            raise SupplyWalLsnFormatError(
                "PRIMARY_NODE_MUST_NEVER_SLEEP_IN_WAL_LSN_FENCE"
            )
        if expected_eff is None:
            if out != SupplyWalLsnFenceOutcome.NO_FENCE_REQUESTED or not passed or sleeps != 0:
                raise SupplyWalLsnFormatError("EMPTY_MIN_LSN_REQUIRES_NO_FENCE_REQUESTED")
        else:
            caught_up = observed >= expected_eff
            if caught_up != passed:
                raise SupplyWalLsnFormatError(
                    f"OBSERVED_VS_MIN_LSN_CONTRADICTION:observed={observed.canonical_str}:min={expected_eff.canonical_str}:passed={passed}"
                )
            if not in_rec:
                expected_out = (
                    SupplyWalLsnFenceOutcome.CAUGHT_UP_PRIMARY
                    if caught_up
                    else SupplyWalLsnFenceOutcome.PRIMARY_FORGED_FUTURE_LSN_REJECTED
                )
            else:
                expected_out = (
                    SupplyWalLsnFenceOutcome.CAUGHT_UP_REPLICA
                    if caught_up
                    else SupplyWalLsnFenceOutcome.REPLICA_FENCE_TIMEOUT_503
                )
            if out != expected_out:
                raise SupplyWalLsnFormatError(
                    f"WAL_LSN_OUTCOME_MISMATCH:got={out.value}:expected={expected_out.value}"
                )
        _require_non_blank_text(
            self.evaluated_by_note,
            field_name="evaluated_by_note",
            min_len=4,
            max_len=256,
        )


# ---------------------------------------------------------------------------
# 7. Canonical Pure Evaluators & Manifest Builders
# ---------------------------------------------------------------------------


def evaluate_supply_wal_lsn_fence_decision(
    *,
    tenant_id: str,
    query_min_wal_lsn: str | None,
    header_min_wal_lsn: str | None,
    observed_server_wal_lsn: str,
    server_in_recovery: bool,
    sleep_iterations_executed: int = 0,
    timeout_budget_ms: int = 2000,
    evaluated_by_note: str = "pg_pool.wait_for_wal_lsn_fence",
) -> SupplyWalLsnFenceEvaluationRecord:
    """Pure Ring-0 mirror of hardened pg_pool.wait_for_wal_lsn_fence (0 sleeps on primary; `SP-35`)."""
    # Validate all entry arguments strictly BEFORE any early-return branch (`SP-35`)
    _require_canonical_uuid(tenant_id, field_name="tenant_id")
    observed = parse_canonical_supply_wal_lsn(observed_server_wal_lsn)
    effective, source = resolve_effective_supply_min_wal_lsn(
        query_min_wal_lsn=query_min_wal_lsn,
        header_min_wal_lsn=header_min_wal_lsn,
    )
    in_rec = validate_supply_strict_bool(
        server_in_recovery, field_name="server_in_recovery"
    )
    validated_sleeps = validate_supply_strict_non_bool_int(
        sleep_iterations_executed,
        field_name="sleep_iterations_executed",
        min_value=0,
        max_value=1000,
    )
    validated_budget_ms = validate_supply_strict_non_bool_int(
        timeout_budget_ms,
        field_name="timeout_budget_ms",
        min_value=50,
        max_value=10000,
    )
    _require_non_blank_text(
        evaluated_by_note,
        field_name="evaluated_by_note",
        min_len=4,
        max_len=256,
    )
    if effective is None:
        return SupplyWalLsnFenceEvaluationRecord(
            tenant_id=tenant_id,
            query_min_wal_lsn=None,
            header_min_wal_lsn=None,
            effective_min_wal_lsn=None,
            observed_server_wal_lsn=observed.canonical_str,
            resolution_source=source,
            server_in_recovery=in_rec,
            sleep_iterations_executed=0,
            timeout_budget_ms=validated_budget_ms,
            fence_passed=True,
            outcome=SupplyWalLsnFenceOutcome.NO_FENCE_REQUESTED,
            http_status_code=200,
            evaluated_by_note=evaluated_by_note,
        )
    caught_up = observed >= effective
    if not in_rec:
        outcome = (
            SupplyWalLsnFenceOutcome.CAUGHT_UP_PRIMARY
            if caught_up
            else SupplyWalLsnFenceOutcome.PRIMARY_FORGED_FUTURE_LSN_REJECTED
        )
        effective_sleeps = 0
    else:
        outcome = (
            SupplyWalLsnFenceOutcome.CAUGHT_UP_REPLICA
            if caught_up
            else SupplyWalLsnFenceOutcome.REPLICA_FENCE_TIMEOUT_503
        )
        effective_sleeps = validated_sleeps
    return SupplyWalLsnFenceEvaluationRecord(
        tenant_id=tenant_id,
        query_min_wal_lsn=query_min_wal_lsn,
        header_min_wal_lsn=header_min_wal_lsn,
        effective_min_wal_lsn=effective.canonical_str,
        observed_server_wal_lsn=observed.canonical_str,
        resolution_source=source,
        server_in_recovery=in_rec,
        sleep_iterations_executed=effective_sleeps,
        timeout_budget_ms=validated_budget_ms,
        fence_passed=caught_up,
        outcome=outcome,
        http_status_code=200 if caught_up else 503,
        evaluated_by_note=evaluated_by_note,
    )


def assert_canary_grant_chiral_disjointness(
    manifest: SupplyCanaryGrantClosureManifest,
) -> None:
    """Double-checks RO_49 & CHIRAL_6 == empty and total static table coverage == 49."""
    if not isinstance(manifest, SupplyCanaryGrantClosureManifest):
        raise SupplyCanaryGrantDisjointnessError("MANIFEST_INSTANCE_REQUIRED")
    ro_union = frozenset(manifest.ro_pre_061_tables) | frozenset(
        manifest.ro_new_061_064_tables
    )
    chiral = frozenset(manifest.chiral_write_tables)
    if len(ro_union) != SUPPLY_CANARY_TOTAL_CLOSURE_TABLE_COUNT:
        raise SupplyCanaryGrantDisjointnessError(
            f"EXPECTED_49_RO_TABLES:got={len(ro_union)}"
        )
    if ro_union & chiral:
        raise SupplyCanaryGrantDisjointnessError(
            f"NON_EMPTY_CHIRAL_INTERSECTION:{sorted(ro_union & chiral)}"
        )


def assert_keda_counter_not_phantom(function_name: str) -> SupplyKedaCounterFunctionKind:
    """Rejects phantom count_runnable_supply_triage_and_guild_jobs and unknown names (`SP-35`)."""
    if isinstance(function_name, SupplyKedaCounterFunctionKind):
        member = function_name
    elif type(function_name) is str:
        if function_name in SUPPLY_PHANTOM_KEDA_FUNCTION_DENYSET:
            raise SupplyKedaCounterContractError(
                f"PHANTOM_OR_FORBIDDEN_KEDA_FUNCTION:{function_name!r}"
            )
        try:
            member = SupplyKedaCounterFunctionKind(function_name)
        except ValueError as exc:
            raise SupplyKedaCounterContractError(
                f"UNREGISTERED_SUPPLY_KEDA_FUNCTION:{function_name!r}"
            ) from exc
    else:
        raise SupplyKedaCounterContractError(
            f"PHANTOM_OR_FORBIDDEN_KEDA_FUNCTION:{function_name!r}"
        )
    if (
        not isinstance(member, SupplyKedaCounterFunctionKind)
        or member not in _ALL_KEDA_COUNTER_KINDS
    ):
        raise SupplyKedaCounterContractError(
            f"UNREGISTERED_SUPPLY_KEDA_FUNCTION:{function_name!r}"
        )
    return member


def build_canonical_canary_grant_closure_manifest() -> SupplyCanaryGrantClosureManifest:
    """Builds the authoritative 49-table + 2-view chiral canary closure manifest."""
    return SupplyCanaryGrantClosureManifest(
        ro_pre_061_tables=tuple(sorted(SUPPLY_CANARY_RO_PRE_061_TABLES)),
        ro_new_061_064_tables=tuple(sorted(SUPPLY_CANARY_RO_NEW_061_064_TABLES)),
        ro_views=tuple(sorted(SUPPLY_CANARY_RO_CLOSURE_VIEWS)),
        chiral_write_tables=tuple(sorted(SUPPLY_CHIRAL_CANARY_WRITE_TABLES)),
        enforced_canary_roles=frozenset({SupplyChiralDbRole.QUOTATION_CANARY_VERIFIER}),
        revoke_all_before_grant_select=True,
    )


def build_canonical_worm_hardening_manifest() -> SupplyWormHardeningManifest:
    """Builds the authoritative SLM-53/54/63 PG16 WORM & search_path hardening manifest."""
    return SupplyWormHardeningManifest(
        pre_054_worm_truncate_tables=tuple(sorted(SUPPLY_PRE_054_WORM_TRUNCATE_TABLES)),
        unpinned_search_path_functions=SUPPLY_UNPINNED_SEARCH_PATH_FUNCTIONS,
        inline_rls_policies=SUPPLY_INLINE_RLS_POLICIES_TO_NORMALIZE,
        updatable_views_lockdown=tuple(sorted(SUPPLY_UPDATABLE_VIEWS_LOCKDOWN)),
        pre_039_public_revoke_sequences=tuple(sorted(SUPPLY_PRE_039_PUBLIC_REVOKE_SEQUENCES)),
        tenant_scoped_uniqueness_tables=tuple(sorted(SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGETS)),
        required_actions=frozenset(SupplyWormHardeningAction),
    )


__all__ = (
    "PG_BIGINT_MAX",
    "SUPPLY_ALLOWED_RUNTIME_ROLES",
    "SUPPLY_CANARY_MISSED_VIEW_COUNT",
    "SUPPLY_CANARY_NEW_061_064_TABLE_COUNT",
    "SUPPLY_CANARY_PRE_061_MISSED_TABLE_COUNT",
    "SUPPLY_CANARY_RO_CLOSURE_TABLES",
    "SUPPLY_CANARY_RO_CLOSURE_VIEWS",
    "SUPPLY_CANARY_RO_NEW_061_064_TABLES",
    "SUPPLY_CANARY_RO_PRE_061_TABLES",
    "SUPPLY_CANARY_TOTAL_CLOSURE_TABLE_COUNT",
    "SUPPLY_CHIRAL_CANARY_WRITE_TABLES",
    "SUPPLY_CHIRAL_CANARY_WRITE_TABLE_COUNT",
    "SUPPLY_COMPILER_OUTBOX_COUNTED_EVENTS",
    "SUPPLY_INLINE_RLS_POLICIES_TO_NORMALIZE",
    "SUPPLY_INLINE_RLS_POLICY_NORMALIZATION_COUNT",
    "SUPPLY_PG_ADAPTER_POOL_GUARD_MISSING_COUNT",
    "SUPPLY_PHANTOM_KEDA_FUNCTION_DENYSET",
    "SUPPLY_PLATFORM_ROLE_SCOPED_RO_COUNT",
    "SUPPLY_PRE_039_PUBLIC_REVOKE_SEQUENCES",
    "SUPPLY_PRE_039_SEQUENCE_PUBLIC_REVOKE_COUNT",
    "SUPPLY_PRE_054_WORM_TRUNCATE_TABLES",
    "SUPPLY_PRE_054_WORM_TRUNCATE_TABLE_COUNT",
    "SUPPLY_RO_TX_MIGRATION_TARGET_COUNT",
    "SUPPLY_RO_TX_TOTAL_AUDITED_COUNT",
    "SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGETS",
    "SUPPLY_TENANT_SCOPED_UNIQUENESS_TARGET_COUNT",
    "SUPPLY_UNPINNED_SEARCH_PATH_FUNCTIONS",
    "SUPPLY_UNPINNED_SEARCH_PATH_FUNCTION_COUNT",
    "SUPPLY_UPDATABLE_VIEWS_LOCKDOWN",
    "SUPPLY_UPDATABLE_VIEW_LOCKDOWN_COUNT",
    "SUPPLY_WAL_LSN_MAX_UINT64",
    "SupplyCanaryGrantClosureManifest",
    "SupplyCanaryGrantDisjointnessError",
    "SupplyCanaryGrantMode",
    "SupplyChiralDbRole",
    "SupplyKedaCounterContractError",
    "SupplyKedaCounterFunctionKind",
    "SupplyKedaCounterSpecRecord",
    "SupplyRoTxFenceAuditRecord",
    "SupplyRoTxFenceViolationError",
    "SupplyRoTxHelperTarget",
    "SupplyRoTxSiteKind",
    "SupplySqlClosureError",
    "SupplySqlClosureIntegerError",
    "SupplyWalLsnFenceEvaluationRecord",
    "SupplyWalLsnFenceOutcome",
    "SupplyWalLsnFormatError",
    "SupplyWalLsnResolutionSource",
    "SupplyWalLsnWatermark",
    "SupplyWormHardeningAction",
    "SupplyWormHardeningManifest",
    "assert_canary_grant_chiral_disjointness",
    "assert_keda_counter_not_phantom",
    "build_canonical_canary_grant_closure_manifest",
    "build_canonical_worm_hardening_manifest",
    "evaluate_supply_wal_lsn_fence_decision",
    "parse_canonical_supply_wal_lsn",
    "resolve_effective_supply_min_wal_lsn",
    "validate_supply_chiral_role_frozenset",
    "validate_supply_hardening_action_frozenset",
    "validate_supply_strict_bool",
    "validate_supply_strict_non_bool_int",
)
