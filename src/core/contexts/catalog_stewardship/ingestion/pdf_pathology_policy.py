"""Compatibility re-export & unbound-caller neutral Stratum-alpha wrapper (`Q-DS-02 § 4.1`, `retire_by_epoch="epoch_0018"`)."""

from __future__ import annotations

from src.core.shared_kernel.optical_metrology_policy import (
    OpticalMetrologyPolicyProfile,
    get_bound_optical_policy,
    parse_optical_policy_from_dict,
)
from src.core.shared_kernel.pdf_pathology import (
    CORRUPTING_TEXT_SIGNALS as CORRUPTING_TEXT_SIGNALS,
    EnvelopeVerdictKind as EnvelopeVerdictKind,
    GlyphPathologyAudit as GlyphPathologyAudit,
    MAX_DO_OPERATOR_EXPANSIONS as MAX_DO_OPERATOR_EXPANSIONS,
    MAX_EMBEDDED_IMAGE_PIXELS as MAX_EMBEDDED_IMAGE_PIXELS,
    MAX_FORM_XOBJECT_DEPTH as MAX_FORM_XOBJECT_DEPTH,
    MAX_SAFE_PAGE_PIXELS as MAX_SAFE_PAGE_PIXELS,
    MAX_SINGLE_STREAM_INFLATED_BYTES as MAX_SINGLE_STREAM_INFLATED_BYTES,
    OpticalSignalKind as OpticalSignalKind,
    PDF_POINTS_PER_INCH as PDF_POINTS_PER_INCH,
    PdfEnvelopeVerdict as PdfEnvelopeVerdict,
    compute_safe_raster_scale_micros_and_dpi as _shared_compute_safe_raster_scale_micros_and_dpi,
    probe_text_gibberish_signals as _shared_probe_text_gibberish_signals,
    shield_scientific_degrees_and_cryo_minus as _shared_shield_scientific_degrees_and_cryo_minus,
)

_NEUTRAL_STRATUM_ALPHA_PROFILE: OpticalMetrologyPolicyProfile | None = None


def _resolve_neutral_stratum_alpha_policy(
    policy: OpticalMetrologyPolicyProfile | None,
) -> OpticalMetrologyPolicyProfile:
    if policy is not None:
        return policy
    try:
        return get_bound_optical_policy()
    except RuntimeError:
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
                    "standard_ligature_pairs": (),
                    "metrology_equiv_pairs": (),
                    "homoglyph_skeleton_pairs": (),
                    "dropout_punctuation_chars": (),
                    "low_conf_metrology_symbols": (),
                    "status_watermark_phrases": (),
                    "ordering_title_regex": r"(?!x)x",
                    "numbered_slot_header_regex": r"(?!x)x",
                    "footnote_line_start_regex": r"(?!x)x",
                    "infix_multiply_regex": r"(?!x)x",
                    "inline_callout_token_regex": r"(?!x)x",
                    "table_label_regex": r"(?!x)x",
                    "cross_ref_regex": r"(?!x)x",
                    "legend_equation_regex": r"(?!x)x",
                    "colon_kv_line_regex": r"(?!x)x",
                    "digit_sandwich_confusable_regex": r"(?!x)x",
                    "si_rn_confusable_regex": r"(?!x)x",
                    "ordering_code_hint_token": "CODE",
                    "discrete_sku_header_tokens": (),
                    "pressure_temp_rating_regex": r"(?!x)x",
                    "inline_pt_qualifier_tokens": (),
                    "dimensional_mm_tokens": (),
                    "pad_mounting_tokens": (),
                    "smoke_sample_filenames": (),
                }
            )
        return _NEUTRAL_STRATUM_ALPHA_PROFILE


def shield_scientific_degrees_and_cryo_minus(
    raw_text: str,
    *,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> str:
    return _shared_shield_scientific_degrees_and_cryo_minus(
        raw_text,
        policy=_resolve_neutral_stratum_alpha_policy(policy),
    )


def probe_text_gibberish_signals(
    raw_text: str,
    *,
    line_samples: tuple[str, ...] = (),
    has_tr3_invisible_runs: bool = False,
    non_link_annotation_count: int = 0,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> GlyphPathologyAudit:
    return _shared_probe_text_gibberish_signals(
        raw_text,
        line_samples=line_samples,
        has_tr3_invisible_runs=has_tr3_invisible_runs,
        non_link_annotation_count=non_link_annotation_count,
        policy=_resolve_neutral_stratum_alpha_policy(policy),
    )


def compute_safe_raster_scale_micros_and_dpi(
    width_pt_milli: int,
    height_pt_milli: int,
    *,
    target_dpi: int | None = None,
    max_safe_pixels: int = MAX_SAFE_PAGE_PIXELS,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> tuple[int, int]:
    return _shared_compute_safe_raster_scale_micros_and_dpi(
        width_pt_milli,
        height_pt_milli,
        target_dpi=target_dpi,
        max_safe_pixels=max_safe_pixels,
        policy=_resolve_neutral_stratum_alpha_policy(policy),
    )

__all__ = [
    "CORRUPTING_TEXT_SIGNALS",
    "EnvelopeVerdictKind",
    "GlyphPathologyAudit",
    "MAX_DO_OPERATOR_EXPANSIONS",
    "MAX_EMBEDDED_IMAGE_PIXELS",
    "MAX_FORM_XOBJECT_DEPTH",
    "MAX_SAFE_PAGE_PIXELS",
    "MAX_SINGLE_STREAM_INFLATED_BYTES",
    "OpticalSignalKind",
    "PDF_POINTS_PER_INCH",
    "PdfEnvelopeVerdict",
    "compute_safe_raster_scale_micros_and_dpi",
    "probe_text_gibberish_signals",
    "shield_scientific_degrees_and_cryo_minus",
]
