"""Ring 0 Wall-1 Rupee-Free Technical Complexity Scorer (`C-F01`, `SEC-R3-03`, `R3-DEC`).

Pure Python 3.12 integer scoring engine (`0` floats, `0` `Any`, `0` currency/pricing tokens,
`0` tenant nouns). Computes deterministic `0..100` complexity score and routing band strictly
from engineering, statutory, metallurgy, and tag-count structure while capping untrusted
buyer prose cues at `<= 10` points (`SEC-R3-03`) to prevent prompt-stuffing queue hijack.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
import re

MAX_PROSE_COMPLEXITY_POINTS: int = 10
HIGH_COMPLEXITY_THRESHOLD_DEFAULT: int = 50
ELEVATED_COMPLEXITY_THRESHOLD: int = 25

_HARD_STATUTORY_RE = re.compile(
    r"\b(?:PESO|IBR|ATEX|IECEx|SIL[\s\-]?[23]|NACE|MR0175|EX[\s\-]?D|EX[\s\-]?IA|PED|ASME[\s\-]?SEC[\s\-]?VIII)\b",
    re.IGNORECASE | re.ASCII,
)
_EXOTIC_WETTED_RE = re.compile(
    r"\b(?:HASTELLOY|MONEL|INCONEL|TITANIUM|TANTALUM|DUPLEX|SUPER[\s\-]?DUPLEX|PTFE[\s\-]?LINED|ALLOY[\s\-]?20|ZIRCONIUM)\b",
    re.IGNORECASE | re.ASCII,
)
_PROSE_EPC_CUE_RE = re.compile(
    r"\b(?:EPC|PMC|REFINERY|OFFSHORE|SHUTDOWN|TURNAROUND|CLIENT[\s\-]?APPROVAL|THIRD[\s\-]?PARTY|TPI|QAP|ITP)\b",
    re.IGNORECASE | re.ASCII,
)


class ComplexityBand(StrEnum):
    STANDARD = "STANDARD"
    ELEVATED = "ELEVATED"
    HIGH_COMPLEXITY_ETO = "HIGH_COMPLEXITY_ETO"


@dataclass(frozen=True, slots=True)
class ComplexityScoringInput:
    """Strictly Wall-1 rupee-free technical complexity inputs (`0` commercial amounts)."""

    line_item_count: int = 1
    distinct_family_count: int = 1
    has_custom_escape_o: bool = False
    statutory_codes: tuple[str, ...] = ()
    max_design_pressure_bar_int: int = 0
    max_design_temp_c_int: int = 25
    min_design_temp_c_int: int = 25
    wetted_material_tokens: tuple[str, ...] = ()
    untrusted_prose_snippet: str = ""


@dataclass(frozen=True, slots=True)
class ComplexityScoringResult:
    """Immutable deterministic `C-F01` complexity evaluation receipt."""

    score_c_f01: int
    band: ComplexityBand
    hard_statutory_triggered: bool
    prose_points_applied: int
    structural_points_applied: int
    reasons: tuple[str, ...]
    requires_senior_routing: bool


def evaluate_technical_complexity_c_f01(
    inp: ComplexityScoringInput,
    *,
    high_threshold: int = HIGH_COMPLEXITY_THRESHOLD_DEFAULT,
) -> ComplexityScoringResult:
    """Computes Wall-1 rupee-free integer `C-F01` score (`0..100`) and routing band."""
    if isinstance(inp.line_item_count, bool) or inp.line_item_count < 0:
        raise ValueError("line_item_count must be a non-negative integer.")
    if isinstance(inp.distinct_family_count, bool) or inp.distinct_family_count < 0:
        raise ValueError("distinct_family_count must be a non-negative integer.")

    structural_pts = 0
    reasons: list[str] = []

    # 1. Tag / line-item cardinality (0..25 pts)
    if inp.line_item_count >= 25:
        structural_pts += 25
        reasons.append("TAG_COUNT_GE_25")
    elif inp.line_item_count >= 10:
        structural_pts += 15
        reasons.append("TAG_COUNT_GE_10")
    elif inp.line_item_count >= 4:
        structural_pts += 8
        reasons.append("TAG_COUNT_GE_4")

    # 2. Multi-family / ETO custom escape (0..25 pts)
    if inp.distinct_family_count >= 4:
        structural_pts += 15
        reasons.append("MULTI_FAMILY_GE_4")
    elif inp.distinct_family_count >= 2:
        structural_pts += 8
        reasons.append("MULTI_FAMILY_GE_2")
    if inp.has_custom_escape_o:
        structural_pts += 15
        reasons.append("OPEN_WORLD_CUSTOM_ESCAPE_O")

    # 3. Hard statutory / hazardous-area triggers (30 pts + mandatory HIGH_COMPLEXITY_ETO floor)
    statutory_blob = " ".join(inp.statutory_codes)
    stat_hits = sorted({m.group(0).upper() for m in _HARD_STATUTORY_RE.finditer(statutory_blob)})
    hard_statutory = bool(stat_hits)
    if hard_statutory:
        structural_pts += 30
        reasons.append(f"HARD_STATUTORY:{','.join(stat_hits[:4])}")

    # 4. Process severity & exotic wetted metallurgy (0..20 pts)
    if inp.max_design_pressure_bar_int >= 40:
        structural_pts += 10
        reasons.append("HIGH_PRESSURE_GE_40_BAR")
    if inp.max_design_temp_c_int >= 250 or inp.min_design_temp_c_int <= -20:
        structural_pts += 10
        reasons.append("EXTREME_TEMPERATURE_ENVELOPE")
    mat_blob = " ".join(inp.wetted_material_tokens)
    if _EXOTIC_WETTED_RE.search(mat_blob):
        structural_pts += 12
        reasons.append("EXOTIC_WETTED_METALLURGY")

    # 5. SEC-R3-03 Untrusted prose cues strictly capped at <= 10 points (anti-hijack)
    prose_pts = 0
    if inp.untrusted_prose_snippet:
        epc_hits = {m.group(0).upper() for m in _PROSE_EPC_CUE_RE.finditer(inp.untrusted_prose_snippet)}
        prose_pts = min(MAX_PROSE_COMPLEXITY_POINTS, len(epc_hits) * 4)
        if prose_pts > 0:
            reasons.append(f"PROSE_EPC_CUES_CAPPED_{prose_pts}")

    raw_total = structural_pts + prose_pts
    score = min(100, max(0, raw_total))
    if hard_statutory and score < high_threshold:
        score = high_threshold

    if hard_statutory or score >= high_threshold:
        band = ComplexityBand.HIGH_COMPLEXITY_ETO
    elif score >= ELEVATED_COMPLEXITY_THRESHOLD:
        band = ComplexityBand.ELEVATED
    else:
        band = ComplexityBand.STANDARD

    return ComplexityScoringResult(
        score_c_f01=score,
        band=band,
        hard_statutory_triggered=hard_statutory,
        prose_points_applied=prose_pts,
        structural_points_applied=structural_pts,
        reasons=tuple(reasons),
        requires_senior_routing=(band is ComplexityBand.HIGH_COMPLEXITY_ETO),
    )


def score_envelope_keywords(
    *,
    line_item_count: int,
    family_codes: Sequence[str],
    statutory_codes: Sequence[str] = (),
    wetted_materials: Sequence[str] = (),
    untrusted_prose: str = "",
    has_custom_escape_o: bool = False,
) -> ComplexityScoringResult:
    """Convenience wrapper for intake/queue callers."""
    return evaluate_technical_complexity_c_f01(
        ComplexityScoringInput(
            line_item_count=line_item_count,
            distinct_family_count=len({f.strip().upper() for f in family_codes if f.strip()}),
            has_custom_escape_o=has_custom_escape_o,
            statutory_codes=tuple(statutory_codes),
            wetted_material_tokens=tuple(wetted_materials),
            untrusted_prose_snippet=untrusted_prose,
        )
    )


__all__: tuple[str, ...] = (
    "ComplexityBand",
    "ComplexityScoringInput",
    "ComplexityScoringResult",
    "ELEVATED_COMPLEXITY_THRESHOLD",
    "HIGH_COMPLEXITY_THRESHOLD_DEFAULT",
    "MAX_PROSE_COMPLEXITY_POINTS",
    "evaluate_technical_complexity_c_f01",
    "score_envelope_keywords",
)
