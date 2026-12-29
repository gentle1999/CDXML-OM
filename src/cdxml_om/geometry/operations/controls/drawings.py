"""Directed handles, shape axes, images and curves own their control conventions."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from math import atan2, degrees, isfinite, ulp
from typing import TYPE_CHECKING, TypeVar

from cdxml_om._generated.enums import ArrowType, GraphicType, LineType
from cdxml_om._generated.models import (
    Arrow,
    BioShape,
    Curve,
    EmbeddedObject,
    Graphic,
    Group,
    Page,
    PlasmidMarker,
    Text,
)
from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from ...coordinates import INPUTS, Coordinates, Role
from ...coordinates.bindings import (
    BOX,
    CENTER,
    CURVE,
    CURVE_3D,
    HEAD,
    MAJOR,
    MINOR,
    TAIL,
    XYZ,
    Binding,
    CoordinateValue,
    Presence,
)
from ...coordinates.state import ControlKey, Handle
from ...graphics.arrows import Shaft, arc_center, companion_shaft
from ...graphics.shapes import Shape, oval_axes, rectangle_residual
from ...page.bounds import FrameOrigin, drawing_frame
from ...primitives import Vec, bounds, corners, displaced_edges, rounded
from ...structure.labels import NodeLabels
from ...visibility import Scope, sheet
from ..changes import GeometryEdit
from ..context import Follower, GeometryContext, GeometrySource
from ..transform import Transform, midpoint, point2, point3
from .common import Attachment, Controls, Reference, rotation
from .dependencies import IndependentInput, Inheritance, PairedHandles
from .effects import PAINT, STROKES, Effect, affects, combine

if TYPE_CHECKING:
    from ..compose import Composition
    from ..selection import Selection


class ImageControls(Controls[EmbeddedObject]):
    inheritance = Inheritance((BOX,), required=BOX)

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        if (box := edit.before.box(self.item)) is None:
            raise MutationError("embedded image needs a placement box")
        # The stored placement is unrotated. Only the measured envelope rotates.
        center = midpoint(box)
        resize = Transform(center, move.apply(center), factor=move.factor)
        edit.controls.set(self.item, BOX, resize.pair(box))
        rotation(edit, self.item, move.degrees)


def _shape_axes(item: Graphic | BioShape, edit: GeometryEdit, move: Transform) -> bool:
    """Promote box-only shapes to axes when rotation needs an orientation."""
    if edit.before.axes(item):
        return True
    if not move.degrees or (box := edit.before.box(item)) is None:
        return False
    center = XYZ if isinstance(item, BioShape) else CENTER
    precise = isinstance(item, Graphic) and item.graphic_type is GraphicType.RECTANGLE
    a, b = corners(bounds(corners(box)))
    c = (a + b) * 0.5
    for slot, p in ((center, c), (MAJOR, Vec(b.x, c.y)), (MINOR, Vec(c.x, b.y))):
        edit.controls.set(
            item, slot, point3(move.apply(p, precise=precise), edit.before.get(item, slot))
        )
    return True


class BioShapeControls(Controls[BioShape]):
    frame_role = Role.BOUNDS
    inherited_defaults = Effect.DRAWING
    reference = True
    effects = affects(
        Effect.FRAME,
        BioShape.bio_shape_type,
        BioShape.line_width,
        BioShape.bold_width,
        BioShape.line_type,
        BioShape.fill_type,
        BioShape.neck_width,
        BioShape.enzyme_receptor_size,
        BioShape.membrane_element_size,
        BioShape.membrane_start_angle,
        BioShape.membrane_end_angle,
        BioShape.dna_wave_length,
        BioShape.dna_wave_height,
        BioShape.dna_wave_offset,
        BioShape.dna_wave_width,
        BioShape.pipe_width,
        BioShape.cylinder_width,
        BioShape.cylinder_height,
        BioShape.cylinder_distance,
        BioShape.helix_protein_extra,
    )

    def box_role(self, present: Presence) -> Role:
        if all(present(self.item, slot) for slot in (XYZ, MAJOR, MINOR)):
            return self.frame_role
        return Role.PLACEMENT

    def anchor(self, view: Selection) -> Vec | None:
        if center := view.coords.get(self.item, XYZ):
            return Vec.of(center)
        return None

    def body_anchor(self, coords: Coordinates) -> Vec | None:
        if center := coords.get(self.item, XYZ):
            return Vec.of(center)
        return super().body_anchor(coords)

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        if _shape_axes(self.item, edit, move):
            omit = (BOX,) if edit.before.axes(self.item) else (BOX, XYZ, MAJOR, MINOR)
            self.project_slots(edit, move, omit=omit)
        else:
            self.project_slots(edit, move)


def _arc_handles(item: Graphic, tip: Vec, other: Vec, head: bool, value: Vec) -> tuple[Vec, Vec]:
    # Hold the opposite endpoint fixed. The second handle is a center.
    turn = Transform(degrees=-(item.angular_size or 0))
    tail = other + turn.vector(tip - other) if head else value
    if head:
        tip = value
    if (center := arc_center(tail, tip, item.angular_size)) is None:
        raise MutationError("cannot set a single endpoint of a zero-sweep legacy arc")
    return tip, center


def companion_motion(
    before: tuple[Vec, Vec], after: tuple[Vec, Vec], legacy: tuple[Vec, Vec]
) -> Transform | None:
    """Carry the old shaft and its two rounding residuals through an axis change.

    The registration error is measured in points. Multiplying it by a zoom
    would eventually break the link on the next edit or after reopening.
    """
    a, b = before[1] - before[0], after[1] - after[0]
    if not a.length or not b.length or before == after:
        return None
    turn = Transform(degrees=degrees(atan2(a.cross(b), a.dot(b))))
    target = after[0] + turn.vector(legacy[0] - before[0])
    tip = after[1] + turn.vector(legacy[1] - before[1])
    start, end = legacy[1] - legacy[0], tip - target
    if not start.length or not end.length:
        return None
    return Transform(
        legacy[0],
        target,
        degrees(atan2(start.cross(end), start.dot(end))),
        end.length / start.length,
    )


Drawing = TypeVar("Drawing", bound=Arrow | Graphic | Curve, covariant=True)


class DrawingControls(Controls[Drawing]):
    """A saved ink frame follows the measured displacement of its strokes."""

    frame_role = Role.BOUNDS
    inherited_defaults = Effect.DRAWING

    @classmethod
    def defaults_for(cls, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        return cls.inherited_defaults if isinstance(parent, Scope) else Effect.NONE

    def measures_defaults(self) -> bool:
        # A hidden drawing without a saved frame has no extent to update.
        # The default still applies as soon as the drawing is revealed.
        return bool(self.item.visible) or BOX.explicit(self.item)

    def effect(self, key: str) -> Effect:
        if (
            key in PAINT or key in (Arrow.alpha.property_id, Arrow.z.property_id)
        ) and not isinstance(self.item.parent, PlasmidMarker):
            return Effect.PAINT
        return super().effect(key)

    def basis(self, slot: Binding, view: GeometrySource) -> Reference | None:
        if slot is BOX and (mark := view.page(self.item).inspect(self.item)):
            if not isinstance(mark, NodeLabels):
                return Reference(drawing_frame(self.item, view.coords, mark.frame), (self.item,))
        return None

    def _measure(self, context: GeometrySource) -> BoundingBox | None:
        box = context.page(self.item).frame(self.item)
        return drawing_frame(self.item, context.coords, box) if box else None

    def follow(self, before: GeometrySource, edit: GeometryEdit | None = None) -> Follower | None:
        item = self.item
        saved = before.coords.box(item)
        if saved is None or before.coords.role(item) is Role.HANDLES:
            return None
        prior = self._measure(before)
        motion = edit.transforms.get(item) if edit is not None else None
        carried = None
        if (
            motion
            and not motion.degrees
            and motion.factor == 1
            and edit is not None
            and (item, HEAD) not in edit.fixed
            and (item, TAIL) not in edit.fixed
        ):
            # A rigid drag carries the authored frame at full precision. An
            # absolute endpoint instead derives the frame from the final ink.
            carried = FrameOrigin(motion.pair(saved), motion.pair(prior) if prior else None)

        def update(context: GeometryContext) -> None:
            if context.coords.role(item) is not Role.BOUNDS:
                return
            current = self._measure(context)
            if carried is not None:
                self.write_frame(context.coords, carried.dragged(current))
            elif current is not None and current != prior:
                # A typed restoration already allows the previous relative
                # rule to see the new ink. Always use the captured old frame
                # so its displacement enters the candidate exactly once.
                self.write_frame(
                    context.coords, displaced_edges(saved, prior, current) if prior else current
                )

        return update


_LEGACY = PairedHandles(
    Graphic, Graphic.graphic_type.property_id, (GraphicType.LINE, GraphicType.ARC), (HEAD, TAIL)
)


class ShaftControls(DrawingControls[Arrow | Graphic]):
    point_inputs = (HEAD, TAIL)

    def series_pen(self, property_id: str) -> bool:
        return property_id in STROKES and self.series_input(HEAD) is not None

    def series_input(self, slot: Binding) -> IndependentInput | None:
        def valid(value: CoordinateValue | None) -> bool:
            return isinstance(value, (Point2D, Point3D)) and isfinite(
                value.x * value.x + value.y * value.y
            )

        owner = self.item
        if (
            slot in self.point_inputs
            and isinstance(owner, Arrow)
            and isinstance(owner.parent, (Page, Group))
            and not owner.__cdxml_has_children__()
            and not BOX.explicit(owner)
            and not owner.angular_size
            and valid(HEAD.input(owner))
            and valid(TAIL.input(owner))
        ):
            return IndependentInput(valid)
        return None

    def precise_axis(self, slot: Binding) -> bool:
        return (
            slot in (CENTER, MAJOR, MINOR)
            and isinstance(self.item, Graphic)
            and self.item.graphic_type is GraphicType.RECTANGLE
        )

    @property
    def paired_handles(self) -> bool:
        try:
            return (
                self.directed
                and self.box_role(lambda item, slot: slot.explicit(item)) is Role.HANDLES
            )
        except CodecError:
            # A damaged legacy selector can be repaired independently of its coordinates.
            return False

    @property
    def independent_handles(self) -> bool:
        item = self.item
        return (
            isinstance(item, Arrow)
            and isinstance(item.parent, Page)
            and not item.__cdxml_has_children__()
            and not BOX.explicit(item)
            and HEAD.explicit(item)
            and TAIL.explicit(item)
        )

    def replacement_check(
        self, slot: Binding, *, margins: BoundingBox | None = None
    ) -> Callable[[Vec], bool] | None:
        """An isolated straight shaft follows by a difference of rounded edges.

        Each displacement cancels the previous one unless an intermediate
        shaft disappears or shrinks so far that displaced_edges() would
        discard the saved margins. Check both dimensions in the input frame,
        allowing for four independently rounded edges at 0.01 pt precision.
        """
        item = self.item
        if (
            not isinstance(item.parent, Page)
            or item.__cdxml_has_children__()
            or item.angular_size
            or item.line_type is LineType.WAVY
        ):
            return None
        if isinstance(item, Graphic):
            if item.graphic_type is not GraphicType.LINE or item.arrow_type not in (
                None,
                ArrowType.NO_HEAD,
            ):
                return None
        elif item.arrowhead_head or item.arrowhead_tail or item.arrow_shaft_spacing:
            return None
        head, tail = HEAD.input(item), TAIL.input(item)
        if not head or not tail:
            return None
        start, fixed = (Vec.of(p) for p in ((head, tail) if slot is HEAD else (tail, head)))
        if start == fixed:
            return None
        if (box := margins or BOX.input(item)) is None:
            return lambda point: point != fixed
        # Each displacement rounds the adjusted edges to ten decimal
        # places. Retain their chronology if cancellation can exceed that
        # precision, including oversized pens and high-precision margins.
        edges = box.left, box.top, box.right, box.bottom
        tolerance = 1e-11 if margins else 0.0
        if any(abs(round(v, 10) - v) > tolerance for v in edges):
            return None
        root = item.document.root
        dimensions = item.line_width, item.bold_width, root.line_width, root.bold_width
        if any(v is not None and v < 0 for v in dimensions) or any(
            ulp(8 * v) > 1e-11
            for v in (*edges, start.x, start.y, fixed.x, fixed.y, *dimensions)
            if v is not None
        ):
            return None
        # A derived frame already stores its four signed ink residuals.
        # Its width is a lower bound without the positive pen contribution.
        span = Vec(0, 0) if margins else start - fixed

        def accepts(point: Vec) -> bool:
            trial = point - fixed
            return (
                point != fixed
                and ulp(8 * point.x) <= 1e-11
                and ulp(8 * point.y) <= 1e-11
                and box.right - box.left + abs(trial.x) - abs(span.x) > 0.02
                and box.bottom - box.top + abs(trial.y) - abs(span.y) > 0.02
            )

        return accepts

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        # Legacy graphics can encode both endpoints in a single pair of handles.
        if isinstance(self.item.parent, PlasmidMarker):
            return None
        if handle in (Handle.HEAD, Handle.TAIL) and isinstance(self.item, Arrow):
            return ((self.item, HEAD if handle is Handle.HEAD else TAIL),)
        if self.directed and HEAD.explicit(self.item) and TAIL.explicit(self.item):
            if handle in (Handle.HEAD, Handle.TAIL):
                return ((self.item, HEAD if handle is Handle.HEAD else TAIL),)
            if handle is Handle.ANCHOR and isinstance(self.item.parent, Scope):
                return ((self.item, HEAD), (self.item, TAIL))
        return None

    def companions(self, edit: GeometryEdit) -> Iterator[tuple[Graphic, Transform]]:
        item = self.item
        if not isinstance(item, Arrow):
            return
        for link in item.document.references_to(item):
            other = link.source
            if not (
                isinstance(other, Graphic)
                and link.property_id == Graphic.superseded_by.property_id
                and sheet(other) is sheet(item)
                and (pair := companion_shaft(item, other, edit.before))
            ):
                continue
            # A replacement can have a distinct legacy sweep or a shorter shaft.
            # Preserve this construction relative to the active shaft on edits.
            before = pair.axis(item, edit.before, other)
            after = pair.axis(item, edit.controls, other)
            legacy = pair.handles(other, edit.before)
            if before and after and legacy and (move := companion_motion(before, after, legacy)):
                yield other, move

    def attachments(self) -> Iterator[Attachment]:
        yield from super().attachments()
        if isinstance(self.item, Graphic):
            yield from self.item.texts

    inheritance = Inheritance(
        (BOX, HEAD, TAIL, CENTER, MAJOR, MINOR),
        similarity=True,
        fixed_frame=BOX,
        paired_handles=_LEGACY,
        scale_sensitive=(Graphic.superseded_by.property_id,),
    )
    reference = True
    effects = combine(
        STROKES,
        affects(
            Effect.DRAWING,
            Arrow.angular_size,
            Arrow.head_size,
            Arrow.arrowhead_head,
            Arrow.arrowhead_tail,
            Arrow.arrowhead_type,
            Arrow.arrowhead_center_size,
            Arrow.arrowhead_width,
            Arrow.arrow_shaft_spacing,
            Arrow.arrow_equilibrium_ratio,
            Arrow.line_type,
            Graphic.arrow_type,
            Graphic.graphic_type,
            Graphic.symbol_type,
            Graphic.bracket_type,
            Graphic.lip_size,
            Graphic.rectangle_type,
            Graphic.oval_type,
            Graphic.corner_radius,
            Graphic.orbital_type,
            Graphic.shadow_size,
        ),
    )

    def basis(self, slot: Binding, view: GeometrySource) -> Reference | None:
        item = self.item
        if slot is BOX and isinstance(item, Graphic) and view.coords.role(item) is Role.HANDLES:
            if axes := view.coords.axes(item):
                bounds = (
                    oval_axes(axes).perpendicular().ellipse_box
                    if item.graphic_type is GraphicType.OVAL
                    else axes.perpendicular().box
                )
                return Reference(bounds, (item,))
            return None
        return super().basis(slot, view)

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        if shaft := view.coords.endpoints(self.item):
            return Reference(point2((shaft.start + shaft.end) * 0.5), (self.item,))
        if isinstance(self.item, Graphic) and (frame := view.coords.box(self.item)):
            return Reference(point2(midpoint(frame)), (self.item,))
        return super().caption_basis(text, view)

    @property
    def directed(self) -> bool:
        return isinstance(self.item, Arrow) or self.item.graphic_type in _LEGACY.choices

    def anchor(self, view: Selection) -> Vec | None:
        if point := self.attached_anchor(view):
            return point
        return self.body_anchor(view.coords)

    def body_anchor(self, coords: Coordinates) -> Vec | None:
        """Origin for tracked captions, including edits to only one end of the host."""
        item = self.item
        if self.directed:
            if shaft := coords.endpoints(item) or Shaft.read(item, coords):
                return (shaft.start + shaft.end) * 0.5
        elif isinstance(item, Graphic):
            if center := coords.get(item, CENTER):
                return Vec.of(center)
            if box := coords.box(item):
                return corners(box)[0] if item.graphic_type is GraphicType.SYMBOL else midpoint(box)
        return None

    def box_role(self, present: Presence) -> Role:
        item = self.item
        if isinstance(item, Arrow) or (
            item.graphic_type in _LEGACY.choices
            and all(present(item, slot) for slot in _LEGACY.endpoints)
        ):
            return self.frame_role
        return Role.HANDLES

    def follow(self, before: GeometrySource, edit: GeometryEdit | None = None) -> Follower | None:
        item = self.item
        if isinstance(item.parent, PlasmidMarker):
            # Marker leader endpoints are only fallbacks.
            return None
        if not isinstance(item, Graphic) or not (handles := before.coords.handles(item)):
            return super().follow(before, edit)
        if edit is None:
            return None

        # The saved pair can be directed corners or a radius and the center.
        def update(context: GeometryContext) -> None:
            if context.coords.role(item) is Role.BOUNDS:
                if (box := self._measure(context)) is not None:
                    self.write_frame(context.coords, box)
            elif axes := context.coords.axes(item):
                # Rectangle corners are determined by the transformed axes.
                # Rounding them through a measured frame introduces drift on
                # repeated motions and can make a small move disappear.
                if item.graphic_type is GraphicType.RECTANGLE and item in edit.transforms:
                    motion = edit.transforms[item]
                    prior = edit.before.axes(item)
                    saved = edit.before.box(item)
                    # A simultaneous pen change still carries exactly the same corners.
                    # If an imported pair collapsed a thin side, recover it from the axes.
                    if (
                        not motion.degrees
                        and motion.factor == 1
                        and not any(
                            (item, slot) in edit.fixed for slot in (BOX, CENTER, MAJOR, MINOR)
                        )
                        and prior
                        and saved
                        and saved.left != saved.right
                        and saved.top != saved.bottom
                    ):
                        context.coords.set_handles(item, motion.pair(saved))
                        return
                    box = axes.perpendicular().box
                    if prior and saved:
                        if discrepancy := rectangle_residual(prior, saved):
                            box = displaced_edges(*discrepancy, box)
                    context.coords.set_handles(item, handles.project(axes, box))
                    return
                shape = context.page(item).resolve(item)
                if isinstance(shape, Shape):
                    context.coords.set_handles(item, rounded(handles.project(axes, shape.box)))

        return update

    def endpoint(self, view: Selection, head: bool) -> Vec | None:
        if isinstance(self.item.parent, PlasmidMarker) and (detail := view.detail(self.item)):
            point = detail.head if head else detail.tail
            return Vec.of(point) if point else None
        if self.box_role(view.coords.present) is Role.BOUNDS:
            value = view.coords.get(self.item, HEAD if head else TAIL)
            return Vec.of(value) if value else None
        if self.directed:
            if shaft := Shaft.read(self.item, view.coords):
                return shaft.end if head else shaft.start
            if value := view.coords.get(self.item, HEAD if head else TAIL):
                return Vec.of(value)
        return None

    def check_endpoint(self, view: Selection, head: bool) -> None:
        item = self.item
        if isinstance(item, Arrow):
            return
        if (kind := item.graphic_type) not in _LEGACY.choices:
            raise MutationError("only lines and arcs have arrow endpoints")
        if (
            kind is GraphicType.ARC
            and not (item.angular_size or 0) % 360
            and not view.coords.endpoints(item)
            and view.coords.box(item)
        ):
            raise MutationError("cannot set a single endpoint of a zero-sweep legacy arc")

    def set_endpoint(self, composition: Composition, head: bool, point: Vec) -> None:
        self.check_endpoint(composition.selection, head)
        item = self.item
        model = composition.edit.controls
        if (
            isinstance(item, Graphic)
            and self.box_role(model.present) is Role.HANDLES
            and (box := model.box(item))
        ):
            tip, other = corners(box)
            if item.graphic_type is GraphicType.ARC:
                tip, other = _arc_handles(item, tip, other, head, point)
            elif head:
                tip = point
            else:
                other = point
            model.set_handles(item, BoundingBox(tip.x, tip.y, other.x, other.y))
        else:
            slot = HEAD if head else TAIL
            model.set(item, slot, point3(point, model.get(item, slot)))

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        item = self.item
        if isinstance(item, Graphic) and item.graphic_type in (
            GraphicType.OVAL,
            GraphicType.RECTANGLE,
        ):
            if _shape_axes(item, edit, move):
                omit = (BOX,) if edit.before.axes(item) else (BOX, CENTER, MAJOR, MINOR)
                self.project_slots(edit, move, omit=omit)
                return
        self.project_slots(edit, move)


class CurveControls(DrawingControls[Curve]):
    points = (CURVE, CURVE_3D)

    def series_pen(self, property_id: str) -> bool:
        return property_id in STROKES and self.series_input(CURVE) is not None

    def series_input(self, slot: Binding) -> IndependentInput | None:
        curve = self.item
        if (
            slot not in self.points
            or not isinstance(curve.parent, (Page, Group))
            or curve.__cdxml_has_children__()
            or BOX.explicit(curve)
        ):
            return None
        spatial = CURVE_3D.input(curve)
        source = spatial or CURVE.input(curve)
        if not source or len(source) < 6 or len(source) % 3:
            return None

        def valid(value: CoordinateValue | None) -> bool:
            # A 2D handle gesture preserves every existing depth. Changing
            # arity or representation requires the original ordered checks.
            return (
                isinstance(value, tuple)
                and len(value) == len(source)
                and all(
                    (isinstance(point, Point3D) == (slot is CURVE_3D))
                    and isfinite(point.x * point.x + point.y * point.y)
                    for point in value
                )
            )

        return IndependentInput(valid)

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        return tuple((self.item, key) for key in self.points) if handle is Handle.CURVE else None

    inheritance = Inheritance((*points, BOX), similarity=True, fixed_frame=BOX)
    reference = True
    effects = combine(
        STROKES,
        affects(
            Effect.DRAWING,
            Curve.closed,
            Curve.curve_type,
            Curve.fill_type,
            Curve.head_size,
            Curve.head_center_size,
            Curve.head_width,
            Curve.arrowhead_type,
            Curve.arrowhead_head,
            Curve.arrowhead_tail,
            Curve.line_type,
        ),
    )

    def body_anchor(self, coords: Coordinates) -> Vec | None:
        points = coords.get(self.item, CURVE) or coords.get(self.item, CURVE_3D)
        if points:
            return midpoint(bounds(Vec.of(p) for p in points))
        return None

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        curve = self.item
        if points := edit.before.get(curve, CURVE):
            edit.controls.set(curve, CURVE, tuple(move.point(p) for p in points))
        if spatial := edit.before.get(curve, CURVE_3D):
            edit.controls.set(curve, CURVE_3D, tuple(move.spatial(p) for p in spatial))

    def check_points(self, points: tuple[Point2D, ...], before: Coordinates = INPUTS) -> None:
        if len(points) < 6 or len(points) % 3:
            raise ValueError("expected at least two handle-anchor-handle triples")
        spatial = before.get(self.item, CURVE_3D)
        if spatial and len(spatial) != len(points):
            raise MutationError("cannot change the number of 3D points without supplying depths")

    def set_points(self, edit: GeometryEdit, points: tuple[Point2D, ...]) -> None:
        self.check_points(points, edit.before)
        spatial = edit.before.get(self.item, CURVE_3D)
        if spatial:
            edit.controls.set(
                self.item,
                CURVE_3D,
                tuple(point3(Vec.of(p), old) for p, old in zip(points, spatial, strict=True)),
            )
        if not spatial or edit.before.present(self.item, CURVE):
            edit.controls.set(self.item, CURVE, points)
