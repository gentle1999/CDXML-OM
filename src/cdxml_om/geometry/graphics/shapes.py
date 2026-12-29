"""Directed bracket handles, legacy symbol marks and principal axes of shapes."""

from __future__ import annotations

import math
from dataclasses import dataclass

from cdxml_om._generated.enums import BracketType, FillType, GraphicType, LineType, OrbitalType
from cdxml_om._generated.models import Graphic
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.values import OvalStyle, RectangleStyle

from ..coordinates import Axes
from ..paths import Cubic, Path, Quadratic
from ..primitives import Vec, bounds, corners, expand, rounded
from ..style import DrawingStyle
from .strokes import Drawing, Stroke
from .symbols import Symbol, symbol_geometry


@dataclass(frozen=True, slots=True)
class Bracket:
    paths: tuple[Path, ...]
    width: float
    frame: BoundingBox


@dataclass(frozen=True, slots=True)
class Shape:
    center: Vec
    rx: float
    ry: float
    angle: float
    aligned: bool
    dashed: bool
    corner: float | None
    width: float
    box: BoundingBox
    frame: BoundingBox
    shadow: Vec | None = None
    fill: FillType | None = None
    hairline: bool = False


def _shape_fill(graphic: Graphic) -> FillType | None:
    if graphic.graphic_type == GraphicType.RECTANGLE:
        style = graphic.rectangle_type
        if isinstance(style, RectangleStyle) and style.filled:
            return FillType.SOLID
        if style in (
            RectangleStyle.SHADED,
            RectangleStyle.ROUND_EDGE_SHADED,
            RectangleStyle.SHADOW_SHADED,
        ):
            return FillType.SHADED
    else:
        oval = graphic.oval_type
        orbital = graphic.orbital_type if graphic.graphic_type == GraphicType.ORBITAL else None
        if oval in (OvalStyle.SHADED, OvalStyle.CIRCLE_SHADED) or orbital in (
            OrbitalType.S_SHADED,
            OrbitalType.OVAL_SHADED,
        ):
            return FillType.SHADED
        if oval in (OvalStyle.FILLED, OvalStyle.CIRCLE_FILLED) or orbital in (
            OrbitalType.S_FILLED,
            OrbitalType.OVAL_FILLED,
        ):
            return FillType.SOLID
    return None


def _bracket(graphic: Graphic, a: Vec, b: Vec, width: float) -> Bracket:
    # Endpoint order carries the handedness of an individual bracket.
    axis = b - a
    if graphic.bracket_type == BracketType.SQUARE:
        # ChemDraw 25.5 normalizes LipSize to 60 on import. Its square arms
        # scale with shaft length (10 pt → 0.75 pt, 50 pt → 3.635 pt).
        lip = axis.unit().right() * ((axis.length + 0.4) * 0.75 / 10.4)
        # Independent butt caps leave the outer corner squares unpainted.

        paths = (Path(a + lip, (a,)), Path(a, (b,)), Path(b, (b + lip,)))
        return Bracket(paths, width, expand(bounds((a, b, a + lip, b + lip)), width / 2))
    lip = axis.unit().right() * ((graphic.lip_size or 60) / 10)
    mid = (a + b) * 0.5
    if graphic.bracket_type is BracketType.ROUND:
        path = Path(a + lip, (Quadratic(mid - lip, b + lip),))
    elif graphic.bracket_type is BracketType.CURLY:
        # Four quarter circles with straight runs between them. The
        # standard 60-unit lip spans 0.75 pt per 10.4 pt of shaft.
        arm = axis * min(0.25, (graphic.lip_size or 60) / 832)
        lip = arm.right()
        dx, dy = arm * (1 - 0.552), lip * (1 - 0.552)
        path = Path(
            a + lip,
            (
                Cubic(a + dy, a + dx, a + arm),
                mid - arm,
                Cubic(mid - dx, mid - dy, mid - lip),
                Cubic(mid - dy, mid + dx, mid + arm),
                b - arm,
                Cubic(b - dx, b + dy, b + lip),
            ),
        )
    else:
        path = Path(a + lip, (a, b, b + lip))
    return Bracket((path,), width, expand(bounds((a, b, a + lip, b + lip, mid - lip)), width / 2))


def _rounded_corners(shift: Vec, drx: float, dry: float) -> bool:
    return shift.length < 0.008 and abs(drx) < 0.006 and abs(dry) < 0.006


def rectangle_residual(axes: Axes, box: BoundingBox) -> tuple[BoundingBox, BoundingBox] | None:
    """Recover independent corner rounding in page units, even after a turn."""
    saved = bounds(corners(box))
    if saved.left == saved.right or saved.top == saved.bottom:
        return None
    measured = axes.perpendicular().box
    if rounded(saved, 10) == rounded(measured, 10):
        return None
    a, b = corners(saved)
    u, v = corners(measured)
    shift = (a + b - u - v) * 0.5
    radius = (b - a - v + u) * 0.5
    if _rounded_corners(shift, radius.x, radius.y):
        return saved, measured
    return None


def _shadow_offset(size: float, box: BoundingBox, axes: Axes | None) -> Vec:
    """Express a directed shadow in the same local frame as the front face."""
    if axes is None:
        # For old rectangles the first corner points towards the shadow.
        u, v = corners(box)
        return Vec(size if u.x >= v.x else -size, size if u.y >= v.y else -size)
    x, y = axes.major, axes.minor
    if not x.y:
        return Vec(size if x.x >= 0 else -size, size if y.y >= 0 else -size)
    # Major-axis rotation is applied later. The sign of the minor handle
    # distinguishes two mirrored shapes with the same angle and bounds.
    return Vec(size, size if x.cross(y) >= 0 else -size)


def _shape(
    graphic: Graphic, box: BoundingBox, width: float, axes: Axes | None, *, pen: float | None = None
) -> Shape:
    deg = 0.0
    directed = box
    box = bounds(corners(box))
    p, q = corners(box)
    mid = (p + q) * 0.5
    rx, ry = (q.x - p.x) / 2, (q.y - p.y) / 2
    aligned = True
    if axes:
        origin, x, y = axes.origin, axes.major, axes.minor
        aligned = x.y == y.x == 0
        # For an axis-aligned box the corners are saved directly. Recovering
        # them by reflecting a rounded center can shift an edge by 0.01 pt.
        # A small but nonzero axis can fit entirely inside the corner grid.
        if not (
            aligned
            and rx > 0
            and ry > 0
            and _rounded_corners(origin - mid, rx - x.length, ry - y.length)
        ):
            mid = origin
            rx, ry = x.length, y.length
            oriented = axes.perpendicular()
            box = (
                oriented.ellipse_box
                if graphic.graphic_type in (GraphicType.OVAL, GraphicType.ORBITAL)
                else oriented.box
            )
        if x.y:
            deg = math.degrees(math.atan2(x.y, x.x))
    style = graphic.rectangle_type
    dashed = graphic.line_type in (LineType.DASHED, LineType.DASHED_BOLD) or (
        isinstance(style, RectangleStyle) and style.dashed
    )

    corner = None
    if (
        graphic.graphic_type is GraphicType.RECTANGLE
        and isinstance(style, RectangleStyle)
        and style.rounded
    ):
        # CornerRadius is in hundredths of LineWidth even on a bold frame.
        corner = min((graphic.corner_radius or 500) * (pen or width) / 100, rx, ry)
    fill = _shape_fill(graphic)
    circle = graphic.oval_type in (
        OvalStyle.CIRCLE,
        OvalStyle.CIRCLE_FILLED,
        OvalStyle.CIRCLE_SHADED,
    ) or (
        graphic.graphic_type == GraphicType.ORBITAL
        and graphic.orbital_type in (OrbitalType.S, OrbitalType.S_FILLED, OrbitalType.S_SHADED)
    )
    # Native axis-aligned ellipses retain their pen even when solid. Solid
    # rectangles, circles and general affine ellipses paint just the interior.
    # A second CDXML graphic may independently outline the same boundary.
    oblique = not aligned and axes is not None and not (axes.major.x == axes.minor.y == 0)
    rectangle = graphic.graphic_type == GraphicType.RECTANGLE
    hairline = oblique and not (rectangle or circle) and fill == FillType.SHADED
    if fill == FillType.SOLID and not dashed and (rectangle or circle or oblique):
        width = 0.0
    elif hairline:
        width = min(width, 0.24)
    shadow = None
    frame = expand(box, width / 2)
    if graphic.graphic_type == GraphicType.RECTANGLE and style in (
        RectangleStyle.SHADOW,
        RectangleStyle.SHADOW_BOLD,
        RectangleStyle.ROUND_EDGE_SHADOW,
        RectangleStyle.SHADOW_SHADED,
    ):
        try:
            size = float(graphic.shadow_size or "400") * (pen or width) / 100
        except ValueError as exc:
            raise CodecError("invalid rectangle shadow size") from exc
        if not math.isfinite(size):
            raise CodecError("invalid rectangle shadow size")
        if size:
            shadow = _shadow_offset(size, directed, axes)
            delta = shadow.rotate(math.radians(deg))
            frame = bounds((*corners(frame), *(v + delta for v in corners(box))))
    return Shape(
        mid, rx, ry, deg, aligned, dashed, corner, width, box, frame, shadow, fill, hairline
    )


def raster_rectangle(graphic: Graphic, shape: Shape, style: DrawingStyle) -> Shape:
    """Project the native export's rectangle from its handles, including the shadow."""
    if not shape.aligned or graphic.graphic_type != GraphicType.RECTANGLE:
        return shape
    axes = style.coords.axes(graphic)
    if not axes or not axes.major.x or not axes.minor.y:
        return shape
    # On a bitmap export the reflected corner follows the centre and axes.
    # Keep the independently rounded BoundingBox for editing and vector output.
    residual = rectangle_residual(axes, shape.box)
    if not residual:
        return shape
    return _shape(
        graphic, residual[1], shape.width, axes, pen=graphic.line_width or style.line_width
    )


def oval_axes(axes: Axes) -> Axes:
    """Resolve a pair of sheared ellipse handles to principal axes."""
    u, v = axes.major, axes.minor
    # Near-orthogonal handles can reflect ordinary CDXML coordinate rounding.
    if abs(u.dot(v)) <= 0.02 * (u.length + v.length):
        return axes
    xx = u.x * u.x + v.x * v.x
    xy = u.x * u.y + v.x * v.y
    yy = u.y * u.y + v.y * v.y
    theta = math.atan2(2 * xy, xx - yy) / 2
    first, second = u.rotate(-theta), v.rotate(-theta)
    major = math.hypot(first.x, second.x)
    minor = math.hypot(first.y, second.y)
    if minor <= 1e-7:
        return axes
    return Axes(axes.origin, Vec(major, 0).rotate(theta), Vec(0, minor).rotate(theta))


def _orbital(
    obj: Graphic, a: Vec, b: Vec, width: float, axes: Axes | None
) -> Drawing | Shape | None:
    """The first handle is the far end, the second is the centre or lobe root."""
    kind = obj.orbital_type
    axis = a - b
    if kind in (OrbitalType.LOBE, OrbitalType.LOBE_FILLED, OrbitalType.LOBE_SHADED):
        if not axis.length:
            return None
        normal = axis.right()
        # Both ends are rounded. The broad shoulder is two thirds of the
        # way along the handle, with a horizontal tangent at each extremum.
        height = normal * 0.29124
        shoulder = b + axis * 0.6675
        outer, inner = b + axis * 0.86, b + axis * 0.51
        shape = Path(
            b,
            (
                Cubic(b - normal * 0.15625, inner - height, shoulder - height),
                Cubic(outer - height, a - normal * 0.25, a),
                Cubic(a + normal * 0.25, outer + height, shoulder + height),
                Cubic(inner + height, b + normal * 0.15625, b),
            ),
            closed=True,
        )
        if kind == OrbitalType.LOBE_FILLED:
            width = 0.0
        elif kind == OrbitalType.LOBE_SHADED:
            width = min(width, 0.24)
        return Drawing(
            (Stroke(shape),),
            width,
            expand(bounds(shape.vertices()), width / 2),
            filled=kind == OrbitalType.LOBE_FILLED,
        )
    if kind in (
        OrbitalType.S,
        OrbitalType.S_FILLED,
        OrbitalType.S_SHADED,
        OrbitalType.OVAL,
        OrbitalType.OVAL_FILLED,
        OrbitalType.OVAL_SHADED,
    ):
        axes = axes or Axes(b, axis, axis.right())
        if min(axes.major.length, axes.minor.length) > 0:
            if kind in (OrbitalType.OVAL, OrbitalType.OVAL_FILLED, OrbitalType.OVAL_SHADED):
                axes = oval_axes(axes)
            return _shape(obj, axes.perpendicular().ellipse_box, width, axes)
    return None


def shape_geometry(obj: Graphic, style: DrawingStyle) -> Shape | Bracket | Symbol | Drawing | None:
    box = style.coords.box(obj)
    axes = (
        style.coords.axes(obj)
        if obj.graphic_type in (GraphicType.OVAL, GraphicType.RECTANGLE, GraphicType.ORBITAL)
        else None
    )
    if box is None and axes is not None:
        box = axes.perpendicular().box
    if not box:
        return None
    a, b = corners(box)
    width = obj.line_width or style.line_width
    if obj.line_type in (LineType.BOLD, LineType.DASHED_BOLD) or (
        obj.graphic_type == GraphicType.RECTANGLE
        and obj.rectangle_type
        in (RectangleStyle.SHADOW_BOLD, RectangleStyle.ROUND_EDGE_DASHED_BOLD)
    ):
        width = obj.bold_width or style.bold_width
    if obj.graphic_type is GraphicType.ORBITAL:
        return _orbital(obj, a, b, width, axes)
    if obj.graphic_type is GraphicType.BRACKET:
        return _bracket(obj, a, b, width)
    if obj.graphic_type is GraphicType.SYMBOL:
        return symbol_geometry(obj.symbol_type, a, b, width)
    if obj.graphic_type in (GraphicType.OVAL, GraphicType.RECTANGLE):
        if obj.graphic_type == GraphicType.OVAL and axes:
            axes = oval_axes(axes)
        return _shape(obj, box, width, axes, pen=obj.line_width or style.line_width)
    return None
