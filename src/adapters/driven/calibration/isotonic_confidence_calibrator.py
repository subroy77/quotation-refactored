"""Adapter-Side Pure-Integer Monotone Isotonic Confidence Calibrator (PAVA).

Delegates 100% of PAVA fitting, conservative left-floor monotone step evaluation,
RFC-8785 JCS digest hashing, and immutable Ring-0 threshold locking
`(9800, 9500, 8500)` to `src.core.shared_kernel.demand_pava_calibration_contracts`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsCalibrationKnot,
    IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
    compute_calibration_map_jcs_sha256,
    evaluate_monotone_step_bps,
    fit_exact_integer_pava_knots_bps,
)

FOUR_DECIMAL = Decimal("0.0001")
_TEN_THOUSAND = Decimal("10000")
_ZERO = Decimal("0")
_ONE = Decimal("1")


@dataclass(frozen=True, slots=True)
class ExactBpsCalibrationReport:
    """Zero-float integer basis-point calibration diagnostics verifying ECE <= 200 bps."""

    model_slot_name: str
    model_weight_epoch: str
    sample_count: int
    ece_pre_bps: int
    ece_post_bps: int
    brier_pre_bps: int
    brier_post_bps: int
    knots: tuple[ExactBpsCalibrationKnot, ...]
    calibration_gate_passed: bool
    calibration_map_sha256: str
    ring0_thresholds_bps: tuple[int, int, int] = IMMUTABLE_RING0_BAND_THRESHOLDS_BPS


@dataclass(frozen=True, slots=True)
class IsotonicCalibrationKnot:
    """Leased legacy knot view projected from exact integer basis-point PAVA knots."""

    raw_lower: float
    raw_upper: float
    calibrated_probability: float
    sample_weight: float


@dataclass(frozen=True, slots=True)
class IsotonicCalibrationReport:
    """Leased legacy calibration diagnostics projected from exact integer basis-point metrics."""

    model_epoch_id: str
    sample_count: int
    pre_calibration_ece: Decimal
    post_calibration_ece: Decimal
    pre_calibration_brier: Decimal
    post_calibration_brier: Decimal
    knots: tuple[IsotonicCalibrationKnot, ...]
    calibration_gate_passed: bool


def _decimal_score_to_bps(raw_value: Decimal | int | float, *, field_name: str) -> int:
    if isinstance(raw_value, bool):
        raise ValueError(f"CALIBRATION_BOOL_FORBIDDEN:{field_name}")
    try:
        dec = raw_value if isinstance(raw_value, Decimal) else Decimal(str(raw_value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"CALIBRATION_INVALID_SCORE:{field_name}") from exc
    if not dec.is_finite():
        raise ValueError(f"CALIBRATION_NON_FINITE_SCORE:{field_name}")
    clamped = max(_ZERO, min(_ONE, dec))
    return int((clamped * _TEN_THOUSAND).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _bps_to_four_decimal(bps: int) -> Decimal:
    return (Decimal(bps) / _TEN_THOUSAND).quantize(FOUR_DECIMAL, rounding=ROUND_HALF_UP)


def _exact_knot_to_legacy(knot: ExactBpsCalibrationKnot) -> IsotonicCalibrationKnot:
    return IsotonicCalibrationKnot(
        raw_lower=float(_bps_to_four_decimal(knot.raw_min_bps)),
        raw_upper=float(_bps_to_four_decimal(knot.raw_max_bps)),
        calibrated_probability=float(_bps_to_four_decimal(knot.calibrated_bps)),
        sample_weight=float(knot.sample_count),
    )


def _legacy_knot_to_exact(knot: IsotonicCalibrationKnot) -> ExactBpsCalibrationKnot:
    lo_bps = _decimal_score_to_bps(knot.raw_lower, field_name="raw_lower")
    hi_bps = _decimal_score_to_bps(knot.raw_upper, field_name="raw_upper")
    cal_bps = _decimal_score_to_bps(knot.calibrated_probability, field_name="calibrated_probability")
    weight_dec = Decimal(str(knot.sample_weight))
    if not weight_dec.is_finite() or weight_dec < Decimal("1"):
        raise ValueError("CALIBRATION_KNOT_SAMPLE_COUNT_INVALID")
    sample_count = int(weight_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return ExactBpsCalibrationKnot(
        raw_min_bps=lo_bps,
        raw_max_bps=hi_bps,
        calibrated_bps=cal_bps,
        sample_count=sample_count,
    )


class MonotoneIsotonicConfidenceCalibrator:
    """Pool-Adjacent-Violators Algorithm (PAVA) calibrator backed by Ring-0 integer-bps kernels."""

    def __init__(
        self,
        model_epoch_id: str = "DEMAND-RFQ-ISOTONIC-V1",
        knots: Sequence[IsotonicCalibrationKnot] = (),
        exact_knots: Sequence[ExactBpsCalibrationKnot] = (),
    ) -> None:
        self.model_epoch_id = model_epoch_id
        if exact_knots:
            resolved_exact = tuple(exact_knots)
        elif knots:
            resolved_exact = tuple(_legacy_knot_to_exact(k) for k in knots)
        else:
            resolved_exact = ()
        self._exact_knots: tuple[ExactBpsCalibrationKnot, ...] = resolved_exact
        self._knots: tuple[IsotonicCalibrationKnot, ...] = tuple(
            _exact_knot_to_legacy(k) for k in resolved_exact
        )

    @classmethod
    def fit_exact_bps_pava(
        cls,
        *,
        model_slot_name: str,
        model_weight_epoch: str,
        samples_bps: Sequence[tuple[int, int]],
        min_samples: int = 30,
        max_ece_bps: int = 200,
    ) -> tuple[MonotoneIsotonicConfidenceCalibrator, ExactBpsCalibrationReport]:
        """Fit exact integer-bps tie-order-invariant PAVA delegating 100% to Ring-0 kernel."""
        if not isinstance(model_slot_name, str) or not model_slot_name.strip():
            raise ValueError("CALIBRATION_MODEL_SLOT_NAME_INVALID")
        if not isinstance(model_weight_epoch, str) or not model_weight_epoch.strip():
            raise ValueError("CALIBRATION_MODEL_WEIGHT_EPOCH_INVALID")
        paired_bps = tuple(samples_bps)
        (
            knots,
            ece_pre_bps,
            ece_post_bps,
            brier_pre_bps,
            brier_post_bps,
            gate_passed,
            map_sha,
        ) = fit_exact_integer_pava_knots_bps(
            paired_bps,
            min_samples=min_samples,
            max_ece_bps=max_ece_bps,
            allow_legacy_test_shim_min_samples=False,
        )
        calibrator = cls(
            model_epoch_id=f"{model_slot_name}:{model_weight_epoch}",
            exact_knots=knots,
        )
        report = ExactBpsCalibrationReport(
            model_slot_name=model_slot_name,
            model_weight_epoch=model_weight_epoch,
            sample_count=len(paired_bps),
            ece_pre_bps=ece_pre_bps,
            ece_post_bps=ece_post_bps,
            brier_pre_bps=brier_pre_bps,
            brier_post_bps=brier_post_bps,
            knots=knots,
            calibration_gate_passed=gate_passed,
            calibration_map_sha256=map_sha,
            ring0_thresholds_bps=IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
        )
        return calibrator, report

    def calibrate_bps(self, raw_bps: int) -> int:
        """Conservative left-floor integer basis-point step lookup (0 upward interpolation)."""
        return evaluate_monotone_step_bps(self._exact_knots, raw_bps)

    @property
    def exact_knots(self) -> tuple[ExactBpsCalibrationKnot, ...]:
        return self._exact_knots

    @property
    def knots(self) -> tuple[IsotonicCalibrationKnot, ...]:
        return self._knots

    @property
    def calibration_map_sha256(self) -> str:
        if not self._exact_knots:
            return ""
        return compute_calibration_map_jcs_sha256(
            self._exact_knots,
            ring0_thresholds_bps=IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
        )

    @classmethod
    def fit_pava(
        cls,
        samples_or_epoch: Sequence[tuple[Decimal | int | float, int]] | str | None = None,
        raw_scores: Sequence[Decimal | int | float] | None = None,
        empirical_outcomes: Sequence[int] | None = None,
        max_allowed_ece: Decimal | float | int | None = None,
        *,
        model_epoch_id: str | None = None,
        samples: Sequence[tuple[Decimal | int | float, int]] | None = None,
        max_ece: Decimal | float | int | None = None,
    ) -> tuple[MonotoneIsotonicConfidenceCalibrator, IsotonicCalibrationReport]:
        """Leased compatibility bridge delegating via exact Decimal*10000 into integer-bps PAVA."""
        resolved_epoch = model_epoch_id
        resolved_pairs: list[tuple[Decimal | int | float, int]] = []

        if samples is not None:
            resolved_pairs = list(samples)
            if resolved_epoch is None and isinstance(samples_or_epoch, str):
                resolved_epoch = samples_or_epoch
        elif isinstance(samples_or_epoch, str):
            if resolved_epoch is None:
                resolved_epoch = samples_or_epoch
            if raw_scores is not None or empirical_outcomes is not None:
                if raw_scores is None or empirical_outcomes is None:
                    raise ValueError("CALIBRATION_SAMPLES_LENGTH_MISMATCH")
                if len(raw_scores) != len(empirical_outcomes):
                    raise ValueError("CALIBRATION_SAMPLES_LENGTH_MISMATCH")
                resolved_pairs = list(zip(raw_scores, empirical_outcomes))
        elif samples_or_epoch is not None:
            resolved_pairs = list(samples_or_epoch)
        elif raw_scores is not None or empirical_outcomes is not None:
            if raw_scores is None or empirical_outcomes is None:
                raise ValueError("CALIBRATION_SAMPLES_LENGTH_MISMATCH")
            if len(raw_scores) != len(empirical_outcomes):
                raise ValueError("CALIBRATION_SAMPLES_LENGTH_MISMATCH")
            resolved_pairs = list(zip(raw_scores, empirical_outcomes))

        epoch_label = resolved_epoch if resolved_epoch is not None else "DEMAND-RFQ-ISOTONIC-V1"

        raw_max_ece = max_ece if max_ece is not None else max_allowed_ece
        if raw_max_ece is None:
            max_ece_bps = 200
        else:
            if isinstance(raw_max_ece, bool):
                raise ValueError("CALIBRATION_MAX_ECE_BPS_MUST_BE_TIGHTEN_ONLY_0_TO_200")
            try:
                ece_dec = raw_max_ece if isinstance(raw_max_ece, Decimal) else Decimal(str(raw_max_ece))
            except (InvalidOperation, ValueError) as exc:
                raise ValueError("CALIBRATION_MAX_ECE_BPS_MUST_BE_TIGHTEN_ONLY_0_TO_200") from exc
            if not ece_dec.is_finite() or ece_dec < _ZERO or ece_dec > Decimal("0.02"):
                raise ValueError("CALIBRATION_MAX_ECE_BPS_MUST_BE_TIGHTEN_ONLY_0_TO_200")
            max_ece_bps = int((ece_dec * _TEN_THOUSAND).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        samples_bps_list: list[tuple[int, int]] = []
        for raw_val, outcome in resolved_pairs:
            raw_bps = _decimal_score_to_bps(raw_val, field_name="raw_score")
            if isinstance(outcome, bool) or not isinstance(outcome, int) or outcome not in (0, 1):
                raise ValueError("OUTCOME_MUST_BE_INT_0_OR_1")
            samples_bps_list.append((raw_bps, outcome))

        samples_bps = tuple(samples_bps_list)
        (
            exact_knots,
            ece_pre_bps,
            ece_post_bps,
            brier_pre_bps,
            brier_post_bps,
            gate_passed,
            _map_sha,
        ) = fit_exact_integer_pava_knots_bps(
            samples_bps,
            min_samples=1,
            max_ece_bps=max_ece_bps,
            allow_legacy_test_shim_min_samples=True,
        )

        calibrator = cls(model_epoch_id=epoch_label, exact_knots=exact_knots)
        report = IsotonicCalibrationReport(
            model_epoch_id=epoch_label,
            sample_count=len(samples_bps),
            pre_calibration_ece=_bps_to_four_decimal(ece_pre_bps),
            post_calibration_ece=_bps_to_four_decimal(ece_post_bps),
            pre_calibration_brier=_bps_to_four_decimal(brier_pre_bps),
            post_calibration_brier=_bps_to_four_decimal(brier_post_bps),
            knots=calibrator.knots,
            calibration_gate_passed=gate_passed,
        )
        return calibrator, report

    def calibrate(self, raw_score: Decimal | int | float) -> float:
        """Leased compatibility bridge mapping raw confidence via conservative left-floor step bps."""
        raw_bps = _decimal_score_to_bps(raw_score, field_name="raw_score")
        calibrated_bps = self.calibrate_bps(raw_bps)
        return float(_bps_to_four_decimal(calibrated_bps))


__all__ = [
    "ExactBpsCalibrationReport",
    "IsotonicCalibrationKnot",
    "IsotonicCalibrationReport",
    "MonotoneIsotonicConfidenceCalibrator",
]
