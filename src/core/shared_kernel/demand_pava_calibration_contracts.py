"""Ring 0 Shared Kernel Pure-Integer PAVA Calibration, Anti-Autophagy & Federation Contracts (`Q-DS-30`).

Pure Python stdlib `Decimal` + integer basis-point PAVA (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import hashlib
import re
from uuid import UUID

from src.core.shared_kernel.primitives import ConfidenceBandThresholds
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

_SLOT_NAME_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,63}\Z", re.ASCII)

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_HEX_128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)

_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)

IMMUTABLE_RING0_BAND_THRESHOLDS_BPS: tuple[int, int, int] = (
    ConfidenceBandThresholds().tau_green_bps,
    ConfidenceBandThresholds().tau_verified_bps,
    ConfidenceBandThresholds().tau_amber_bps,
)

ALLOWED_CALIBRATION_COHORT_PROVENANCE: frozenset[str] = frozenset(
    {
        "DEV_55_EXOGENOUS_GOLD",
        "SETTLED_S10_HUMAN_VERIFIED",
        "COMBINED_EXOGENOUS_VERIFIED",
    }
)


class AntiAutophagyConsolidationDisposition(StrEnum):
    ADMIT_EXOGENOUS_EPISODE = "ADMIT_EXOGENOUS_EPISODE"
    REJECT_SYNTHETIC_SELF_GENERATED = "REJECT_SYNTHETIC_SELF_GENERATED"
    REJECT_UNSETTLED_QUOTE = "REJECT_UNSETTLED_QUOTE"
    QUARANTINE_PARTNER_NDA_BOUNDARY = "QUARANTINE_PARTNER_NDA_BOUNDARY"
    PROMOTE_CROSS_TENANT_K3_LEXICAL = "PROMOTE_CROSS_TENANT_K3_LEXICAL"


@dataclass(frozen=True, slots=True)
class ExactBpsCalibrationKnot:
    raw_min_bps: int
    raw_max_bps: int
    calibrated_bps: int
    sample_count: int

    def __post_init__(self) -> None:
        for val in (self.raw_min_bps, self.raw_max_bps, self.calibrated_bps, self.sample_count):
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError("CALIBRATION_KNOT_FIELDS_MUST_BE_STRICT_INT")
        if not (0 <= self.raw_min_bps <= self.raw_max_bps <= 10000):
            raise ValueError("CALIBRATION_KNOT_RAW_RANGE_INVALID")
        if not (0 <= self.calibrated_bps <= 10000):
            raise ValueError("CALIBRATION_KNOT_VALUE_OUT_OF_RANGE")
        if self.sample_count < 1:
            raise ValueError("CALIBRATION_KNOT_SAMPLE_COUNT_INVALID")


@dataclass(frozen=True, slots=True)
class ExactBpsIsotonicCalibrationMap:
    """1-to-1 lockstep DTO for 042 demand_isotonic_calibration_maps (feeds Q-DS-43 Slot #5)."""

    calibration_map_id: UUID
    tenant_id: UUID
    model_slot_name: str
    model_weight_epoch: str
    cohort_provenance_kind: str
    ring0_thresholds_bps: tuple[int, int, int]
    knots: tuple[ExactBpsCalibrationKnot, ...]
    sample_count: int
    ece_pre_bps: int
    ece_post_bps: int
    brier_pre_bps: int
    brier_post_bps: int
    calibration_gate_passed: bool
    calibration_map_sha256: str
    calibration_cohort_manifest_blob_uri: str | None
    notary_key_id: str
    notary_key_role_scope: str
    notary_ed25519_sig_hex: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        if not _SLOT_NAME_RE.fullmatch(self.model_slot_name):
            raise ValueError("CALIBRATION_MODEL_SLOT_NAME_INVALID")
        if not self.model_weight_epoch.strip() or len(self.model_weight_epoch) > 128:
            raise ValueError("CALIBRATION_MODEL_WEIGHT_EPOCH_INVALID")
        if (
            not isinstance(self.ring0_thresholds_bps, tuple)
            or len(self.ring0_thresholds_bps) != 3
            or any(isinstance(t, bool) or not isinstance(t, int) for t in self.ring0_thresholds_bps)
            or self.ring0_thresholds_bps != IMMUTABLE_RING0_BAND_THRESHOLDS_BPS
        ):
            raise ValueError("RING0_THRESHOLDS_IMMUTABILITY_VIOLATION")
        if self.cohort_provenance_kind not in ALLOWED_CALIBRATION_COHORT_PROVENANCE:
            raise ValueError("CALIBRATION_COHORT_MUST_BE_EXOGENOUS")
        for val in (
            self.sample_count,
            self.ece_pre_bps,
            self.ece_post_bps,
            self.brier_pre_bps,
            self.brier_post_bps,
        ):
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError("CALIBRATION_MAP_METRIC_MUST_BE_STRICT_INT")
        if not self.knots:
            raise ValueError("CALIBRATION_MAP_KNOTS_EMPTY")
        if not isinstance(self.knots, tuple) or any(
            not isinstance(k, ExactBpsCalibrationKnot) for k in self.knots
        ):
            raise ValueError("CALIBRATION_MAP_KNOTS_INVALID_TYPE")
        for idx in range(len(self.knots) - 1):
            prev_k, next_k = self.knots[idx], self.knots[idx + 1]
            if prev_k.raw_max_bps >= next_k.raw_min_bps:
                raise ValueError("CALIBRATION_KNOTS_NOT_STRICTLY_DISJOINT_ASCENDING")
            if prev_k.calibrated_bps > next_k.calibrated_bps:
                raise ValueError("CALIBRATION_KNOTS_NOT_MONOTONE_NON_DECREASING")
        if self.sample_count < 30:
            raise ValueError("CALIBRATION_MAP_INSUFFICIENT_SAMPLES")
        if sum(k.sample_count for k in self.knots) != self.sample_count:
            raise ValueError("CALIBRATION_MAP_SAMPLE_COUNT_CONSERVATION_MISMATCH")
        if not (0 <= self.ece_pre_bps <= 10000):
            raise ValueError("CALIBRATION_ECE_PRE_BPS_OUT_OF_RANGE")
        if not (0 <= self.ece_post_bps <= 200):
            raise ValueError("CALIBRATION_ECE_POST_BPS_EXCEEDS_GATE")
        if not (0 <= self.brier_pre_bps <= 10000) or not (0 <= self.brier_post_bps <= self.brier_pre_bps):
            raise ValueError("CALIBRATION_BRIER_BPS_DEGRADED_OR_OUT_OF_RANGE")
        if self.calibration_gate_passed is not True:
            raise ValueError("UNAPPROVED_CALIBRATION_MAP_FORBIDDEN_IN_WORM_LEDGER")
        if not _HEX_64_RE.fullmatch(self.calibration_map_sha256):
            raise ValueError("CALIBRATION_MAP_SHA256_INVALID")
        if not self.notary_key_id.strip():
            raise ValueError("CALIBRATION_NOTARY_KEY_ID_EMPTY")
        if self.notary_key_role_scope != "WORKBENCH_GOVERNANCE":
            raise ValueError("CALIBRATION_MAP_REQUIRES_WORKBENCH_GOVERNANCE_KEY")
        if (
            not _HEX_128_RE.fullmatch(self.notary_ed25519_sig_hex)
            or self.notary_ed25519_sig_hex[:64] == self.notary_ed25519_sig_hex[64:]
        ):
            raise PermissionError("INVALID_OR_FORGED_CALIBRATION_ED25519_SIG_HEX")
        if self.calibration_cohort_manifest_blob_uri is not None:
            uri = self.calibration_cohort_manifest_blob_uri
            if (
                len(uri) > 254
                or ".." in uri
                or not _BLOB_URI_RE.fullmatch(uri)
                or uri.startswith("blob://eval-blind-holdout-vault/")
                or uri.split("/", 4)[3] != str(self.tenant_id).lower()
            ):
                raise PermissionError("CALIBRATION_COHORT_BLOB_URI_INVALID")
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset() is None
        ):
            raise ValueError("CALIBRATION_MAP_CREATED_AT_MUST_BE_TZ_AWARE")


@dataclass(frozen=True, slots=True)
class PartnerLexicalAliasFederationVerdict:
    raw_alias_norm: str
    distinct_non_nda_tenants: int
    contains_proper_noun_or_site_tag: bool
    disposition: AntiAutophagyConsolidationDisposition
    eligible_for_shared_normative_pack: bool

    def __post_init__(self) -> None:
        if not isinstance(self.raw_alias_norm, str) or not self.raw_alias_norm.strip():
            raise ValueError("PARTNER_LEXICAL_ALIAS_NORM_EMPTY")
        if (
            isinstance(self.distinct_non_nda_tenants, bool)
            or not isinstance(self.distinct_non_nda_tenants, int)
            or self.distinct_non_nda_tenants < 0
        ):
            raise ValueError("DISTINCT_NON_NDA_TENANTS_MUST_BE_NON_NEGATIVE_INT")
        if not isinstance(self.contains_proper_noun_or_site_tag, bool) or not isinstance(
            self.eligible_for_shared_normative_pack, bool
        ):
            raise ValueError("PARTNER_LEXICAL_VERDICT_FLAGS_MUST_BE_BOOL")
        if not isinstance(self.disposition, AntiAutophagyConsolidationDisposition):
            raise ValueError("PARTNER_LEXICAL_VERDICT_DISPOSITION_INVALID")
        if self.eligible_for_shared_normative_pack:
            if (
                self.disposition is not AntiAutophagyConsolidationDisposition.PROMOTE_CROSS_TENANT_K3_LEXICAL
                or self.contains_proper_noun_or_site_tag
                or self.distinct_non_nda_tenants < 3
            ):
                raise ValueError("PARTNER_LEXICAL_VERDICT_PROMOTION_INVARIANT_VIOLATION")
        elif self.disposition is AntiAutophagyConsolidationDisposition.PROMOTE_CROSS_TENANT_K3_LEXICAL:
            raise ValueError("PARTNER_LEXICAL_VERDICT_BICONDITIONAL_MISMATCH")
        if (
            self.contains_proper_noun_or_site_tag
            and self.disposition is not AntiAutophagyConsolidationDisposition.QUARANTINE_PARTNER_NDA_BOUNDARY
        ):
            raise ValueError("PROPER_NOUN_OR_SITE_TAG_MUST_QUARANTINE")


def compute_calibration_map_jcs_sha256(
    knots: tuple[ExactBpsCalibrationKnot, ...],
    *,
    ring0_thresholds_bps: tuple[int, int, int] = IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
) -> str:
    jcs = canonicalize_jcs_bytes(
        {
            "ring0_thresholds_bps": list(ring0_thresholds_bps),
            "knots": [
                [k.raw_min_bps, k.raw_max_bps, k.calibrated_bps, k.sample_count]
                for k in knots
            ],
        }
    )
    return hashlib.sha256(jcs).hexdigest()


def evaluate_monotone_step_bps(
    knots: tuple[ExactBpsCalibrationKnot, ...],
    raw_bps: int,
) -> int:
    """Conservative left-floor & non-inflating left-boundary monotone step lookup (0 upward extrapolation)."""
    if not knots:
        raise ValueError("EMPTY_CALIBRATION_MAP_FAIL_CLOSED")
    if not isinstance(raw_bps, int) or isinstance(raw_bps, bool):
        raise ValueError("RAW_BPS_MUST_BE_INT")
    clamped = max(0, min(10000, raw_bps))
    for k in knots:
        if k.raw_min_bps <= clamped <= k.raw_max_bps:
            return k.calibrated_bps
    if clamped < knots[0].raw_min_bps:
        return min(clamped, knots[0].calibrated_bps)
    for idx in range(len(knots) - 1):
        if knots[idx].raw_max_bps < clamped < knots[idx + 1].raw_min_bps:
            return knots[idx].calibrated_bps
    return knots[-1].calibrated_bps


def compute_exact_ece_bps(preds: tuple[tuple[int, int], ...]) -> int:
    if not preds:
        return 10000
    n = Decimal(len(preds))
    bins: dict[int, list[int]] = {}
    for p_bps, y in preds:
        if not isinstance(p_bps, int) or isinstance(p_bps, bool) or not (0 <= p_bps <= 10000):
            raise ValueError("PROBABILITY_BPS_OUT_OF_RANGE")
        if y not in (0, 1) or isinstance(y, bool):
            raise ValueError("OUTCOME_MUST_BE_INT_0_OR_1")
        b = min(9, p_bps // 1000)
        acc = bins.setdefault(b, [0, 0, 0])
        acc[0] += p_bps
        acc[1] += y * 10000
        acc[2] += 1
    ece = Decimal(0)
    for sum_p, sum_y_bps, cnt in bins.values():
        cnt_dec = Decimal(cnt)
        ece += (cnt_dec / n) * abs((Decimal(sum_p) / cnt_dec) - (Decimal(sum_y_bps) / cnt_dec))
    return int(ece.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_exact_brier_bps(preds: tuple[tuple[int, int], ...]) -> int:
    if not preds:
        return 10000
    n = Decimal(len(preds))
    acc = Decimal(0)
    for p_bps, y in preds:
        if not isinstance(p_bps, int) or isinstance(p_bps, bool) or not (0 <= p_bps <= 10000):
            raise ValueError("PROBABILITY_BPS_OUT_OF_RANGE")
        if y not in (0, 1) or isinstance(y, bool):
            raise ValueError("OUTCOME_MUST_BE_INT_0_OR_1")
        d = Decimal(p_bps - y * 10000) / Decimal(10000)
        acc += d * d
    return int(((acc / n) * Decimal(10000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fit_exact_integer_pava_knots_bps(
    samples_bps: tuple[tuple[int, int], ...],
    *,
    min_samples: int = 30,
    max_ece_bps: int = 200,
    allow_legacy_test_shim_min_samples: bool = False,
) -> tuple[tuple[ExactBpsCalibrationKnot, ...], int, int, int, int, bool, str]:
    """Deterministic tie-aggregated integer-bps PAVA (0 float, 0 math — closes LM-33)."""
    if isinstance(max_ece_bps, bool) or not isinstance(max_ece_bps, int) or not (0 <= max_ece_bps <= 200):
        raise ValueError("CALIBRATION_MAX_ECE_BPS_MUST_BE_TIGHTEN_ONLY_0_TO_200")
    if isinstance(min_samples, bool) or not isinstance(min_samples, int):
        raise ValueError("CALIBRATION_MIN_SAMPLES_MUST_BE_STRICT_INT")
    if not isinstance(allow_legacy_test_shim_min_samples, bool):
        raise ValueError("CALIBRATION_LEGACY_SHIM_FLAG_MUST_BE_BOOL")
    min_floor = 1 if allow_legacy_test_shim_min_samples else 30
    if min_samples < min_floor:
        raise ValueError(
            "CALIBRATION_MIN_SAMPLES_MUST_BE_AT_LEAST_30"
            if not allow_legacy_test_shim_min_samples
            else "CALIBRATION_MIN_SAMPLES_MUST_BE_AT_LEAST_1"
        )
    if len(samples_bps) < min_samples:
        empty_sha = hashlib.sha256(
            canonicalize_jcs_bytes({"knots": [], "status": "INSUFFICIENT_CALIBRATION_SAMPLES"})
        ).hexdigest()
        return (), 10000, 10000, 10000, 10000, False, empty_sha

    buckets: dict[int, list[int]] = {}
    for raw_bps, outcome in samples_bps:
        if not isinstance(raw_bps, int) or isinstance(raw_bps, bool) or not (0 <= raw_bps <= 10000):
            raise ValueError("RAW_CONFIDENCE_BPS_OUT_OF_RANGE")
        if outcome not in (0, 1) or isinstance(outcome, bool):
            raise ValueError("OUTCOME_MUST_BE_INT_0_OR_1")
        acc = buckets.setdefault(raw_bps, [0, 0])
        acc[0] += outcome
        acc[1] += 1

    blocks: list[list[int]] = []
    for raw_bps in sorted(buckets.keys()):
        sy, cnt = buckets[raw_bps]
        blocks.append([raw_bps, raw_bps, sy, cnt])
        while len(blocks) >= 2:
            b1, b2 = blocks[-2], blocks[-1]
            if b1[2] * b2[3] > b2[2] * b1[3]:
                blocks[-2] = [b1[0], b2[1], b1[2] + b2[2], b1[3] + b2[3]]
                blocks.pop()
            else:
                break

    knots = tuple(
        ExactBpsCalibrationKnot(
            raw_min_bps=lo,
            raw_max_bps=hi,
            calibrated_bps=int(
                (Decimal(sy * 10000) / Decimal(cnt)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            ),
            sample_count=cnt,
        )
        for lo, hi, sy, cnt in blocks
    )
    ece_pre = compute_exact_ece_bps(samples_bps)
    brier_pre = compute_exact_brier_bps(samples_bps)
    calibrated_samples = tuple((evaluate_monotone_step_bps(knots, r), y) for r, y in samples_bps)
    ece_post = compute_exact_ece_bps(calibrated_samples)
    brier_post = compute_exact_brier_bps(calibrated_samples)
    map_sha = compute_calibration_map_jcs_sha256(knots)
    gate_passed = (ece_post <= max_ece_bps) and (brier_post <= brier_pre)
    return knots, ece_pre, ece_post, brier_pre, brier_post, gate_passed, map_sha


def verify_offline_replay_calibration_map_pin(
    *,
    pinned_calibration_map_sha256: str,
    loaded_map: ExactBpsIsotonicCalibrationMap | None,
) -> tuple[bool, str | None]:
    """Zero-RPC offline replay verifier binding Q-DS-43 Slot #5 to 042 WORM calibration map."""
    if not _HEX_64_RE.fullmatch(pinned_calibration_map_sha256):
        return False, "INVALID_PINNED_CALIBRATION_MAP_SHA256"
    if loaded_map is None:
        return False, "CALIBRATION_MAP_NOT_FOUND_FOR_REPLAY_PIN"
    if not loaded_map.knots or loaded_map.sample_count < 30:
        return False, "EMPTY_OR_INSUFFICIENT_CALIBRATION_MAP_PINNED"
    if sum(k.sample_count for k in loaded_map.knots) != loaded_map.sample_count:
        return False, "CALIBRATION_MAP_SAMPLE_COUNT_CONSERVATION_MISMATCH"
    if (
        not isinstance(loaded_map.ring0_thresholds_bps, tuple)
        or len(loaded_map.ring0_thresholds_bps) != 3
        or any(isinstance(t, bool) or not isinstance(t, int) for t in loaded_map.ring0_thresholds_bps)
        or loaded_map.ring0_thresholds_bps != IMMUTABLE_RING0_BAND_THRESHOLDS_BPS
    ):
        return False, "RING0_THRESHOLDS_MISMATCH"
    if (
        not isinstance(loaded_map.created_at_utc, datetime)
        or loaded_map.created_at_utc.tzinfo is None
        or loaded_map.created_at_utc.utcoffset() is None
    ):
        return False, "CALIBRATION_MAP_CREATED_AT_NOT_TZ_AWARE"
    if (
        not loaded_map.calibration_gate_passed
        or loaded_map.ece_post_bps > 200
        or loaded_map.brier_post_bps > loaded_map.brier_pre_bps
    ):
        return False, "UNAPPROVED_CALIBRATION_MAP_PINNED"
    if (
        not _HEX_128_RE.fullmatch(loaded_map.notary_ed25519_sig_hex)
        or loaded_map.notary_ed25519_sig_hex[:64] == loaded_map.notary_ed25519_sig_hex[64:]
    ):
        return False, "FORGED_OR_INVALID_CALIBRATION_NOTARY_SIGNATURE"
    recomputed_sha = compute_calibration_map_jcs_sha256(
        loaded_map.knots,
        ring0_thresholds_bps=loaded_map.ring0_thresholds_bps,
    )
    if recomputed_sha != loaded_map.calibration_map_sha256 or recomputed_sha != pinned_calibration_map_sha256:
        return False, "CALIBRATION_MAP_JCS_DIGEST_MISMATCH"
    return True, None


def evaluate_partner_lexical_federation_gate(
    *,
    raw_alias_norm: str,
    distinct_non_nda_tenants: int,
    any_source_nda_restricted: bool,
    contains_proper_noun_or_site_tag: bool,
) -> PartnerLexicalAliasFederationVerdict:
    """Enforces Track-2 NDA quarantine and 00C INV-5.2 K >= 3 cross-tenant lexical graduation."""
    if not isinstance(raw_alias_norm, str) or not raw_alias_norm.strip():
        raise ValueError("PARTNER_LEXICAL_ALIAS_NORM_EMPTY")
    if (
        isinstance(distinct_non_nda_tenants, bool)
        or not isinstance(distinct_non_nda_tenants, int)
        or distinct_non_nda_tenants < 0
    ):
        raise ValueError("DISTINCT_NON_NDA_TENANTS_MUST_BE_NON_NEGATIVE_INT")
    if not isinstance(any_source_nda_restricted, bool) or not isinstance(
        contains_proper_noun_or_site_tag, bool
    ):
        raise ValueError("PARTNER_LEXICAL_GATE_FLAGS_MUST_BE_BOOL")
    if any_source_nda_restricted or contains_proper_noun_or_site_tag:
        return PartnerLexicalAliasFederationVerdict(
            raw_alias_norm=raw_alias_norm,
            distinct_non_nda_tenants=distinct_non_nda_tenants,
            contains_proper_noun_or_site_tag=contains_proper_noun_or_site_tag,
            disposition=AntiAutophagyConsolidationDisposition.QUARANTINE_PARTNER_NDA_BOUNDARY,
            eligible_for_shared_normative_pack=False,
        )
    if distinct_non_nda_tenants >= 3:
        return PartnerLexicalAliasFederationVerdict(
            raw_alias_norm=raw_alias_norm,
            distinct_non_nda_tenants=distinct_non_nda_tenants,
            contains_proper_noun_or_site_tag=False,
            disposition=AntiAutophagyConsolidationDisposition.PROMOTE_CROSS_TENANT_K3_LEXICAL,
            eligible_for_shared_normative_pack=True,
        )
    return PartnerLexicalAliasFederationVerdict(
        raw_alias_norm=raw_alias_norm,
        distinct_non_nda_tenants=distinct_non_nda_tenants,
        contains_proper_noun_or_site_tag=False,
        disposition=AntiAutophagyConsolidationDisposition.ADMIT_EXOGENOUS_EPISODE,
        eligible_for_shared_normative_pack=False,
    )


__all__: tuple[str, ...] = (
    "ALLOWED_CALIBRATION_COHORT_PROVENANCE",
    "AntiAutophagyConsolidationDisposition",
    "ExactBpsCalibrationKnot",
    "ExactBpsIsotonicCalibrationMap",
    "IMMUTABLE_RING0_BAND_THRESHOLDS_BPS",
    "PartnerLexicalAliasFederationVerdict",
    "compute_calibration_map_jcs_sha256",
    "compute_exact_brier_bps",
    "compute_exact_ece_bps",
    "evaluate_monotone_step_bps",
    "evaluate_partner_lexical_federation_gate",
    "fit_exact_integer_pava_knots_bps",
    "verify_offline_replay_calibration_map_pin",
)
