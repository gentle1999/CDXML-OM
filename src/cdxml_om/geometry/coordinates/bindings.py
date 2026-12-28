"""One definition per coordinate property, bound to generated OM descriptors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Generic, TypeAlias, TypeVar, cast

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated.enums import PositioningType, Side
from cdxml_om._generated.models import (
    AltGroup,
    Arrow,
    Border,
    CDXMLRoot,
    Curve,
    Graphic,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    TemplateGrid,
    Text,
    TextRun,
    TLCPlate,
    TLCSpot,
)
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.fields import FieldDescriptor
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from .._registry import controls_for

CoordinateValue: TypeAlias = (
    Point2D
    | Point3D
    | BoundingBox
    | tuple[Point2D, ...]
    | tuple[Point3D, ...]
    | float
    | Side
    | PositioningType
    | bool
)
T = TypeVar("T", bound=CoordinateValue)


class Writer(Enum):
    """The broadest operation that may change a field, refined by its owner."""

    ASSIGNMENT = auto()  # Only the authored value, even across an enclosing motion.
    GESTURE = auto()  # A motion or handle edit can also write this control.
    LAYOUT = auto()  # Dependent ink or a sibling can also change the value.


class Role(Enum):
    """The same datatype can describe a control, a result or a fixed page."""

    ANCHOR = auto()
    BASELINE = auto()
    AXIS = auto()
    ENDPOINT = auto()
    CURVE = auto()
    CORNER = auto()
    OFFSET = auto()
    BOUNDS = auto()
    HANDLES = auto()
    PLACEMENT = auto()
    SHEET = auto()
    CELL = auto()
    SETTINGS = auto()
    DIMENSION = auto()
    MODE = auto()


def _stored(owner: CDXMLElement, slot: Binding) -> bool:
    return slot.explicit(owner)


@dataclass(frozen=True, slots=True)
class Coordinate(Generic[T]):
    property_id: str
    owners: tuple[type[CDXMLElement], ...]
    default_role: Role
    writer: Writer
    _read: Callable[[CDXMLElement], T | None]
    explicit: Callable[[CDXMLElement], bool]

    @property
    def name(self) -> str:
        return PROPERTY_METADATA[self.property_id].name

    def read(self, owner: CDXMLElement) -> T | None:
        if not isinstance(owner, self.owners):
            raise TypeError(f"{type(owner).__name__} has no coordinate {self.property_id}")
        return self._read(owner)

    def input(self, owner: CDXMLElement) -> T | None:
        """Preflight invariants such as depth count without applying pending motions."""
        if not isinstance(owner, self.owners):
            raise TypeError(f"{type(owner).__name__} has no coordinate {self.property_id}")
        return cast(T | None, owner.document.__cdxml_input__(owner, self.property_id))

    def role(self, owner: CDXMLElement, present: Presence = _stored) -> Role:
        if not isinstance(owner, self.owners):
            raise TypeError(f"{type(owner).__name__} has no coordinate {self.property_id}")
        if self is BOX:
            return controls_for(owner).box_role(present)
        if self is POSITION:
            return controls_for(owner).position_role
        return self.default_role


def _bind(
    field: FieldDescriptor[T | None] | FieldDescriptor[T], role: Role, writer: Writer
) -> Coordinate[T]:
    return Coordinate(
        field.property_id,
        tuple(OBJECT_BY_SPEC_ID[key] for key in PROPERTY_METADATA[field.property_id].owners),
        role,
        writer,
        lambda obj: field.__get__(obj),
        # Presence depends only on descriptor identity, including defaulted fields.
        lambda obj: obj.is_explicit(cast(FieldDescriptor[T | None], field)),
    )


# Field owners and types come from the generated model. Only geometric
# meaning is defined here, once per canonical coordinate property.
POSITION = _bind(Node.position, Role.ANCHOR, Writer.GESTURE)
XYZ = _bind(Node.xyz, Role.ANCHOR, Writer.GESTURE)
CENTER = _bind(Graphic.center_3d, Role.ANCHOR, Writer.GESTURE)
MAJOR = _bind(Graphic.major_axis_end_3d, Role.AXIS, Writer.GESTURE)
MINOR = _bind(Graphic.minor_axis_end_3d, Role.AXIS, Writer.GESTURE)
HEAD = _bind(Arrow.head_3d, Role.ENDPOINT, Writer.GESTURE)
TAIL = _bind(Arrow.tail_3d, Role.ENDPOINT, Writer.GESTURE)
CURVE = _bind(Curve.curve_points, Role.CURVE, Writer.GESTURE)
CURVE_3D = _bind(Curve.curve_points_3d, Role.CURVE, Writer.GESTURE)
TOP_LEFT = _bind(TLCPlate.top_left, Role.CORNER, Writer.GESTURE)
TOP_RIGHT = _bind(TLCPlate.top_right, Role.CORNER, Writer.GESTURE)
BOTTOM_RIGHT = _bind(TLCPlate.bottom_right, Role.CORNER, Writer.GESTURE)
BOTTOM_LEFT = _bind(TLCPlate.bottom_left, Role.CORNER, Writer.GESTURE)
OFFSET = _bind(ObjectTag.positioning_offset, Role.OFFSET, Writer.LAYOUT)
BOX = _bind(Text.bounding_box, Role.PLACEMENT, Writer.LAYOUT)
CELL = _bind(Page.bounds_in_parent, Role.CELL, Writer.GESTURE)
TEXT_FRAME = _bind(AltGroup.text_frame, Role.PLACEMENT, Writer.GESTURE)
GROUP_FRAME = _bind(AltGroup.group_frame, Role.PLACEMENT, Writer.GESTURE)
GRID_EXTENT = _bind(TemplateGrid.extent, Role.SETTINGS, Writer.ASSIGNMENT)
WINDOW_SIZE = _bind(CDXMLRoot.window_size, Role.SETTINGS, Writer.ASSIGNMENT)
WINDOW_POSITION = _bind(CDXMLRoot.window_position, Role.SETTINGS, Writer.ASSIGNMENT)
PRINT_MARGINS = _bind(CDXMLRoot.print_margins, Role.SETTINGS, Writer.ASSIGNMENT)
FIXED_GAP = _bind(CDXMLRoot.fix_in_place_gap, Role.SETTINGS, Writer.ASSIGNMENT)
FIXED_EXTENT = _bind(CDXMLRoot.fix_in_place_extent, Role.SETTINGS, Writer.ASSIGNMENT)

# Dimensions participate in a transform and measurement just like point controls.
# Keep them out of the public coordinate inventory, which enumerates spatial fields.
ROTATION_UNITS_PER_DEGREE = 65_536.0


def rotation_input(degrees: float) -> float | None:
    """Use the same unrounded native angle when inserting or turning a caption."""
    return (degrees % 360) * ROTATION_UNITS_PER_DEGREE or None


ANGLE = _bind(Text.rotation_angle, Role.DIMENSION, Writer.GESTURE)
RUN_SIZE = _bind(TextRun.size, Role.DIMENSION, Writer.GESTURE)
LABEL_SIZE = _bind(Node.label_size, Role.DIMENSION, Writer.ASSIGNMENT)
RADIUS = _bind(PlasmidMap.ring_radius, Role.DIMENSION, Writer.GESTURE)
WIDTH = _bind(TLCSpot.width, Role.DIMENSION, Writer.GESTURE)
HEIGHT = _bind(TLCSpot.height, Role.DIMENSION, Writer.GESTURE)
TAIL_LENGTH = _bind(TLCSpot.tail_value, Role.DIMENSION, Writer.GESTURE)
BORDER_SIDE = _bind(Border.side, Role.MODE, Writer.GESTURE)
POSITIONING = _bind(ObjectTag.positioning_type, Role.MODE, Writer.ASSIGNMENT)
TRACKING = _bind(ObjectTag.tracking, Role.MODE, Writer.ASSIGNMENT)

Binding: TypeAlias = (
    Coordinate[Point2D]
    | Coordinate[Point3D]
    | Coordinate[BoundingBox]
    | Coordinate[tuple[Point2D, ...]]
    | Coordinate[tuple[Point3D, ...]]
    | Coordinate[float]
    | Coordinate[Side]
    | Coordinate[PositioningType]
    | Coordinate[bool]
)
# The raw index and the typed view must agree on which captions stay on the sheet.
FIXED_CAPTION: tuple[tuple[Binding, CoordinateValue], ...] = (
    (TRACKING, False),
    (POSITIONING, PositioningType.ABSOLUTE),
)
Presence: TypeAlias = Callable[[CDXMLElement, Binding], bool]
COORDINATES: tuple[Binding, ...] = (
    POSITION,
    XYZ,
    CENTER,
    MAJOR,
    MINOR,
    HEAD,
    TAIL,
    CURVE,
    CURVE_3D,
    TOP_LEFT,
    TOP_RIGHT,
    BOTTOM_RIGHT,
    BOTTOM_LEFT,
    OFFSET,
    BOX,
    CELL,
    TEXT_FRAME,
    GROUP_FRAME,
    GRID_EXTENT,
    WINDOW_SIZE,
    WINDOW_POSITION,
    PRINT_MARGINS,
    FIXED_GAP,
    FIXED_EXTENT,
)
DIMENSIONS: tuple[Binding, ...] = (
    ANGLE,
    RUN_SIZE,
    LABEL_SIZE,
    RADIUS,
    WIDTH,
    HEIGHT,
    TAIL_LENGTH,
)
MODES: tuple[Binding, ...] = (BORDER_SIDE, POSITIONING, TRACKING)
_BY_FIELD = {
    (owner, key.property_id): key
    for key in (*COORDINATES, *DIMENSIONS, *MODES)
    for owner in key.owners
}


def binding_on(kind: type[CDXMLElement], property_id: str) -> Binding | None:
    """Resolve the same slot before an instance exists, e.g. during construction."""
    return _BY_FIELD.get((kind, property_id))


def binding_for(owner: CDXMLElement, property_id: str) -> Binding | None:
    return binding_on(type(owner), property_id)
