"""Ring 0 Shared Kernel Declarative Optical Metrology, Pathology & Table-Archetype Policy (`Q-DS-02`, `Q-DS-46`, `Z-A`).

Promoted from `src/core/contexts/catalog_stewardship/ingestion/optical_metrology_policy.py` with `0` upward
imports, `0` floats, `0` `Any`, `0` inline Python defaults (`test_ca05 G-Test 8` compliance!), and `D-07 § 3.3 C`
(`GAP-D5-01` / `P-62`) base-`64`-field `policy_sha256` isolation paired with full `77`-field `combined_policy_sha256`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextvars import ContextVar, Token
from dataclasses import dataclass
import hashlib
import json
from types import MappingProxyType

BASE_051_OPTICAL_POLICY_HASH_FIELDS: frozenset[str] = frozenset(
    {
        "policy_version",
        "batch_cap_micro_inr",
        "subbatch_pages_count",
        "lease_ttl_seconds",
        "cli_instant_drain_max_jobs",
        "cli_instant_drain_max_rounds",
        "studio_eager_sidecar_hydrate_max_pages",
        "standard_raster_dpi",
        "skew_poly_threshold_bps",
        "span_angle_poly_threshold_cdeg",
        "default_roi_padding_bps",
        "numeric_effective_dpi_amber_floor",
        "amber_conflict_conf_cap_bps",
        "word_conf_high_floor_bps",
        "min_non_ws_chars_signal1",
        "gibberish_threshold_bps",
        "latin_ext_threshold_bps",
        "min_ascii_vowel_bps",
        "max_safe_consonant_run",
        "line_min_alpha_for_vowel_check",
        "hybrid_line_bad_ratio_bps",
        "hybrid_line_min_vowel_bps",
        "vector_grid_snap_tol_bps",
        "ray_angle_cluster_cdeg",
        "ray_perp_tol_bps",
        "ray_short_syllable_gap_bps",
        "band_perp_merge_tol_bps",
        "table_caption_max_gap_bps",
        "borderless_kv_min_rows",
        "spanning_banner_min_width_bps",
        "column_band_width_bps",
        "default_table_conf_bps",
        "default_kv_conf_bps",
        "default_prose_conf_bps",
        "default_callout_conf_bps",
        "decorative_bullet_codepoints",
        "fake_degree_before_temp_regex",
        "header_temp_fake_degree_regex",
        "angular_fake_degree_regex",
        "cryo_minus_before_digit_regex",
        "standard_ligature_pairs",
        "metrology_equiv_pairs",
        "homoglyph_skeleton_pairs",
        "dropout_punctuation_chars",
        "low_conf_metrology_symbols",
        "status_watermark_phrases",
        "ordering_title_regex",
        "numbered_slot_header_regex",
        "footnote_line_start_regex",
        "infix_multiply_regex",
        "inline_callout_token_regex",
        "table_label_regex",
        "cross_ref_regex",
        "legend_equation_regex",
        "colon_kv_line_regex",
        "digit_sandwich_confusable_regex",
        "si_rn_confusable_regex",
        "ordering_code_hint_token",
        "discrete_sku_header_tokens",
        "pressure_temp_rating_regex",
        "inline_pt_qualifier_tokens",
        "dimensional_mm_tokens",
        "pad_mounting_tokens",
        "smoke_sample_filenames",
    }
)

DEMAND_OPTICAL_POLICY_FIELDS: frozenset[str] = frozenset(
    {
        "slash_cid_token_regex",
        "min_slash_cid_runs_signal2",
        "slash_cid_token_ratio_bps",
        "shifted_punct_token_ratio_bps",
        "exempt_unicode_script_ranges",
        "demand_auto_raster_page_cap",
        "always_optical_t4_gtc",
        "signal5_min_pua_checkbox_count",
        "signal5_max_annotations_per_page",
        "signal5_strikeout_overlap_bps",
        "signal5_selection_mark_conf_floor_bps",
        "signal5_cad_shx_subject_tokens",
        "tenant_author_patterns",
    }
)

# Wave-1 compatibility bridge strictly for 1-arg legacy Supply-only callers
# (e.g. `catalog_cartridge_adapter.py:640` owned by Wave-2 Shard S3) before
# `demand_optical_policy` is forwarded; `OpticalMetrologyPolicyProfile` itself
# carries 0 inline Python defaults (`test_ca05 G-Test 8`), and any explicit
# `None` or partial `demand_block` always fails closed with `ValueError`.
_WAVE1_LEGACY_SUPPLY_ONLY_DEMAND_BRIDGE: Mapping[str, object] = MappingProxyType(
    {
        "slash_cid_token_regex": r"(?:/[iIgG]?\d{1,4}){4,}|(?<![A-Za-z0-9])/i\d{1,4}\b",
        "min_slash_cid_runs_signal2": 3,
        "slash_cid_token_ratio_bps": 1500,
        "shifted_punct_token_ratio_bps": 1800,
        "exempt_unicode_script_ranges": ((0x0900, 0x097F), (0x0600, 0x06FF), (0x00C0, 0x00FF)),
        "demand_auto_raster_page_cap": 25,
        "always_optical_t4_gtc": False,
        "signal5_min_pua_checkbox_count": 2,
        "signal5_max_annotations_per_page": 2000,
        "signal5_strikeout_overlap_bps": 5000,
        "signal5_selection_mark_conf_floor_bps": 9500,
        "signal5_cad_shx_subject_tokens": ("AUTOCAD SHX TEXT",),
        "tenant_author_patterns": (),
    }
)


def _normalize_hash_value(key: str, value: object) -> object:
    if key == "decorative_bullet_codepoints" and isinstance(value, (frozenset, set)):
        return sorted(int(cp) for cp in value)
    if isinstance(value, (frozenset, set)):
        return sorted(value)  # type: ignore[type-var]
    if isinstance(value, tuple):
        return [_normalize_hash_value("", item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class OpticalMetrologyPolicyProfile:
    """Immutable per-tenant optical calibration, operational budget & lexical normalization policy (`78` zero-default fields)."""

    policy_version: int
    policy_sha256: str

    # Bucket 2A — Operational & FinOps Stage-W4 Controls
    batch_cap_micro_inr: int
    subbatch_pages_count: int
    lease_ttl_seconds: int
    cli_instant_drain_max_jobs: int
    cli_instant_drain_max_rounds: int
    studio_eager_sidecar_hydrate_max_pages: int

    # Bucket 2B — Raster, Spatial & Optical Confidence Calibration (`bps` & `DPI`)
    standard_raster_dpi: int
    skew_poly_threshold_bps: int
    span_angle_poly_threshold_cdeg: int
    default_roi_padding_bps: int
    numeric_effective_dpi_amber_floor: int
    amber_conflict_conf_cap_bps: int
    word_conf_high_floor_bps: int
    min_non_ws_chars_signal1: int
    gibberish_threshold_bps: int
    latin_ext_threshold_bps: int
    min_ascii_vowel_bps: int
    max_safe_consonant_run: int
    line_min_alpha_for_vowel_check: int
    hybrid_line_bad_ratio_bps: int
    hybrid_line_min_vowel_bps: int
    vector_grid_snap_tol_bps: int
    ray_angle_cluster_cdeg: int
    ray_perp_tol_bps: int
    ray_short_syllable_gap_bps: int
    band_perp_merge_tol_bps: int
    table_caption_max_gap_bps: int
    borderless_kv_min_rows: int
    spanning_banner_min_width_bps: int
    column_band_width_bps: int
    default_table_conf_bps: int
    default_kv_conf_bps: int
    default_prose_conf_bps: int
    default_callout_conf_bps: int

    # Bucket 1 — Declarative Lexical, Typographic & Table-Archetype Rules (`Stratum beta / gamma`)
    decorative_bullet_codepoints: frozenset[int]
    fake_degree_before_temp_regex: str
    header_temp_fake_degree_regex: str
    angular_fake_degree_regex: str
    cryo_minus_before_digit_regex: str
    standard_ligature_pairs: tuple[tuple[str, str], ...]
    metrology_equiv_pairs: tuple[tuple[str, str], ...]
    homoglyph_skeleton_pairs: tuple[tuple[str, str], ...]
    dropout_punctuation_chars: tuple[str, ...]
    low_conf_metrology_symbols: tuple[str, ...]
    status_watermark_phrases: tuple[str, ...]
    ordering_title_regex: str
    numbered_slot_header_regex: str
    footnote_line_start_regex: str
    infix_multiply_regex: str
    inline_callout_token_regex: str
    table_label_regex: str
    cross_ref_regex: str
    legend_equation_regex: str
    colon_kv_line_regex: str
    digit_sandwich_confusable_regex: str
    si_rn_confusable_regex: str
    ordering_code_hint_token: str
    discrete_sku_header_tokens: tuple[str, ...]
    pressure_temp_rating_regex: str
    inline_pt_qualifier_tokens: tuple[str, ...]
    dimensional_mm_tokens: tuple[str, ...]
    pad_mounting_tokens: tuple[str, ...]
    smoke_sample_filenames: tuple[str, ...]

    # Demand Optical & Annotation Extensions (`Q-DS-02` + `Q-DS-46` — `13` strictly non-defaulted fields)
    slash_cid_token_regex: str
    min_slash_cid_runs_signal2: int
    slash_cid_token_ratio_bps: int
    shifted_punct_token_ratio_bps: int
    exempt_unicode_script_ranges: tuple[tuple[int, int], ...]
    demand_auto_raster_page_cap: int
    always_optical_t4_gtc: bool
    signal5_min_pua_checkbox_count: int
    signal5_max_annotations_per_page: int
    signal5_strikeout_overlap_bps: int
    signal5_selection_mark_conf_floor_bps: int
    signal5_cad_shx_subject_tokens: tuple[str, ...]
    tenant_author_patterns: tuple[str, ...]

    @property
    def version_tag(self) -> str:
        """Compact deterministic provenance tag (`norm-v{version}:{sha12}`)."""
        return f"norm-v{self.policy_version}:{self.policy_sha256[:12]}"

    @property
    def combined_policy_sha256(self) -> str:
        """Canonical RFC-8785-sorted SHA-256 across all `77` fields (`64` base `051` + `13` Demand fields)."""
        payload: dict[str, object] = {}
        for field_name in sorted(BASE_051_OPTICAL_POLICY_HASH_FIELDS | DEMAND_OPTICAL_POLICY_FIELDS):
            payload[field_name] = _normalize_hash_value(field_name, getattr(self, field_name))
        canonical_bytes = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()


SupplyOpticalPolicyProfile = OpticalMetrologyPolicyProfile


_OPTICAL_POLICY_CTX: ContextVar[OpticalMetrologyPolicyProfile | None] = ContextVar(
    "_OPTICAL_POLICY_CTX",
    default=None,
)


def bind_default_optical_policy(
    policy: OpticalMetrologyPolicyProfile,
) -> Token[OpticalMetrologyPolicyProfile | None]:
    """Binds the active Cartridge/PostgreSQL policy into task-local context (`0` global mutation)."""
    return _OPTICAL_POLICY_CTX.set(policy)


def reset_default_optical_policy(token: Token[OpticalMetrologyPolicyProfile | None]) -> None:
    """Restores the prior task-local optical policy from a `bind_default_optical_policy` Token."""
    _OPTICAL_POLICY_CTX.reset(token)


def get_bound_optical_policy() -> OpticalMetrologyPolicyProfile:
    """Returns the bound `OpticalMetrologyPolicyProfile` (requires adapter/cartridge bootstrap prior to un-injected calls)."""
    bound = _OPTICAL_POLICY_CTX.get()
    if bound is None:
        raise RuntimeError(
            "OpticalMetrologyPolicyProfile is not bound yet; load Cartridge or pass explicit policy from SupplyOpticalExtractionRepositoryPort."
        )
    return bound


def compute_optical_policy_sha256(profile_without_hash: Mapping[str, object]) -> str:
    """Computes canonical RFC-8785-sorted `SHA-256` strictly over the `64` base `051` Supply policy fields (`GAP-D5-01`)."""
    payload: dict[str, object] = {}
    for key in sorted(BASE_051_OPTICAL_POLICY_HASH_FIELDS):
        if key in profile_without_hash:
            payload[key] = _normalize_hash_value(key, profile_without_hash[key])
    canonical_bytes = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def _lookup_required(field_name: str, *sources: Mapping[str, object]) -> object:
    for src in sources:
        if field_name in src:
            raw_val = src[field_name]
            if raw_val is None:
                raise ValueError(f"OPTICAL_POLICY_NULL_VALUE_FORBIDDEN:{field_name}")
            return raw_val
    raise ValueError(f"OPTICAL_POLICY_MISSING_REQUIRED_FIELD:{field_name}")


def _require_strict_int(field_name: str, *sources: Mapping[str, object]) -> int:
    raw_val = _lookup_required(field_name, *sources)
    if isinstance(raw_val, bool):
        raise ValueError(f"OPTICAL_POLICY_BOOL_FORBIDDEN_FOR_INT:{field_name}")
    if isinstance(raw_val, int):
        return raw_val
    if isinstance(raw_val, str):
        cleaned = raw_val.strip()
        if not cleaned:
            raise ValueError(f"OPTICAL_POLICY_EMPTY_INT_STRING:{field_name}")
        try:
            return int(cleaned)
        except ValueError as exc:
            raise ValueError(f"OPTICAL_POLICY_INVALID_INT:{field_name}={raw_val!r}") from exc
    raise ValueError(f"OPTICAL_POLICY_INVALID_INT_TYPE:{field_name}:{type(raw_val).__name__}")


def _require_strict_bool(field_name: str, *sources: Mapping[str, object]) -> bool:
    raw_val = _lookup_required(field_name, *sources)
    if not isinstance(raw_val, bool):
        raise ValueError(f"OPTICAL_POLICY_BOOL_REQUIRED:{field_name}:{type(raw_val).__name__}")
    return raw_val


def _require_str(field_name: str, *sources: Mapping[str, object]) -> str:
    raw_val = _lookup_required(field_name, *sources)
    if not isinstance(raw_val, str):
        raise ValueError(f"OPTICAL_POLICY_STR_REQUIRED:{field_name}:{type(raw_val).__name__}")
    return raw_val


def _require_str_tuple(field_name: str, *sources: Mapping[str, object]) -> tuple[str, ...]:
    raw_val = _lookup_required(field_name, *sources)
    if isinstance(raw_val, (str, bytes, bytearray)) or not isinstance(raw_val, Sequence):
        raise ValueError(f"OPTICAL_POLICY_SEQUENCE_REQUIRED:{field_name}")
    items: list[str] = []
    for item in raw_val:
        if item is None or not isinstance(item, str):
            raise ValueError(f"OPTICAL_POLICY_STR_ELEMENT_REQUIRED:{field_name}")
        items.append(item)
    return tuple(items)


def _require_str_pair_tuple(field_name: str, *sources: Mapping[str, object]) -> tuple[tuple[str, str], ...]:
    raw_val = _lookup_required(field_name, *sources)
    if isinstance(raw_val, (str, bytes, bytearray)) or not isinstance(raw_val, Sequence):
        raise ValueError(f"OPTICAL_POLICY_PAIR_SEQUENCE_REQUIRED:{field_name}")
    pairs: list[tuple[str, str]] = []
    for pair in raw_val:
        if (
            isinstance(pair, (str, bytes, bytearray))
            or not isinstance(pair, Sequence)
            or len(pair) != 2
            or pair[0] is None
            or pair[1] is None
            or not isinstance(pair[0], str)
            or not isinstance(pair[1], str)
        ):
            raise ValueError(f"OPTICAL_POLICY_INVALID_STR_PAIR:{field_name}")
        pairs.append((pair[0], pair[1]))
    return tuple(pairs)


def _require_int_frozenset(field_name: str, *sources: Mapping[str, object]) -> frozenset[int]:
    raw_val = _lookup_required(field_name, *sources)
    if isinstance(raw_val, (str, bytes, bytearray)) or not isinstance(raw_val, (Sequence, set, frozenset)):
        raise ValueError(f"OPTICAL_POLICY_INT_SET_REQUIRED:{field_name}")
    parsed: set[int] = set()
    for item in raw_val:
        if item is None or isinstance(item, bool) or not isinstance(item, int):
            raise ValueError(f"OPTICAL_POLICY_INVALID_CODEPOINT_INT:{field_name}")
        parsed.add(item)
    return frozenset(parsed)


def _require_int_range_tuple(field_name: str, *sources: Mapping[str, object]) -> tuple[tuple[int, int], ...]:
    raw_val = _lookup_required(field_name, *sources)
    if isinstance(raw_val, (str, bytes, bytearray)) or not isinstance(raw_val, Sequence):
        raise ValueError(f"OPTICAL_POLICY_RANGE_SEQUENCE_REQUIRED:{field_name}")
    ranges: list[tuple[int, int]] = []
    for pair in raw_val:
        if (
            isinstance(pair, (str, bytes, bytearray))
            or not isinstance(pair, Sequence)
            or len(pair) != 2
            or pair[0] is None
            or pair[1] is None
            or isinstance(pair[0], bool)
            or isinstance(pair[1], bool)
            or not isinstance(pair[0], int)
            or not isinstance(pair[1], int)
            or pair[0] < 0
            or pair[1] < pair[0]
        ):
            raise ValueError(f"OPTICAL_POLICY_INVALID_SCRIPT_RANGE:{field_name}")
        ranges.append((pair[0], pair[1]))
    return tuple(ranges)


def parse_optical_policy_from_dict(
    raw_block: Mapping[str, object],
    demand_block: Mapping[str, object] | None = None,
) -> OpticalMetrologyPolicyProfile:
    """None-safe deserializer hydrating `supply_optical_policy` + sibling `demand_optical_policy` into `OpticalMetrologyPolicyProfile`."""
    if not isinstance(raw_block, Mapping):
        raise ValueError("OPTICAL_POLICY_ROOT_MAPPING_REQUIRED")

    supply_root = raw_block
    nested_supply = raw_block.get("supply_optical_policy")
    if isinstance(nested_supply, Mapping):
        supply_root = nested_supply

    controls_raw = supply_root.get("controls")
    cal_raw = supply_root.get("calibration")
    lex_raw = supply_root.get("lexical_rules")
    controls: Mapping[str, object] = controls_raw if isinstance(controls_raw, Mapping) else {}
    cal: Mapping[str, object] = cal_raw if isinstance(cal_raw, Mapping) else {}
    lex: Mapping[str, object] = lex_raw if isinstance(lex_raw, Mapping) else {}

    has_nested_demand_key = "demand_optical_policy" in raw_block or "demand_optical_policy" in supply_root
    nested_demand = raw_block.get("demand_optical_policy")
    if nested_demand is None and "demand_optical_policy" in supply_root:
        nested_demand = supply_root.get("demand_optical_policy")
    if has_nested_demand_key and not isinstance(nested_demand, Mapping):
        raise ValueError("OPTICAL_POLICY_NULL_OR_INVALID_DEMAND_BLOCK")

    demand_sources: list[Mapping[str, object]] = []
    if demand_block is not None:
        if not isinstance(demand_block, Mapping):
            raise ValueError("OPTICAL_POLICY_DEMAND_BLOCK_MAPPING_REQUIRED")
        demand_sources.append(demand_block)
    if isinstance(nested_demand, Mapping):
        demand_sources.append(nested_demand)
    demand_sources.extend((supply_root, cal, lex))

    any_demand_key_present = (
        demand_block is not None
        or has_nested_demand_key
        or any(k in src for src in (supply_root, cal, lex) for k in DEMAND_OPTICAL_POLICY_FIELDS)
    )
    if not any_demand_key_present:
        demand_sources.append(_WAVE1_LEGACY_SUPPLY_ONLY_DEMAND_BRIDGE)
    d_srcs = tuple(demand_sources)

    bullets = _require_int_frozenset("decorative_bullet_codepoints", lex, supply_root)
    ligs = _require_str_pair_tuple("standard_ligature_pairs", lex, supply_root)
    mets = _require_str_pair_tuple("metrology_equiv_pairs", lex, supply_root)
    homos = _require_str_pair_tuple("homoglyph_skeleton_pairs", lex, supply_root)

    base_kwargs: dict[str, object] = {
        "policy_version": _require_strict_int("policy_version", supply_root),
        "batch_cap_micro_inr": _require_strict_int("batch_cap_micro_inr", controls, supply_root),
        "subbatch_pages_count": _require_strict_int("subbatch_pages_count", controls, supply_root),
        "lease_ttl_seconds": _require_strict_int("lease_ttl_seconds", controls, supply_root),
        "cli_instant_drain_max_jobs": _require_strict_int("cli_instant_drain_max_jobs", controls, supply_root),
        "cli_instant_drain_max_rounds": _require_strict_int("cli_instant_drain_max_rounds", controls, supply_root),
        "studio_eager_sidecar_hydrate_max_pages": _require_strict_int(
            "studio_eager_sidecar_hydrate_max_pages", controls, supply_root
        ),
        "standard_raster_dpi": _require_strict_int("standard_raster_dpi", cal, supply_root),
        "skew_poly_threshold_bps": _require_strict_int("skew_poly_threshold_bps", cal, supply_root),
        "span_angle_poly_threshold_cdeg": _require_strict_int("span_angle_poly_threshold_cdeg", cal, supply_root),
        "default_roi_padding_bps": _require_strict_int("default_roi_padding_bps", cal, supply_root),
        "numeric_effective_dpi_amber_floor": _require_strict_int(
            "numeric_effective_dpi_amber_floor", cal, supply_root
        ),
        "amber_conflict_conf_cap_bps": _require_strict_int("amber_conflict_conf_cap_bps", cal, supply_root),
        "word_conf_high_floor_bps": _require_strict_int("word_conf_high_floor_bps", cal, supply_root),
        "min_non_ws_chars_signal1": _require_strict_int("min_non_ws_chars_signal1", cal, supply_root),
        "gibberish_threshold_bps": _require_strict_int("gibberish_threshold_bps", cal, supply_root),
        "latin_ext_threshold_bps": _require_strict_int("latin_ext_threshold_bps", cal, supply_root),
        "min_ascii_vowel_bps": _require_strict_int("min_ascii_vowel_bps", cal, supply_root),
        "max_safe_consonant_run": _require_strict_int("max_safe_consonant_run", cal, supply_root),
        "line_min_alpha_for_vowel_check": _require_strict_int("line_min_alpha_for_vowel_check", cal, supply_root),
        "hybrid_line_bad_ratio_bps": _require_strict_int("hybrid_line_bad_ratio_bps", cal, supply_root),
        "hybrid_line_min_vowel_bps": _require_strict_int("hybrid_line_min_vowel_bps", cal, supply_root),
        "vector_grid_snap_tol_bps": _require_strict_int("vector_grid_snap_tol_bps", cal, supply_root),
        "ray_angle_cluster_cdeg": _require_strict_int("ray_angle_cluster_cdeg", cal, supply_root),
        "ray_perp_tol_bps": _require_strict_int("ray_perp_tol_bps", cal, supply_root),
        "ray_short_syllable_gap_bps": _require_strict_int("ray_short_syllable_gap_bps", cal, supply_root),
        "band_perp_merge_tol_bps": _require_strict_int("band_perp_merge_tol_bps", cal, supply_root),
        "table_caption_max_gap_bps": _require_strict_int("table_caption_max_gap_bps", cal, supply_root),
        "borderless_kv_min_rows": _require_strict_int("borderless_kv_min_rows", cal, supply_root),
        "spanning_banner_min_width_bps": _require_strict_int("spanning_banner_min_width_bps", cal, supply_root),
        "column_band_width_bps": _require_strict_int("column_band_width_bps", cal, supply_root),
        "default_table_conf_bps": _require_strict_int("default_table_conf_bps", cal, supply_root),
        "default_kv_conf_bps": _require_strict_int("default_kv_conf_bps", cal, supply_root),
        "default_prose_conf_bps": _require_strict_int("default_prose_conf_bps", cal, supply_root),
        "default_callout_conf_bps": _require_strict_int("default_callout_conf_bps", cal, supply_root),
        "decorative_bullet_codepoints": bullets,
        "fake_degree_before_temp_regex": _require_str("fake_degree_before_temp_regex", lex, supply_root),
        "header_temp_fake_degree_regex": _require_str("header_temp_fake_degree_regex", lex, supply_root),
        "angular_fake_degree_regex": _require_str("angular_fake_degree_regex", lex, supply_root),
        "cryo_minus_before_digit_regex": _require_str("cryo_minus_before_digit_regex", lex, supply_root),
        "standard_ligature_pairs": ligs,
        "metrology_equiv_pairs": mets,
        "homoglyph_skeleton_pairs": homos,
        "dropout_punctuation_chars": _require_str_tuple("dropout_punctuation_chars", lex, supply_root),
        "low_conf_metrology_symbols": _require_str_tuple("low_conf_metrology_symbols", lex, supply_root),
        "status_watermark_phrases": _require_str_tuple("status_watermark_phrases", lex, supply_root),
        "ordering_title_regex": _require_str("ordering_title_regex", lex, supply_root),
        "numbered_slot_header_regex": _require_str("numbered_slot_header_regex", lex, supply_root),
        "footnote_line_start_regex": _require_str("footnote_line_start_regex", lex, supply_root),
        "infix_multiply_regex": _require_str("infix_multiply_regex", lex, supply_root),
        "inline_callout_token_regex": _require_str("inline_callout_token_regex", lex, supply_root),
        "table_label_regex": _require_str("table_label_regex", lex, supply_root),
        "cross_ref_regex": _require_str("cross_ref_regex", lex, supply_root),
        "legend_equation_regex": _require_str("legend_equation_regex", lex, supply_root),
        "colon_kv_line_regex": _require_str("colon_kv_line_regex", lex, supply_root),
        "digit_sandwich_confusable_regex": _require_str("digit_sandwich_confusable_regex", lex, supply_root),
        "si_rn_confusable_regex": _require_str("si_rn_confusable_regex", lex, supply_root),
        "ordering_code_hint_token": _require_str("ordering_code_hint_token", lex, supply_root),
        "discrete_sku_header_tokens": _require_str_tuple("discrete_sku_header_tokens", lex, supply_root),
        "pressure_temp_rating_regex": _require_str("pressure_temp_rating_regex", lex, supply_root),
        "inline_pt_qualifier_tokens": _require_str_tuple("inline_pt_qualifier_tokens", lex, supply_root),
        "dimensional_mm_tokens": _require_str_tuple("dimensional_mm_tokens", lex, supply_root),
        "pad_mounting_tokens": _require_str_tuple("pad_mounting_tokens", lex, supply_root),
        "smoke_sample_filenames": _require_str_tuple("smoke_sample_filenames", lex, supply_root),
    }

    demand_kwargs: dict[str, object] = {
        "slash_cid_token_regex": _require_str("slash_cid_token_regex", *d_srcs),
        "min_slash_cid_runs_signal2": _require_strict_int("min_slash_cid_runs_signal2", *d_srcs),
        "slash_cid_token_ratio_bps": _require_strict_int("slash_cid_token_ratio_bps", *d_srcs),
        "shifted_punct_token_ratio_bps": _require_strict_int("shifted_punct_token_ratio_bps", *d_srcs),
        "exempt_unicode_script_ranges": _require_int_range_tuple("exempt_unicode_script_ranges", *d_srcs),
        "demand_auto_raster_page_cap": _require_strict_int("demand_auto_raster_page_cap", *d_srcs),
        "always_optical_t4_gtc": _require_strict_bool("always_optical_t4_gtc", *d_srcs),
        "signal5_min_pua_checkbox_count": _require_strict_int("signal5_min_pua_checkbox_count", *d_srcs),
        "signal5_max_annotations_per_page": _require_strict_int("signal5_max_annotations_per_page", *d_srcs),
        "signal5_strikeout_overlap_bps": _require_strict_int("signal5_strikeout_overlap_bps", *d_srcs),
        "signal5_selection_mark_conf_floor_bps": _require_strict_int(
            "signal5_selection_mark_conf_floor_bps", *d_srcs
        ),
        "signal5_cad_shx_subject_tokens": _require_str_tuple("signal5_cad_shx_subject_tokens", *d_srcs),
        "tenant_author_patterns": _require_str_tuple("tenant_author_patterns", *d_srcs),
    }

    # The hash is always computed from the fields. A hash written in the block is a claim about
    # those fields and must agree with them.
    if base_kwargs["min_non_ws_chars_signal1"] < 1:  # type: ignore[operator]
        raise ValueError("OPTICAL_POLICY_MIN_NON_WS_CHARS_SIGNAL1_MUST_BE_AT_LEAST_1")
    sha_hex = compute_optical_policy_sha256(base_kwargs)
    if "policy_sha256" in supply_root:
        explicit_sha = supply_root["policy_sha256"]
        if explicit_sha is None or not isinstance(explicit_sha, str) or not explicit_sha.strip():
            raise ValueError("OPTICAL_POLICY_INVALID_EXPLICIT_SHA256")
        if explicit_sha.strip().lower() != sha_hex:
            raise ValueError(
                f"OPTICAL_POLICY_SHA256_MISMATCH: declared {explicit_sha.strip().lower()[:16]}… "
                f"but the fields hash to {sha_hex[:16]}…"
            )

    return OpticalMetrologyPolicyProfile(policy_sha256=sha_hex, **base_kwargs, **demand_kwargs)  # type: ignore[arg-type]


__all__: tuple[str, ...] = (
    "BASE_051_OPTICAL_POLICY_HASH_FIELDS",
    "DEMAND_OPTICAL_POLICY_FIELDS",
    "OpticalMetrologyPolicyProfile",
    "SupplyOpticalPolicyProfile",
    "bind_default_optical_policy",
    "compute_optical_policy_sha256",
    "get_bound_optical_policy",
    "parse_optical_policy_from_dict",
    "reset_default_optical_policy",
)
