"""Two-way conversion of logical shape pens, decorations and inactive depths."""

from __future__ import annotations

from math import ceil, isclose, isfinite

from cdxml_om._generated.creation import ArrowValues, GraphicValues
from cdxml_om._generated.enums import (
    ArrowheadSide,
    ArrowheadType,
    ArrowType,
    FillType,
    LineType,
    NoGo,
)
from cdxml_om._generated.models import Arrow, Graphic
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import Point3D
from cdxml_om.geometry.style import ShapePen, opacity

from ..changes import Control
from ..coordinates import Space, Unit
from ..pens import (
    NO_HEADS,
    ArrowPaint,
    ArrowStyle,
    Depths,
    FillStyle,
    HeadShape,
    HeadSide,
    LinePattern,
    ShaftMark,
)
from ..shapes import Bend, Outline, Rectangle, Shaft, SpacingPen, Stroke, StrokeKind, StrokePen
from .context import Delta, Projection, points, pt
from .readers import optional
from .roles import Hint, has_hint, hint, magnification

_SIDES = {
    HeadSide.NONE: None,
    HeadSide.FULL: ArrowheadSide.FULL,
    HeadSide.HALF_LEFT: ArrowheadSide.HALF_LEFT,
    HeadSide.HALF_RIGHT: ArrowheadSide.HALF_RIGHT,
}
_SHAPES = {
    HeadShape.STRAIGHT: None,
    HeadShape.SOLID: ArrowheadType.SOLID,
    HeadShape.HOLLOW: ArrowheadType.HOLLOW,
    HeadShape.ANGLE: ArrowheadType.ANGLE,
}
_LINES = {
    LinePattern.SOLID: None,
    LinePattern.DASHED: LineType.DASHED,
    LinePattern.WAVY: LineType.WAVY,
    LinePattern.BOLD: LineType.BOLD,
    LinePattern.DASHED_BOLD: LineType.DASHED_BOLD,
}
_FILLS = {
    FillStyle.AUTO: FillType.UNSPECIFIED,
    FillStyle.CLEAR: FillType.VALUE_NONE,
    FillStyle.SOLID: FillType.SOLID,
    FillStyle.SHADED: FillType.SHADED,
}
_MARKS = {
    ShaftMark.AUTO: NoGo.UNSPECIFIED,
    ShaftMark.NONE: NoGo.VALUE_NONE,
    ShaftMark.CROSS: NoGo.CROSS,
    ShaftMark.HASH: NoGo.HASH,
}
_FILL = {native: fill for fill, native in _FILLS.items()}
_MARK = {native: mark for mark, native in _MARKS.items()}
_SIDE = {native: side for side, native in _SIDES.items()}
_SHAPE = {native: shape for shape, native in _SHAPES.items()}
_LINE = {native: line for line, native in _LINES.items()}


def read_depths(native: Graphic | Arrow) -> Depths:
    def depth(point: Point3D | None) -> float:
        return Unit.PT.convert(point.z, Unit.CM) if point else 0

    return Depths(
        depth(native.head_3d),
        depth(native.tail_3d),
        depth(native.center_3d),
        depth(native.major_axis_end_3d),
        depth(native.minor_axis_end_3d),
    )


def read_pen(
    native: Graphic | Arrow, ctx: Projection, parent: Space, style: ArrowStyle = NO_HEADS
) -> StrokePen:
    """Widths are local. Fixed dash and wave pitch use the page's physical scale."""
    equilibrium = style.equilibrium and not native.angular_size
    # A legacy graphic with heads still needs its ordinary pen for their
    # dimensions. Modern arrows may acquire heads after import as well.
    widths = ShapePen.scaled(
        ctx.doc.root, 1, native, equilibrium=not style.headless or isinstance(native, Arrow)
    )
    zoom = ctx.zoom(parent) * magnification(native)
    width = Unit.PT.convert(widths.width, Unit.CM) / zoom
    spacing = None
    if widths.bold is not None and widths.line is not None:
        line = Unit.PT.convert(widths.line, Unit.CM)
        spacing = SpacingPen(line / zoom if equilibrium else line, equilibrium)
    pitch = native.hash_spacing
    bold = optional(lambda: native.bold_width)
    return StrokePen(
        width,
        _LINE.get(native.line_type, LinePattern.SOLID),
        spacing,
        Unit.PT.convert(pitch, Unit.CM) if pitch else None,
        opacity(native.alpha),
        native.line_type is LineType.SOLID,
        Unit.PT.convert(bold, Unit.CM) if bold is not None else None,
    )


def pattern(item: Outline, ctx: Projection, delta: Delta) -> GraphicValues:
    if isinstance(item, Stroke) and item.kind is StrokeKind.DIVIDER:
        return GraphicValues()
    pen = item.pen
    row = GraphicValues()
    if pen.pattern is LinePattern.SOLID and pen.explicit_solid:
        row["line_type"] = LineType.SOLID
    elif pen.pattern is not LinePattern.SOLID or not delta.initial:
        row["line_type"] = _LINES[pen.pattern]
    if delta.initial and pen.pitch_cm is not None:
        row["hash_spacing"] = pt(pen.pitch_cm)
    if delta.initial and pen.opacity != 1:
        row["alpha"] = pen.opacity
    return row


def _corner_code(percent: float) -> int:
    # The native percentage is integral. A half step rounds inward so the
    # preferred radius can still fit along an exactly matched edge.
    return max(1, ceil(round(percent, 10) - 0.5))


def corner_code(item: Rectangle) -> int:
    return _corner_code(100 * item.preferred_radius_cm / item.pen.width_cm)


def remember_corner(item: Rectangle, ctx: Projection, delta: Delta | None = None) -> None:
    """Keep only sub-percent precision that the integer corner field cannot encode."""
    native = ctx.native(item, Graphic)
    if Graphic.corner_radius.property_id in ctx.restored.get(item, ()):
        ctx.relations.restore_value(native, Hint.CORNER_ROUNDING)
        return
    width = item.pen.width_cm
    code = corner_code(item)
    remainder = 100 * item.preferred_radius_cm / width - code
    if item.radius_cm and abs(remainder) > 1e-10:
        # The original code and local pen width identify the rounding operation.
        # A later edit to either input supersedes this remainder.
        ctx.relations.set_value(native, Hint.CORNER_ROUNDING, f"{code} {width} {remainder}")
    elif has_hint(native, Hint.CORNER_ROUNDING):
        ctx.relations.set_value(native, Hint.CORNER_ROUNDING, "0", optional=True)


def read_corner(native: Graphic, width_cm: float) -> float:
    code = native.corner_radius or 500
    if value := hint(native, Hint.CORNER_ROUNDING):
        try:
            expected, width, remainder = map(float, value.split())
            percent = code + remainder
            if (
                expected == native.corner_radius
                and isclose(width_cm, width, rel_tol=1e-11, abs_tol=1e-13)
                and isfinite(percent)
                and percent > 0
                and _corner_code(percent) == code
            ):
                return width_cm * percent / 100
        except ValueError:
            pass
    return width_cm * code / 100


def _ratio(value: float | None) -> float | None:
    return value / 100 if value else None


def read_heads(native: Arrow | Graphic) -> ArrowStyle:
    """Recover shape, orientation and independent dimensions in pen widths."""
    raw = native.head_size
    length = raw / 100 if raw is not None else 10.0
    try:
        if isinstance(native, Graphic):
            return _legacy(native.arrow_type, length)
        center = _ratio(native.arrowhead_center_size)
        width = _ratio(native.arrowhead_width)
        # Only the complete conventional triple follows changes in curvature.
        # Omitted dimensions are native defaults, including on curved shafts.
        default = NO_HEADS.dimensions(bool(native.angular_size))
        policy = hint(native, Hint.HEAD_SIZING)
        custom = policy == "automatic" and length == default[0]
        adaptive = policy != "fixed" and not custom and (length, center, width) == default
        return ArrowStyle(
            head=_SIDE.get(native.arrowhead_head, HeadSide.NONE),
            tail=_SIDE.get(native.arrowhead_tail, HeadSide.NONE),
            shape=_SHAPE[native.arrowhead_type],
            length=None if adaptive or custom else length,
            center=None if adaptive else center,
            half_width=None if adaptive else width,
            gap=_ratio(native.arrow_shaft_spacing) or 0,
            ratio=_ratio(native.arrow_equilibrium_ratio) or 1,
            fill=_FILL[native.fill_type] if native.fill_type else None,
            mark=_MARK[native.no_go] if native.no_go else None,
            dipole=native.dipole if native.is_explicit(Arrow.dipole) else None,
        )
    except ValueError as exc:
        raise CodecError("invalid arrow dimensions") from exc


def _legacy(kind: ArrowType | None, length: float) -> ArrowStyle:
    if kind in (None, ArrowType.NO_HEAD):
        return NO_HEADS
    head = HeadSide.FULL
    tail = HeadSide.NONE
    if kind in (ArrowType.EQUILIBRIUM, ArrowType.HALF_HEAD):
        head = HeadSide.HALF_LEFT
    if kind in (ArrowType.EQUILIBRIUM, ArrowType.RESONANCE):
        tail = head
    shape = HeadShape.HOLLOW if kind is ArrowType.HOLLOW else HeadShape.SOLID
    return ArrowStyle(head, tail, shape, length, gap=3 if kind is ArrowType.EQUILIBRIUM else 0)


def _graphic(style: ArrowStyle) -> GraphicValues:
    if style.headless:
        return GraphicValues()
    if style.paired:
        kind = ArrowType.EQUILIBRIUM
    elif style.head.half:
        kind = ArrowType.HALF_HEAD
    elif style.tail is HeadSide.FULL:
        kind = ArrowType.RESONANCE
    elif style.shape is HeadShape.HOLLOW:
        kind = ArrowType.HOLLOW
    else:
        kind = ArrowType.FULL_HEAD
    return GraphicValues(arrow_type=kind, head_size=points(style.dimensions(False)[0] * 100))


def _dimensions(style: ArrowStyle, curved: bool) -> ArrowValues:
    length, center, half_width = style.dimensions(curved)
    adaptive = style.length is style.center is style.half_width is None
    return ArrowValues(
        head_size=points(length * 100),
        arrowhead_center_size=points(center * 100) if adaptive or style.center else None,
        arrowhead_width=points(half_width * 100) if adaptive or style.half_width else None,
    )


def remember_sizing(item: Shaft, ctx: Projection) -> None:
    """Disambiguate automatic and fixed shapes with equal native dimensions."""
    native = ctx.native(item, Arrow)
    style = item.arrow_style
    policy = "default"
    if style.length is None and (style.center or style.half_width):
        policy = "automatic"
    elif (style.length, style.center, style.half_width) == NO_HEADS.dimensions(
        isinstance(item, Stroke) and bool(item.sweep)
    ):
        policy = "fixed"
    if policy != "default" or has_hint(native, Hint.HEAD_SIZING):
        ctx.relations.set_value(native, Hint.HEAD_SIZING, policy, optional=policy == "default")


def _paint(style: ArrowPaint) -> ArrowValues:
    return ArrowValues(
        fill_type=_FILLS[style.fill] if style.fill else None,
        no_go=_MARKS[style.mark] if style.mark else None,
        dipole=style.dipole,
    )


def update_paint(item: Shaft, ctx: Projection, delta: Delta) -> None:
    """These selectors do not invalidate the position of the shaft or its axes."""
    previous = delta.change.before[Control.ARROW_PAINT]
    assert isinstance(previous, ArrowPaint)
    after = _paint(item.arrow_style.paint)
    native = ctx.native(item, Arrow)
    if previous.fill is not item.arrow_style.fill:
        native.fill_type = after.get("fill_type")
    if previous.mark is not item.arrow_style.mark:
        native.no_go = after.get("no_go")
    if previous.dipole is not item.arrow_style.dipole:
        native.dipole = after.get("dipole")


def decorations(item: Shaft, ctx: Projection, delta: Delta) -> ArrowValues | GraphicValues:
    style = item.arrow_style
    curved = False
    if isinstance(item, Stroke):
        if item.kind is StrokeKind.DIVIDER:
            return GraphicValues()
        if item.kind is StrokeKind.LINE:
            return _graphic(style)
        curved = bool(item.sweep)
    if delta.initial or Control.HEADS in delta.change:
        fields = _dimensions(style, curved)
        fields.update(
            ArrowValues(
                arrowhead_head=_SIDES[style.head],
                arrowhead_tail=_SIDES[style.tail],
                arrowhead_type=_SHAPES[style.shape],
                arrow_shaft_spacing=points(style.gap * 100) if style.gap else None,
                arrow_equilibrium_ratio=points(style.ratio * 100) if style.ratio != 1 else None,
            )
        )
        if delta.initial:
            fields.update(_paint(style.paint))
        return fields
    before = delta.change.before[Control.SWEEP]
    assert isinstance(before, Bend)
    if style.length is None and bool(before.sweep) != curved:
        return _dimensions(style, curved)
    return ArrowValues()
