"""Read stored or pending coordinates and project local controls into the page."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import InitVar, dataclass, field
from enum import Enum, auto
from math import hypot
from typing import cast

from cdxml_om._generated.enums import GraphicType, PositioningType
from cdxml_om._generated.models import (
    Arrow,
    BioShape,
    Bond,
    ChemicalProperty,
    Curve,
    GEPPlate,
    Graphic,
    Node,
    ObjectTag,
    Page,
    PlasmidMarker,
    PlasmidRegion,
    TLCPlate,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement

from ..paths import Line
from ..primitives import Vec, bounds, corners, preserve_extent, swap_corners
from .bindings import (
    ANGLE,
    BOTTOM_LEFT,
    BOTTOM_RIGHT,
    BOX,
    CELL,
    CENTER,
    COORDINATES,
    CURVE,
    CURVE_3D,
    FIXED_CAPTION,
    HEAD,
    MAJOR,
    MINOR,
    OFFSET,
    POSITION,
    POSITIONING,
    ROTATION_UNITS_PER_DEGREE,
    TAIL,
    TOP_LEFT,
    TOP_RIGHT,
    TRACKING,
    XYZ,
    Binding,
    Coordinate,
    CoordinateValue,
    Role,
    T,
)


@dataclass(frozen=True, slots=True)
class ComponentCoordinate:
    """One coordinate at the time of reading, including its role for this owner."""

    owner: CDXMLElement
    slot: Binding
    value: CoordinateValue | None
    role: Role = field(init=False)

    view: InitVar[Coordinates | None] = None

    def __post_init__(self, view: Coordinates | None) -> None:
        role = view.role(self.owner, self.slot) if view else self.slot.role(self.owner)
        object.__setattr__(self, "role", role)

    @property
    def name(self) -> str:
        return self.slot.name

    @property
    def property_id(self) -> str:
        return self.slot.property_id


@dataclass(frozen=True, slots=True)
class Axes:
    """Vectors from a component's origin to its major and minor handles."""

    origin: Vec
    major: Vec
    minor: Vec

    def point(self, x: float, y: float) -> Vec:
        return self.origin + self.major * x + self.minor * y

    def perpendicular(self) -> Axes:
        """The major handle sets rotation. The other supplies a length."""
        normal = self.major.unit(tolerance=0).right()
        return Axes(self.origin, self.major, normal * self.minor.length)

    @property
    def box(self) -> BoundingBox:
        # Reflecting an endpoint across a decimal center can leave a tiny
        # residual after an inverse transform. Apply the same cleanup as points.
        raw = bounds(self.point(x, y) for x in (-1, 1) for y in (-1, 1))
        a, b = corners(raw)
        low, high = a.cleaned(), b.cleaned()
        return preserve_extent(raw, BoundingBox(low.x, low.y, high.x, high.y))

    @property
    def ellipse_box(self) -> BoundingBox:
        radius = Vec(hypot(self.major.x, self.minor.x), hypot(self.major.y, self.minor.y))
        return bounds((self.origin - radius, self.origin + radius))


class PairOrder(Enum):
    CORNERS = auto()
    MAJOR_CENTER = auto()
    CENTER_MAJOR = auto()


@dataclass(frozen=True, slots=True)
class Handles:
    """Keep the saved convention when an axis edit moves one endpoint."""

    order: PairOrder
    reverse_x: bool = False
    reverse_y: bool = False

    @classmethod
    def from_box(cls, box: BoundingBox) -> Handles:
        return cls(PairOrder.CORNERS, box.left > box.right, box.top > box.bottom)

    def project(self, axes: Axes, box: BoundingBox) -> BoundingBox:
        if self.order is PairOrder.CORNERS:
            return swap_corners(box, self.reverse_x, self.reverse_y)
        major, center = axes.origin + axes.major, axes.origin
        a, b = (major, center) if self.order is PairOrder.MAJOR_CENTER else (center, major)
        return BoundingBox(a.x, a.y, b.x, b.y)


@dataclass(frozen=True, slots=True)
class Quadrilateral:
    top_left: Vec
    top_right: Vec
    bottom_right: Vec
    bottom_left: Vec

    @property
    def points(self) -> tuple[Vec, Vec, Vec, Vec]:
        return self.top_left, self.top_right, self.bottom_right, self.bottom_left

    @property
    def box(self) -> BoundingBox:
        return bounds(self.points)


Projection = Callable[[CDXMLElement, Binding, CoordinateValue], CoordinateValue | None]


class Coordinates:
    """Read-only view. The editor can overlay a single plan on the live OM."""

    def __init__(
        self,
        changes: Mapping[tuple[CDXMLElement, Binding], ComponentCoordinate] | None = None,
        *,
        projection: Projection | None = None,
    ) -> None:
        self._changes = changes
        self.projection = projection

    def changes(self) -> Iterator[ComponentCoordinate]:
        """Pending controls, including dimensions, in first-write order."""
        if self._changes:
            for change in self._changes.values():
                if change.slot is BOX:
                    # Additional controls can turn a placement into a derived box.
                    yield ComponentCoordinate(change.owner, BOX, change.value, self)
                else:
                    yield change

    def difference(self, before: Coordinates) -> Iterator[ComponentCoordinate]:
        """Only this gesture's changes, including reversions to stored values."""
        if not before._changes:
            yield from self.changes()
            return
        for change in self.changes():
            old = before._changes.get((change.owner, change.slot))
            if old is None or old.value != change.value:
                yield change
        for item, slot in before._changes:
            if not self._changes or (item, slot) not in self._changes:
                yield ComponentCoordinate(item, slot, slot.read(item), self)

    def get(self, item: CDXMLElement, slot: Coordinate[T]) -> T | None:
        # Slot identity fixes the decoded type of every proposal for this field.
        return cast(T | None, self.value(item, cast(Binding, slot)))

    def value(self, item: CDXMLElement, slot: Binding) -> CoordinateValue | None:
        """Read a dynamically selected dependency through this same trial view."""
        if self._changes and (record := self._changes.get((item, slot))):
            return record.value
        value = slot.read(item)
        if self.projection is not None and value is not None:
            return self.projection(item, slot, value)
        return value

    def present(self, item: CDXMLElement, slot: Binding) -> bool:
        if self._changes and (change := self._changes.get((item, slot))):
            return change.value is not None
        return slot.explicit(item)

    def role(self, item: CDXMLElement, slot: Binding = BOX) -> Role:
        """Infer meaning from the same controls that will be measured."""
        return slot.role(item, self.present)

    def rotation(self, item: CDXMLElement) -> float:
        """Clockwise degrees from the same view as the component's position."""
        return (self.get(item, ANGLE) or 0) / ROTATION_UNITS_PER_DEGREE

    def anchor(self, item: CDXMLElement) -> Point2D | None:
        """Prefer the drawing point. Project spatial-only atoms without authoring p."""
        position = self.get(item, POSITION)
        if position is None and isinstance(item, Node) and (point := self.get(item, XYZ)):
            return Point2D(point.x, point.y)
        return position

    def box(self, item: CDXMLElement) -> BoundingBox | None:
        return self.get(item, BOX)

    def bond_center(self, bond: Bond) -> Vec | None:
        a, b = self.anchor(bond.begin), self.anchor(bond.end)
        return (Vec.of(a) + Vec.of(b)) * 0.5 if a and b else None

    def positioning(self, item: ObjectTag | PlasmidMarker | ChemicalProperty) -> PositioningType:
        # Clearing the attribute restores its schema default.
        return self.get(item, POSITIONING) or PositioningType.AUTO

    def tracks(self, tag: ObjectTag | PlasmidMarker) -> bool:
        if isinstance(tag, PlasmidMarker):
            return self.positioning(tag) is not PositioningType.ABSOLUTE
        return not any(self.value(tag, slot) is value for slot, value in FIXED_CAPTION)

    def automatic(self, tag: ObjectTag) -> bool:
        return self.tracks(tag) and self.positioning(tag) is PositioningType.AUTO

    def offset(self, item: ObjectTag | PlasmidMarker | ChemicalProperty) -> Point2D | None:
        """A saved offset is only a live displacement when relative positioning is active."""
        if self.positioning(item) is not PositioningType.OFFSET:
            return None
        if isinstance(item, ObjectTag) and self.get(item, TRACKING) is False:
            return None
        return self.get(item, OFFSET)

    def axes(self, item: Graphic | Arrow | PlasmidRegion | BioShape) -> Axes | None:
        center = self.get(item, XYZ if isinstance(item, BioShape) else CENTER)
        major, minor = self.get(item, MAJOR), self.get(item, MINOR)
        if center is None or major is None or minor is None:
            return None
        origin = Vec.of(center)
        return Axes(origin, Vec.of(major) - origin, Vec.of(minor) - origin)

    def handles(self, graphic: Graphic) -> Handles | None:
        box = self.box(graphic)
        if box is None or self.role(graphic) is not Role.HANDLES:
            return None
        if graphic.graphic_type is GraphicType.OVAL and (axes := self.axes(graphic)):
            # ChemDraw can store one radius as a directed pair, even on an ellipse.
            # Capture this before an axis changes and its old endpoint is lost.
            a, b = corners(box)
            end = axes.origin + axes.major
            if (a - end).length < 0.01 and (b - axes.origin).length < 0.01:
                return Handles(PairOrder.MAJOR_CENTER)
            if (b - end).length < 0.01 and (a - axes.origin).length < 0.01:
                return Handles(PairOrder.CENTER_MAJOR)
        return Handles.from_box(box)

    def endpoints(self, item: Arrow | Graphic | PlasmidRegion) -> Line | None:
        head, tail = self.get(item, HEAD), self.get(item, TAIL)
        return Line(Vec.of(tail), Vec.of(head)) if head and tail else None

    def curve(self, item: Curve) -> tuple[Vec, ...]:
        return tuple(Vec.of(p) for p in self.get(item, CURVE) or self.get(item, CURVE_3D) or ())

    def plate(self, item: TLCPlate | GEPPlate) -> Quadrilateral | None:
        a, b = self.get(item, TOP_LEFT), self.get(item, TOP_RIGHT)
        c, d = self.get(item, BOTTOM_RIGHT), self.get(item, BOTTOM_LEFT)
        if a and b and c and d:
            return Quadrilateral(Vec.of(a), Vec.of(b), Vec.of(c), Vec.of(d))
        if box := self.box(item):
            p, q = corners(bounds(corners(box)))
            return Quadrilateral(p, Vec(q.x, p.y), q, Vec(p.x, q.y))
        return None

    def cell(self, item: Page) -> BoundingBox | None:
        return self.get(item, CELL) or self.box(item)

    def of(self, item: CDXMLElement) -> Iterator[ComponentCoordinate]:
        for slot in COORDINATES:
            if isinstance(item, slot.owners):
                # Enumerating the closed union erases the individual slot type.
                value = self.get(item, cast(Coordinate[CoordinateValue], slot))
                yield ComponentCoordinate(item, slot, value, self)


class _Inputs(Coordinates):
    """Only authored controls, including queued assignments, for edit preflight."""

    def value(self, item: CDXMLElement, slot: Binding) -> CoordinateValue | None:
        return slot.input(item)

    def present(self, item: CDXMLElement, slot: Binding) -> bool:
        return slot.input(item) is not None


INPUTS = _Inputs()
STORED = Coordinates()


def coordinates_of(item: CDXMLElement) -> tuple[ComponentCoordinate, ...]:
    """Inspect the typed component coordinates without drawing or mutating the document."""
    return tuple(STORED.of(item))
