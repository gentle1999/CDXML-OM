"""Local data of a composite drawing and its unexposed parts.

These records hold values and logical references only. A subdrawing such as a
table cell defines its own plane. Its page placement belongs to the outer one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple, TypeAlias

from cdxml_om.core.handles import LiveHandle

from .appearance import Value

if TYPE_CHECKING:
    from .coordinates import Point, Space, Units
    from .structure import Bond


class Vertex(NamedTuple):
    x_cm: float
    y_cm: float
    depth_cm: float | None = None


@dataclass(frozen=True, slots=True)
class Path:
    vertices: tuple[Vertex, ...]


@dataclass(frozen=True, slots=True)
class Corners:
    first: Vertex
    last: Vertex


class PartKey:
    """Identity shared by a logical part and its incoming references. No document ID."""

    __slots__ = ()


class Member(Enum):
    """Stable subdivisions of a logical object with multiple native identities."""

    RAIL = auto()
    HALF = auto()
    SEGMENT = auto()
    CAPTION = auto()
    GROUP = auto()
    VERTEX = auto()
    EDGE = auto()
    REACTION_STEP = auto()


class Address(NamedTuple):
    role: Member
    ordinal: int


@dataclass(frozen=True, slots=True)
class Target:
    owner: Space | Bond | PartKey
    address: Address | None = None


@dataclass(frozen=True, slots=True)
class Links:
    targets: tuple[Target | None, ...]


@dataclass(frozen=True, slots=True)
class Association:
    """A relation between logical parts represented by different adapters."""

    source: Target
    field: str
    value: Target | Links


class CrossingRows(LiveHandle):
    """Ordered logical slots, with direct lookup of both directions for an edited edge."""

    def __init__(self, units: Units) -> None:
        self._units = units
        self._rows: dict[Target, tuple[Target, ...]] = {}
        self._peers: dict[Target, dict[Target, bool]] = {}

    @property
    def rows(self) -> Mapping[Target, tuple[Target, ...]]:
        return MappingProxyType(self._rows)

    def record(self, edge: Target, targets: tuple[Target, ...]) -> None:
        self._units.__cdxml_require_import__()
        if edge in self._rows:
            raise ValueError("each edge has only one original crossing row")
        self._rows[edge] = targets
        for peer in targets:
            self._peers.setdefault(edge, {})[peer] = True
            self._peers.setdefault(peer, {}).setdefault(edge, False)

    def peers(self, edge: Target) -> tuple[Target, ...]:
        return tuple(self._peers.get(edge, ()))

    def directions(self, first: Target, second: Target) -> tuple[bool, bool]:
        return (
            self._peers.get(first, {}).get(second, False),
            self._peers.get(second, {}).get(first, False),
        )


@dataclass(frozen=True, slots=True)
class Angle:
    degrees: float


Parameter: TypeAlias = (
    Value
    | Vertex
    | Corners
    | Path
    | Angle
    | Target
    | Links
    | bytes
    | tuple[int, ...]
    | tuple[float, ...]
)


@dataclass(frozen=True, slots=True)
class Part:
    """One typed component with a stable local origin and ordered children."""

    kind: str
    fields: tuple[tuple[str, Parameter], ...]
    children: tuple[Part, ...]
    identity: PartKey | None = None


@dataclass(frozen=True, slots=True)
class Illustration:
    """Local, editable placement of a composite at its intrinsic size and orientation."""

    body: Part
    angle: float
    zoom: float


@dataclass(frozen=True, slots=True)
class Sector:
    """The directed bonds bounding an upright label's original sector."""

    rays: tuple[tuple[Target, Point], ...]
    sides: tuple[tuple[int, int] | None, ...]
    reserved: frozenset[int]


@dataclass(frozen=True, slots=True)
class Track:
    """An upright label's distance is relative to this bond's outer track."""

    normal: Point
    gap_cm: float


@dataclass(frozen=True, slots=True)
class BodyAnchor:
    """An offset tag follows the centre of its host's ink in the local frame."""

    center_cm: Point


@dataclass(frozen=True, slots=True)
class Decoration:
    """Attached drawing or reference-based part stored separately from its driver."""

    parent: Space | Bond
    driver: Space | Bond
    picture: Illustration
    attachment: Sector | Track | BodyAnchor | None = None
    centered: bool = False
    address: Address | None = None
    # Number of preceding surface children. Equal Z values use sibling order.
    slot: int | None = None
