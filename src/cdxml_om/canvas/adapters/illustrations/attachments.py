"""Relative baselines for molecular labels and offset tags on containers."""

from __future__ import annotations

from cdxml_om._generated.models import Bond as Link
from cdxml_om._generated.models import Fragment, Group, Node, ObjectTag
from cdxml_om.geometry.coordinates import STORED, GeometryModel
from cdxml_om.geometry.coordinates.bindings import OFFSET
from cdxml_om.geometry.operations import Composition, Selection
from cdxml_om.geometry.operations.controls import TextControls
from cdxml_om.geometry.operations.transform import Transform, midpoint, point2
from cdxml_om.geometry.page import PageResolver
from cdxml_om.geometry.page.measure import measure_body
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.tags import TrackOrigin

from ...coordinates import Point, Space
from ...drawing import Level, descendants
from ...parts import BodyAnchor, Decoration, Sector, Track, Vertex
from ..appearance import cm
from ..context import Projection, pt
from . import sectors


def _center(ctx: Projection, host: Group | Fragment) -> Vec | None:
    plan = ctx.doc.__cdxml_drawing__(host).page(host)
    return midpoint(body) if (body := measure_body(plan, host)) else None


def relative(ctx: Projection, tag: ObjectTag) -> Sector | Track | BodyAnchor | None:
    owner = tag.parent
    if isinstance(owner, (Group, Fragment)) and STORED.offset(tag):
        frame = ctx.logical[owner]
        if isinstance(frame, Space) and (body := _center(ctx, owner)):
            frame.retain_frame()
            for item in descendants(frame):
                if isinstance(item, Space) and item.definition is frame.definition:
                    item.retain_frame()
            return BodyAnchor(frame.units.point(ctx.local(frame, (body.x, body.y))))
    if not isinstance(owner, (Node, Link)) or not tag.texts or not STORED.automatic(tag):
        return None
    graph = ctx.doc.__cdxml_drawing__(owner).page(owner).graph
    if isinstance(owner, Node):
        return sectors.capture(ctx, tag, owner, graph)
    if line := graph.edges.get(owner):
        normal = line.vector.unit().right()
        return Track((normal.x, normal.y), cm(TrackOrigin.separation(line)))
    return None


def _translate(tag: ObjectTag, delta: Vec) -> None:
    model = GeometryModel()
    for text in tag.texts:
        TextControls(text).move(model, delta)
    for change in model.changes():
        setattr(change.owner, change.slot.name, change.value)


def orient_offset(tag: ObjectTag, turn: float, scale: float) -> None:
    """Only the tracked displacement turns and scales. Baselines stay upright."""
    if (not turn and scale == 1) or (offset := STORED.offset(tag)) is None:
        return
    vector = Vec.of(offset)
    transformed = Transform(degrees=turn, factor=scale).vector(vector).cleaned()
    tag.positioning_offset = point2(transformed)
    _translate(tag, transformed - vector)


def _rigid_center(ctx: Projection, host: Group | Fragment, frame: Space, final: Vec) -> Vec:
    """Measure the host turn before the independently edited descendants move."""
    target, initial = frame.world, frame.reference_world
    drawing = ctx.doc.__cdxml_drawing__(host)
    composition = Composition(Selection((host,), drawing.page), include_external_vertices=False)
    for item in descendants(frame):
        if not isinstance(item, Space) or item.definition is not frame.definition:
            continue
        native = ctx.objects.get(item)
        if native is None or isinstance(native, (Group, Fragment)):
            continue
        before = target.compose(item.reference_world.relative_to(initial))
        now = item.world
        origin = Vec(*ctx.point(item, now.origin))
        destination = Vec(*ctx.point(item, before.origin))
        turn = (before.angle - now.angle) % 360
        scale = before.zoom / now.zoom
        if (origin - destination).length < 1e-10 and not turn and abs(scale - 1) < 1e-12:
            continue
        move = Transform(origin, destination, turn, scale)
        for part in ctx.read_rail(item) if isinstance(item, Level) else (native,):
            composition.visit(part, move)
            if isinstance(part, Node):
                for text in part.texts:
                    TextControls(text).move(composition.edit.controls, destination - origin)
    if not composition.edit.transforms:
        return final
    plan = PageResolver(ctx.doc.root, composition.edit.controls).page(host)
    return midpoint(body) if (body := measure_body(plan, host)) else final


def _corrections(
    ctx: Projection, tag: ObjectTag, frame: Space, anchor: BodyAnchor, motion: Transform
) -> tuple[Vec, Vec]:
    """Separate an envelope's change under a turn from a moving child's displacement."""
    host = tag.parent
    if not isinstance(host, (Fragment, Group)) or (current := _center(ctx, host)) is None:
        return Vec(0, 0), Vec(0, 0)
    projected = Vec(*ctx.point(frame, frame.world.apply(anchor.center_cm)))
    before = projected if motion.identity else _rigid_center(ctx, host, frame, current)
    return projected - before, current - before


def follow_body(
    ctx: Projection, tag: ObjectTag, frame: Space, anchor: BodyAnchor, motion: Transform
) -> None:
    """Place newly constructed lines before applying the host's orientation."""
    correction, shift = _corrections(ctx, tag, frame, anchor, motion)
    inverse = motion.inverse()
    if correction.length > 1e-10 and (offset := STORED.offset(tag)):
        shifted = Vec.of(offset) + inverse.vector(correction)
        tag.positioning_offset = point2(shifted.cleaned())
    if shift.length > 1e-10:
        _translate(tag, inverse.vector(shift))


def _offset(decoration: Decoration) -> Vec:
    for key, value in decoration.picture.body.fields:
        if key == OFFSET.property_id and isinstance(value, Vertex):
            return Vec(pt(value.x_cm), pt(value.y_cm))
    raise ValueError("a relative body anchor requires an offset")


def update_body_offsets(ctx: Projection, transformed: set[Space]) -> None:
    """An earlier solve of a child drag must not become a new pivot for a later turn."""
    tags = {tag: row for item in transformed for tag, row in ctx.body_tags[item].items()}
    targets: list[tuple[ObjectTag, Space, Decoration]] = []
    for tag, decoration in tags.items():
        assert isinstance(decoration.parent, Space)
        targets.append((tag, decoration.parent, decoration))
    for tag, frame, decoration in sorted(targets, key=lambda row: -row[1].depth):
        anchor, picture = decoration.attachment, decoration.picture
        assert isinstance(anchor, BodyAnchor)
        motion = Transform(
            degrees=(ctx.angle(frame) - picture.angle) % 360, factor=ctx.zoom(frame) / picture.zoom
        )
        correction, _ = _corrections(ctx, tag, frame, anchor, motion)
        vector = (motion.vector(_offset(decoration)) + correction).cleaned()
        if (present := STORED.offset(tag)) and (Vec.of(present) - vector).length > 1e-10:
            model = GeometryModel()
            model.set(tag, OFFSET, point2(vector))
            ctx.doc.__cdxml_project_geometry__(model, writes=(OFFSET,))


def align(ctx: Projection, tag: ObjectTag, center: Point, constraint: Track) -> None:
    """Use the same displacement and baseline rounding as a native gesture."""
    owner = tag.parent
    assert isinstance(owner, Link)
    graph = ctx.doc.__cdxml_drawing__(owner).page(owner).graph
    if (edge := graph.edges.get(owner)) is None:
        return
    model = GeometryModel()
    for text in tag.texts:
        if (box := STORED.box(text)) is None:
            continue
        offset = midpoint(box) - Vec(*center)
        origin = TrackOrigin(offset, Vec(*constraint.normal), pt(constraint.gap_cm))
        TextControls(text).move(model, origin.at(edge) - offset)
    for change in model.changes():
        setattr(change.owner, change.slot.name, change.value)
