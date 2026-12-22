from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_variability_contracts import (
    ORTHOGONAL_ROTATION_TARGET_CDEG,
    ORTHOGONAL_ROTATION_TOLERANCE_CDEG,
)

ROTATED_TABLE_MIN_SPANS: Final[int] = 12
ROTATED_TABLE_MIN_SHARE_BPS: Final[int] = 3_500
MIN_ANGLE_CDEG: Final[int] = -18_000
MAX_ANGLE_CDEG: Final[int] = 18_000
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
SUPPORTED_ROTATION_DEGREES: Final[tuple[int, int, int]] = (0, 90, 270)


def _require_strict_int(
    value: int,
    *,
    field_name: str,
    min_value: int | None = None,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_INT:{field_name}_NOT_STRICT_INT")
    if min_value is not None and value < min_value:
        raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_INT:{field_name}={value}_LT_{min_value}")
    if value > max_value:
        raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_INT:{field_name}={value}_GT_{max_value}")
    return value


def _validate_bbox_non_bool(box: NormalizedBBoxBps, *, field_name: str) -> None:
    if not isinstance(box, NormalizedBBoxBps):
        raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_BBOX:{field_name}")
    for coord_name, coord_val in (
        ("x0_bps", box.x0_bps),
        ("y0_bps", box.y0_bps),
        ("x1_bps", box.x1_bps),
        ("y1_bps", box.y1_bps),
    ):
        _require_strict_int(coord_val, field_name=f"{field_name}.{coord_name}", min_value=BPS_MIN, max_value=BPS_MAX)


def classify_orthogonal_rotation_deg(span_angle_cdeg: int) -> int | None:
    """Classifies integer centidegree angle in `[-18000, +18000]` into `0`, `90`, `270`, or `None` (`ARB-S2-03`)."""
    ang = _require_strict_int(
        span_angle_cdeg,
        field_name="span_angle_cdeg",
        min_value=MIN_ANGLE_CDEG,
        max_value=MAX_ANGLE_CDEG,
    )
    if abs(ang) <= ORTHOGONAL_ROTATION_TOLERANCE_CDEG:
        return 0
    if abs(ang - ORTHOGONAL_ROTATION_TARGET_CDEG) <= ORTHOGONAL_ROTATION_TOLERANCE_CDEG:
        return 90
    if abs(ang + ORTHOGONAL_ROTATION_TARGET_CDEG) <= ORTHOGONAL_ROTATION_TOLERANCE_CDEG:
        return 270
    return None


def transpose_bbox_to_local_upright_frame(box: NormalizedBBoxBps, rotation_deg: int) -> NormalizedBBoxBps:
    """Re-orients a `+90°` or `270°` (`-90°`) span bbox into local upright coordinates (`ARB-S2-03`)."""
    _validate_bbox_non_bool(box, field_name="box")
    deg = _require_strict_int(rotation_deg, field_name="rotation_deg")
    if deg == 0:
        return box
    if deg == 90:
        return box.rotate_quadrant_clockwise(270)
    if deg == 270:
        return box.rotate_quadrant_clockwise(90)
    raise ValueError(f"UNSUPPORTED_ORTHOGONAL_ROTATION_DEG:{deg}")


def inverse_transpose_bbox_to_page_frame(local_box: NormalizedBBoxBps, rotation_deg: int) -> NormalizedBBoxBps:
    """Inverse-projects a local upright table box back into upright page `0..10000` bps (`ARB-S2-03`)."""
    _validate_bbox_non_bool(local_box, field_name="local_box")
    deg = _require_strict_int(rotation_deg, field_name="rotation_deg")
    if deg == 0:
        return local_box
    if deg == 90:
        return local_box.rotate_quadrant_clockwise(90)
    if deg == 270:
        return local_box.rotate_quadrant_clockwise(270)
    raise ValueError(f"UNSUPPORTED_ORTHOGONAL_ROTATION_DEG:{deg}")


@dataclass(frozen=True, slots=True)
class RotatedSpanProjectionInput:
    """Pure integer word/span geometry input (`0` float, `0` bool-as-int, `[-18000, +18000]` cdeg)."""

    span_index: int
    bbox_bps: NormalizedBBoxBps
    angle_cdeg: int

    def __post_init__(self) -> None:
        _require_strict_int(self.span_index, field_name="span_index", min_value=0)
        _validate_bbox_non_bool(self.bbox_bps, field_name="bbox_bps")
        _require_strict_int(
            self.angle_cdeg,
            field_name="angle_cdeg",
            min_value=MIN_ANGLE_CDEG,
            max_value=MAX_ANGLE_CDEG,
        )


@dataclass(frozen=True, slots=True)
class OrthogonalPageProjectionDecision:
    """Deterministic page-level rotation projection result gating figure-callout diversion."""

    is_rotated_table_page: bool
    dominant_rotation_deg: int
    projected_boxes_by_index: tuple[tuple[int, NormalizedBBoxBps], ...]
    divert_vertical_spans_to_figure_callout: bool

    def __post_init__(self) -> None:
        if not isinstance(self.is_rotated_table_page, bool):
            raise ValueError("ORTHOGONAL_PROJECTOR_INVALID_BOOL:is_rotated_table_page")
        if not isinstance(self.divert_vertical_spans_to_figure_callout, bool):
            raise ValueError("ORTHOGONAL_PROJECTOR_INVALID_BOOL:divert_vertical_spans_to_figure_callout")
        deg = _require_strict_int(self.dominant_rotation_deg, field_name="dominant_rotation_deg")
        if deg not in SUPPORTED_ROTATION_DEGREES:
            raise ValueError(f"UNSUPPORTED_ORTHOGONAL_ROTATION_DEG:{deg}")
        if not isinstance(self.projected_boxes_by_index, tuple):
            raise ValueError("ORTHOGONAL_PROJECTOR_INVALID_TUPLE:projected_boxes_by_index")
        for idx, pair in enumerate(self.projected_boxes_by_index):
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_ENTRY:projected_boxes_by_index[{idx}]")
            span_idx, box = pair
            _require_strict_int(span_idx, field_name=f"projected_boxes_by_index[{idx}].span_index", min_value=0)
            _validate_bbox_non_bool(box, field_name=f"projected_boxes_by_index[{idx}].bbox_bps")


def evaluate_orthogonal_page_projection(
    spans: tuple[RotatedSpanProjectionInput, ...],
) -> OrthogonalPageProjectionDecision:
    """Detects +-9000 cdeg rotated table pages in pure integer arithmetic (`SP-10`)."""
    if not isinstance(spans, tuple):
        raise ValueError("ORTHOGONAL_PROJECTOR_INVALID_TUPLE:spans")
    for idx, sp in enumerate(spans):
        if not isinstance(sp, RotatedSpanProjectionInput):
            raise ValueError(f"ORTHOGONAL_PROJECTOR_INVALID_ENTRY:spans[{idx}]")
    total = len(spans)
    if total == 0:
        return OrthogonalPageProjectionDecision(
            is_rotated_table_page=False,
            dominant_rotation_deg=0,
            projected_boxes_by_index=(),
            divert_vertical_spans_to_figure_callout=True,
        )
    count_90 = 0
    count_270 = 0
    for sp in spans:
        rot = classify_orthogonal_rotation_deg(sp.angle_cdeg)
        if rot == 90:
            count_90 += 1
        elif rot == 270:
            count_270 += 1
    dominant_count = max(count_90, count_270)
    is_rotated_table = (
        dominant_count >= ROTATED_TABLE_MIN_SPANS
        and dominant_count * 10_000 >= ROTATED_TABLE_MIN_SHARE_BPS * total
    )
    if not is_rotated_table:
        return OrthogonalPageProjectionDecision(
            is_rotated_table_page=False,
            dominant_rotation_deg=0,
            projected_boxes_by_index=tuple((sp.span_index, sp.bbox_bps) for sp in spans),
            divert_vertical_spans_to_figure_callout=True,
        )
    dom_deg = 90 if count_90 >= count_270 else 270
    projected = tuple(
        (sp.span_index, transpose_bbox_to_local_upright_frame(sp.bbox_bps, dom_deg))
        for sp in spans
    )
    return OrthogonalPageProjectionDecision(
        is_rotated_table_page=True,
        dominant_rotation_deg=dom_deg,
        projected_boxes_by_index=projected,
        divert_vertical_spans_to_figure_callout=False,
    )


def restore_upright_page_bbox(
    local_bbox_bps: NormalizedBBoxBps,
    dominant_rotation_deg: int,
) -> NormalizedBBoxBps:
    """Inverse-projects a locally normalized table box back into upright page `0..10000` bps."""
    _validate_bbox_non_bool(local_bbox_bps, field_name="local_bbox_bps")
    deg = _require_strict_int(dominant_rotation_deg, field_name="dominant_rotation_deg")
    if deg == 0:
        return local_bbox_bps
    return inverse_transpose_bbox_to_page_frame(local_bbox_bps, deg)
