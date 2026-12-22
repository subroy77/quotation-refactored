"""Declarative Cartridge & PostgreSQL Policy Loader + Compiled Regex Cache (`src/adapters/driven/supply_intake/optical_policy_loader.py`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Deterministic Policy Hydration Adapter (`< 1 ms` Memoized)]
- Is It a Sidecar?: NO (`0` sidecars; hydrates `SupplyOpticalPolicyProfile` from PostgreSQL `051` RLS tables in live cloud
  or from `cartridges/<tenant>/runtime_policies.json` in `<1s` pure-CPU fitness tests, caching compiled regexes by `policy_sha256`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
import json
import os
from pathlib import Path
import re

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import discover_active_cartridge_dir
from src.core.shared_kernel.optical_metrology_policy import (
    BASE_051_OPTICAL_POLICY_HASH_FIELDS,
    DEMAND_OPTICAL_POLICY_FIELDS,
    OpticalMetrologyPolicyProfile,
    SupplyOpticalPolicyProfile,
    compute_optical_policy_sha256,
    get_bound_optical_policy,
    parse_optical_policy_from_dict,
)
from src.core.shared_kernel.runtime_environment import CLOUD_ENV_MARKERS, evaluate_is_cloud_environment

_LEGACY_35_SQL_PROFILE_COLS: tuple[str, ...] = (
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
)

_DEMAND_OPTICAL_INT_FIELDS: tuple[str, ...] = (
    "min_slash_cid_runs_signal2",
    "slash_cid_token_ratio_bps",
    "shifted_punct_token_ratio_bps",
    "demand_auto_raster_page_cap",
    "signal5_min_pua_checkbox_count",
    "signal5_max_annotations_per_page",
    "signal5_strikeout_overlap_bps",
    "signal5_selection_mark_conf_floor_bps",
)
_DEMAND_OPTICAL_BOOL_FIELDS: tuple[str, ...] = ("always_optical_t4_gtc",)
_DEMAND_OPTICAL_STR_FIELDS: tuple[str, ...] = ("slash_cid_token_regex",)
_DEMAND_OPTICAL_STR_TUPLE_FIELDS: tuple[str, ...] = (
    "signal5_cad_shx_subject_tokens",
    "tenant_author_patterns",
)

_CARTRIDGE_POLICY_CACHE: dict[Path, OpticalMetrologyPolicyProfile] = {}
_DEFAULT_CARTRIDGE_POLICY: tuple[str, OpticalMetrologyPolicyProfile] | None = None
_NEUTRAL_STRATUM_ALPHA_PROFILE: OpticalMetrologyPolicyProfile | None = None
_COMPILED_REGEX_CACHE: dict[tuple[str, str], re.Pattern[str]] = {}


def clear_optical_policy_caches() -> None:
    """Clears memoized cartridge optical policy and compiled regex caches (`INV-EP-01` Cache-Erase Equivalence)."""
    global _DEFAULT_CARTRIDGE_POLICY, _NEUTRAL_STRATUM_ALPHA_PROFILE
    _CARTRIDGE_POLICY_CACHE.clear()
    _DEFAULT_CARTRIDGE_POLICY = None
    _NEUTRAL_STRATUM_ALPHA_PROFILE = None
    _COMPILED_REGEX_CACHE.clear()


def _parse_exempt_unicode_script_ranges(raw_val: object) -> tuple[tuple[int, int], ...]:
    if raw_val is None:
        return ()
    parsed_val: object = raw_val
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        if not stripped:
            return ()
        parsed_val = json.loads(stripped)
    if not isinstance(parsed_val, Sequence) or isinstance(parsed_val, (str, bytes)):
        raise ValueError("exempt_unicode_script_ranges must be a sequence of [lo, hi] integer pairs.")
    out: list[tuple[int, int]] = []
    for pair in parsed_val:
        if not isinstance(pair, Sequence) or len(pair) != 2:
            raise ValueError(f"Invalid exempt_unicode_script_ranges entry: {pair!r}")
        lo, hi = int(pair[0]), int(pair[1])
        if lo > hi or lo < 0 or hi > 0x10FFFF:
            raise ValueError(f"Out-of-bounds Unicode script range: [{lo}, {hi}]")
        out.append((lo, hi))
    return tuple(out)


def _parse_str_tuple_field(raw_val: object) -> tuple[str, ...]:
    if raw_val is None:
        return ()
    parsed_val: object = raw_val
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        if not stripped:
            return ()
        parsed_val = json.loads(stripped)
    if not isinstance(parsed_val, Sequence) or isinstance(parsed_val, (str, bytes)):
        raise ValueError("Expected sequence of strings for optical tuple policy field.")
    return tuple(str(x) for x in parsed_val)


def _overlay_demand_optical_fields(
    rebuilt_dict: dict[str, Any],
    source: Mapping[str, Any] | None,
) -> None:
    """Applies additive `demand_optical_policy` fields from PG16 `060` Mapping rows without altering the 64-field hash."""
    if not source:
        return
    for key in _DEMAND_OPTICAL_INT_FIELDS:
        if key in source and source[key] is not None:
            rebuilt_dict[key] = int(source[key])
    for key in _DEMAND_OPTICAL_BOOL_FIELDS:
        if key in source and source[key] is not None:
            rebuilt_dict[key] = bool(source[key])
    for key in _DEMAND_OPTICAL_STR_FIELDS:
        if key in source and source[key] is not None:
            rebuilt_dict[key] = str(source[key])
    for key in _DEMAND_OPTICAL_STR_TUPLE_FIELDS:
        if key in source and source[key] is not None:
            rebuilt_dict[key] = _parse_str_tuple_field(source[key])
    if "exempt_unicode_script_ranges" in source and source["exempt_unicode_script_ranges"] is not None:
        rebuilt_dict["exempt_unicode_script_ranges"] = _parse_exempt_unicode_script_ranges(
            source["exempt_unicode_script_ranges"]
        )


def get_compiled_policy_regex(
    policy: OpticalMetrologyPolicyProfile,
    field_name: str,
    pattern: str,
) -> re.Pattern[str]:
    """Returns a memoized `re.Pattern` keyed on `(policy.combined_policy_sha256, field_name)` (`< 1 us` lookup)."""
    cache_key = (policy.combined_policy_sha256, field_name)
    hit = _COMPILED_REGEX_CACHE.get(cache_key)
    if hit is None:
        hit = re.compile(pattern)
        _COMPILED_REGEX_CACHE[cache_key] = hit
    return hit


def clear_compiled_policy_regex_cache() -> None:
    """Clears compiled policy regexes and cached cartridge profiles (`Cache-Erase`)."""
    clear_optical_policy_caches()


def load_demand_optical_policy_dict(cartridge_dir: Path | None = None) -> dict[str, object]:
    """Loads the sibling `13`-field `demand_optical_policy` block from `runtime_policies.json` (`Q-DS-59`)."""
    resolved_dir = (cartridge_dir or discover_active_cartridge_dir()).resolve()
    pol_path = resolved_dir / "runtime_policies.json"
    raw_root = json.loads(pol_path.read_text(encoding="utf-8"))
    demand_raw = raw_root.get("demand_optical_policy")
    return dict(demand_raw) if isinstance(demand_raw, Mapping) else {}


def _get_neutral_stratum_alpha_optical_policy() -> OpticalMetrologyPolicyProfile:
    """Pure `Stratum-alpha` neutral optical metrology policy (`0` disk reads, `0` tenant/instance nouns)."""
    global _NEUTRAL_STRATUM_ALPHA_PROFILE
    if _NEUTRAL_STRATUM_ALPHA_PROFILE is None:
        _NEUTRAL_STRATUM_ALPHA_PROFILE = parse_optical_policy_from_dict(
            {
                "policy_version": 1,
                "batch_cap_micro_inr": 850_000_001,
                "subbatch_pages_count": 5,
                "lease_ttl_seconds": 90,
                "cli_instant_drain_max_jobs": 8,
                "cli_instant_drain_max_rounds": 30,
                "studio_eager_sidecar_hydrate_max_pages": 40,
                "standard_raster_dpi": 300,
                "skew_poly_threshold_bps": 35,
                "span_angle_poly_threshold_cdeg": 35,
                "default_roi_padding_bps": 150,
                "numeric_effective_dpi_amber_floor": 220,
                "amber_conflict_conf_cap_bps": 8800,
                "word_conf_high_floor_bps": 9500,
                "min_non_ws_chars_signal1": 15,
                "gibberish_threshold_bps": 800,
                "latin_ext_threshold_bps": 500,
                "min_ascii_vowel_bps": 1500,
                "max_safe_consonant_run": 9,
                "line_min_alpha_for_vowel_check": 18,
                "hybrid_line_bad_ratio_bps": 1500,
                "hybrid_line_min_vowel_bps": 1000,
                "vector_grid_snap_tol_bps": 80,
                "ray_angle_cluster_cdeg": 800,
                "ray_perp_tol_bps": 160,
                "ray_short_syllable_gap_bps": 140,
                "band_perp_merge_tol_bps": 350,
                "table_caption_max_gap_bps": 450,
                "borderless_kv_min_rows": 4,
                "spanning_banner_min_width_bps": 6200,
                "column_band_width_bps": 3400,
                "default_table_conf_bps": 9750,
                "default_kv_conf_bps": 9700,
                "default_prose_conf_bps": 9800,
                "default_callout_conf_bps": 9600,
                "decorative_bullet_codepoints": (
                    8226,
                    8227,
                    9642,
                    9679,
                    9702,
                    61550,
                    61558,
                    61607,
                    61623,
                    61656,
                    61692,
                ),
                "fake_degree_before_temp_regex": r"(\d[\d\s\u00a0]*)[\u2070\u00ba\u02da\u2218](\s*[CFK](?![A-Za-z]))",
                "header_temp_fake_degree_regex": r"(?i)(\btemp(?:erature)?\.?[\s\u00a0(:]*)[\u2070\u00ba\u02da\u2218](\s*[CFK](?![A-Za-z]))",
                "angular_fake_degree_regex": r"\b(45|90|180|270|360)[\u2070\u02da\u2218](?![0-9A-Za-z])",
                "cryo_minus_before_digit_regex": r"[\u2010\u2011\u2012\u2212](?=[\s\u00a0]*\d)",
                "standard_ligature_pairs": (
                    ("\ufb00", "ff"),
                    ("\ufb01", "fi"),
                    ("\ufb02", "fl"),
                    ("\ufb03", "ffi"),
                    ("\ufb04", "ffl"),
                    ("\ufb05", "st"),
                    ("\ufb06", "st"),
                ),
                "metrology_equiv_pairs": (
                    ("\u00bd", "1/2"),
                    ("\u00bc", "1/4"),
                    ("\u00be", "3/4"),
                    ("\u215b", "1/8"),
                    ("\u215c", "3/8"),
                    ("\u215d", "5/8"),
                    ("\u215e", "7/8"),
                    ("\u2300", "\u00d8"),
                    ("\u00f8", "\u00d8"),
                    ("+/-", "\u00b1"),
                    ("\u00b5", "\u03bc"),
                    ("\u2126", "\u03a9"),
                ),
                "homoglyph_skeleton_pairs": (
                    ("0", "O"),
                    ("1", "I"),
                    ("L", "I"),
                    ("5", "S"),
                    ("8", "B"),
                ),
                "dropout_punctuation_chars": ("/", ".", "-"),
                "low_conf_metrology_symbols": ("\u00b1", "\u00d8", "/", "%"),
                "status_watermark_phrases": (
                    "OBSOLETE",
                    "SUPERSEDED",
                    "DO NOT USE",
                    "CANCELLED",
                    "CANCELED",
                    "WITHDRAWN",
                    "DISCONTINUED",
                    "FOR REFERENCE ONLY",
                    "DRAFT",
                    "NOT FOR CONSTRUCTION",
                    "PRELIMINARY",
                ),
                "ordering_title_regex": r"(?i)\b(ordering\s+(?:information|code|details|table|matrix|guide)|model\s+(?:identification|selection|code|numbering)|how\s+to\s+order)\b",
                "numbered_slot_header_regex": r"^\s*(?:0?[1-9]|[12][0-9])\s*[.):\-]\s*[A-Za-z]",
                "footnote_line_start_regex": r"(?i)^\s*(\*{1,3}|\u2020|\u2021|note\s*\d*\s*[:.\-]|n\.?b\.?\s*[:.\-])",
                "infix_multiply_regex": r"\d\s*\*\s*\d",
                "inline_callout_token_regex": r"(?P<lead>\*{1,3}|[\u2020\u2021])?(?P<core>[A-Za-z0-9][A-Za-z0-9./\"'\-]*)(?P<trail>\*{1,3}|[\u2020\u2021])?",
                "table_label_regex": r"(?i)\btable[\s\-]*([0-9]+[A-Za-z]?)\b",
                "cross_ref_regex": r"(?i)\b(?:refer|see)\s+(?:to\s+)?(?:table[\s\-]*[0-9A-Za-z]+|page\s*[0-9]+|respective\s+catalogs?[^.;\n]{0,60}|catalog\s+of\s+[A-Za-z0-9\-_, ]{2,40})",
                "legend_equation_regex": r"^\s*[A-Z]{1,6}\s*=\s*[A-Za-z][A-Za-z0-9 /()\-]{2,}",
                "colon_kv_line_regex": r"^\s*[A-Za-z][A-Za-z0-9 ./()\-]{1,38}\s*:\s*\S+",
                "digit_sandwich_confusable_regex": r"\d[IOl]\d|[IO]\d{2,}|\d{2,}[IO]\b",
                "si_rn_confusable_regex": r"\brn(?:A|V|m|s|bar|Pa|Hz|W)\b",
                "ordering_code_hint_token": "CODE",
                "discrete_sku_header_tokens": ("MODEL NO", "PART NO", "CAT NO", "ITEM CODE", "SKU"),
                "pressure_temp_rating_regex": r"\b\d+\s*(?:\u00b0C|DEGC|BAR|KG/CM)",
                "inline_pt_qualifier_tokens": ("UPTO", "MAX"),
                "dimensional_mm_tokens": ("PCD", "CC ", "VISIBILITY", "WALL THICKNESS", "(MM)", "DIM"),
                "pad_mounting_tokens": ("WELDING PAD", "MOUNTING PAD", "BOLT SIZE", "STUD"),
                "smoke_sample_filenames": (),
            },
            demand_block={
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
            },
        )
    return _NEUTRAL_STRATUM_ALPHA_PROFILE


def get_neutral_stratum_alpha_optical_policy() -> OpticalMetrologyPolicyProfile:
    """Returns the pure `Stratum-alpha` neutral optical metrology baseline (`0` disk reads, `0` tenant nouns)."""
    return _get_neutral_stratum_alpha_optical_policy()


def load_cartridge_optical_policy(cartridge_dir: Path | None = None) -> OpticalMetrologyPolicyProfile:
    """Loads and memoizes `OpticalMetrologyPolicyProfile` from bound context, env cartridge, or Stratum-alpha neutral."""
    global _DEFAULT_CARTRIDGE_POLICY
    if cartridge_dir is None:
        try:
            return get_bound_optical_policy()
        except RuntimeError:
            pass
        env_dir = os.environ.get("QUOTATION_CARTRIDGE_DIR", "").strip()
        if env_dir:
            if _DEFAULT_CARTRIDGE_POLICY is not None and _DEFAULT_CARTRIDGE_POLICY[0] == env_dir:
                return _DEFAULT_CARTRIDGE_POLICY[1]
            resolved_dir = discover_active_cartridge_dir(Path(env_dir)).resolve()
        elif not any(os.environ.get(m, "").strip() for m in CLOUD_ENV_MARKERS) and not os.environ.get("APP_ENV", "").strip():
            return _get_neutral_stratum_alpha_optical_policy()
        elif not evaluate_is_cloud_environment(os.environ):
            return _get_neutral_stratum_alpha_optical_policy()
        else:
            resolved_dir = discover_active_cartridge_dir().resolve()
    else:
        env_dir = ""
        resolved_dir = cartridge_dir.resolve()

    cached = _CARTRIDGE_POLICY_CACHE.get(resolved_dir)
    if cached is not None:
        if cartridge_dir is None:
            _DEFAULT_CARTRIDGE_POLICY = (env_dir, cached)
        return cached

    pol_path = resolved_dir / "runtime_policies.json"
    raw_root = json.loads(pol_path.read_text(encoding="utf-8"))
    opt_raw = raw_root.get("supply_optical_policy")
    if not isinstance(opt_raw, dict):
        raise KeyError(f"Missing 'supply_optical_policy' block in {pol_path}")
    demand_raw = raw_root.get("demand_optical_policy")
    demand_map = dict(demand_raw) if isinstance(demand_raw, Mapping) else None

    parsed = parse_optical_policy_from_dict(opt_raw, demand_block=demand_map)
    _CARTRIDGE_POLICY_CACHE[resolved_dir] = parsed
    if cartridge_dir is None:
        _DEFAULT_CARTRIDGE_POLICY = (env_dir, parsed)
    return parsed


def hydrate_optical_policy_from_sql_rows(
    profile_row: Mapping[str, object] | Sequence[object],
    lexical_rows: Sequence[Sequence[object]],
    fallback_base: OpticalMetrologyPolicyProfile | None = None,
) -> OpticalMetrologyPolicyProfile:
    """Reconstructs `OpticalMetrologyPolicyProfile` from PG16 `051`/`060` rows (named `Mapping` or legacy `35`-tuple)."""
    if fallback_base is None:
        raise ValueError("MISSING_OPTICAL_FALLBACK_BASE")
    base = fallback_base

    by_cat: dict[str, list[tuple[str, str]]] = {}
    for r_cat, r_key, r_val in lexical_rows:
        by_cat.setdefault(str(r_cat), []).append((str(r_key), str(r_val)))

    def _single_reg(cat: str, default_val: str) -> str:
        items = by_cat.get(cat)
        return items[0][1] if items else default_val

    def _list_vals(cat: str, default_vals: tuple[str, ...]) -> tuple[str, ...]:
        items = by_cat.get(cat)
        return tuple(v for _k, v in items) if items else default_vals

    def _pair_vals(cat: str, default_pairs: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
        items = by_cat.get(cat)
        return tuple((k, v) for k, v in items) if items else default_pairs

    bullet_items = by_cat.get("DECORATIVE_BULLET_CP")
    bullets = frozenset(int(v) for _k, v in bullet_items) if bullet_items else base.decorative_bullet_codepoints

    rebuilt_dict: dict[str, object] = dict(asdict(base))
    if isinstance(profile_row, Mapping):
        for col_name in _LEGACY_35_SQL_PROFILE_COLS:
            if col_name in profile_row and profile_row[col_name] is not None:
                rebuilt_dict[col_name] = int(profile_row[col_name])
        _overlay_demand_optical_fields(rebuilt_dict, profile_row)
    else:
        if len(profile_row) < len(_LEGACY_35_SQL_PROFILE_COLS):
            raise ValueError(
                f"Expected at least {len(_LEGACY_35_SQL_PROFILE_COLS)} positional profile columns, got {len(profile_row)}."
            )
        for idx, col_name in enumerate(_LEGACY_35_SQL_PROFILE_COLS):
            rebuilt_dict[col_name] = int(profile_row[idx])
        # Legacy 35-tuple rows retain sibling `demand_optical_policy` fallback values from `base` (`Q-DS-59`).

    rebuilt_dict.update(
        {
            "decorative_bullet_codepoints": bullets,
            "fake_degree_before_temp_regex": _single_reg("REGEX_FAKE_DEGREE_TEMP", base.fake_degree_before_temp_regex),
            "header_temp_fake_degree_regex": _single_reg("REGEX_HEADER_FAKE_DEGREE", base.header_temp_fake_degree_regex),
            "angular_fake_degree_regex": _single_reg("REGEX_ANGULAR_FAKE_DEGREE", base.angular_fake_degree_regex),
            "cryo_minus_before_digit_regex": _single_reg("REGEX_CRYO_MINUS", base.cryo_minus_before_digit_regex),
            "standard_ligature_pairs": _pair_vals("LIGATURE_MAP", base.standard_ligature_pairs),
            "metrology_equiv_pairs": _pair_vals("METROLOGY_EQUIV", base.metrology_equiv_pairs),
            "homoglyph_skeleton_pairs": _pair_vals("HOMOGLYPH_PAIR", base.homoglyph_skeleton_pairs),
            "dropout_punctuation_chars": _list_vals("DROPOUT_PUNCT", base.dropout_punctuation_chars),
            "low_conf_metrology_symbols": _list_vals("LOW_CONF_SYMBOL", base.low_conf_metrology_symbols),
            "status_watermark_phrases": _list_vals("WATERMARK_PHRASE", base.status_watermark_phrases),
            "ordering_title_regex": _single_reg("REGEX_ORDERING_TITLE", base.ordering_title_regex),
            "numbered_slot_header_regex": _single_reg("REGEX_NUMBERED_SLOT", base.numbered_slot_header_regex),
            "footnote_line_start_regex": _single_reg("REGEX_FOOTNOTE_START", base.footnote_line_start_regex),
            "infix_multiply_regex": _single_reg("REGEX_INFIX_MULTIPLY", base.infix_multiply_regex),
            "inline_callout_token_regex": _single_reg("REGEX_INLINE_CALLOUT", base.inline_callout_token_regex),
            "table_label_regex": _single_reg("REGEX_TABLE_LABEL", base.table_label_regex),
            "cross_ref_regex": _single_reg("REGEX_CROSS_REF", base.cross_ref_regex),
            "legend_equation_regex": _single_reg("REGEX_LEGEND_EQ", base.legend_equation_regex),
            "colon_kv_line_regex": _single_reg("REGEX_COLON_KV", base.colon_kv_line_regex),
            "digit_sandwich_confusable_regex": _single_reg("REGEX_DIGIT_SANDWICH", base.digit_sandwich_confusable_regex),
            "si_rn_confusable_regex": _single_reg("REGEX_SI_RN", base.si_rn_confusable_regex),
            "ordering_code_hint_token": _single_reg("ORDERING_CODE_TOKEN", base.ordering_code_hint_token),
            "discrete_sku_header_tokens": _list_vals("DISCRETE_SKU_TOKEN", base.discrete_sku_header_tokens),
            "pressure_temp_rating_regex": _single_reg("REGEX_PT_RATING", base.pressure_temp_rating_regex),
            "inline_pt_qualifier_tokens": _list_vals("INLINE_PT_TOKEN", base.inline_pt_qualifier_tokens),
            "dimensional_mm_tokens": _list_vals("DIMENSIONAL_MM_TOKEN", base.dimensional_mm_tokens),
            "pad_mounting_tokens": _list_vals("PAD_MOUNTING_TOKEN", base.pad_mounting_tokens),
            "smoke_sample_filenames": _list_vals("SMOKE_SAMPLE_FILE", base.smoke_sample_filenames),
            "slash_cid_token_regex": _single_reg("REGEX_SLASH_CID_TOKEN", str(rebuilt_dict["slash_cid_token_regex"])),
            "signal5_cad_shx_subject_tokens": _list_vals(
                "SIGNAL5_CAD_SHX_SUBJECT",
                tuple(rebuilt_dict["signal5_cad_shx_subject_tokens"]),
            ),
            "tenant_author_patterns": _list_vals(
                "TENANT_AUTHOR_PATTERN",
                tuple(rebuilt_dict["tenant_author_patterns"]),
            ),
        }
    )

    # Preserve exact 64-base-field `policy_sha256` (`Q-DS-59`, `test_ca05 G-Test 8` lock).
    hashable = {
        k: v
        for k, v in rebuilt_dict.items()
        if k in BASE_051_OPTICAL_POLICY_HASH_FIELDS and k not in DEMAND_OPTICAL_POLICY_FIELDS
    }
    hashable["decorative_bullet_codepoints"] = sorted(bullets)
    rebuilt_dict["policy_sha256"] = compute_optical_policy_sha256(hashable)
    return OpticalMetrologyPolicyProfile(**rebuilt_dict)
