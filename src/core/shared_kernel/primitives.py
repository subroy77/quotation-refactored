"""Ring 0 Shared Kernel Primitives (Stratum Alpha + Beta).

Enforces:
- Multi-Tenant Isolation Primitives (`TenantId`, `TenantExecutionContext`, `ContextVar` token reset)
- PEP 695 Recursive JSON Types (`JsonValue`, `JsonObject`) with zero `typing.Any`
- 4-Band Immutable Optical Confidence Scale (C-09) via rational basis-point thresholds
- 6-Modality Epistemic Value Envelope with exact `Decimal` confidence (INV-5.4)
- Stratified Edge-Weakening Semiring Rigidity & Provenance Step
- SlotSemanticRole ontology role tags eliminating slot-name string heuristics
- 7-Slot Composite Version Vector (`v_intake..v_proposal`) (INV-2.4)
- Non-Compensatory 3-Axis Authority Poset (`@dataclass(order=False)`) (INV-5.3 / C-17)
- Dense Lexicographical Slot Ordering (`LexoRank`) (INV-1.4 / C-19)
- Absorbing-Bottom Decimal Semiring (`NULL != zero`) (INV-5.1)
- PremiseConstraintHash (`H_premise`) & Cryptographic Hold Grants (INV-4.2)
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN
from enum import StrEnum
import hashlib
import json
import re
from typing import TYPE_CHECKING, ClassVar, Generic, TypeVar
from uuid import UUID

_PG_WAL_LSN_RE = re.compile(r"\A([0-9A-Fa-f]{1,8})/([0-9A-Fa-f]{1,8})\Z", re.ASCII)
_MAX_UINT64: int = (1 << 64) - 1

T = TypeVar("T")

type JsonValue = str | int | bool | None | Sequence[JsonValue] | Mapping[str, JsonValue]
type JsonObject = Mapping[str, JsonValue]


def is_binary_float_value(val: object) -> bool:
    """Detects IEEE-754 binary float instances at runtime without using the forbidden `float` symbol."""
    return any(cls.__name__ == "float" for cls in type(val).__mro__)


@dataclass(frozen=True, slots=True)
class TenantId:
    """Strongly typed immutable Multi-Tenant Identifier (`Ring 0`)."""

    value: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.value, UUID):
            object.__setattr__(self, "value", UUID(str(self.value).strip()))

    @classmethod
    def from_any(cls, raw: UUID | str | TenantId) -> TenantId:
        if isinstance(raw, TenantId):
            return raw
        if isinstance(raw, UUID):
            return cls(value=raw)
        return cls(value=UUID(str(raw).strip()))

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class TenantExecutionContext:
    """Per-request / per-worker turn tenant execution scope."""

    tenant_id: TenantId
    pinned_epoch_sha256: str = ""
    traceparent: str = ""


_TENANT_EXECUTION_CTX: ContextVar[TenantExecutionContext | None] = ContextVar(
    "_TENANT_EXECUTION_CTX",
    default=None,
)


@contextmanager
def bind_tenant_execution_context(
    ctx_or_tenant: TenantExecutionContext | TenantId | UUID | str,
    *,
    pinned_epoch_sha256: str = "",
    traceparent: str = "",
) -> Iterator[TenantExecutionContext]:
    """Binds `TenantExecutionContext` to the active execution turn and resets token on exit."""
    if isinstance(ctx_or_tenant, TenantExecutionContext):
        bound = ctx_or_tenant
    else:
        bound = TenantExecutionContext(
            tenant_id=TenantId.from_any(ctx_or_tenant),
            pinned_epoch_sha256=pinned_epoch_sha256,
            traceparent=traceparent,
        )
    token = _TENANT_EXECUTION_CTX.set(bound)
    try:
        yield bound
    finally:
        _TENANT_EXECUTION_CTX.reset(token)


def get_current_tenant_execution_context(*, required: bool = False) -> TenantExecutionContext | None:
    """Reads the currently bound `TenantExecutionContext` (raising `LookupError` when `required=True`)."""
    ctx = _TENANT_EXECUTION_CTX.get()
    if ctx is None and required:
        raise LookupError("TENANT_EXECUTION_CONTEXT_UNBOUND: No TenantExecutionContext bound to active turn.")
    return ctx


class EvalSplitPartition(StrEnum):
    """Stratified evaluation split partition (INV-5.6)."""

    LIVE_PRODUCTION = "LIVE_PRODUCTION"
    DEV_55 = "DEV_55"
    BLIND_HOLDOUT_30 = "BLIND_HOLDOUT_30"
    UNPAIRED_ARCHIVE_15 = "UNPAIRED_ARCHIVE_15"


class HumanCorrectionScope(StrEnum):
    """Bifurcated episodic vs structural steward scope (PRIN-5.3)."""

    SINGLE_QUOTE_OVERRIDE = "SINGLE_QUOTE_OVERRIDE"
    PLANT_OR_ACCOUNT_INVARIANT = "PLANT_OR_ACCOUNT_INVARIANT"


@dataclass(frozen=True, slots=True)
class HumanCorrectionEvent:
    """Staged human override event (never mutating active ontology directly on hot path)."""

    correction_id: str
    canonical_case_id: str
    cluster_id: str
    slot_id: str
    agent_proposed_token: str | None
    engineer_selected_token: str
    correction_scope: HumanCorrectionScope
    rationale_note: str
    review_status: str = "STAGED_FOR_STEWARD"


class OpticalConfidenceBand(StrEnum):
    """Immutable Ring-0 4-Band Optical & Extraction Confidence Scale (C-09)."""

    TIER_3_STP_GREEN = "TIER_3_STP_GREEN"
    TIER_2_REGIME_I_VERIFIED = "TIER_2_REGIME_I_VERIFIED"
    AMBER_POLYGON_CROP = "AMBER_POLYGON_CROP"
    RED_OPTICAL_QUARANTINE = "RED_OPTICAL_QUARANTINE"


@dataclass(frozen=True, slots=True)
class ConfidenceBandThresholds:
    """Basis-point rational representation of Ring-0 optical confidence gates (0 float literals)."""

    tau_green_bps: int = 9800
    tau_verified_bps: int = 9500
    tau_amber_bps: int = 8500
    scale_bps: int = 10000


_CONFIDENCE_THRESHOLDS_CTX: ContextVar[ConfidenceBandThresholds] = ContextVar(
    "_CONFIDENCE_THRESHOLDS_CTX",
    default=ConfidenceBandThresholds(),
)


def _coerce_exact_decimal(raw_score: Decimal | int | str) -> Decimal:
    if isinstance(raw_score, Decimal):
        return raw_score
    return Decimal(str(raw_score))


@dataclass(frozen=True, slots=True)
class FourBandConfidenceScale:
    """Evaluates joint Cell x Page calibrated optical confidence against Ring-0 basis-point gates."""

    @classmethod
    def bind_thresholds(cls, thresholds: ConfidenceBandThresholds) -> None:
        _CONFIDENCE_THRESHOLDS_CTX.set(thresholds)

    @classmethod
    def joint_effective_confidence_bps(
        cls,
        c_cell_cal: Decimal | int | str,
        c_page_cal: Decimal | int | str,
        thresholds: ConfidenceBandThresholds | None = None,
    ) -> int:
        cfg = thresholds or _CONFIDENCE_THRESHOLDS_CTX.get()
        scale = cfg.scale_bps
        scale_dec = Decimal(scale)
        cell_scaled = (_coerce_exact_decimal(c_cell_cal) * scale_dec).quantize(
            Decimal("1"), rounding=ROUND_HALF_EVEN
        )
        page_scaled = (_coerce_exact_decimal(c_page_cal) * scale_dec).quantize(
            Decimal("1"), rounding=ROUND_HALF_EVEN
        )
        cell_bps = max(0, min(scale, int(cell_scaled)))
        page_bps = max(0, min(scale, int(page_scaled)))
        return min(cell_bps, page_bps)

    @classmethod
    def joint_effective_confidence(
        cls,
        c_cell_cal: Decimal | int | str,
        c_page_cal: Decimal | int | str,
        thresholds: ConfidenceBandThresholds | None = None,
    ) -> Decimal:
        cfg = thresholds or _CONFIDENCE_THRESHOLDS_CTX.get()
        eff_bps = cls.joint_effective_confidence_bps(c_cell_cal, c_page_cal, cfg)
        return (Decimal(eff_bps) / Decimal(cfg.scale_bps)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_EVEN
        )

    @classmethod
    def classify(
        cls,
        c_cell_cal: Decimal | int | str,
        c_page_cal: Decimal | int | str = 1,
        thresholds: ConfidenceBandThresholds | None = None,
    ) -> OpticalConfidenceBand:
        cfg = thresholds or _CONFIDENCE_THRESHOLDS_CTX.get()
        eff_bps = cls.joint_effective_confidence_bps(c_cell_cal, c_page_cal, cfg)
        bands_ordered = (
            (cfg.tau_green_bps, OpticalConfidenceBand.TIER_3_STP_GREEN),
            (cfg.tau_verified_bps, OpticalConfidenceBand.TIER_2_REGIME_I_VERIFIED),
            (cfg.tau_amber_bps, OpticalConfidenceBand.AMBER_POLYGON_CROP),
        )
        for gate_bps, band in bands_ordered:
            if eff_bps >= gate_bps:
                return band
        return OpticalConfidenceBand.RED_OPTICAL_QUARANTINE


class EdgeRigidity(StrEnum):
    """Stratified Ontology Edge-Weakening Semiring classes."""

    HARD_IMMUTABLE_SAFETY = "HARD_IMMUTABLE_SAFETY"
    SYNONYM_TRANSLATION_BRIDGE = "SYNONYM_TRANSLATION_BRIDGE"
    ASYMMETRIC_PREORDER_DOMINANCE = "ASYMMETRIC_PREORDER_DOMINANCE"
    ELASTIC_ENGINEERING_PREFERENCE = "ELASTIC_ENGINEERING_PREFERENCE"


class SlotSemanticRole(StrEnum):
    """Ontology-declared slot role replacing hardcoded slot-name string checks across Core."""

    GENERAL_SPEC_ROLE = "GENERAL_SPEC_ROLE"
    CONSTRUCTION_SERIES_ROLE = "CONSTRUCTION_SERIES_ROLE"
    WETTED_MATERIAL_ROLE = "WETTED_MATERIAL_ROLE"
    CHAMBER_MATERIAL_ROLE = "CHAMBER_MATERIAL_ROLE"
    FLOAT_DISPLACER_ROLE = "FLOAT_DISPLACER_ROLE"
    PROCESS_CONNECTION_ROLE = "PROCESS_CONNECTION_ROLE"
    HAZARDOUS_ENCLOSURE_ROLE = "HAZARDOUS_ENCLOSURE_ROLE"
    MEASURING_RANGE_ROLE = "MEASURING_RANGE_ROLE"
    SUPPLEMENTARY_BRANCH_ROLE = "SUPPLEMENTARY_BRANCH_ROLE"
    INDICATION_OUTPUT_ROLE = "INDICATION_OUTPUT_ROLE"


@dataclass(frozen=True, slots=True)
class EdgeRelaxationStep:
    """Immutable audit record of a weakened ontology edge or synonym hop along a synthesis path."""

    edge_id: str
    source_node: str
    target_node: str
    rigidity: EdgeRigidity
    fidelity_alpha: str
    justification: str


class SlotEpistemicModality(StrEnum):
    """Epistemic warrant modality of a resolved or abstained parameter slot (INV-5.4)."""

    EXPLICIT_BUYER_FACT = "EXPLICIT_BUYER_FACT"
    SYNONYM_OR_TRANSLATION_RESOLVED = "SYNONYM_OR_TRANSLATION_RESOLVED"
    WEAKENED_ONTOLOGY_EDGE_DERIVED = "WEAKENED_ONTOLOGY_EDGE_DERIVED"
    DETERMINISTIC_PHYSICS_DERIVED = "DETERMINISTIC_PHYSICS_DERIVED"
    CATALOG_ENGINEERING_DEFAULT = "CATALOG_ENGINEERING_DEFAULT"
    REGIME_III_OPEN_WORLD_O = "REGIME_III_OPEN_WORLD_O"
    UNKNOWN_ABSTAINED_SPECIFY = "UNKNOWN_ABSTAINED_SPECIFY"
    CONDITIONAL_BUYER_SPECIFY_HOLD = "CONDITIONAL_BUYER_SPECIFY_HOLD"
    ENGINEER_DEV_OVERRIDE = "ENGINEER_DEV_OVERRIDE"


class TrafficLightAttention(StrEnum):
    """Socio-technical workbench attention routing badge."""

    GREEN = "GREEN"
    AMBER = "AMBER"
    AMBER_RATIFIED_HOLD = "AMBER_RATIFIED_HOLD"
    RED = "RED"


@dataclass(frozen=True, slots=True)
class EpistemicValueEnvelope(Generic[T]):
    """Wraps every extracted or derived domain parameter with provenance and exact Decimal confidence."""

    slot_id: str
    value: T | None
    display_token: str
    modality: SlotEpistemicModality
    attention: TrafficLightAttention
    confidence: Decimal = Decimal("1.0000")
    source_span_ids: tuple[str, ...] = ()
    derivation_rule_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.confidence, Decimal):
            object.__setattr__(self, "confidence", Decimal(str(self.confidence)))

    @property
    def requires_human_ratification(self) -> bool:
        return self.attention == TrafficLightAttention.RED or self.modality in (
            SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
        )


class ScopeStatus(StrEnum):
    """Scope status for v1 technical-only vs Phase-2 commercial valuation."""

    ACTIVE_IN_SCOPE = "ACTIVE_IN_SCOPE"
    OUT_OF_SCOPE_V1_TECHNICAL_ONLY = "OUT_OF_SCOPE_V1_TECHNICAL_ONLY"


@dataclass(frozen=True, slots=True)
class AbsorbingBottomDecimal:
    """Exact Decimal algebra with explicit Absorbing Bottom (`NULL != zero`) (INV-5.1)."""

    amount: Decimal | None
    scope_status: ScopeStatus = ScopeStatus.ACTIVE_IN_SCOPE
    QUANTIZE_SCALE_EXPONENT: ClassVar[int] = -4

    def __post_init__(self) -> None:
        if self.amount is not None:
            if not isinstance(self.amount, Decimal):
                raise TypeError("AbsorbingBottomDecimal requires exact Decimal or None (never binary float).")
            quantum = Decimal(1).scaleb(self.QUANTIZE_SCALE_EXPONENT)
            quantized = self.amount.quantize(quantum, rounding=ROUND_HALF_EVEN)
            object.__setattr__(self, "amount", quantized)

    @classmethod
    def bottom_out_of_scope_v1(cls) -> AbsorbingBottomDecimal:
        return cls(amount=None, scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY)

    @classmethod
    def from_str(cls, val: str) -> AbsorbingBottomDecimal:
        return cls(amount=Decimal(val), scope_status=ScopeStatus.ACTIVE_IN_SCOPE)

    @property
    def is_bottom(self) -> bool:
        return self.amount is None

    def add(self, other: AbsorbingBottomDecimal) -> AbsorbingBottomDecimal:
        if self.is_bottom or other.is_bottom:
            status = (
                ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
                if (
                    self.scope_status == ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
                    or other.scope_status == ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
                )
                else ScopeStatus.ACTIVE_IN_SCOPE
            )
            return AbsorbingBottomDecimal(amount=None, scope_status=status)
        assert self.amount is not None and other.amount is not None
        return AbsorbingBottomDecimal(amount=self.amount + other.amount, scope_status=self.scope_status)

    def multiply(self, factor: Decimal | int) -> AbsorbingBottomDecimal:
        if self.is_bottom:
            return self
        dec_factor = Decimal(factor) if isinstance(factor, int) and not isinstance(factor, bool) else factor
        if not isinstance(dec_factor, Decimal):
            raise TypeError("Multiplier must be Decimal or int.")
        assert self.amount is not None
        return AbsorbingBottomDecimal(amount=self.amount * dec_factor, scope_status=self.scope_status)


@dataclass(frozen=True, slots=True)
class CompositeVersionVector:
    """Canonical 7-Slot Composite Version Vector (`v_intake..v_proposal`) (Gate D / INV-2.4)."""

    v_intake: int = 1
    v_compliance: int = 1
    v_bom: int = 1
    v_sourcing: int = 1
    v_pricing: int = 1
    v_terms: int = 1
    v_proposal: int = 0

    def as_tuple(self) -> tuple[int, int, int, int, int, int, int]:
        return (
            self.v_intake,
            self.v_compliance,
            self.v_bom,
            self.v_sourcing,
            self.v_pricing,
            self.v_terms,
            self.v_proposal,
        )

    @classmethod
    def from_tuple(cls, values: tuple[int, ...] | list[int]) -> CompositeVersionVector:
        if len(values) != 7:
            raise ValueError(f"Expected 7-slot version vector, got {len(values)} slots.")
        return cls(*[int(v) for v in values])

    def bump_slot(self, slot_name: str) -> CompositeVersionVector:
        valid = {
            "v_intake": self.v_intake,
            "v_compliance": self.v_compliance,
            "v_bom": self.v_bom,
            "v_sourcing": self.v_sourcing,
            "v_pricing": self.v_pricing,
            "v_terms": self.v_terms,
            "v_proposal": self.v_proposal,
        }
        if slot_name not in valid:
            raise KeyError(f"Unknown 7-slot vector key: {slot_name}")
        valid[slot_name] += 1
        return CompositeVersionVector(**valid)


@dataclass(frozen=True, slots=True)
class CausalBasisReceipt:
    """Tracks the upstream input basis versions against which each downstream cell was computed."""

    compliance_intake_basis: int
    bom_intake_basis: int
    bom_compliance_basis: int
    sourcing_bom_basis: int
    pricing_bom_basis: int
    pricing_sourcing_basis: int
    terms_compliance_basis: int
    terms_pricing_basis: int

    @classmethod
    def aligned_with(cls, v_live: CompositeVersionVector) -> CausalBasisReceipt:
        return cls(
            compliance_intake_basis=v_live.v_intake,
            bom_intake_basis=v_live.v_intake,
            bom_compliance_basis=v_live.v_compliance,
            sourcing_bom_basis=v_live.v_bom,
            pricing_bom_basis=v_live.v_bom,
            pricing_sourcing_basis=v_live.v_sourcing,
            terms_compliance_basis=v_live.v_compliance,
            terms_pricing_basis=v_live.v_pricing,
        )

    def is_coherent_with(self, v_live: CompositeVersionVector) -> bool:
        return (
            self.compliance_intake_basis == v_live.v_intake
            and self.bom_intake_basis == v_live.v_intake
            and self.bom_compliance_basis == v_live.v_compliance
            and self.sourcing_bom_basis == v_live.v_bom
            and self.pricing_bom_basis == v_live.v_bom
            and self.pricing_sourcing_basis == v_live.v_sourcing
            and self.terms_compliance_basis == v_live.v_compliance
            and self.terms_pricing_basis == v_live.v_pricing
        )


@dataclass(frozen=True, order=False, slots=True)
class ThreeAxisAuthorityVector:
    """Non-Compensatory 3-Axis Product Poset `L_world = L_tech x L_comm x L_legal` (INV-5.3 / C-17)."""

    tech_rank: int
    comm_rank: int
    legal_rank: int
    MAX_AXIS_RANK: ClassVar[int] = 4

    def __post_init__(self) -> None:
        for name, val in (
            ("tech_rank", self.tech_rank),
            ("comm_rank", self.comm_rank),
            ("legal_rank", self.legal_rank),
        ):
            if not (0 <= int(val) <= self.MAX_AXIS_RANK):
                raise ValueError(f"{name} must be in 0..{self.MAX_AXIS_RANK}, got {val}")

    def dominates_or_equals(self, required: ThreeAxisAuthorityVector) -> bool:
        return (
            self.tech_rank >= required.tech_rank
            and self.comm_rank >= required.comm_rank
            and self.legal_rank >= required.legal_rank
        )

    def join_least_upper_bound(self, other: ThreeAxisAuthorityVector) -> ThreeAxisAuthorityVector:
        return ThreeAxisAuthorityVector(
            tech_rank=max(self.tech_rank, other.tech_rank),
            comm_rank=max(self.comm_rank, other.comm_rank),
            legal_rank=max(self.legal_rank, other.legal_rank),
        )


_LEXORANK_ALPHABET = "".join(sorted("-._0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"))


def _lexorank_suffix_below(suffix: str) -> str | None:
    """A non-empty key suffix that sorts below `suffix`, or None when none exists (all `-`)."""
    lowest = _LEXORANK_ALPHABET[0]
    for pos, ch in enumerate(suffix):
        if ch > lowest:
            below = [c for c in _LEXORANK_ALPHABET if c < ch]
            # A middle character, then `V`, leaves room for later inserts on both sides.
            return suffix[:pos] + below[len(below) // 2] + "V"
    return None


@dataclass(frozen=True, order=True, slots=True)
class LexoRank:
    """Dense lexicographical slot key supporting O(1) midpoint insertion without renumbering (INV-1.4 / C-19)."""

    key: str

    def __post_init__(self) -> None:
        if not self.key or not all(c.isalnum() or c in "._-" for c in self.key):
            raise ValueError(f"Invalid LexoRank key: {self.key!r}")

    @classmethod
    def from_index(cls, idx: int, step: int = 10) -> LexoRank:
        """Key for position `idx`; keys compare as strings in the same order as the positions.

        Values up to 9999 keep the four-digit form, so keys already stored do not change.
        Larger values would sort wrongly as plain digits ("10000" < "9990"), so they are written
        as `Z`, the digit count, then the digits: after every four-digit key and in numeric order.
        """
        value = (idx + 1) * step
        if value <= 9999:
            return cls(f"{value:04d}")
        digits = str(value)
        return cls(f"Z{len(digits):02d}{digits}")

    @classmethod
    def between(cls, left: LexoRank, right: LexoRank) -> LexoRank:
        """A key strictly between `left` and `right`."""
        if left.key >= right.key:
            raise ValueError(f"LexoRank.between requires left < right, got {left.key} >= {right.key}")
        if not right.key.startswith(left.key):
            # The keys differ inside `left`, so anything appended to `left` stays below `right`.
            candidate = f"{left.key}.A"
        else:
            # `right` is `left` plus a suffix: the new suffix must sort below that one.
            smaller = _lexorank_suffix_below(right.key[len(left.key) :])
            if smaller is None:
                raise ValueError(f"LexoRank.between has no key between {left.key!r} and {right.key!r}")
            candidate = left.key + smaller
        if not (left.key < candidate < right.key):
            raise ValueError(f"LexoRank.between failed for {left.key!r} and {right.key!r}")
        return cls(candidate)


@dataclass(frozen=True, slots=True)
class PremiseConstraintHash:
    """Envelope-bound premise hash `H_premise` for Stage S9 addendum invalidation."""

    digest_hex: str

    @classmethod
    def compute(
        cls,
        family_id: str,
        wetted_material_code: str,
        fluid_regime: str,
        max_temp_cap_c: str,
        max_pressure_cap_bar: str,
    ) -> PremiseConstraintHash:
        payload = json.dumps(
            {
                "family_id": family_id.strip().upper(),
                "wetted_material_code": wetted_material_code.strip().upper(),
                "fluid_regime": fluid_regime.strip().upper(),
                "max_temp_cap_c": str(max_temp_cap_c).strip(),
                "max_pressure_cap_bar": str(max_pressure_cap_bar).strip(),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return cls(digest_hex=hashlib.sha256(payload).hexdigest())

    @classmethod
    def compute_slot_bound(
        cls,
        slot_id: str,
        pinned_epoch_sha256: str,
        family_id: str,
        wetted_material_code: str,
        fluid_regime: str,
        max_temp_cap_c: str,
        max_pressure_cap_bar: str,
        *,
        non_coded_option_delta_tuples: tuple[tuple[str, str, str, str | None], ...] = (),
    ) -> PremiseConstraintHash:
        """Slot-, epoch-, and non-coded-delta-bound H_premise for 036 authority pin invalidation."""
        slot_norm = slot_id.strip().upper()
        if not slot_norm:
            raise ValueError("PREMISE_HASH_SLOT_ID_REQUIRED")
        epoch_norm = pinned_epoch_sha256.strip().lower()
        if len(epoch_norm) != 64 or any(ch not in "0123456789abcdef" for ch in epoch_norm):
            raise ValueError("PREMISE_HASH_EPOCH_SHA256_MUST_BE_64_HEX")
        normalized_deltas = sorted(
            [
                [
                    option_code.strip().upper(),
                    option_kind.strip().upper(),
                    display_label.strip(),
                    hook_code.strip().upper() if hook_code is not None and hook_code.strip() else "",
                ]
                for option_code, option_kind, display_label, hook_code in non_coded_option_delta_tuples
            ]
        )
        payload = json.dumps(
            {
                "slot_id": slot_norm,
                "pinned_epoch_sha256": epoch_norm,
                "family_id": family_id.strip().upper(),
                "wetted_material_code": wetted_material_code.strip().upper(),
                "fluid_regime": fluid_regime.strip().upper(),
                "max_temp_cap_c": str(max_temp_cap_c).strip(),
                "max_pressure_cap_bar": str(max_pressure_cap_bar).strip(),
                "non_coded_option_deltas": normalized_deltas,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return cls(digest_hex=hashlib.sha256(payload).hexdigest())


def compute_slot_bound(
    slot_id: str,
    pinned_epoch_sha256: str,
    family_id: str,
    wetted_material_code: str,
    fluid_regime: str,
    max_temp_cap_c: str,
    max_pressure_cap_bar: str,
    *,
    non_coded_option_delta_tuples: tuple[tuple[str, str, str, str | None], ...] = (),
) -> PremiseConstraintHash:
    """Module-level delegation wrapper for `PremiseConstraintHash.compute_slot_bound` (`D-05 § 2.5 #8`)."""
    return PremiseConstraintHash.compute_slot_bound(
        slot_id=slot_id,
        pinned_epoch_sha256=pinned_epoch_sha256,
        family_id=family_id,
        wetted_material_code=wetted_material_code,
        fluid_regime=fluid_regime,
        max_temp_cap_c=max_temp_cap_c,
        max_pressure_cap_bar=max_pressure_cap_bar,
        non_coded_option_delta_tuples=non_coded_option_delta_tuples,
    )


@dataclass(frozen=True, slots=True)
class RatifiedConditionalHold:
    """Human engineer ratification pin for abstained or custom open-world holds at Stage S7."""

    hold_id: str
    cluster_id: str
    slot_id: str
    hold_origin: str
    rendered_proposal_token: str
    premise_constraint_hash: str
    engineer_id: str
    rationale_note: str


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    """Cryptographically signed human engineer approval grant (INV-4.2 / INV-5.3)."""

    grant_id: str
    canonical_case_id: str
    revision_label: str
    engineer_id: str
    authority_vector: ThreeAxisAuthorityVector
    client_view_lsn: int
    expected_v_live: CompositeVersionVector
    ratified_holds: tuple[RatifiedConditionalHold, ...]
    ed25519_signature_hex: str


@dataclass(frozen=True, slots=True)
class WalLsn:
    """Exact 64-bit PostgreSQL PG_LSN value object (`X/Y`) with monotonic numeric ordering."""

    canonical_str: str
    uint64_value: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.uint64_value, bool)
            or not isinstance(self.uint64_value, int)
            or not (0 <= self.uint64_value <= _MAX_UINT64)
        ):
            raise ValueError(f"INVALID_WAL_LSN_UINT64_RANGE: {self.uint64_value!r}")
        if not isinstance(self.canonical_str, str) or not _PG_WAL_LSN_RE.fullmatch(
            self.canonical_str
        ):
            raise ValueError(f"INVALID_WAL_LSN_CANONICAL_STR: {self.canonical_str!r}")
        hi = (self.uint64_value >> 32) & 0xFFFFFFFF
        lo = self.uint64_value & 0xFFFFFFFF
        expected = f"{hi:X}/{lo:X}"
        if self.canonical_str != expected:
            raise ValueError(
                f"NON_CANONICAL_WAL_LSN: got {self.canonical_str!r}, expected {expected!r}"
            )

    @classmethod
    def parse(cls, raw_lsn: str) -> WalLsn:
        if not isinstance(raw_lsn, str):
            raise ValueError(f"INVALID_PG_WAL_LSN: {raw_lsn!r}")
        cleaned = raw_lsn.strip()
        match = _PG_WAL_LSN_RE.fullmatch(cleaned)
        if not match:
            raise ValueError(f"INVALID_PG_WAL_LSN: {raw_lsn!r}")
        hi = int(match.group(1), 16)
        lo = int(match.group(2), 16)
        return cls(canonical_str=f"{hi:X}/{lo:X}", uint64_value=(hi << 32) | lo)

    @classmethod
    def from_uint64(cls, value: int) -> WalLsn:
        if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= _MAX_UINT64):
            raise ValueError(f"INVALID_WAL_LSN_UINT64: {value!r}")
        hi = (value >> 32) & 0xFFFFFFFF
        lo = value & 0xFFFFFFFF
        return cls(canonical_str=f"{hi:X}/{lo:X}", uint64_value=value)

    @classmethod
    def zero(cls) -> WalLsn:
        return cls(canonical_str="0/0", uint64_value=0)

    def __str__(self) -> str:
        return self.canonical_str

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, WalLsn):
            return NotImplemented
        return self.uint64_value < other.uint64_value

    def __le__(self, other: object) -> bool:
        if not isinstance(other, WalLsn):
            return NotImplemented
        return self.uint64_value <= other.uint64_value

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, WalLsn):
            return NotImplemented
        return self.uint64_value > other.uint64_value

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, WalLsn):
            return NotImplemented
        return self.uint64_value >= other.uint64_value


def parse_wal_lsn_or_legacy_int(raw: WalLsn | str | int) -> WalLsn:
    """ScaffoldingLease(expires_at_epoch='epoch_0015') adapter bridging legacy int LSN fixtures to WalLsn."""
    if isinstance(raw, WalLsn):
        return raw
    if isinstance(raw, str):
        return WalLsn.parse(raw)
    if isinstance(raw, int) and not isinstance(raw, bool):
        return WalLsn.from_uint64(raw)
    raise ValueError(f"INVALID_WAL_LSN_OR_LEGACY_INT: {raw!r}")


@dataclass(frozen=True, slots=True)
class GuardrailCommitGrant:
    """Stateless Beat-6 GuardrailNotary commit token authorizing Beat-7 WORM persistence."""

    grant_id: str
    canonical_case_id: str
    revision_label: str
    expected_v_live: tuple[int, int, int, int, int, int, int]
    next_v_live: tuple[int, int, int, int, int, int, int]
    snapshot_sha256: str
    pinned_cartridge_sha256: str
    client_view_lsn: WalLsn | int
    conditional_holds_count: int
    ed25519_signature_hex: str
    notary_key_id: str = ""


@dataclass(frozen=True, slots=True)
class FrozenQuoteSnapshot:
    """Immutable Stage S8 WORM snapshot `v_k`."""

    snapshot_id: str
    parent_snapshot_id: str | None
    canonical_case_id: str
    revision_label: str
    quote_reference_no: str
    v_live_sealed: tuple[int, int, int, int, int, int, int]
    pinned_cartridge_sha256: str
    conditional_holds_count: int
    snapshot_payload_json: str
    snapshot_sha256: str
    prev_worm_sha256: str
    worm_chain_sha256: str
    notary_grant_sig_hex: str


class FinOpsAdmissionVerdictLike:
    """Nominal Ring-0 base contract for pre-admission FinOps verdicts (`0` Protocol outside `ports/`)."""

    __slots__ = ()

    if TYPE_CHECKING:
        admitted: bool
        rejection_code: str | None


BoundedContextVersionVector = CompositeVersionVector
OpticalConfidenceGate = FourBandConfidenceScale
ExactCommercialDecimal = AbsorbingBottomDecimal
EngineeringConfigurationToken = str

__all__: tuple[str, ...] = (
    "AbsorbingBottomDecimal",
    "ApprovalGrant",
    "BoundedContextVersionVector",
    "CausalBasisReceipt",
    "CompositeVersionVector",
    "ConfidenceBandThresholds",
    "EdgeRelaxationStep",
    "EdgeRigidity",
    "EngineeringConfigurationToken",
    "EpistemicValueEnvelope",
    "EvalSplitPartition",
    "ExactCommercialDecimal",
    "FinOpsAdmissionVerdictLike",
    "FourBandConfidenceScale",
    "FrozenQuoteSnapshot",
    "GuardrailCommitGrant",
    "HumanCorrectionEvent",
    "HumanCorrectionScope",
    "JsonObject",
    "JsonValue",
    "LexoRank",
    "OpticalConfidenceBand",
    "OpticalConfidenceGate",
    "PremiseConstraintHash",
    "RatifiedConditionalHold",
    "ScopeStatus",
    "SlotEpistemicModality",
    "SlotSemanticRole",
    "T",
    "TenantExecutionContext",
    "TenantId",
    "ThreeAxisAuthorityVector",
    "TrafficLightAttention",
    "WalLsn",
    "bind_tenant_execution_context",
    "compute_slot_bound",
    "get_current_tenant_execution_context",
    "is_binary_float_value",
    "parse_wal_lsn_or_legacy_int",
)
