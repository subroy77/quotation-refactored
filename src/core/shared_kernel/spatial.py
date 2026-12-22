"""Ring 0 Shared Kernel Spatial Primitives (`0..10000` Basis-Point Geometry).

Pure Python stdlib value objects (`0` upward imports, `0` floats, `0` `Any`) shared across
`intake_triage`, `catalog_stewardship`, and Hexagonal ports without cross-context coupling.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import StrEnum
from numbers import Real

BPS_MIN: int = 0
BPS_MAX: int = 10_000
HALF_BPS_DIVISOR: int = 5_000
DEFAULT_ROI_PADDING_BPS: int = 120
_ZERO_DEC: Decimal = Decimal("0")
_ONE_DEC: Decimal = Decimal("1")
_BPS_MAX_DEC: Decimal = Decimal("10000")


class CalloutMarkerPosition(StrEnum):
    """Token-level footnote/asterisk attachment position."""

    INLINE = "INLINE"
    TRAILING = "TRAILING"
    LEADING = "LEADING"


def clamp_bps(val: int) -> int:
    """Clamps an integer basis-point coordinate strictly inside `[0, 10000]`."""
    if val < BPS_MIN:
        return BPS_MIN
    if val > BPS_MAX:
        return BPS_MAX
    return val


def _parse_finite_decimal_for_bps(raw_val: object, *, field_name: str) -> Decimal:
    """Parses a finite numeric wire value into `Decimal`, strictly rejecting `bool` and `None`."""
    if isinstance(raw_val, bool) or raw_val is None:
        raise ValueError(f"{field_name}_INVALID_TYPE:{type(raw_val).__name__}")
    if isinstance(raw_val, Decimal):
        dec = raw_val
    elif isinstance(raw_val, int):
        dec = Decimal(raw_val)
    elif isinstance(raw_val, str):
        cleaned = raw_val.strip()
        if not cleaned:
            raise ValueError(f"{field_name}_EMPTY_STRING")
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"{field_name}_INVALID_DECIMAL:{raw_val!r}") from exc
    elif isinstance(raw_val, Real):
        try:
            dec = Decimal(str(raw_val))
        except InvalidOperation as exc:
            raise ValueError(f"{field_name}_INVALID_REAL:{raw_val!r}") from exc
    else:
        raise ValueError(f"{field_name}_UNSUPPORTED_TYPE:{type(raw_val).__name__}")
    if not dec.is_finite():
        raise ValueError(f"{field_name}_NON_FINITE")
    return dec


def coerce_bps_from_bps(raw_val: object, *, field_name: str = "confidence_bps") -> int:
    """Coerces an explicit basis-point value in `[0, 10000]` without type-dependent scale flips.

    Representation-invariant across `int`, `Decimal`, integral `Real`, and numeric `str`
    (e.g. `1`, `1.0`, `Decimal("1.0")`, and `"1"` all yield `1`). Rejects `bool`, `None`,
    non-finite values, fractional unit-interval inputs (e.g. `0.95`), and out-of-range
    values (`< 0` or `> 10000`) with `ValueError`.
    """
    dec = _parse_finite_decimal_for_bps(raw_val, field_name=field_name)
    if dec < _ZERO_DEC or dec > _BPS_MAX_DEC:
        raise ValueError(f"{field_name}_OUT_OF_RANGE_BPS:{dec}")
    if dec != dec.to_integral_value():
        raise ValueError(f"{field_name}_NON_INTEGER_BPS:{dec}")
    return int(dec)


def coerce_bps_from_unit_interval(raw_val: object, *, field_name: str = "confidence_score") -> int:
    """Coerces an explicit unit-interval probability in `[0, 1]` to exact `[0, 10000]` `bps`.

    Representation-invariant across `int`, `Decimal`, `Real`, and numeric `str`
    (e.g. `1`, `1.0`, `Decimal("1.0")`, and `"1"` all yield `10000`; `0.95` yields `9500`).
    Rejects `bool`, `None`, non-finite values, and values outside `[0, 1]` with `ValueError`.
    """
    dec = _parse_finite_decimal_for_bps(raw_val, field_name=field_name)
    if dec < _ZERO_DEC or dec > _ONE_DEC:
        raise ValueError(f"{field_name}_OUT_OF_UNIT_INTERVAL:{dec}")
    scaled = (dec * _BPS_MAX_DEC).quantize(_ONE_DEC, rounding=ROUND_HALF_UP)
    return int(scaled)


def parse_optional_bps_from_bps(
    raw_val: object,
    *,
    default_bps: int,
    field_name: str = "confidence_bps",
) -> int:
    """Returns validated `default_bps` ONLY when `raw_val is None`; otherwise enforces `coerce_bps_from_bps`."""
    validated_default = coerce_bps_from_bps(default_bps, field_name=f"{field_name}_default")
    if raw_val is None:
        return validated_default
    return coerce_bps_from_bps(raw_val, field_name=field_name)


@dataclass(frozen=True, slots=True)
class NormalizedBBoxBps:
    """Top-left upright `CropBox` integer basis-point box (`1 bps = 0.01%` of page span)."""

    x0_bps: int
    y0_bps: int
    x1_bps: int
    y1_bps: int
    poly8_bps: tuple[int, int, int, int, int, int, int, int] | None = None

    def __post_init__(self) -> None:
        if not (BPS_MIN <= self.x0_bps <= self.x1_bps <= BPS_MAX):
            raise ValueError(f"Invalid X bps span: [{self.x0_bps}, {self.x1_bps}]")
        if not (BPS_MIN <= self.y0_bps <= self.y1_bps <= BPS_MAX):
            raise ValueError(f"Invalid Y bps span: [{self.y0_bps}, {self.y1_bps}]")
        if self.poly8_bps is not None and (
            len(self.poly8_bps) != 8
            or any(not (BPS_MIN <= v <= BPS_MAX) for v in self.poly8_bps)
        ):
            raise ValueError(f"Invalid 8-point polygon bps: {self.poly8_bps}")

    @property
    def width_bps(self) -> int:
        return self.x1_bps - self.x0_bps

    @property
    def height_bps(self) -> int:
        return self.y1_bps - self.y0_bps

    @property
    def area_bps(self) -> int:
        return self.width_bps * self.height_bps

    def to_pixel_box(self, width_px: int, height_px: int) -> tuple[int, int, int, int]:
        """Deterministic Half-Up integer pixel projection onto any `300 DPI` PNG or HTML5 `<canvas>`."""
        if width_px <= 0 or height_px <= 0:
            raise ValueError(f"Canvas/image pixel dimensions must be positive: ({width_px}, {height_px})")
        return (
            (self.x0_bps * width_px + HALF_BPS_DIVISOR) // BPS_MAX,
            (self.y0_bps * height_px + HALF_BPS_DIVISOR) // BPS_MAX,
            (self.x1_bps * width_px + HALF_BPS_DIVISOR) // BPS_MAX,
            (self.y1_bps * height_px + HALF_BPS_DIVISOR) // BPS_MAX,
        )

    def pad_bbox_bps(self, margin_bps: int | None = DEFAULT_ROI_PADDING_BPS) -> NormalizedBBoxBps:
        """Expands `[x0, y0, x1, y1]` symmetrically by `margin_bps` clamped to `0..10000`."""
        eff_margin = DEFAULT_ROI_PADDING_BPS if margin_bps is None else margin_bps
        m = max(0, eff_margin)
        return NormalizedBBoxBps(
            x0_bps=clamp_bps(self.x0_bps - m),
            y0_bps=clamp_bps(self.y0_bps - m),
            x1_bps=clamp_bps(self.x1_bps + m),
            y1_bps=clamp_bps(self.y1_bps + m),
            poly8_bps=None,
        )

    def rotate_quadrant_clockwise(self, angle_deg: int) -> NormalizedBBoxBps:
        """Exact integer `0 / 90 / 180 / 270` degree clockwise frame rotation (`0` floats)."""
        norm_deg = angle_deg % 360
        if norm_deg == 0:
            return self
        if norm_deg not in (90, 180, 270):
            raise ValueError(f"Quadrant rotation must be a multiple of 90 degrees, got {angle_deg}.")

        def _rot_pt(x: int, y: int) -> tuple[int, int]:
            if norm_deg == 90:
                return (BPS_MAX - y, x)
            if norm_deg == 180:
                return (BPS_MAX - x, BPS_MAX - y)
            return (y, BPS_MAX - x)

        corners = (
            _rot_pt(self.x0_bps, self.y0_bps),
            _rot_pt(self.x1_bps, self.y0_bps),
            _rot_pt(self.x1_bps, self.y1_bps),
            _rot_pt(self.x0_bps, self.y1_bps),
        )
        xs = tuple(pt[0] for pt in corners)
        ys = tuple(pt[1] for pt in corners)
        rot_poly: tuple[int, int, int, int, int, int, int, int] | None = None
        if self.poly8_bps is not None:
            p = self.poly8_bps
            rp0 = _rot_pt(p[0], p[1])
            rp1 = _rot_pt(p[2], p[3])
            rp2 = _rot_pt(p[4], p[5])
            rp3 = _rot_pt(p[6], p[7])
            rot_poly = (rp0[0], rp0[1], rp1[0], rp1[1], rp2[0], rp2[1], rp3[0], rp3[1])
        return NormalizedBBoxBps(
            x0_bps=min(xs),
            y0_bps=min(ys),
            x1_bps=max(xs),
            y1_bps=max(ys),
            poly8_bps=rot_poly,
        )


def project_roi_local_to_page_bps(
    roi_on_page: NormalizedBBoxBps,
    local_in_roi: NormalizedBBoxBps,
) -> NormalizedBBoxBps:
    """Projects a `0..10000` box inside a cropped ROI back into full-page `0..10000` `bps` (`0` floats)."""
    span_w = roi_on_page.width_bps
    span_h = roi_on_page.height_bps

    def _map_x(lx: int) -> int:
        return clamp_bps(roi_on_page.x0_bps + (lx * span_w + HALF_BPS_DIVISOR) // BPS_MAX)

    def _map_y(ly: int) -> int:
        return clamp_bps(roi_on_page.y0_bps + (ly * span_h + HALF_BPS_DIVISOR) // BPS_MAX)

    mapped_poly: tuple[int, int, int, int, int, int, int, int] | None = None
    if local_in_roi.poly8_bps is not None:
        lp = local_in_roi.poly8_bps
        mapped_poly = (
            _map_x(lp[0]),
            _map_y(lp[1]),
            _map_x(lp[2]),
            _map_y(lp[3]),
            _map_x(lp[4]),
            _map_y(lp[5]),
            _map_x(lp[6]),
            _map_y(lp[7]),
        )
    return NormalizedBBoxBps(
        x0_bps=_map_x(local_in_roi.x0_bps),
        y0_bps=_map_y(local_in_roi.y0_bps),
        x1_bps=_map_x(local_in_roi.x1_bps),
        y1_bps=_map_y(local_in_roi.y1_bps),
        poly8_bps=mapped_poly,
    )


def project_canvas_pointer_to_upright_bps(
    *,
    offset_x_px: int,
    offset_y_px: int,
    rendered_width_px: int,
    rendered_height_px: int,
    view_rotation_deg: int = 0,
) -> tuple[int, int]:
    """Inverse HTML5 `<canvas>` pointer projection into upright `0..10000` `bps`."""
    if rendered_width_px <= 0 or rendered_height_px <= 0:
        raise ValueError("Rendered canvas dimensions must be positive.")
    vx_bps = clamp_bps((offset_x_px * BPS_MAX + (rendered_width_px // 2)) // rendered_width_px)
    vy_bps = clamp_bps((offset_y_px * BPS_MAX + (rendered_height_px // 2)) // rendered_height_px)
    inv_deg = (-view_rotation_deg) % 360
    if inv_deg == 0:
        return (vx_bps, vy_bps)
    if inv_deg == 90:
        return (BPS_MAX - vy_bps, vx_bps)
    if inv_deg == 180:
        return (BPS_MAX - vx_bps, BPS_MAX - vy_bps)
    if inv_deg == 270:
        return (vy_bps, BPS_MAX - vx_bps)
    raise ValueError(f"Unsupported view_rotation_deg: {view_rotation_deg}")


__all__: tuple[str, ...] = (
    "BPS_MAX",
    "BPS_MIN",
    "CalloutMarkerPosition",
    "DEFAULT_ROI_PADDING_BPS",
    "HALF_BPS_DIVISOR",
    "NormalizedBBoxBps",
    "clamp_bps",
    "coerce_bps_from_bps",
    "coerce_bps_from_unit_interval",
    "parse_optional_bps_from_bps",
    "project_canvas_pointer_to_upright_bps",
    "project_roi_local_to_page_bps",
)
