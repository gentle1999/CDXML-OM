"""Read a published drawing or record a logical gesture for a live selection."""

from __future__ import annotations

from collections.abc import Generator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from typing import Literal

from cdxml_om._generated.models import Fragment, Group, Page
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.transactions import operation
from cdxml_om.geometry.coordinates import ComponentCoordinate, coordinates_of
from cdxml_om.geometry.coordinates.bindings import CURVE, HEAD, POSITION, TAIL
from cdxml_om.geometry.coordinates.state import ControlRead, Handle
from cdxml_om.geometry.operations import (
    CoordinateSpace,
    PointInput,
    Selection,
    point2,
    scalar,
    xy,
)
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.gestures import (
    CurvePoints,
    Endpoint,
    Gesture,
    Motion,
    MoveTo,
    PositionBasis,
)
from cdxml_om.geometry.operations.markers import companions as profile_captions
from cdxml_om.geometry.operations.pens import stroke_owners
from cdxml_om.geometry.operations.reference import ParentReference
from cdxml_om.geometry.operations.transform import Transform
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Scope
from cdxml_om.layout import Layout

from .fields import FieldWriter
from .transaction import MutationPlan


@dataclass(slots=True)
class GeometryEditor(LiveHandle):
    """Read or edit one component or a temporary selection in its sheet's points.

    Reads share the document drawing. A logical operation can wait for the first
    dependent read. A handle stays valid across successful edits.
    """

    _objects: ObjectRegistry
    _fields: FieldWriter
    _items: tuple[CDXMLElement, ...]
    _space: CoordinateSpace | None = None
    _include_external_vertices: bool = True

    def __cdxml_operation__(self) -> AbstractContextManager[None]:
        return self._objects.__cdxml_operation__()

    def in_space(self, space: CoordinateSpace) -> GeometryEditor:
        """Read and write every point and explicit transform origin in a fixed frame."""
        handle = replace(self, _space=space)
        handle._selection(Layout())
        return handle

    def _selection(self, before: GeometrySource) -> Selection:
        for item in self._items:
            self._objects.require_current(item, "geometry target")
        if not self._items:
            raise MutationError("select at least one component")
        session = self._fields.layout
        poses = session.model.poses if session.enabled and not self._objects.raw_exposed else None
        selection = Selection(
            self._items,
            before,
            poses=poses,
            undo=self._objects.__cdxml_transaction__,
            independent_frame=session.model.axes.independent,
        )
        if self._space is not None and self._space.root is not selection.space.root:
            raise MutationError("coordinate spaces belong to different pages or definitions")
        return selection

    @contextmanager
    def _inspect(self) -> Generator[Selection, None, None]:
        """Identity and direct coordinate queries do not request a measured selection."""
        if self._fields.inputs is not None:
            self._fields.inputs.require_geometry(self._items)
        with self._fields.delegated():
            yield self._selection(Layout())

    @contextmanager
    def _read(
        self,
        *,
        axes: Literal["local", "parent"] | None = None,
        handle: Handle | None = None,
        absolute: bool = False,
        measure_bounds: bool = False,
    ) -> Generator[Selection, None, None]:
        if self._fields.inputs is not None:
            self._fields.inputs.require_geometry(self._items)
        with self._fields.delegated():
            model = self._fields.layout.model
            # Normalize aliases and redundant descendants before choosing a read boundary.
            selection = self._selection(model.drawing)
            items = selection.items
            scope: Scope | None = None
            if axes == "parent":
                reference = ParentReference.of(items)
                if handle is None and not reference.candidates:
                    # An unparented space depends only on possible cell offsets.
                    yield selection
                    return
                scope = reference.axes
            elif axes == "local" and len(items) == 1 and isinstance(items[0], Scope):
                scope = items[0]
            ready = False
            if scope is not None and model.pending:
                if model.poses.origin(scope) is None:
                    items = (scope,)
                else:
                    ready = model.schedule.stable_axes(scope)
            if not ready:
                query = ControlRead(
                    items,
                    handle=handle,
                    outer=absolute or self._space is not None,
                    measure_bounds=measure_bounds,
                )
                items[0].document.__cdxml_drawing__(query)
            with model.published(controls=True):
                if scope is not None and selection.poses is not None:
                    # An earlier turn or scale may have deferred measuring its
                    # pre-motion origin. A read never chooses a new reference.
                    model.axes.resolve(scope, selection.undo)
                yield selection

    def _input(self, selection: Selection, value: PointInput) -> Vec:
        if self._space is None:
            return xy(value)
        return Vec.of(self._space.convert(value, selection.space))

    def _output(self, selection: Selection, point: Vec) -> Point2D:
        if self._space is None:
            return point2(point)
        return selection.space.convert(point2(point), self._space)

    def _gesture(self, selection: Selection, command: Gesture) -> None:
        # Adapter callbacks may only submit their declared handles. The general
        # pose pass runs outside a field program, including inherited motion.
        if isinstance(command, MoveTo):
            self._fields.require_target(POSITION.property_id)
        elif isinstance(command, Endpoint):
            self._fields.require_target((HEAD if command.head else TAIL).property_id)
        elif isinstance(command, CurvePoints):
            self._fields.require_target(CURVE.property_id)
        else:
            self._fields.require_target(None)
        for owner in selection.items:
            self._fields.require_owner(owner)
        with self._fields.delegated():
            self._apply(selection, command)

    def _apply(self, selection: Selection, command: Gesture) -> None:
        command.check(selection)
        session = self._fields.layout
        if isinstance(command, (Motion, MoveTo)):
            companions: tuple[CDXMLElement, ...] = ()
            if session.model.solver.native_metadata:
                labels = tuple(profile_captions(selection.items))
                companions = (*labels, *session.companions((*selection.items, *labels)))
            if companions or not self._include_external_vertices:
                command = replace(
                    command,
                    companions=companions,
                    include_external_vertices=self._include_external_vertices,
                )
        elif session.model.solver.native_metadata:
            if following := session.companions(command.drivers):
                command = replace(command, companions=following)
        if session.enabled:
            session.edit(command)
            return
        edit = command.project(selection)
        owners = edit.owners()
        if owners or edit.transforms:
            for owner in owners:
                self._objects.require_current(owner, "geometry control")
            plan = MutationPlan(self._objects, "geometry edit")
            session.controls(plan, edit)
            plan.commit()

    @property
    def coordinates(self) -> tuple[ComponentCoordinate, ...]:
        """Stored coordinates, including unset controls and their component roles."""
        with self._inspect() as selection:
            return tuple(c for obj in selection.items for c in coordinates_of(obj))

    @property
    def controlled_by(self) -> CDXMLElement:
        with self._inspect() as selection:
            if not selection.needs_controller(selection.single):
                return selection.single
        with self._read() as selection:
            return selection.controller(selection.single)

    @property
    def bounds(self) -> BoundingBox | None:
        """Current effective frame of the selection, independent of device pixels."""
        with self._read(measure_bounds=True) as selection:
            box = selection.bounds()
            if self._space is not None and box is not None:
                return selection.space.convert_bounds(box, self._space)
            return box

    @property
    def absolute_bounds(self) -> BoundingBox | None:
        with self._read(measure_bounds=True, absolute=True) as selection:
            space = selection.space
            box = selection.bounds()
            return space.convert_bounds(box, space.absolute) if box is not None else None

    @property
    def page_space(self) -> CoordinateSpace:
        """The coordinate system of this page or table cell."""
        with self._inspect() as selection:
            return selection.space

    @property
    def local_space(self) -> CoordinateSpace:
        """Snapshot the current axes. Use set_local_origin() to fix a session origin."""
        with self._read(axes="local") as selection:
            space = selection.space
            if len(selection.items) == 1 and isinstance(selection.single, Scope):
                scope = selection.single
                if declared := selection.explicit_space(scope):
                    return declared
                if (poses := selection.poses) is not None:
                    return poses.space(scope, space, poses.origin(scope) or _pivot(selection))
                if isinstance(scope, Page):
                    return space
            return space.at(point2(_pivot(selection)))

    def set_local_origin(self, point: PointInput | None = None) -> CoordinateSpace:
        """Set a group's or fragment's session origin without moving its children.

        The point uses the handle's coordinate system. Omit it to use the
        current anchor, including any authored margins.
        """
        session = self._fields.layout
        self._fields.require_target(None)
        scope = self._selection(Layout()).single
        if not isinstance(scope, (Group, Fragment)):
            raise MutationError("a local origin requires one group or fragment")
        if not session.enabled or self._objects.raw_exposed:
            raise MutationError("a local origin requires an active logical layout session")
        with self._read() as selection:
            pivot = self._input(selection, point) if point is not None else _pivot(selection)
            space = selection.space
            if session.model.poses.rebase(scope, pivot, selection.undo):
                session.model.advance()
            return selection.explicit_space(scope) or session.model.poses.space(scope, space, pivot)

    @property
    def parent_space(self) -> CoordinateSpace:
        """Snapshot the axes of the nearest positioned parent or the local sheet."""
        with self._read(axes="parent") as selection:
            return selection.parent_space

    def position_in(self, space: CoordinateSpace) -> Point2D | None:
        return self.in_space(space).position

    def set_position_in(self, space: CoordinateSpace, value: PointInput) -> None:
        self.in_space(space).position = value

    @property
    def position(self) -> Point2D | None:
        """Anchor, baseline, endpoint midpoint or center of the selected content."""
        with self._read(handle=Handle.ANCHOR) as selection:
            pivot = selection.pivot()
            return self._output(selection, pivot) if pivot is not None else None

    @position.setter
    @operation
    def position(self, value: PointInput) -> None:
        selection = self._selection(Layout())
        self._gesture(selection, MoveTo(selection.items, self._input(selection, value)))

    @property
    def absolute_position(self) -> Point2D | None:
        """Position in the outer sheet, including all table-cell translations."""
        with self._read(handle=Handle.ANCHOR, absolute=True) as selection:
            pivot = selection.pivot()
            return selection.space.to_absolute(point2(pivot)) if pivot is not None else None

    @absolute_position.setter
    @operation
    def absolute_position(self, value: PointInput) -> None:
        selection = self._selection(Layout())
        self._gesture(selection, MoveTo(selection.items, xy(value), PositionBasis.ABSOLUTE))

    @property
    def relative_position(self) -> Point2D | None:
        """Read in current parent axes. A first assignment can establish their origin."""
        with self._read(axes="parent") as selection:
            frame = selection.parent_transform()
        with self._read(handle=Handle.ANCHOR) as selection:
            pivot = selection.pivot()
            return point2(frame.inverse().apply(pivot)) if pivot is not None else None

    @relative_position.setter
    @operation
    def relative_position(self, value: PointInput) -> None:
        selection = self._selection(Layout())
        self._gesture(selection, MoveTo(selection.items, xy(value), PositionBasis.PARENT))

    def _endpoint(self, head: bool) -> Point2D | None:
        with self._read(handle=Handle.HEAD if head else Handle.TAIL) as selection:
            result = selection.endpoint(head)
            return self._output(selection, result) if result is not None else None

    @operation
    def _set_endpoint(self, head: bool, value: PointInput) -> None:
        selection = self._selection(Layout())
        self._gesture(selection, Endpoint(selection.items, head, self._input(selection, value)))

    @property
    def head(self) -> Point2D | None:
        return self._endpoint(True)

    @head.setter
    def head(self, value: PointInput) -> None:
        self._set_endpoint(True, value)

    @property
    def tail(self) -> Point2D | None:
        return self._endpoint(False)

    @tail.setter
    def tail(self, value: PointInput) -> None:
        self._set_endpoint(False, value)

    @property
    def points(self) -> tuple[Point2D, ...]:
        with self._read(handle=Handle.CURVE) as selection:
            return tuple(
                self._output(selection, p) for p in selection.coords.curve(selection.curve)
            )

    @points.setter
    @operation
    def points(self, value: Sequence[PointInput]) -> None:
        selection = self._selection(Layout())
        points = tuple(point2(self._input(selection, p)) for p in value)
        self._gesture(selection, CurvePoints(selection.items, points))

    @operation
    def translate(self, dx: float, dy: float) -> None:
        """Move by a displacement in points, positive to the right and down."""
        self.transform(offset=(scalar(dx, "dx"), scalar(dy, "dy")))

    def __cdxml_follow_parent__(self, motion: Transform) -> None:
        """Apply a host's placement to a newly constructed child in sheet points."""
        if self._objects.transaction is None:
            raise RuntimeError("parent motion requires a projection batch")
        target = self._selection(Layout())
        self._gesture(
            target,
            Motion(
                (target.single,),
                motion.origin,
                motion.destination - motion.origin,
                degrees=motion.degrees,
                factor=motion.factor,
                carried=True,
            ),
        )

    @operation
    def transform(
        self,
        *,
        origin: PointInput | None = None,
        degrees: float = 0,
        factor: float = 1,
        offset: PointInput = (0, 0),
        scale_strokes: bool | None = None,
    ) -> None:
        """Turn and scale about the same pivot, then translate, as one gesture.

        The pivot defaults to the selection center. The offset is a vector
        in the editing space. Followers see only the final placement.
        """
        turn = scalar(degrees, "degrees") % 360
        amount = scalar(factor, "factor")
        if amount <= 0:
            raise ValueError("scale factor must be positive")
        delta = xy(offset)
        selection = self._selection(Layout())
        if self._space is not None:
            delta = self._space.transform.vector(delta).cleaned()
        pivot = self._input(selection, origin) if origin is not None else None
        if not turn and amount == 1:
            if delta.x or delta.y:
                self._gesture(selection, Motion(selection.items, delta=delta))
            return
        # Classification needs the authored frame, never the location
        # awaiting a previous gesture in this same transaction.
        with self._fields.layout.model.published():
            pens = stroke_owners(selection.items, scale_strokes) if amount != 1 else ()
        self._gesture(
            selection,
            Motion(
                selection.items,
                pivot,
                delta,
                degrees=turn,
                factor=amount,
                strokes=pens,
            ),
        )

    def rotate(self, degrees: float, *, origin: PointInput | None = None) -> None:
        """Rotate clockwise about a page point, defaulting to the selection pivot."""
        self.transform(origin=origin, degrees=degrees)

    def scale(
        self, factor: float, *, origin: PointInput | None = None, scale_strokes: bool | None = None
    ) -> None:
        """Scale about a page point, defaulting to the selection pivot.

        By default, groups and fragments with authored local axes carry their
        stroke widths. Explicitly enable or disable this for the whole selection.
        """
        self.transform(origin=origin, factor=factor, scale_strokes=scale_strokes)


def _pivot(selection: Selection) -> Vec:
    pivot = selection.pivot()
    if pivot is None:
        raise MutationError("selection has no position to use as a transform origin")
    return pivot
