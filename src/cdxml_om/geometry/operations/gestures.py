"""Immutable logical gestures. Only projection needs the previous page placement."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from math import isfinite

from cdxml_om._generated.models import ObjectTag, Page, Table, Text
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.models import CDXMLElement

from ..coordinates import INPUTS
from ..coordinates.bindings import POSITION
from ..coordinates.state import Control, Parameter
from ..primitives import Vec
from ..visibility import Scope
from .changes import GeometryEdit
from .compose import Composition
from .context import FollowerTarget
from .controls import RESTRICTED_ROTATIONS, CurveControls, controls_for
from .pens import PenTarget, scaled_pens
from .relations import ancestors
from .selection import Selection
from .transform import ZERO, Transform, point2


@dataclass(frozen=True, slots=True)
class Gesture(ABC):
    targets: tuple[CDXMLElement, ...]
    companions: tuple[CDXMLElement, ...] = field(default=(), kw_only=True)

    @property
    def drivers(self) -> tuple[CDXMLElement, ...]:
        return self.targets

    @abstractmethod
    def check(self, selection: Selection) -> None:
        """Reject invalid inputs without expanding groups or computing a pivot."""

    def check_pivot(self, selection: Selection) -> None:
        if len(selection.items) != 1:
            return
        item = selection.single
        if isinstance(item, Scope) and not item.__cdxml_has_children__():
            if isinstance(item, Page) or INPUTS.box(item) is None:
                raise MutationError("selection has no position to use as a transform origin")

    @abstractmethod
    def project(self, selection: Selection) -> GeometryEdit:
        """Expand this intent into component controls in the supplied revision."""


class PositionBasis(Enum):
    SHEET = auto()
    ABSOLUTE = auto()
    PARENT = auto()


@dataclass(frozen=True, slots=True)
class _GroupGesture(Gesture):
    """The scope of a motion is fixed when it is queued, including any replay."""

    include_external_vertices: bool = field(default=True, kw_only=True)

    def composition(self, selection: Selection) -> Composition:
        return Composition(
            selection, self.companions, include_external_vertices=self.include_external_vertices
        )


@dataclass(frozen=True, slots=True)
class MoveTo(_GroupGesture):
    destination: Vec
    basis: PositionBasis = PositionBasis.SHEET

    def check(self, selection: Selection) -> None:
        self.check_pivot(selection)
        if len(selection.items) == 1 and isinstance(selection.single, POSITION.owners):
            # A first assignment can supply a previously missing anchor.
            selection.require_control(selection.single)
            return
        for item in selection.items:
            Composition.check_target(selection, item, preflight=True)

    def point(self, selection: Selection) -> Vec:
        """Convert a position request at the moment its dependencies are ready."""
        target = self.destination
        if self.basis is PositionBasis.ABSOLUTE:
            target = Vec.of(selection.space.from_absolute(point2(target)))
        elif self.basis is PositionBasis.PARENT:
            # Only a committed placement owns an undo journal. A projection
            # preview or a coordinate read must leave the reference untouched.
            target = selection.parent_transform(establish=selection.undo).apply(target)
        return target

    def project(self, selection: Selection) -> GeometryEdit:
        return self.composition(selection).place(self.point(selection))


@dataclass(frozen=True, slots=True)
class Endpoint(Gesture):
    head: bool
    destination: Vec

    @property
    def drivers(self) -> tuple[CDXMLElement, ...]:
        return (controls_for(self.targets[0]).endpoint_owner(self.head),)

    def check(self, selection: Selection) -> None:
        item = selection.single
        selection.require_control(item)
        controls_for(item).check_endpoint(selection, self.head)

    def project(self, selection: Selection) -> GeometryEdit:
        return Composition(selection, self.companions).set_endpoint(self.head, self.destination)


@dataclass(frozen=True, slots=True)
class CurvePoints(Gesture):
    points: tuple[Point2D, ...]

    def check(self, selection: Selection) -> None:
        CurveControls(selection.curve).check_points(self.points)

    def project(self, selection: Selection) -> GeometryEdit:
        return Composition(selection, self.companions).set_points(self.points)


@dataclass(frozen=True, slots=True)
class Motion(_GroupGesture):
    """One ordered similarity. A missing pivot means the preceding version's center."""

    origin: Vec | None = ZERO
    delta: Vec = ZERO
    degrees: float = 0
    factor: float = 1
    strokes: tuple[CDXMLElement, ...] = ()
    pen_targets: tuple[PenTarget, ...] = ()
    carried: bool = field(default=False, kw_only=True)
    point_digits: int | None = field(default=None, kw_only=True)

    @property
    def bounded(self) -> bool:
        """Lengths and their squares must be representable during local evaluation."""
        return isfinite(self.delta.dot(self.delta)) and (
            self.origin is None or isfinite(self.origin.dot(self.origin))
        )

    def check(self, selection: Selection) -> None:
        if self.origin is None:
            self.check_pivot(selection)
        # The sheet model uses squared distances as well as lengths.
        if not isfinite(self.factor * self.factor) or not isfinite(1 / self.factor):
            raise MutationError("scale exceeds the finite geometry range")
        if self.carried:
            # A nested caption can inherit its only placement from the parent.
            # No independent anchor or placement permission is required here.
            if not isinstance(selection.single, (ObjectTag, Text)):
                raise MutationError("expected an owned caption")
            return
        for item in selection.items:
            Composition.check_target(selection, item, preflight=True)
            controls_for(item).check_rotation(self.degrees)
        if not self.degrees:
            return
        # Use indexed type lookups, without projecting all descendants or
        # building a molecular graph. Private abbreviation sheets stop traversal.
        containers = {o for o in selection.items if isinstance(o, (Scope, Table))}
        if not containers:
            return
        document = selection.owner.document
        for kind in RESTRICTED_ROTATIONS:
            for part in document.find(kind):
                for parent in ancestors(part):
                    if parent in containers:
                        controls_for(part).check_rotation(self.degrees)
                        break
                    if not isinstance(parent, (Scope, Table)):
                        break

    def translation(self) -> Transform:
        """Use the same point precision when a drag stays on its parent frame."""
        return Transform(destination=self.delta, point_digits=self.point_digits)

    def transform(self, selection: Selection | None = None) -> Transform:
        """An explicit pivot is independent of the current selection geometry."""
        pivot = self.origin
        if pivot is None:
            pivot = selection.pivot() if selection is not None else None
            if pivot is None:
                raise MutationError("selection has no position to use as a transform origin")
        # The pivot itself bypasses Transform.apply's cleanup. Give its
        # displaced destination the same precision as all the other points.
        return Transform(
            pivot,
            pivot.displaced(self.delta),
            self.degrees,
            self.factor,
            point_digits=self.point_digits,
        )

    def project_points(self, selection: Selection) -> GeometryEdit:
        """A molecular point read needs only the selected vertices and their pivot."""
        edit = self.composition(selection).edit
        motion = self.transform(selection)
        for item in selection.items:
            Composition.check_target(selection, item)
            controls_for(item).project_points(edit, selection.local_motion(item, motion))
        return edit

    def project(self, selection: Selection) -> GeometryEdit:
        group = self.composition(selection)
        motion = self.transform(selection)
        if self.carried:
            # Project the branch exactly as a visit from its moving host. A
            # direct selection would edit the displacement of an offset tag.
            group.visit(selection.single, motion)
            edit = group.edit
        else:
            edit = group.transform(motion)
        if self.pen_targets:
            edit.strokes = tuple(
                field for target in self.pen_targets for field in target.assignments()
            )
        elif self.strokes:
            edit.strokes = tuple(scaled_pens(selection, edit, self.strokes))
        return edit


@dataclass(slots=True)
class MotionBatch:
    """Final typed inputs for one connected set of gestures."""

    commands: list[Motion] = field(default_factory=list[Motion])
    parents: dict[int, int] = field(default_factory=dict[int, int])
    controls: list[Control] = field(default_factory=list[Control])
    followers: list[FollowerTarget] = field(default_factory=list[FollowerTarget])
    parameters: list[Parameter] = field(default_factory=list[Parameter])
    # Component declarations also cover direct inputs outside the moving
    # branches. They share the solve, but inherit none of the gestures.
    independent: frozenset[CDXMLElement] = frozenset()
