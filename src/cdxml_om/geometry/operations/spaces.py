"""Sheet origins, nesting and explicit coordinate conversions."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite

from cdxml_om._generated.models import Page, Table
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement

from ..coordinates import STORED, Coordinates
from ..coordinates.bindings import BOX, CELL
from ..coordinates.state import ControlKey
from ..primitives import Vec, bounds, corners
from ..visibility import Scope, sheet
from .transform import ZERO, PointInput, Transform, point2, xy


@dataclass(frozen=True, slots=True)
class CoordinateSpace:
    """Frozen local axes in a top-level page or private abbreviation definition."""

    root: Scope
    origin: Point2D
    degrees: float = 0.0
    factor: float = 1.0

    def __post_init__(self) -> None:
        if not isfinite(self.degrees) or not isfinite(self.factor) or self.factor <= 0:
            raise ValueError("expected a finite angle and positive scale")

    @property
    def absolute(self) -> CoordinateSpace:
        """The fixed outer page of this coordinate system."""
        return CoordinateSpace(self.root, Point2D(0, 0))

    @property
    def transform(self) -> Transform:
        return Transform(ZERO, Vec.of(self.origin), self.degrees, self.factor)

    def to_absolute(self, point: PointInput) -> Point2D:
        return point2(self.transform.apply(xy(point)))

    def from_absolute(self, point: PointInput) -> Point2D:
        return point2(self.transform.inverse().apply(xy(point)))

    def at(self, point: PointInput) -> CoordinateSpace:
        return CoordinateSpace(self.root, self.to_absolute(point), self.degrees, self.factor)

    def to(self, target: CoordinateSpace) -> Transform:
        if self.root is not target.root:
            raise MutationError("coordinate spaces belong to different pages or definitions")
        return Transform(
            ZERO,
            target.transform.inverse().apply(Vec.of(self.origin)),
            self.degrees - target.degrees,
            self.factor / target.factor,
        )

    def convert(self, point: PointInput, target: CoordinateSpace) -> Point2D:
        return point2(self.to(target).apply(xy(point)))

    def convert_bounds(self, box: BoundingBox, target: CoordinateSpace) -> BoundingBox:
        """An axis-aligned envelope needs all four corners in rotated axes."""
        return self.to(target).envelope(box)


def _sheets(item: CDXMLElement) -> Iterator[Scope]:
    """An abbreviation ends the chain even when it belongs to a positioned node."""
    current = sheet(item)
    if current is None:
        raise MutationError("geometry requires a drawing page or a fragment")
    yield current
    while isinstance(current, Page) and isinstance(current.parent, Table):
        current = sheet(current.parent)
        if current is None:
            raise MutationError("a table cell requires a parent sheet")
        yield current


def common_sheet(items: Iterable[CDXMLElement]) -> Scope:
    """Use the closest shared sheet for a selection crossing cell boundaries."""
    targets = iter(items)
    chain = tuple(_sheets(next(targets)))
    common = set(chain)
    for item in targets:
        common.intersection_update(_sheets(item))
        if not common:
            raise MutationError("a selection must share one page coordinate space")
    return next(owner for owner in chain if owner in common)


def cell_inputs(items: tuple[CDXMLElement, ...], *, outer: bool) -> Iterator[ControlKey]:
    """Use the cells between each point and the requested coordinate system."""
    if not outer and len(items) == 1:
        return
    shared = None if outer else common_sheet(items)
    for item in items:
        for cell, _ in pairwise(_sheets(item)):
            if cell is shared:
                break
            yield cell, CELL
            yield cell, BOX


def sheet_origin(
    item: CDXMLElement, coords: Coordinates, *, within: Scope | None = None
) -> tuple[Scope, Vec]:
    """Accumulate only the cell origins traversed by this coordinate conversion.

    Subtracting two absolute origins reads unrelated ancestors and loses small
    local displacements when a shared enclosing sheet is far from the page.
    """
    path = _sheets(item)
    current = next(path)
    delta = ZERO
    while current is not within and (parent := next(path, None)) is not None:
        assert isinstance(current, Page)
        placement = coords.cell(current)
        if placement is None:
            raise MutationError("cannot locate a table cell without parent bounds")
        origin, _ = corners(bounds(corners(placement)))
        delta += origin
        current = parent
    if within is not None and current is not within:
        raise MutationError("a selection must share one page coordinate space")
    return current, delta.cleaned()


def page_space(item: CDXMLElement, coords: Coordinates = STORED) -> CoordinateSpace:
    root, origin = sheet_origin(item, coords)
    return CoordinateSpace(root, point2(origin))
