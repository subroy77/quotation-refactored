"""Ring 0 Shared Kernel Technical Lyapunov Potential, Saga Rollover & 4-Zone Attention Contracts (`Q-DS-40`, `Q-DS-41`).

Pure Python stdlib frozen value objects and archive URI builders (`0` upward imports, `0` floats, `0` `Any`).
Enforces `P-44` (`\\A...\\Z` + `re.ASCII`) and `P-47` strict non-bool integer validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from uuid import UUID

MAX_MACRO_REENTRY_CYCLES: int = 2

MAX_MICRO_CEGAR_CYCLES: int = 3

MAX_EVENTS_PER_SAGA_GENERATION: int = 200

MAX_SAFE_BLOB_KEY_CHARS: int = 221

DEMAND_SANITIZED_CONTAINER: str = "demand-rfq-sanitized"

_SHA256_HEX_CHARS: frozenset[str] = frozenset("0123456789abcdef")

_SAFE_BLOB_NAME_RE = re.compile(r"\A[a-zA-Z0-9][a-zA-Z0-9._/-]{0,220}\Z", re.ASCII)

_ARCHIVE_BLOB_KEY_RE = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"/saga_generations/"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"/[0-9a-f]{64}\.json\.zst\Z",
    re.ASCII,
)


def _validate_sha256_hex(field_name: str, digest: str) -> None:
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in _SHA256_HEX_CHARS for ch in digest):
        raise ValueError(f"INVALID_SHA256_DIGEST:{field_name}")


def _require_non_negative_strict_int(field_name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"NON_NEGATIVE_STRICT_INT_REQUIRED:{field_name}")


def build_saga_generation_archive_blob_key(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    archive_sha256: str,
) -> str:
    """Build leading-tenant full-64-hex blob key (164 <= 221 chars) failing closed on tenant_id=None."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VAULT")
    clean_sha = archive_sha256.strip().lower()
    if len(clean_sha) != 64 or any(ch not in _SHA256_HEX_CHARS for ch in clean_sha):
        raise ValueError("NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN")
    key = (
        f"{str(tenant_id).lower()}/saga_generations/"
        f"{str(quote_case_uuid).lower()}/{clean_sha}.json.zst"
    )
    if len(key) > MAX_SAFE_BLOB_KEY_CHARS or not _SAFE_BLOB_NAME_RE.fullmatch(key):
        raise ValueError(f"BLOB_KEY_EXCEEDS_SAFE_LIMIT:{len(key)}")
    return key


def build_saga_generation_archive_blob_uri(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    archive_sha256: str,
) -> str:
    """Build canonical blob://demand-rfq-sanitized/{tenant_id}/saga_generations/... URI."""
    blob_key = build_saga_generation_archive_blob_key(
        tenant_id=tenant_id,
        quote_case_uuid=quote_case_uuid,
        archive_sha256=archive_sha256,
    )
    return f"blob://{DEMAND_SANITIZED_CONTAINER}/{blob_key}"


class TombstoneLoopOrigin(StrEnum):
    """Unified cross-loop origin tag preventing 2-cycle ping-pong across CEGAR, Loop A, Loop C, and Recall."""

    MICRO_CEGAR = "MICRO_CEGAR"
    LOOP_A_SOURCING = "LOOP_A_SOURCING"
    LOOP_C_VALUE_ENG = "LOOP_C_VALUE_ENG"
    EPOCH_RECALL = "EPOCH_RECALL"


@dataclass(frozen=True, order=True, slots=True)
class TechnicalLyapunovPotential:
    """Float-free, currency-free well-ordered convergence potential over Z>=0^7 aligned with precedence poset."""

    unresolved_hard_safety_veto_count: int
    unresolved_statutory_or_cert_gap_count: int
    unresolved_missing_mandatory_fact_count: int
    open_world_escape_o_count: int
    lead_time_sla_breach_count: int
    explicit_buyer_deviation_count: int
    weighted_preference_rank_sum: int

    def __post_init__(self) -> None:
        coords = (
            ("unresolved_hard_safety_veto_count", self.unresolved_hard_safety_veto_count),
            ("unresolved_statutory_or_cert_gap_count", self.unresolved_statutory_or_cert_gap_count),
            ("unresolved_missing_mandatory_fact_count", self.unresolved_missing_mandatory_fact_count),
            ("open_world_escape_o_count", self.open_world_escape_o_count),
            ("lead_time_sla_breach_count", self.lead_time_sla_breach_count),
            ("explicit_buyer_deviation_count", self.explicit_buyer_deviation_count),
            ("weighted_preference_rank_sum", self.weighted_preference_rank_sum),
        )
        for name, coord in coords:
            if isinstance(coord, bool) or not isinstance(coord, int) or coord < 0:
                raise ValueError(f"LYAPUNOV_NEGATIVE_OR_BOOL_COORDINATE_FORBIDDEN:{name}")

    def strictly_descends_from(self, prior: TechnicalLyapunovPotential) -> bool:
        return self < prior


@dataclass(frozen=True, slots=True)
class SagaGenerationRolloverReceipt:
    """Hash-chained 200-event Continue-As-New WORM rollover receipt with drained Signal Inbox watermark."""

    prior_generation: int
    next_generation: int
    closed_event_count: int
    event_archive_blob_uri: str
    event_archive_sha256: str
    state_snapshot_sha256: str
    prior_generation_chain_sha256: str
    next_generation_chain_sha256: str
    last_processed_signal_seq: int

    def __post_init__(self) -> None:
        _require_non_negative_strict_int("prior_generation", self.prior_generation)
        _require_non_negative_strict_int("next_generation", self.next_generation)
        _require_non_negative_strict_int("closed_event_count", self.closed_event_count)
        _require_non_negative_strict_int("last_processed_signal_seq", self.last_processed_signal_seq)
        if self.prior_generation < 1 or self.next_generation != self.prior_generation + 1:
            raise ValueError("SAGA_GENERATION_MUST_INCREMENT_BY_ONE")
        if not (1 <= self.closed_event_count <= MAX_EVENTS_PER_SAGA_GENERATION):
            raise ValueError("SAGA_GENERATION_EVENT_COUNT_OUT_OF_RANGE")
        _validate_sha256_hex("event_archive_sha256", self.event_archive_sha256)
        _validate_sha256_hex("state_snapshot_sha256", self.state_snapshot_sha256)
        _validate_sha256_hex("prior_generation_chain_sha256", self.prior_generation_chain_sha256)
        _validate_sha256_hex("next_generation_chain_sha256", self.next_generation_chain_sha256)
        expected_prefix = f"blob://{DEMAND_SANITIZED_CONTAINER}/"
        if not self.event_archive_blob_uri.startswith(expected_prefix):
            raise ValueError("SAGA_ARCHIVE_URI_INVALID_CONTAINER_PREFIX")
        blob_key = self.event_archive_blob_uri[len(expected_prefix) :]
        if (
            ".." in blob_key
            or len(blob_key) > MAX_SAFE_BLOB_KEY_CHARS
            or not _SAFE_BLOB_NAME_RE.fullmatch(blob_key)
            or not _ARCHIVE_BLOB_KEY_RE.fullmatch(blob_key)
            or not blob_key.endswith(f"/{self.event_archive_sha256}.json.zst")
        ):
            raise ValueError("SAGA_ARCHIVE_URI_KEY_OR_SHA_MISMATCH")


ZONE_1_MAX_TOKENS: int = 1_600

ZONE_2_MAX_TOKENS: int = 1_500

ZONE_2_PER_SUBGROUP_MAX_TOKENS: int = 300

ZONE_3_MAX_TOKENS: int = 2_400

ZONE_3_MAX_COUPLED_SUBCLUSTERS: int = 40

ZONE_3_MAX_UTF8_BYTES: int = 12_288

ZONE_4_MAX_TOKENS: int = 644

ATTENTION_FRAME_MAX_TOTAL_TOKENS: int = 6_144

EXPAND_STATE_HANDLE_MAX_TOKENS: int = 400

REVERSIBLE_HANDLE_MAX_BYTES: int = 64

FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS: frozenset[str] = frozenset(
    {
        "quantity",
        "unit_price",
        "extended_amount",
        "discount_pct",
        "authoritative_worm_uri",
    }
)


@dataclass(frozen=True, slots=True)
class ReversibleStateHandle:
    """Sanitized cognitive pointer: <= 64 B compact Zone-4 wire token paired with full 64-hex Blob digest (0 WORM URI)."""

    handle_id: str
    turn_seq: int
    sanitized_projection_sha256: str
    compact_wire_bytes_len: int

    def __post_init__(self) -> None:
        _require_non_negative_strict_int("turn_seq", self.turn_seq)
        _require_non_negative_strict_int("compact_wire_bytes_len", self.compact_wire_bytes_len)
        if not self.handle_id or self.turn_seq < 0:
            raise ValueError("INVALID_REVERSIBLE_STATE_HANDLE_IDENTITY")
        if not (1 <= self.compact_wire_bytes_len <= REVERSIBLE_HANDLE_MAX_BYTES):
            raise ValueError("REVERSIBLE_STATE_HANDLE_EXCEEDS_64_BYTES")
        _validate_sha256_hex("sanitized_projection_sha256", self.sanitized_projection_sha256)


@dataclass(frozen=True, slots=True)
class PromptCacheEpochPin:
    """Three-leaf cognitive epoch pin (binds SHA256('{\"skills\":[]}') for pre-skill epoch_0014 bundles)."""

    leaf_morphology_sha256: str
    leaf_physics_policy_sha256: str
    leaf_skills_sha256: str
    cognitive_prefix_epoch_sha256: str
    bp1_prefix_sha256: str
    transitive_playbook_sha256: str

    def __post_init__(self) -> None:
        _validate_sha256_hex("leaf_morphology_sha256", self.leaf_morphology_sha256)
        _validate_sha256_hex("leaf_physics_policy_sha256", self.leaf_physics_policy_sha256)
        _validate_sha256_hex("leaf_skills_sha256", self.leaf_skills_sha256)
        _validate_sha256_hex("cognitive_prefix_epoch_sha256", self.cognitive_prefix_epoch_sha256)
        _validate_sha256_hex("bp1_prefix_sha256", self.bp1_prefix_sha256)
        _validate_sha256_hex("transitive_playbook_sha256", self.transitive_playbook_sha256)


@dataclass(frozen=True, slots=True)
class FourZoneAttentionFrame:
    """Immutable Wave-1 4-zone attention frame (<= 6,144 tok) passed to DemandSemanticLifterPort."""

    epoch_pin: PromptCacheEpochPin
    zone_1_frozen_prefix: str
    zone_2_dynamic_context: str
    zone_3_stripped_subclusters_json: str
    zone_4_working_memory: str
    zone_1_tokens: int
    zone_2_tokens: int
    zone_3_tokens: int
    zone_4_tokens: int
    zone_3_coupled_subcluster_count: int
    reversible_handles: tuple[ReversibleStateHandle, ...] = ()

    def __post_init__(self) -> None:
        _require_non_negative_strict_int("zone_1_tokens", self.zone_1_tokens)
        _require_non_negative_strict_int("zone_2_tokens", self.zone_2_tokens)
        _require_non_negative_strict_int("zone_3_tokens", self.zone_3_tokens)
        _require_non_negative_strict_int("zone_4_tokens", self.zone_4_tokens)
        _require_non_negative_strict_int(
            "zone_3_coupled_subcluster_count", self.zone_3_coupled_subcluster_count
        )
        if not (0 <= self.zone_1_tokens <= ZONE_1_MAX_TOKENS):
            raise ValueError("ZONE_1_TOKEN_BUDGET_EXCEEDED")
        if not (0 <= self.zone_2_tokens <= ZONE_2_MAX_TOKENS):
            raise ValueError("ZONE_2_TOKEN_BUDGET_EXCEEDED")
        if not (0 <= self.zone_3_tokens <= ZONE_3_MAX_TOKENS):
            raise ValueError("ZONE_3_TOKEN_BUDGET_EXCEEDED")
        if not (0 <= self.zone_3_coupled_subcluster_count <= ZONE_3_MAX_COUPLED_SUBCLUSTERS):
            raise ValueError("ZONE_3_SUBCLUSTER_COUNT_EXCEEDED")
        if len(self.zone_3_stripped_subclusters_json.encode("utf-8")) > ZONE_3_MAX_UTF8_BYTES:
            raise ValueError("ZONE_3_UTF8_BYTES_EXCEEDED")
        if not (0 <= self.zone_4_tokens <= ZONE_4_MAX_TOKENS):
            raise ValueError("ZONE_4_TOKEN_BUDGET_EXCEEDED")
        if self.total_tokens > ATTENTION_FRAME_MAX_TOTAL_TOKENS:
            raise ValueError("ATTENTION_FRAME_TOTAL_TOKEN_BUDGET_EXCEEDED")

    @property
    def total_tokens(self) -> int:
        return self.zone_1_tokens + self.zone_2_tokens + self.zone_3_tokens + self.zone_4_tokens

    @property
    def prefix_sha256(self) -> str:
        """Read-only compatibility alias for live callers reading .prefix_sha256 -> bp1_prefix_sha256."""
        return self.epoch_pin.bp1_prefix_sha256


__all__: tuple[str, ...] = (
    "ATTENTION_FRAME_MAX_TOTAL_TOKENS",
    "DEMAND_SANITIZED_CONTAINER",
    "EXPAND_STATE_HANDLE_MAX_TOKENS",
    "FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS",
    "FourZoneAttentionFrame",
    "MAX_EVENTS_PER_SAGA_GENERATION",
    "MAX_MACRO_REENTRY_CYCLES",
    "MAX_MICRO_CEGAR_CYCLES",
    "MAX_SAFE_BLOB_KEY_CHARS",
    "PromptCacheEpochPin",
    "REVERSIBLE_HANDLE_MAX_BYTES",
    "ReversibleStateHandle",
    "SagaGenerationRolloverReceipt",
    "TechnicalLyapunovPotential",
    "TombstoneLoopOrigin",
    "ZONE_1_MAX_TOKENS",
    "ZONE_2_MAX_TOKENS",
    "ZONE_2_PER_SUBGROUP_MAX_TOKENS",
    "ZONE_3_MAX_COUPLED_SUBCLUSTERS",
    "ZONE_3_MAX_TOKENS",
    "ZONE_3_MAX_UTF8_BYTES",
    "ZONE_4_MAX_TOKENS",
    "build_saga_generation_archive_blob_key",
    "build_saga_generation_archive_blob_uri",
)
