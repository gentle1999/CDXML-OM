"""Lower canvas strokes, oriented frames and attached captions to native objects."""

from __future__ import annotations

from collections.abc import Iterator
from math import isclose, radians, ulp
from typing import cast

from cdxml_om._generated.creation import ArrowValues, GraphicValues
from cdxml_om._generated.enums import GraphicType, LineType
from cdxml_om._generated.models import Arrow, Bond, Fragment, Graphic, Group, Node, Text, TextRun
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.values import RectangleStyle
from cdxml_om.geometry.coordinates import STORED, Axes
from cdxml_om.geometry.coordinates.bindings import (
    ANGLE,
    BOX,
    CENTER,
    HEAD,
    MAJOR,
    MINOR,
    POSITION,
    RUN_SIZE,
    TAIL,
)
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.coordinates.view import Handles, PairOrder
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.operations.pens import PenTarget
from cdxml_om.geometry.page.bounds import drawing_frame
from cdxml_om.geometry.primitives import Vec, preserve_extent, rounded
from cdxml_om.geometry.style import scaled_length

from ..changes import Control
from ..coordinates import Point, Transform, Unit
from ..drawing import Attachment, EquilibriumArrow
from ..pens import LinePattern
from ..shapes import Outline, Rectangle, Shaft, Stroke, StrokeKind
from . import bounds, frames, pens
from .axes import arc_handles, depth
from .context import POINT_DIGITS, Container, Delta, MemberContainer, Projection, points, pt
from .dependencies import AXES, MARKERS, RESOURCES, SELF, Dependencies, Relation, ports
from .equilibrium import CaptionStack, caption_layer, follow_stack, group_layer, recover_equilibrium
from .graph import stage_divider
from .graph.links import scale_bond
from .inputs import CAPTION_METRICS, PEN_DEFAULTS
from .program import Owned, distribute
from .protocol import Motion, Priority, define, derive, initial_fields, on, reads
from .readers.shapes import (
    read_arrow,
    read_divider,
    read_line,
    read_pair,
    read_rectangle,
)
from .roles import Hint, Role
from .text import caption


def _line_width(item: Outline, zoom: float) -> float:
    return scaled_length(Unit.CM.convert(item.pen.width_cm, Unit.PT), zoom)


def _guides(item: Shaft, ctx: Projection) -> ArrowValues:
    guide = item.guide
    if guide is None:
        return ArrowValues()
    pose = item.world

    def xyz(p: Point | None, z: float) -> tuple[float, float, float] | None:
        if p is None:
            return None
        return (*ctx.point(item, pose.apply(p)), pt(z))

    values = ArrowValues(
        center_3d=xyz(guide.center, item.depths.center),
        major_axis_end_3d=xyz(guide.major, item.depths.major),
        minor_axis_end_3d=xyz(guide.minor, item.depths.minor),
    )
    if guide.inactive_head is not None:
        values["head_3d"] = xyz(guide.inactive_head, item.depths.head)
    if guide.inactive_tail is not None:
        values["tail_3d"] = xyz(guide.inactive_tail, item.depths.tail)
    if guide.inactive_sweep is not None:
        values["angular_size"] = -guide.inactive_sweep
    return values


def _arc(a: Point, b: Point, item: Stroke, ctx: Projection) -> ArrowValues:
    row = _guides(item, ctx)
    if not item.sweep:
        return row
    # The native angle has the opposite sign to clockwise canvas angles.
    row["angular_size"] = -item.sweep
    if item.guide is not None:
        return row
    first, second, third = arc_handles(
        Vec(*a), Vec(*b), -item.sweep, radians(ctx.angle(item)), item.depths, item.ellipse
    )
    row["center_3d"] = first
    row["major_axis_end_3d"] = second
    row["minor_axis_end_3d"] = third
    return row


def _bind_shaft(item: Shaft, ctx: Projection, native: Arrow | Graphic) -> None:
    ctx.bind(item, native)
    if item.margins is not None:
        ink = native.geometry.bounds
        if ink is not None:
            native.bounding_box = bounds.expand(drawing_frame(native, STORED, ink), item.margins)


def _authored(value: float, origin: float = 0.0) -> float:
    """Bound conversion noise by both operands of the local offset sum."""
    snapped = points(value)
    return snapped if abs(snapped - value) <= 4 * max(ulp(value), ulp(origin)) else value


def _ends(item: Stroke | EquilibriumArrow, ctx: Projection) -> tuple[Point, Point]:
    start, end = item.ends_cm
    pose = item.world
    direct = isinstance(item, Stroke) and not pose.angle and pose.zoom == 1

    a = ctx.point(item, start, precise=direct)
    b = ctx.point(item, end, precise=direct)
    if direct:
        # The end is a displacement from the tail. Near the opposite axis,
        # cancellation can make its own ulp much smaller than the addition's.
        b = _authored(b[0], a[0]), _authored(b[1], a[1])
        a = _authored(a[0]), _authored(a[1])
    if a == b and start != end:
        # A short but distinct segment can straddle the same output grid point.
        return ctx.point(item, start, precise=True), ctx.point(item, end, precise=True)
    return a, b


def _shaft(item: Stroke, ctx: Projection, delta: Delta) -> ArrowValues | GraphicValues:
    if item.kind is StrokeKind.DIVIDER:
        return GraphicValues()
    a, b = _ends(item, ctx)
    if not item.directed_ends:
        if not delta.initial and not delta.placement:
            return GraphicValues()
        guides = _guides(item, ctx)
        line = GraphicValues(
            head_3d=guides.get("head_3d"),
            tail_3d=guides.get("tail_3d"),
            angular_size=guides.get("angular_size"),
            center_3d=guides.get("center_3d"),
            major_axis_end_3d=guides.get("major_axis_end_3d"),
            minor_axis_end_3d=guides.get("minor_axis_end_3d"),
        )
        line["bounding_box"] = (*b, *a)
        return line
    absolute = delta.initial or delta.placement
    if not absolute and not item.sweep and Control.SWEEP not in delta.change:
        if delta.carried and Control.END in delta.change:
            return ArrowValues(head_3d=(*b, pt(item.depths.head)))
        return ArrowValues()
    result = _arc(a, b, item, ctx)
    if absolute:
        result["tail_3d"] = (*a, pt(item.depths.tail))
    if absolute or Control.END in delta.change:
        result["head_3d"] = (*b, pt(item.depths.head))
    if Control.SWEEP in delta.change:
        if not item.sweep:
            result.update(
                ArrowValues(
                    angular_size=None,
                    center_3d=None,
                    major_axis_end_3d=None,
                    minor_axis_end_3d=None,
                )
            )
    elif not absolute:
        result.pop("angular_size", None)
    return result


def _frame(item: Stroke, ctx: Projection, delta: Delta) -> FollowerTarget | None:
    owner = ctx.native(item, Graphic) if item.kind is StrokeKind.LINE else ctx.native(item, Arrow)
    return bounds.anchored(owner, item.margins)


def _shaft_role(
    item: Stroke | EquilibriumArrow, ctx: Projection, delta: Delta | None = None
) -> None:
    # Headless shafts imported straight can bend and straighten again. A genuine
    # arc has a nonzero bend constraint even when its head was explicitly None.
    if isinstance(item, Stroke):
        if item.kind is not StrokeKind.ARROW:
            return
        ctx.relations.mark(
            ctx.native(item, Arrow),
            Role.FLEXIBLE_SHAFT,
            active=(bool(item.sweep) and item.arrow_style.headless) or item.arrow_style.paired,
        )
    pens.remember_sizing(item, ctx)


def stroke(item: Stroke, ctx: Projection, parent: MemberContainer) -> None:
    if item.kind is StrokeKind.LINE:
        graphic = cast(GraphicValues, initial_fields(item, ctx))
        graphic.update(
            GraphicValues(
                graphic_type=GraphicType.LINE, color=ctx.color(item.color), z=ctx.z(item.layer)
            )
        )
        _bind_shaft(item, ctx, parent.graphics.create(**graphic))
        return
    if isinstance(parent, Fragment):
        raise ValueError("only a line graphic can be created inside a molecular fragment")
    if item.kind is StrokeKind.DIVIDER:
        stage_divider(ctx, parent, item, *_ends(item, ctx))
        return
    row = cast(ArrowValues, initial_fields(item, ctx))
    row.update(ArrowValues(z=ctx.z(item.layer), color=ctx.color(item.color)))
    _bind_shaft(item, ctx, parent.arrows.create(**row))
    _shaft_role(item, ctx)


def _promoted(item: Rectangle) -> bool:
    """A rectangle stored as two corners acquires explicit axes while turned."""
    return bool(item.guide and item.guide.implicit_axes and item.world.angle)


def _corner_pair(item: Rectangle, axes: Axes, box: BoundingBox) -> BoundingBox:
    guide = item.guide
    if guide is None:
        return box
    if guide.margins:
        box = bounds.expand(box, guide.margins)
    return Handles(PairOrder.CORNERS, guide.reverse_x, guide.reverse_y).project(axes, box)


def _oriented_corners(
    item: Rectangle, held: tuple[NativeControl, ...]
) -> tuple[NativeControl, ...]:
    """Recover the corner pair from the retained axes when a draft resize is cancelled."""
    if held[0].slot is BOX:
        return held
    vectors = {
        control.slot: Vec.of(control.value)
        for control in held
        if isinstance(control.value, Point3D)
    }
    center = vectors[CENTER]
    axes = Axes(center, vectors[MAJOR] - center, vectors[MINOR] - center)
    box = _corner_pair(item, axes, axes.perpendicular().box)
    return (NativeControl(held[0].owner, BOX, box), *held)


def _axes(item: Rectangle, ctx: Projection, delta: Delta) -> GraphicValues:
    pose = item.world
    w, h = item.size_cm
    guide = item.guide

    def xy(p: Point) -> Vec:
        return Vec(*ctx.point(item, pose.apply(p)))

    center = xy((w / 2, h / 2))
    major, side = xy((w, h / 2)), xy((w / 2, h))
    # The second handle may independently point across or along the ink.
    dx, dy = guide.minor_direction if guide else (0.0, 1.0)
    minor = side if (dx, dy) == (0, 1) else xy((w / 2 + dx * h / 2, h / 2 + dy * h / 2))

    zoom = ctx.zoom(item)
    rx, ry = pt(w / 2 * zoom, precise=True), pt(h / 2 * zoom, precise=True)
    precise = not (
        isclose((major - center).length, rx)
        and isclose((side - center).length, ry)
        and isclose((minor - center).length, ry)
    )
    if precise:
        # Project short vectors before translating them. Converting absolute
        # endpoints separately from cm to pt can erase even a representable axis.
        orientation = Transform(angle=ctx.angle(item))
        u = Vec(*orientation.apply((rx, 0)))
        v = Vec(*orientation.apply((0, ry)))
        center = Vec(*ctx.point(item, pose.origin, precise=True)) + (u + v)
        major, side = center + u, center + v
        minor = center + Vec(*orientation.apply((dx * ry, dy * ry)))
    axes = Axes(center, major - center, side - center)
    box = axes.box
    if not precise:
        # The reflected corners share the projected axes' point grid.
        box = preserve_extent(box, rounded(box, POINT_DIGITS))
    return GraphicValues(
        bounding_box=_corner_pair(item, axes, box),
        center_3d=depth(center, item.depths.center, precise=precise),
        major_axis_end_3d=depth(major, item.depths.major, precise=precise),
        minor_axis_end_3d=depth(minor, item.depths.minor, precise=precise),
    )


def _corners(item: Rectangle, ctx: Projection, delta: Delta) -> GraphicValues:
    # A pen pattern and a shape decoration are independent dash selectors.
    # Unknown numeric decorations permit pen edits without being replaced.
    opaque = item.guide.unknown_style if item.guide else None
    pattern = item.pen.pattern
    row = pens.pattern(item, ctx, delta) if delta.initial else GraphicValues()
    pen_dash = pattern is LinePattern.DASHED or (
        (item.filled or opaque is not None) and pattern is LinePattern.SOLID
    )
    if pen_dash:
        if item.dashed or pattern is LinePattern.DASHED or Control.DASHED in delta.change:
            row["line_type"] = LineType.DASHED if item.dashed else None
    elif pattern is LinePattern.SOLID and Control.FILLED in delta.change:
        if delta.change.before.get(Control.DASHED, item.dashed):
            row["line_type"] = None
    dashed = item.dashed and not pen_dash
    if opaque is not None:
        if item.radius_cm or item.filled or dashed:
            raise ValueError("cannot replace an unknown numeric rectangle style")
        if delta.initial:
            row["rectangle_type"] = opaque
        return row
    rounded = bool(item.radius_cm)
    if (
        delta.initial
        or Control.DASHED in delta.change
        or Control.FILLED in delta.change
        or bool(delta.change.before.get(Control.RADIUS, rounded)) != rounded
    ):
        row["rectangle_type"] = RectangleStyle.compose(
            rounded=rounded, filled=item.filled, dashed=dashed
        )
    return row


def _radius(item: Rectangle, ctx: Projection, delta: Delta) -> GraphicValues:
    """Only the radius and physical pen dimensions drive this encoding."""
    row = GraphicValues()
    if item.guide and item.guide.unknown_style is not None:
        return row
    if item.radius_cm:
        row["corner_radius"] = pens.corner_code(item)
    elif item.guide and item.guide.inactive_radius is not None:
        row["corner_radius"] = round(item.guide.inactive_radius * 100)
    else:
        row["corner_radius"] = None
    return row


def rectangle(item: Rectangle, ctx: Projection, parent: MemberContainer) -> None:
    row = cast(GraphicValues, initial_fields(item, ctx))
    row.update(
        GraphicValues(
            graphic_type=GraphicType.RECTANGLE, color=ctx.color(item.color), z=ctx.z(item.layer)
        )
    )
    ctx.bind(item, parent.graphics.create(**row))
    pens.remember_corner(item, ctx)


def _pair(item: EquilibriumArrow, ctx: Projection, delta: Delta) -> ArrowValues:
    if not delta.initial and not delta.placement and Control.LENGTH not in delta.change:
        return ArrowValues()
    start, end = _ends(item, ctx)
    row = _guides(item, ctx) if delta.initial or delta.placement else ArrowValues()
    row["tail_3d"] = (*start, pt(item.depths.tail))
    row["head_3d"] = (*end, pt(item.depths.head))
    return row


def _pair_motion(item: EquilibriumArrow, delta: Delta) -> bool:
    if not item.label_count:
        return True
    # A restack supplies automatic baselines and run sizes. A hand-placed
    # label has an independent rotation and continues to need the gesture.
    return (Control.LENGTH in delta.change or bool(delta.angle) or delta.scale != 1) and all(
        label.placement is None for label in item.labels
    )


def equilibrium(item: EquilibriumArrow, ctx: Projection, parent: Container) -> None:
    group = parent.groups.create(z=group_layer(item)) if item.grouped else parent
    style = cast(ArrowValues, initial_fields(item, ctx))
    style.update(ArrowValues(color=ctx.color(item.color), z=ctx.z(item.layer)))
    _bind_shaft(item, ctx, group.arrows.create(**style))
    _shaft_role(item, ctx)
    if group is not parent:
        ctx.alias(item, group)
    ctx.bind_captions(item)
    _arrange(ctx, item)


def equilibrium_parts(item: EquilibriumArrow, ctx: Projection) -> tuple[Arrow | Text, ...]:
    # The same native gesture as a parent group preserves each run's own
    # size, including mixed point sizes and inherited caption defaults.
    return (ctx.native(item, Arrow), *ctx.read_captions(item))


def _arrange(
    ctx: Projection, item: EquilibriumArrow, *, start: int = 0, resize: bool = False
) -> None:
    if not item.label_count:
        return
    ctx.require_inputs(CAPTION_METRICS)
    arrow = ctx.native(item, Arrow)
    group = arrow.parent
    if not isinstance(group, Group) or ctx.logical.get(group) is not item:
        group = ctx.doc.group(arrow)
        ctx.alias(item, group)
    zoom = item.world.zoom
    captions = ctx.read_captions(item)
    # A new run can introduce a font. Resolve resources after all runs exist.
    for label in item.added_labels(len(captions)):
        pose = item.world.compose(label.placement) if label.placement else None
        text = caption(
            ctx,
            group,
            label.lettering,
            ctx.point(item, pose.origin) if pose else None,
            z=caption_layer(item, len(captions), ctx.z(label.layer)),
            zoom=pose.zoom if pose else zoom,
            angle=pose.angle if pose else 0,
        )
        if pose:
            ctx.relations.mark(text, Role.MANUAL_LABEL)
        ctx.append_caption(item, text)
        ctx.relations.remember(text, Hint.SIDE, label.side.value)
        ctx.alias(item, text)
    stack = CaptionStack(arrow, zoom, resize=resize)
    for i, label in enumerate(item.added_labels(start), start):
        text = captions[i]
        if start and (previous := item.previous_label(i)) is not None and previous < start:
            # Appending to a stack needs only its last visible edge.
            edge = captions[previous].geometry.bounds
            if edge is None:
                raise ValueError("an attached caption needs visible text")
            stack.advance(label.side, edge)
        if label.placement is not None:
            # The native gesture moves these captions with their group.
            # Their actual bounds still reserve space for later attachments.
            box = text.geometry.bounds
            if box is None:
                raise ValueError("an attached caption needs visible text")
        else:
            target = stack.target(text, label)
            if target is None:
                raise ValueError("an attached caption needs visible text")
            target.project(text, stack.placements)
            box = target.box
        stack.advance(label.side, box)
    stack.apply(ctx)


def _widths(item: Outline, zoom: float, *, spacing: bool) -> GraphicValues:
    width = _line_width(item, zoom)
    if not item.pen.bold:
        return GraphicValues(line_width=width)
    fields = GraphicValues(bold_width=width)
    if spacing and item.pen.spacing is not None:
        fields["line_width"] = pt(item.pen.spacing.physical(zoom))
    return fields


def _pen(item: Outline, ctx: Projection, delta: Delta) -> GraphicValues:
    if isinstance(item, Stroke) and item.kind is StrokeKind.DIVIDER:
        return GraphicValues()
    changing = Control.PATTERN in delta.change
    row = GraphicValues()
    if delta.scale == 1 or (delta.replaces_motion and delta.scale_source is item):
        row = _widths(item, ctx.zoom(item), spacing=delta.initial or changing or delta.scale != 1)
    # A scaling gesture carries only active widths. Restore a dormant
    # override from the logical pen, never from an intermediate bold preview.
    if not item.pen.bold and (delta.initial or changing):
        source = item.pen.source_bold_cm
        if source is not None or changing:
            row["bold_width"] = pt(source) if source is not None else None
    return row


def _scaled_pens(item: Outline, ctx: Projection) -> Iterator[PenTarget]:
    native = ctx.objects[item]
    if isinstance(native, Fragment):
        assert isinstance(item, Stroke)
        yield scale_bond(native.bonds[0], item.world.zoom, item.divider_pen)
    else:
        assert isinstance(native, (Graphic, Arrow))
        row = _widths(item, ctx.zoom(item), spacing=True)
        yield PenTarget(native, row.get("line_width"), row.get("bold_width"))


def _ink(item: Rectangle | EquilibriumArrow, ctx: Projection, delta: Delta) -> None:
    native = ctx.objects[item]
    assert isinstance(native, (Graphic, Arrow))
    native.color = ctx.project_ink(item, native, item.color)


def _stroke_ink(item: Stroke, ctx: Projection, delta: Delta) -> None:
    """Only a stage divider carries its pen on a child bond."""
    native = ctx.objects[item]
    if isinstance(native, Fragment):
        ctx.require_inputs(_DIVIDER)
        native = native.bonds[0]
    assert isinstance(native, (Graphic, Arrow, Bond))
    native.color = ctx.project_ink(item, native, item.color)


def _planar_divider(item: Stroke) -> bool:
    return item.kind is StrokeKind.DIVIDER and (
        item.divider_spec is None
        or all(vertex.spec.spatial is None for vertex in item.divider_spec.points)
    )


def _vertices(item: Stroke, ctx: Projection, delta: Delta) -> tuple[tuple[Node, Point2D], ...]:
    # A rigid motion alone can snap a short bond's two endpoints onto one
    # grid point. Carry the final logical pair through that same motion.
    if Control.END not in delta.change and (item in ctx.decorated or not _planar_divider(item)):
        return ()
    link = ctx.native(item, Fragment).bonds[0]
    start, end = _ends(item, ctx)
    return (link.begin, Point2D(*start)), (link.end, Point2D(*end))


def _needs_endpoint(item: Stroke, delta: Delta) -> bool:
    if item.kind is StrokeKind.DIVIDER:
        return delta.scale == 1 and Control.STROKE_WIDTH in delta.change
    return (
        not delta.placement
        and not delta.carried
        and Control.END in delta.change
        and not item.sweep
        and Control.SWEEP not in delta.change
    )


def _endpoint(item: Stroke, ctx: Projection, delta: Delta) -> None:
    native = ctx.objects[item]
    if isinstance(native, Fragment):
        ctx.require_inputs(_DIVIDER | PEN_DEFAULTS)
        link = native.bonds[0]
        link.line_width = scale_bond(link, item.world.zoom, item.divider_pen).line_width
    elif HEAD.property_id not in ctx.restored.get(item, ()):
        # The endpoint protocol also accepts the legacy directed rectangle.
        native.geometry.head = _ends(item, ctx)[1]


_RESTACK = (Control.LENGTH, Control.STROKE_WIDTH, Control.PATTERN, Control.HEADS)


def _labels(item: EquilibriumArrow, ctx: Projection, delta: Delta) -> None:
    append = (
        Control.LABELS in delta.change
        and delta.change.before.keys().isdisjoint(_RESTACK)
        and not delta.angle
        and delta.scale == 1
    )
    resize = (
        delta.replaces_motion and delta.displacement is not None and delta.displacement.factor != 1
    )
    _arrange(ctx, item, start=len(ctx.read_captions(item)) if append else 0, resize=resize)


def verify_labels(item: EquilibriumArrow, ctx: Projection, start: int) -> None:
    captions = ctx.read_captions(item)
    if len(captions) != item.label_count or any(
        ctx.logical.get(caption) is not item for caption in captions[start:]
    ):
        raise ValueError("equilibrium captions must belong to their arrow")


_WIDTHS = (Graphic.line_width, Graphic.bold_width)
_AXES = (CENTER, MAJOR, MINOR)
_PATTERN = (Graphic.line_type, Graphic.hash_spacing, Graphic.alpha)
_ARROW_PAINT = (Arrow.fill_type, Arrow.no_go, Arrow.dipole)
_SHAFT_PAINT = Dependencies(SELF, ports(*_ARROW_PAINT), Effect.PAINT)
_DECORATIONS = (
    Arrow.head_size,
    Arrow.arrowhead_width,
    Arrow.arrowhead_center_size,
    Arrow.arrowhead_head,
    Arrow.arrowhead_tail,
    Arrow.arrowhead_type,
    Arrow.arrow_shaft_spacing,
    Arrow.arrow_equilibrium_ratio,
    *_ARROW_PAINT,
)

_COLOR = Dependencies(
    SELF | ports(Graphic.color, Relation.RESOURCES),
    ports(Graphic.color, Relation.RESOURCES),
    Effect.PAINT,
    prior=ports(Graphic.color, Relation.RESOURCES),
)
_DIVIDER = ports(Relation.MEMBERS, members=(Bond,))
_STROKE_COLOR = Dependencies(_COLOR.reads | _DIVIDER, _COLOR.writes, _COLOR.effects, _COLOR.prior)
_END = Dependencies(
    SELF | _DIVIDER | PEN_DEFAULTS | ports(Relation.PEN, BOX, HEAD, TAIL),
    ports(Bond.line_width, BOX, HEAD),
    Effect.FRAME | Effect.DRAWING,
)
_CAPTIONS = Dependencies(
    CAPTION_METRICS
    | MARKERS
    | ports(
        Relation.LABELS,
        Relation.ATTACHMENT,
        Relation.GEOMETRY,
        Relation.PEN,
        POSITION,
        BOX,
        ANGLE,
        RUN_SIZE,
        Text.caption_line_height,
        Text.color,
        TextRun.content,
        members=(Text,),
    ),
    MARKERS
    | ports(
        Relation.LABELS,
        Relation.RESOURCES,
        POSITION,
        BOX,
        ANGLE,
        RUN_SIZE,
        members=(Group, Text, TextRun),
    ),
    Effect.FRAME | Effect.METRICS | Effect.CAPTIONS,
    prior=MARKERS,
)

define(
    Stroke,
    derive(
        _pen,
        Control.STROKE_WIDTH,
        Control.PATTERN,
        writes=_WIDTHS,
        assignment=True,
        motion=Motion.SCALE,
    ),
    derive(pens.pattern, Control.PATTERN, writes=_PATTERN),
    derive(
        pens.decorations, Control.HEADS, Control.SWEEP, writes=(*_DECORATIONS, Graphic.arrow_type)
    ),
    derive(
        _shaft,
        Control.END,
        Control.SWEEP,
        writes=(BOX, HEAD, TAIL, *_AXES, Arrow.angular_size),
        turn_frame=frames.TurnFrame(
            (TAIL, HEAD, *_AXES),
            ports(Graphic.graphic_type),
            _frame,
            paired_box=lambda item: item.kind is StrokeKind.LINE and not item.directed_ends,
        ),
        assignment=True,
        placement=lambda item: item.kind is not StrokeKind.DIVIDER,
        placement_motion=True,
    ),
    on(_stroke_ink, Control.COLOR, depends=_STROKE_COLOR),
    distribute(
        _vertices,
        Control.END,
        Control.POSE,
        writes=POSITION,
        reads=SELF | _DIVIDER | ports(Bond.begin, Bond.end),
        effects=Effect.FRAME | Effect.ENDPOINTS,
        assignment=True,
        in_motion=lambda item, delta: _planar_divider(item),
        when=lambda item, delta: item.kind is StrokeKind.DIVIDER,
    ),
    on(
        _endpoint,
        Control.END,
        Control.STROKE_WIDTH,
        depends=_END,
        assignment=True,
        when=_needs_endpoint,
    ),
    on(_shaft_role, Control.HEADS, Control.SWEEP, depends=AXES),
    on(pens.update_paint, Control.ARROW_PAINT, depends=_SHAFT_PAINT),
    frame=frames.pose,
    create=stroke,
    create_reads=PEN_DEFAULTS | RESOURCES | ports(Relation.MEMBERS, Relation.GEOMETRY),
    pens=_scaled_pens,
    pen_reads=PEN_DEFAULTS | ports(Relation.MEMBERS, members=(Bond,)),
    sources=(
        reads(Fragment, read_divider, priority=Priority.ROLE),
        reads(Graphic, read_line, priority=Priority.ROLE),
        reads(Arrow, read_arrow),
    ),
)
define(
    Rectangle,
    derive(_pen, Control.STROKE_WIDTH, writes=_WIDTHS, motion=Motion.SCALE),
    derive(
        _corners,
        Control.RADIUS,
        Control.DASHED,
        Control.FILLED,
        writes=(*_PATTERN, Graphic.rectangle_type),
    ),
    derive(_radius, Control.RADIUS, Control.STROKE_WIDTH, writes=(Graphic.corner_radius,)),
    derive(
        _axes,
        Control.SIZE,
        writes=(BOX, *_AXES),
        assignment=True,
        placement=lambda item: item.guide is None or item.guide.complete_frame or _promoted(item),
        placement_motion=lambda item, delta: not _promoted(item),
        turn_frame=frames.TurnFrame(
            (BOX, *_AXES), ports(Graphic.graphic_type), promoted=_promoted, orient=_oriented_corners
        ),
    ),
    on(pens.remember_corner, Control.RADIUS, Control.STROKE_WIDTH, depends=AXES),
    on(_ink, Control.COLOR, depends=_COLOR),
    frame=frames.scale,
    create=rectangle,
    create_reads=RESOURCES,
    pens=_scaled_pens,
    sources=(reads(Graphic, read_rectangle),),
)
define(
    EquilibriumArrow,
    derive(_pen, Control.STROKE_WIDTH, Control.PATTERN, writes=_WIDTHS, motion=Motion.SCALE),
    derive(pens.pattern, Control.PATTERN, writes=_PATTERN),
    derive(pens.decorations, Control.HEADS, writes=_DECORATIONS),
    derive(
        _pair,
        Control.LENGTH,
        Control.POSE,
        writes=(TAIL, HEAD, *_AXES, Arrow.angular_size),
        placement=lambda item: True,
        placement_motion=_pair_motion,
    ),
    on(_shaft_role, Control.HEADS, depends=AXES),
    on(pens.update_paint, Control.ARROW_PAINT, depends=_SHAFT_PAINT),
    on(_ink, Control.COLOR, depends=_COLOR),
    on(
        _labels,
        Control.LABELS,
        *_RESTACK,
        motion=Motion.BOTH,
        depends=_CAPTIONS,
        follow=follow_stack,
        when=lambda item, delta: bool(item.label_count),
    ),
    primary=(Arrow,),
    frame=frames.scale,
    create=equilibrium,
    create_reads=_CAPTIONS.reads,
    pens=_scaled_pens,
    sources=(
        reads(Arrow, read_pair, priority=Priority.COMPOSITE),
        reads(Group, recover_equilibrium, priority=Priority.COMPOSITE),
    ),
    moves=equilibrium_parts,
    driver_reads=ports(Relation.LABELS),
    values=(Owned(Attachment, Control.LABELS, verify_labels, ports(Relation.LABELS)),),
)
