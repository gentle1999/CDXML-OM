"""Canvas lengths are centimetres. Only the OM adapter uses CDXML points."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from math import cos, isclose, isfinite, radians, remainder, sin
from typing import TYPE_CHECKING, Protocol, TypeAlias, TypeVar, cast

from cdxml_om.core.geometry import quarter_turn
from cdxml_om.core.handles import LiveHandle

from .appearance import Presentation
from .changes import Change, Control, Journal, PendingChanges, edit

if TYPE_CHECKING:
    from collections.abc import Iterator

    from . import StyleSheet
    from .chemistry import AtomText, SequenceDrawing
    from .importers.model import Depiction
    from .structure import Atom, Molecule
    from .stylesheet import StyleSettings

T = TypeVar("T")
Point: TypeAlias = tuple[float, float]
ORIGIN: Point = (0.0, 0.0)


def number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError("expected a finite real number")
    return float(value)


def positive(value: float) -> float:
    if number(value) <= 0:
        raise ValueError("expected a positive length or scale")
    return float(value)


class Unit(StrEnum):
    CM = "cm"
    MM = "mm"
    IN = "in"
    PT = "pt"

    @property
    def centimetres(self) -> float:
        return {Unit.CM: 1.0, Unit.MM: 0.1, Unit.IN: 2.54, Unit.PT: 2.54 / 72}[self]

    def convert(self, value: float, to: Unit | str) -> float:
        return number(number(value) * self.centimetres / Unit(to).centimetres)


class Measurements(Protocol):
    """Measure logical content before any native fields have been materialized."""

    def text_advance(self, value: str, size: float, font: str, face: int, /) -> float: ...

    def attached_formula(self, atom: Atom, /, *, check: bool = True) -> AtomText | None: ...

    def molecule_bounds(
        self, molecule: Molecule, pose: Transform, /
    ) -> tuple[float, float, float, float]: ...


@dataclass(slots=True, repr=False, eq=False)
class Units(LiveHandle):
    """One choice of input/output units shared by all handles of a canvas."""

    _unit: Unit
    _changes: Journal
    _stylesheet: StyleSheet
    select_view: Callable[[Iterator[Depiction], StyleSettings], Depiction | None]
    sequence_drawing: Callable[[str, tuple[str, ...], StyleSettings], SequenceDrawing]
    measure: Measurements
    _pending: PendingChanges = field(init=False)
    _presentation: Presentation | None = field(default=None, init=False)
    _importing: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        self._pending = PendingChanges(self._changes)

    @classmethod
    def from_source(
        cls, initial: Units, stylesheet: StyleSheet, read: Callable[[Units], Presentation]
    ) -> Units:
        """Build every handle against one unit system, then seal the source defaults."""
        units = cls(
            Unit.CM,
            initial._changes,
            stylesheet,
            initial.select_view,
            initial.sequence_drawing,
            initial.measure,
        )
        units._importing = True
        try:
            units._presentation = read(units)
        finally:
            units._importing = False
        return units

    def __cdxml_require_import__(self) -> None:
        """Source-only setters can populate controls only while decoding this canvas."""
        self._changes.check_writable()
        if not self._importing:
            raise RuntimeError("source bindings may only be restored during canvas import")

    @property
    def presentation(self) -> Presentation | None:
        self._changes.check_access()
        return self._presentation

    @property
    def stylesheet(self) -> StyleSheet:
        self._changes.check_access()
        return self._stylesheet

    @property
    def stroke_cm(self) -> float:
        return Unit.PT.convert(self.stylesheet.line_width, Unit.CM)

    @property
    def unit(self) -> Unit:
        return cast(Unit, self._changes.attribute(self, "_unit"))

    @unit.setter
    def unit(self, value: str) -> None:
        with self._changes.operation():
            self._unit = Unit(value)

    @property
    def __cdxml_changes__(self) -> Journal:
        """The editor owns mutations and its publication protocol."""
        return self._changes

    @property
    def changes(self) -> PendingChanges:
        """Inspect pending inputs without sharing the editor's mutable journal."""
        self._changes.check_access()
        return self._pending

    def length(self, value: float) -> float:
        return self.unit.convert(value, Unit.CM)

    def read_length(self, cm: float) -> float:
        return Unit.CM.convert(cm, self.unit)

    def point(self, value: Point) -> Point:
        x, y = value
        unit = self.unit
        return unit.convert(x, Unit.CM), unit.convert(y, Unit.CM)

    def read(self, point: Point) -> Point:
        x, y = point
        unit = self.unit
        return Unit.CM.convert(x, unit), Unit.CM.convert(y, unit)


def _rotate(p: Point, degrees: float, factor: float) -> Point:
    if (turned := quarter_turn(p[0], p[1], degrees)) is not None:
        return turned[0] * factor, turned[1] * factor
    angle = radians(degrees)
    c, s = cos(angle) * factor, sin(angle) * factor
    return p[0] * c - p[1] * s, p[0] * s + p[1] * c


@dataclass(frozen=True, slots=True)
class Transform:
    """Origin in the parent, clockwise degrees in a y-down frame, uniform scale."""

    origin: Point = ORIGIN
    angle: float = 0
    zoom: float = 1

    def __post_init__(self) -> None:
        # A hand-positioned arrow caption can supply its own baseline.
        object.__setattr__(self, "origin", tuple(self.origin))

    def apply(self, point: Point) -> Point:
        x, y = _rotate(point, self.angle, self.zoom)
        return self.origin[0] + x, self.origin[1] + y

    def span(self, length: float) -> tuple[Point, Point]:
        return self.apply((-length / 2, 0)), self.apply((length / 2, 0))

    def inverse(self, point: Point) -> Point:
        shift = point[0] - self.origin[0], point[1] - self.origin[1]
        return _rotate(shift, -self.angle, 1 / self.zoom)

    def relative_to(self, parent: Transform) -> Transform:
        """Express this pose in another frame without projecting to a page field."""
        return Transform(
            parent.inverse(self.origin),
            (self.angle - parent.angle) % 360,
            positive(self.zoom / parent.zoom),
        )

    def same_zoom(self, other: Transform) -> bool:
        """Allow only round-off from composing or undoing a change of frame."""
        return isclose(self.zoom, other.zoom, rel_tol=2e-15)

    def compose(self, child: Transform) -> Transform:
        return Transform(
            self.apply(child.origin),
            (self.angle + child.angle) % 360,
            positive(self.zoom * child.zoom),
        )


@dataclass(slots=True)
class RelativeFrame:
    """A cross-branch attachment stored as an offset in the driver's axes."""

    member: Space
    driver: Space
    storage: Space
    offset: Transform

    @property
    def local(self) -> Transform:
        return self.driver.world.compose(self.offset).relative_to(self.storage.world)

    def carry(self, plane: Transform) -> None:
        # Independently moving the symbol's group edits the attachment offset.
        # A motion above the common ancestor never reaches this method.
        self.offset = self.storage.world.compose(plane).relative_to(self.driver.world)


class Space(LiveHandle):
    """A stable local frame. No world positions are stored on its children."""

    __cdxml_copy_hint__ = "Use Canvas.from_document(canvas.to_document()) and find the item there."
    _discarded = False

    def __init__(self, units: Units, parent: Space | None, at: Point = ORIGIN) -> None:
        if parent is not None:
            parent.check_active()
        units.__cdxml_changes__.created(self)
        self._units = units
        self._parent = parent
        self._local = Transform(units.point(at))
        self._sheet: Space = parent.sheet if parent is not None else self
        # A reusable definition lives in its own plane but remains part of
        # the enclosing sheet for editing and for its expanded page preview.
        self._definition: Space | None = parent.definition if parent is not None else None
        self._depth: int = 0 if parent is None else parent.depth + 1

    def __getattribute__(self, name: str) -> object:
        # Guard both the stored controls used by pre-bound methods and the
        # whole property assembling a result from several live objects.
        if name.startswith("__"):
            return object.__getattribute__(self, name)
        return object.__getattribute__(self, "_units").__cdxml_changes__.attribute(self, name)

    @property
    def sheet(self) -> Space:
        return self._sheet

    @property
    def depth(self) -> int:
        return self._depth

    @property
    def definition(self) -> Space | None:
        return self._definition

    @property
    def units(self) -> Units:
        return self._units

    @property
    def parent(self) -> Space | None:
        return self._parent

    @property
    def local(self) -> Transform:
        return self.placement(self._local)

    def placement(self, pose: Transform) -> Transform:
        """Resolve a local control in its storage frame, including external attachments."""
        return pose

    def previous_placement(self, change: Change) -> Transform | None:
        """The last directly controlled pose in the current parent frame."""
        return self.placement(change.pose) if change.pose is not None else None

    @edit
    def retain_frame(self) -> None:
        """A dependent glyph or marker needs this frame's initial orientation."""
        self._units.__cdxml_changes__.retain_frame(self)

    @property
    def reference_world(self) -> Transform:
        """Compose an undeformed reference from only the relevant local controls."""
        pose = self._units.__cdxml_changes__.reference_pose(self) or self._local
        return self._parent.reference_world.compose(pose) if self._parent else pose

    def _original(self, key: Control, current: T) -> T:
        """The first value recorded by this component's setter in the current edit."""
        change = self._units.__cdxml_changes__.change(self)
        return cast(T, change.before[key]) if change and key in change else current

    def _input_length(self, key: Control, value: float) -> float:
        """A getter round trip can cost an ulp even before a frame transform."""
        cm = self._units.length(value)
        original = self._original(key, cm)
        return original if self._units.read_length(original) == value else cm

    def _same_length(self, before: float, after: float) -> bool:
        """Absorb round-off when reassigning a length recovered through rotated axes."""
        return before == after or abs(before - after) * self.world.zoom < 1e-10

    def _same_vector(self, before: Point, after: Point) -> bool:
        return self._same_length(before[0], after[0]) and self._same_length(before[1], after[1])

    def check_active(self) -> None:
        """A handle created in a rolled-back transaction cannot be rebound by accident."""
        if self._discarded:
            raise RuntimeError("this component belongs to a rolled-back transaction")

    def _adopt(self, child: Space) -> None:
        """Move a leaf into these axes while keeping its current pose on this sheet."""
        self.check_active()
        local = child.world.relative_to(self.world)
        child._record(Control.ATTACH, child.parent, self)
        child._parent = self
        child._depth = self.depth + 1
        child._local = local

    def _record(self, key: Control, previous: object, value: object) -> None:
        self.check_active()
        self._units.__cdxml_changes__.record(self, key, previous, value)

    def _append(self, previous_length: int, key: Control = Control.CHILDREN) -> None:
        self._record(key, previous_length, previous_length + 1)

    @property
    def world(self) -> Transform:
        return self._parent.world.compose(self.local) if self._parent else self.local

    def to_page(self, point: Point) -> Point:
        units = self._units
        with units.__cdxml_changes__.reading():
            return units.read(self.world.apply(units.point(point)))

    def from_page(self, point: Point) -> Point:
        units = self._units
        with units.__cdxml_changes__.reading():
            return units.read(self.world.inverse(units.point(point)))


class Placed(Space):
    """A component positioned in its parent's logical coordinates."""

    def __init__(self, parent: Space, at: Point) -> None:
        super().__init__(parent._units, parent, at)

    @property
    def position(self) -> Point:
        return self._units.read(self.local.origin)

    @position.setter
    @edit
    def position(self, at: Point) -> None:
        self.move_to(at)

    @property
    def page_position(self) -> Point:
        return self.to_page(ORIGIN)

    @page_position.setter
    @edit
    def page_position(self, at: Point) -> None:
        if self._parent is None:
            raise ValueError("a placed object needs a parent")
        self.move_to(self._parent.from_page(at))

    @edit
    def move_to(self, at: Point) -> None:
        current = self.local
        self._set_pose(Transform(self._units.point(at), current.angle, current.zoom))

    def _set_pose(self, pose: Transform) -> None:
        # An inverse operation or the round trip through a rotated parent can
        # leave a few floating-point bits. Restore the exact journal baseline.
        change = self.units.__cdxml_changes__.change(self)
        baseline = change.pose if change and Control.ATTACH not in change else None
        for initial in (baseline or self._local, self.units.__cdxml_changes__.reference_pose(self)):
            if (
                initial is not None
                and abs(remainder(pose.angle - initial.angle, 360)) < 1e-12
                and pose.same_zoom(initial)
                and self.parent is not None
                and self.parent._same_vector(initial.origin, pose.origin)
            ):
                pose = initial
                break
        changes = self.units.__cdxml_changes__
        attachments = changes.before_motion(self)
        self._record(Control.POSE, self._local, pose)
        self._local = pose
        for link, plane, carry in attachments:
            if carry:
                link.carry(plane)
            else:
                changes.record(link.member, Control.OFFSET, plane, link.local)

    @edit
    def translate(self, dx: float, dy: float) -> None:
        x, y = self.position
        self.move_to((x + number(dx), y + number(dy)))

    def _around(self, angle: float, factor: float, origin: Point | None) -> None:
        pose = self.local
        pivot = pose.origin if origin is None else self._units.point(origin)
        offset = pose.origin[0] - pivot[0], pose.origin[1] - pivot[1]
        x, y = _rotate(offset, angle, factor)
        self._set_pose(
            Transform(
                (number(x + pivot[0]), number(y + pivot[1])),
                (angle + pose.angle) % 360,
                positive(pose.zoom * factor),
            )
        )

    @edit
    def rotate(self, degrees: float, *, origin: Point | None = None) -> None:
        self._around(number(degrees) % 360, 1, origin)

    @edit
    def scale(self, factor: float, *, origin: Point | None = None) -> None:
        self._around(0, positive(factor), origin)


class Painted(Placed):
    """A drawing command with a stacking position, independent of its container."""

    def __init__(self, parent: Space, at: Point, *, layer: int | None = None) -> None:
        super().__init__(parent, at)
        self._layer = self._units.__cdxml_changes__.draw() if layer is None else layer

    @property
    def layer(self) -> int:
        """Order of logical commands. Existing marks keep their original native order."""
        return self._layer
