"""Recover handle conventions through the same native geometry used for editing."""

from __future__ import annotations

from math import atan2, degrees, hypot, radians

from cdxml_om._generated.enums import BondDisplay, BondOrder, GraphicType
from cdxml_om._generated.models import Arrow, Fragment, Graphic, Node
from cdxml_om.core.geometry import Point3D
from cdxml_om.core.values import RectangleStyle
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.graphics.arcs import Arc
from cdxml_om.geometry.graphics.arrows import Shaft
from cdxml_om.geometry.graphics.shapes import Shape, rectangle_residual
from cdxml_om.geometry.page.bounds import drawing_frame

from ...bounds import EdgeMargins
from ...chemistry import DividerSpec, ProfileStroke, RailPoint
from ...coordinates import Point, Space, Transform, Unit
from ...drawing import EquilibriumArrow, Surface
from ...parts import Member
from ...shapes import AxisGuide, Ellipse, Rectangle, RectangleGuide, Stroke, StrokeKind
from .. import bounds, pens
from ..axes import fitted_circle
from ..context import Projection
from ..graph.specifications import read_atom, read_bond, read_fragment
from ..graph.values import Scale, read_pen
from ..roles import Hint, Role, hint, magnification, orientation
from .profiles import plain_carbon


def read_divider(graph: Fragment, ctx: Projection, parent: Surface) -> Stroke | None:
    if hint(graph, Hint.ROLE) != Role.DIVIDER:
        return None
    if len(graph.bonds) == 1 and len(graph.nodes) == 2:
        link = graph.bonds[0]
        if (
            link.order != BondOrder.SINGLE
            or link.display not in (BondDisplay.SOLID, BondDisplay.DASH)
            or set(graph.nodes) != {link.begin, link.end}
            or not all(map(plain_carbon, graph.nodes))
        ):
            return None
        a, b = link.begin.position, link.end.position
        if a and b and a != b:
            scale = Scale(ctx, parent.world.zoom * magnification(graph))
            angle = parent.world.angle + orientation(graph)

            def point(node: Node, position: Point) -> RailPoint:
                spec = read_atom(ctx, node, position, scale.zoom, angle)
                return RailPoint(int(graph.nodes[0] is not node), node.z, spec)

            part = Stroke(
                parent,
                ctx.local(parent, (a.x, a.y)),
                ctx.local(parent, (b.x, b.y)),
                StrokeKind.DIVIDER,
                0,
                ctx.ink(link),
                divider_pen=read_pen(link, scale.zoom),
                divider_spec=DividerSpec(
                    read_fragment(graph),
                    (point(link.begin, (a.x, a.y)), point(link.end, (b.x, b.y))),
                    (scale.color(link.begin.color), scale.color(link.end.color)),
                    ProfileStroke(0, link.z, read_bond(ctx, link, scale.zoom, reversed=False)),
                ),
                angle=orientation(graph),
                zoom=magnification(graph),
            )
            ctx.bind(part, graph)
            ctx.bind_members(part, Member.EDGE, link)
            ctx.bind_members(part, Member.VERTEX, link.begin, link.end)
            return part
    return None


def _guide(
    native: Graphic | Arrow, ctx: Projection, parent: Space, frame: Transform
) -> AxisGuide | None:
    def local(p: Point3D | None) -> Point | None:
        if p is None:
            return None
        return frame.inverse(parent.units.point(ctx.local(parent, (p.x, p.y))))

    dormant = isinstance(native, Graphic) and not STORED.endpoints(native)
    sweep = native.angular_size
    axes = AxisGuide(
        local(native.center_3d),
        local(native.major_axis_end_3d),
        local(native.minor_axis_end_3d),
        -sweep if sweep is not None and (dormant or not sweep) else None,
        local(native.head_3d) if dormant else None,
        local(native.tail_3d) if dormant else None,
    )
    return axes if sweep is not None or any(axes) else None


def _margins(native: Graphic | Arrow, ctx: Projection) -> EdgeMargins | None:
    if (saved := native.bounding_box) is None:
        return None
    if isinstance(native, Graphic) and not (native.head_3d and native.tail_3d):
        return None  # A directed pair of handles already encodes the two endpoints.
    ink = ctx.doc.__cdxml_drawing__(native).page(native).frame(native)
    return bounds.margins(saved, drawing_frame(native, STORED, ink)) if ink else None


def read_line(native: Graphic, ctx: Projection, parent: Space) -> Stroke | None:
    if native.graphic_type is GraphicType.LINE:
        return _read_shaft(native, ctx, parent)
    return None


def read_rectangle(native: Graphic, ctx: Projection, parent: Space) -> Rectangle | None:
    if native.graphic_type is not GraphicType.RECTANGLE:
        return None
    # Decorations with shadows, shading or a bold edge need the complete
    # graphic pen. The editable rectangle controls cannot express them.
    selector = native.rectangle_type
    if isinstance(selector, RectangleStyle) and selector not in (
        RectangleStyle.compose(
            rounded=selector.rounded, filled=selector.filled, dashed=selector.dashed
        ),
        RectangleStyle.FILLED_ROUND_EDGE,
    ):
        return None
    plan = ctx.doc.__cdxml_drawing__(native).page(native)
    shape = plan.resolve(native)
    if (
        not isinstance(shape, Shape)
        or min(shape.rx, shape.ry) <= 0
        or (shape.corner is not None and shape.corner < 0)
    ):
        return None
    # The rendered box may round to 0.01 pt and has no direction after a
    # half turn. The native axes keep both precision and the original corner.
    direction = (0.0, 1.0)
    if axes := plan.style.coords.axes(native):
        rx, ry = axes.major.length, axes.minor.length
        if min(rx, ry) <= 0:
            return None
        angle = degrees(atan2(axes.major.y, axes.major.x))
        minor = axes.minor.unit(tolerance=0).rotate(-radians(angle))
        direction = minor.x, minor.y
        first = axes.perpendicular().point(-1, -1)
        x, y = first.x, first.y
    else:
        rx, ry = shape.rx, shape.ry
        angle = 0.0
        x, y = shape.center.x - rx, shape.center.y - ry
    zoom = magnification(native)
    k = Unit.PT.convert(1, parent.units.unit) / (ctx.zoom(parent) * zoom)
    order = plan.style.coords.handles(native)
    rounding = None
    if axes and (saved := plan.style.coords.box(native)):
        if discrepancy := rectangle_residual(axes, saved):
            rounding = bounds.margins(*discrepancy)
        elif axes.major.y or axes.minor.x:
            # A tilted frame can store two diagonally opposite control
            # points instead of its enclosing box. Its independent minor
            # axis and the ordered handles must survive as one unit.
            a, b = axes.point(1, 1), axes.point(-1, -1)
            if (
                max(
                    abs(a.x - saved.left),
                    abs(a.y - saved.top),
                    abs(b.x - saved.right),
                    abs(b.y - saved.bottom),
                )
                < 1e-9
            ):
                return None
    guide = RectangleGuide(
        order.reverse_x if order else False,
        order.reverse_y if order else False,
        selector if isinstance(selector, int) else None,
        native.corner_radius / 100
        if shape.corner is None and native.corner_radius is not None
        else None,
        rounding,
        direction,
        implicit_axes=axes is None and native.head_3d is None and native.tail_3d is None,
        complete_frame=(
            axes is not None
            and native.bounding_box is not None
            and native.head_3d is None
            and native.tail_3d is None
        ),
    )
    pen = pens.read_pen(native, ctx, parent)
    radius = pens.read_corner(native, pen.width_cm) if shape.corner is not None else 0
    box = Rectangle(
        parent,
        ctx.local(parent, (x, y)),
        (2 * rx * k, 2 * ry * k),
        parent.units.read_length(radius),
        shape.dashed,
        ctx.ink(native),
        filled=isinstance(selector, RectangleStyle) and selector.filled,
        pen=pen,
        depths=pens.read_depths(native),
        guide=guide,
    )
    box.rotate(angle - ctx.angle(parent))
    box.scale(zoom)
    ctx.bind(box, native)
    return box


def pair_shape(
    arrow: Arrow, ctx: Projection, parent: Space, *, grouped: bool = False
) -> EquilibriumArrow | None:
    style = pens.read_heads(arrow)
    if arrow.angular_size or not style.paired or hint(arrow, Hint.ROLE) == Role.FLEXIBLE_SHAFT:
        return None
    a, b = arrow.geometry.tail, arrow.geometry.head
    if a is None or b is None or a == b:
        return None
    tail = ctx.local(parent, (a.x, a.y))
    head = ctx.local(parent, (b.x, b.y))
    dx, dy = head[0] - tail[0], head[1] - tail[1]
    zoom = magnification(arrow)
    center = tail[0] + dx / 2, tail[1] + dy / 2
    frame = Transform(parent.units.point(center), degrees(atan2(dy, dx)), zoom)
    item = EquilibriumArrow(
        parent,
        center,
        hypot(dx, dy) / zoom,
        ctx.ink(arrow),
        frame.angle,
        grouped=grouped,
        pen=pens.read_pen(arrow, ctx, parent, style),
        depths=pens.read_depths(arrow),
        arrow_style=style,
        guide=_guide(arrow, ctx, parent, frame),
        margins=_margins(arrow, ctx),
    )
    item.scale(zoom)
    return item


def read_pair(arrow: Arrow, ctx: Projection, parent: Space) -> EquilibriumArrow | None:
    if item := pair_shape(arrow, ctx, parent):
        ctx.bind(item, arrow)
        ctx.bind_captions(item)
        return item
    return None


def read_arrow(arrow: Arrow, ctx: Projection, parent: Space) -> Stroke | None:
    return _read_shaft(arrow, ctx, parent)


def _read_shaft(arrow: Arrow | Graphic, ctx: Projection, parent: Space) -> Stroke | None:
    """A directed graphic uses the same endpoint and bend model as a modern arrow."""
    shaft = Shaft.read(arrow, STORED)
    if shaft is None or shaft.start == shaft.end or abs(shaft.angle) >= 360:
        return None
    sweep = -shaft.angle
    tail = ctx.local(parent, (shaft.start.x, shaft.start.y))
    head = ctx.local(parent, (shaft.end.x, shaft.end.y))
    style = pens.read_heads(arrow)
    kind = StrokeKind.ARROW
    if isinstance(arrow, Graphic):
        kind = StrokeKind.LINE
    elif style.headless and sweep and hint(arrow, Hint.ROLE) != Role.FLEXIBLE_SHAFT:
        kind = StrokeKind.ARC
    ellipse = None
    turn = radians(ctx.angle(parent) + orientation(arrow))
    if sweep and (directions := Arc.directions(STORED.axes(arrow))):
        major, minor = (v.rotate(-turn) for v in directions)
        ellipse = Ellipse((major.x, major.y), (minor.x, minor.y))
    frame = Transform(parent.units.point(tail), orientation(arrow), magnification(arrow))

    depths = pens.read_depths(arrow)
    directed = STORED.endpoints(arrow) is not None
    fitted = directed and sweep and ellipse is None and fitted_circle(shaft, turn, depths)
    item = Stroke(
        parent,
        tail,
        head,
        kind,
        sweep,
        ctx.ink(arrow),
        ellipse=ellipse,
        directed_ends=directed,
        guide=None if fitted else _guide(arrow, ctx, parent, frame),
        margins=_margins(arrow, ctx),
        angle=frame.angle,
        zoom=frame.zoom,
        pen=pens.read_pen(arrow, ctx, parent, style),
        depths=depths,
        arrow_style=style,
    )
    ctx.bind(item, arrow)
    return item
