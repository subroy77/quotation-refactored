"""Pure Core Hexagon contracts for `Q-SS-28` / `Q-DS-13` / `Q-DS-49` Asymmetric Legacy Nameplate Decoding, `SAFETY_BANNED` Firewall & Spare Kits.

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Ring-1 Pure Python 3.12 Symbolic Transducer]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` math, `0` Any, `0` stored mutable dicts, `0` tenant/domain literals — `FG-01` & `FG-09`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from enum import StrEnum
from types import MappingProxyType


class CatalogLifecycleState(StrEnum):
    ACTIVE_FOR_NEW_SYNTHESIS = "ACTIVE_FOR_NEW_SYNTHESIS"
    DEPRECATED_LEGACY_DECODE_ONLY = "DEPRECATED_LEGACY_DECODE_ONLY"
    SAFETY_BANNED_MANDATORY_UPGRADE = "SAFETY_BANNED_MANDATORY_UPGRADE"


class BrownfieldSupplyIntent(StrEnum):
    FULL_INSTRUMENT_REPLACEMENT = "FULL_INSTRUMENT_REPLACEMENT"
    CONSUMABLE_SUBKIT_SPARE_ONLY = "CONSUMABLE_SUBKIT_SPARE_ONLY"
    STANDALONE_C2_SUPPLEMENT_ONLY = "STANDALONE_C2_SUPPLEMENT_ONLY"


class MappingGranularity(StrEnum):
    LEGACY_FAMILY_PREFIX = "LEGACY_FAMILY_PREFIX"
    RETIRED_SLOT_TOKEN = "RETIRED_SLOT_TOKEN"


class InterchangeabilityClass(StrEnum):
    DROP_IN_1_TO_1_INTERCHANGEABLE = "DROP_IN_1_TO_1_INTERCHANGEABLE"
    FUNCTIONAL_UPGRADE_WITH_DELTA_WARNING = "FUNCTIONAL_UPGRADE_WITH_DELTA_WARNING"
    SAFETY_MANDATED_MATERIAL_SUBSTITUTION = "SAFETY_MANDATED_MATERIAL_SUBSTITUTION"
    OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD = "OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD"


@dataclass(frozen=True, slots=True)
class LegacyToModernTransducerSpec:
    """Deeply immutable legacy transducer spec (`LEASE-D2-LEGACY-REMAP-DICT-VIEW`, `expires_at_epoch="epoch_0015"`)."""

    mapping_granularity: MappingGranularity
    legacy_family_prefix: str
    legacy_slot_id: str | None
    legacy_token_code: str | None
    lifecycle_state: CatalogLifecycleState
    target_modern_family_code: str | None
    interchangeability_class: InterchangeabilityClass
    fitment_delta_warning_note: str
    slot_token_remap_pairs: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = ()
    slot_token_remaps: InitVar[Mapping[tuple[str, str], tuple[str, str]] | None] = None

    def __post_init__(self, slot_token_remaps: Mapping[tuple[str, str], tuple[str, str]] | None) -> None:
        if isinstance(slot_token_remaps, Mapping) and not self.slot_token_remap_pairs:
            frozen = tuple(
                sorted(
                    ((str(k[0]), str(k[1])), (str(v[0]), str(v[1])))
                    for k, v in slot_token_remaps.items()
                )
            )
            object.__setattr__(self, "slot_token_remap_pairs", frozen)

    @property
    def slot_token_remaps(self) -> MappingProxyType[tuple[str, str], tuple[str, str]]:
        """Read-only view preserving live Supply callers under `LEASE-D2-LEGACY-REMAP-DICT-VIEW`."""
        return MappingProxyType(dict(self.slot_token_remap_pairs))

    def to_dict(self) -> dict[str, str | None | dict[str, list[str]]]:
        return {
            "mapping_granularity": self.mapping_granularity.value,
            "legacy_family_prefix": self.legacy_family_prefix,
            "legacy_slot_id": self.legacy_slot_id,
            "legacy_token_code": self.legacy_token_code,
            "lifecycle_state": self.lifecycle_state.value,
            "target_modern_family_code": self.target_modern_family_code,
            "slot_token_remaps": {
                f"{k[0]}:{k[1]}": [v[0], v[1]] for k, v in self.slot_token_remap_pairs
            },
            "interchangeability_class": self.interchangeability_class.value,
            "fitment_delta_warning_note": self.fitment_delta_warning_note,
        }


@dataclass(frozen=True, slots=True)
class ConsumableSpareKitSpec:
    host_family_code: str
    spare_kit_category: str
    kit_code_template: str
    kit_description_template: str
    sizing_parameters_required: tuple[str, ...]

    def format_kit_code(self, params: Mapping[str, str | int]) -> str:
        rendered = self.kit_code_template
        for k, v in params.items():
            rendered = rendered.replace("{" + k + "}", str(v))
        return rendered

    def to_dict(self) -> dict[str, str | list[str]]:
        return {
            "host_family_code": self.host_family_code,
            "spare_kit_category": self.spare_kit_category,
            "kit_code_template": self.kit_code_template,
            "kit_description_template": self.kit_description_template,
            "sizing_parameters_required": list(self.sizing_parameters_required),
        }


@dataclass(frozen=True, slots=True)
class BrownfieldResolutionOutcome:
    """Deeply immutable brownfield transduction outcome (`LEASE-D2-LEGACY-REMAP-DICT-VIEW`, `expires_at_epoch="epoch_0015"`)."""

    admissible_for_modern_cone_check: bool
    requires_rnd_manual_hold: bool
    escalation_severity: str
    supply_intent: BrownfieldSupplyIntent
    offered_modern_family_or_kit_code: str | None
    mandatory_offer_crossref_note: str
    must_run_active_epoch_safety_cone: bool
    remapped_modern_slots_pairs: tuple[tuple[str, str], ...] = ()
    remapped_modern_slots: InitVar[Mapping[str, str] | None] = None

    def __post_init__(self, remapped_modern_slots: Mapping[str, str] | None) -> None:
        if isinstance(remapped_modern_slots, Mapping) and not self.remapped_modern_slots_pairs:
            frozen = tuple(sorted((str(k), str(v)) for k, v in remapped_modern_slots.items()))
            object.__setattr__(self, "remapped_modern_slots_pairs", frozen)

    @property
    def remapped_modern_slots(self) -> MappingProxyType[str, str]:
        """Read-only view preserving live Supply callers under `LEASE-D2-LEGACY-REMAP-DICT-VIEW`."""
        return MappingProxyType(dict(self.remapped_modern_slots_pairs))

    def to_dict(self) -> dict[str, bool | str | None | dict[str, str]]:
        return {
            "admissible_for_modern_cone_check": self.admissible_for_modern_cone_check,
            "requires_rnd_manual_hold": self.requires_rnd_manual_hold,
            "escalation_severity": self.escalation_severity,
            "supply_intent": self.supply_intent.value,
            "offered_modern_family_or_kit_code": self.offered_modern_family_or_kit_code,
            "remapped_modern_slots": dict(self.remapped_modern_slots_pairs),
            "mandatory_offer_crossref_note": self.mandatory_offer_crossref_note,
            "must_run_active_epoch_safety_cone": self.must_run_active_epoch_safety_cone,
        }


def assert_greenfield_synthesis_excludes_legacy(state: CatalogLifecycleState, token_or_family: str) -> None:
    """Hard `CAP-03` & `Check C4` firewall: zero deprecated/banned codes on fresh synthesis."""
    if state != CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS:
        raise ValueError(f"GREENFIELD_OBSOLESCENCE_LEAK_BLOCKED: {token_or_family} has state {state.value}")


def verify_spare_kit_slot_compatibility(
    *,
    spare_kit: ConsumableSpareKitSpec,
    decoded_host_slot_pairs: tuple[tuple[str, str], ...],
    incompatible_slot_token_pairs: frozenset[tuple[str, str]],
    provided_sizing_keys: frozenset[str],
) -> tuple[bool, tuple[str, ...]]:
    """Verifies consumable spare-kit host slot compatibility and required sizing parameters (`Q-DS-13 § 4.2`)."""
    diagnostics: list[str] = []
    norm_incompat = {
        (slot_id.strip().lower(), tok.strip().upper())
        for slot_id, tok in incompatible_slot_token_pairs
        if slot_id.strip() and tok.strip()
    }
    for slot_id, tok in decoded_host_slot_pairs:
        key = (slot_id.strip().lower(), tok.strip().upper())
        if key in norm_incompat:
            diagnostics.append(
                f"INCOMPATIBLE_HOST_SLOT_FOR_SPARE_KIT:{spare_kit.spare_kit_category}:{slot_id}={tok}"
            )

    norm_provided = {k.strip().lower() for k in provided_sizing_keys if k.strip()}
    for req_key in spare_kit.sizing_parameters_required:
        req_clean = req_key.strip()
        if req_clean and req_clean.lower() not in norm_provided:
            diagnostics.append(f"MISSING_SPARE_KIT_SIZING_PARAMETER:{req_clean}")

    return (len(diagnostics) == 0, tuple(diagnostics))


def _remap_decoded_slots(
    spec: LegacyToModernTransducerSpec,
    decoded_legacy_slots: Mapping[str, str],
) -> tuple[tuple[str, str], ...]:
    remap_lookup = dict(spec.slot_token_remap_pairs)
    modern_slots: dict[str, str] = {}
    for old_s, old_tok in decoded_legacy_slots.items():
        mapped = remap_lookup.get((old_s, old_tok))
        if mapped is not None:
            modern_slots[mapped[0]] = mapped[1]
        else:
            modern_slots[old_s] = old_tok
    return tuple(sorted(modern_slots.items()))


def _has_non_self_safe_remap(spec: LegacyToModernTransducerSpec) -> bool:
    if not spec.legacy_slot_id or not spec.legacy_token_code:
        return False
    key = (spec.legacy_slot_id, spec.legacy_token_code)
    mapped = dict(spec.slot_token_remap_pairs).get(key)
    if mapped is None:
        return False
    return mapped[1].strip().upper() != spec.legacy_token_code.strip().upper()


def _kit_contains_banned_token(kit_code: str, legacy_token_code: str | None) -> bool:
    if not legacy_token_code or not legacy_token_code.strip():
        return False
    return legacy_token_code.strip().upper() in kit_code.strip().upper()


def transduce_legacy_nameplate_request(
    spec: LegacyToModernTransducerSpec,
    *,
    decoded_legacy_slots: Mapping[str, str],
    intent: BrownfieldSupplyIntent,
    resolved_spare_kit_code: str | None = None,
    allow_certified_non_banned_spare_substitute: bool = True,
) -> BrownfieldResolutionOutcome:
    """Maps a decoded legacy code to its modern unit or consumable spare kit + fitment note.

    Enforces `Q-DS-13 § 4.2` top-of-function `SAFETY_BANNED_MANDATORY_UPGRADE` firewall (Rules S1/S2/S3).
    `allow_certified_non_banned_spare_substitute=True` is leased under `LEASE-D2-SAFETY-BANNED-STUDIO-KIT-SHIM`
    (`expires_at_epoch="epoch_0015"`); Demand callers pass `False` until kit compatibility is certified.
    """
    if spec.lifecycle_state is CatalogLifecycleState.SAFETY_BANNED_MANDATORY_UPGRADE:
        modern_slot_pairs = _remap_decoded_slots(spec, decoded_legacy_slots)

        if intent in (
            BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY,
            BrownfieldSupplyIntent.STANDALONE_C2_SUPPLEMENT_ONLY,
        ):
            kit_clean = (resolved_spare_kit_code or "").strip()
            can_offer_certified_substitute = (
                spec.mapping_granularity is MappingGranularity.RETIRED_SLOT_TOKEN
                and intent is BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY
                and spec.target_modern_family_code is not None
                and allow_certified_non_banned_spare_substitute
                and bool(kit_clean)
                and _has_non_self_safe_remap(spec)
                and not _kit_contains_banned_token(kit_clean, spec.legacy_token_code)
            )
            if not can_offer_certified_substitute:
                return BrownfieldResolutionOutcome(
                    admissible_for_modern_cone_check=False,
                    requires_rnd_manual_hold=(spec.target_modern_family_code is None),
                    escalation_severity="RED",
                    supply_intent=intent,
                    offered_modern_family_or_kit_code=spec.target_modern_family_code,
                    remapped_modern_slots_pairs=(),
                    mandatory_offer_crossref_note=(
                        f"SAFETY_BANNED_SPARE_PROHIBITED: Legacy '{spec.legacy_family_prefix}' "
                        f"({spec.legacy_token_code or 'FAMILY'}) is safety-banned; exact spare supply is prohibited. "
                        f"{spec.fitment_delta_warning_note}"
                    ),
                    must_run_active_epoch_safety_cone=False,
                )

            return BrownfieldResolutionOutcome(
                admissible_for_modern_cone_check=True,
                requires_rnd_manual_hold=False,
                escalation_severity="AMBER",
                supply_intent=intent,
                offered_modern_family_or_kit_code=kit_clean,
                remapped_modern_slots_pairs=modern_slot_pairs,
                mandatory_offer_crossref_note=(
                    f"SAFETY_BANNED_MANDATORY_SUBSTITUTION: Legacy banned token '{spec.legacy_token_code}' on "
                    f"'{spec.legacy_family_prefix}' upgraded to certified non-banned substitute '{kit_clean}'. "
                    f"{spec.fitment_delta_warning_note}"
                ),
                must_run_active_epoch_safety_cone=True,
            )

        # Rule S3: FULL_INSTRUMENT_REPLACEMENT on SAFETY_BANNED_MANDATORY_UPGRADE (NEVER GREEN!)
        if (
            spec.interchangeability_class == InterchangeabilityClass.OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD
            or spec.target_modern_family_code is None
        ):
            return BrownfieldResolutionOutcome(
                admissible_for_modern_cone_check=False,
                requires_rnd_manual_hold=True,
                escalation_severity="RED",
                supply_intent=intent,
                offered_modern_family_or_kit_code=None,
                remapped_modern_slots_pairs=(),
                mandatory_offer_crossref_note=(
                    f"SAFETY_BANNED_MANDATORY_UPGRADE: Legacy '{spec.legacy_family_prefix}' is safety-banned "
                    f"with no direct modern successor; R&D hold required. {spec.fitment_delta_warning_note}"
                ),
                must_run_active_epoch_safety_cone=True,
            )
        return BrownfieldResolutionOutcome(
            admissible_for_modern_cone_check=True,
            requires_rnd_manual_hold=False,
            escalation_severity="AMBER",
            supply_intent=intent,
            offered_modern_family_or_kit_code=spec.target_modern_family_code,
            remapped_modern_slots_pairs=modern_slot_pairs,
            mandatory_offer_crossref_note=(
                f"SAFETY_BANNED_MANDATORY_SUBSTITUTION ({spec.interchangeability_class.value}): "
                f"Legacy '{spec.legacy_family_prefix}' must be replaced with modern '{spec.target_modern_family_code}'. "
                f"{spec.fitment_delta_warning_note}"
            ),
            must_run_active_epoch_safety_cone=True,
        )

    if (
        spec.interchangeability_class == InterchangeabilityClass.OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD
        or spec.target_modern_family_code is None
    ):
        return BrownfieldResolutionOutcome(
            admissible_for_modern_cone_check=False,
            requires_rnd_manual_hold=True,
            escalation_severity="RED",
            supply_intent=intent,
            offered_modern_family_or_kit_code=None,
            remapped_modern_slots_pairs=(),
            mandatory_offer_crossref_note=spec.fitment_delta_warning_note,
            must_run_active_epoch_safety_cone=False,
        )

    modern_slot_pairs = _remap_decoded_slots(spec, decoded_legacy_slots)
    severity = (
        "GREEN"
        if spec.interchangeability_class == InterchangeabilityClass.DROP_IN_1_TO_1_INTERCHANGEABLE
        else "AMBER"
    )
    target_code = (
        resolved_spare_kit_code
        if intent == BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY and resolved_spare_kit_code
        else spec.target_modern_family_code
    )
    note = (
        f"Cross-Reference ({spec.interchangeability_class.value}): Legacy '{spec.legacy_family_prefix}' "
        f"mapped to current '{target_code}'. {spec.fitment_delta_warning_note}"
    )
    return BrownfieldResolutionOutcome(
        admissible_for_modern_cone_check=True,
        requires_rnd_manual_hold=False,
        escalation_severity=severity,
        supply_intent=intent,
        offered_modern_family_or_kit_code=target_code,
        remapped_modern_slots_pairs=modern_slot_pairs,
        mandatory_offer_crossref_note=note,
        must_run_active_epoch_safety_cone=True,
    )


__all__ = [
    "BrownfieldResolutionOutcome",
    "BrownfieldSupplyIntent",
    "CatalogLifecycleState",
    "ConsumableSpareKitSpec",
    "InterchangeabilityClass",
    "LegacyToModernTransducerSpec",
    "MappingGranularity",
    "assert_greenfield_synthesis_excludes_legacy",
    "transduce_legacy_nameplate_request",
    "verify_spare_kit_slot_compatibility",
]
