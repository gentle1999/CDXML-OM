"""Writable geometry for a single edit, without an XML or rendering dependency."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from math import isfinite
from typing import cast

from cdxml_om._generated.models import CDXMLRoot
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from .bindings import BOX, Binding, Coordinate, CoordinateValue, Role, T
from .view import ComponentCoordinate, Coordinates


def finite(value: CoordinateValue | None) -> bool:
    if isinstance(value, Point2D):
        return isfinite(value.x) and isfinite(value.y)
    if isinstance(value, Point3D):
        return isfinite(value.x) and isfinite(value.y) and isfinite(value.z)
    if isinstance(value, BoundingBox):
        return all(map(isfinite, (value.left, value.top, value.right, value.bottom)))
    if isinstance(value, tuple):
        return all(finite(point) for point in value)
    return not isinstance(value, float) or isfinite(value)


class GeometryModel(Coordinates):
    """Overlay typed controls and derived placements on the same OM coordinate view.

    Assignments replace earlier proposals for that slot. Restoring its stored value
    cancels the proposal. Only the document's editor can publish these changes.
    """

    def __init__(
        self,
        invalidate: Callable[[CDXMLElement], None] | None = None,
        *,
        source: Coordinates | None = None,
    ) -> None:
        # A fork shares immutable records, never a listener or a mutable change set.
        self._pending: dict[tuple[CDXMLElement, Binding], ComponentCoordinate] = (
            {(c.owner, c.slot): c for c in source.changes()} if source is not None else {}
        )
        super().__init__(self._pending, projection=source.projection if source else None)
        self._invalidate = invalidate

    def __iter__(self) -> Iterator[ComponentCoordinate]:
        return self.changes()

    def pending(self, item: CDXMLElement, slot: Binding) -> bool:
        return (item, slot) in self._pending

    def set(self, item: CDXMLElement, slot: Coordinate[T], value: T | None) -> None:
        # The closed binding union enumerates the possible types of T.
        self.propose(ComponentCoordinate(item, cast(Binding, slot), value, self))

    def propose(self, change: ComponentCoordinate) -> None:
        item, slot = change.owner, change.slot
        if not finite(change.value):
            raise MutationError(f"{slot.name} exceeds the finite coordinate range")
        key = (item, slot)
        stored = slot.read(item)
        prior = self._pending.get(key)
        previous = prior.value if prior else stored
        if change.value == previous:
            return
        if change.value == stored:
            del self._pending[key]
        else:
            self._pending[key] = change
        if isinstance(item, CDXMLRoot) and slot is BOX:
            # A fitted crop does not change a sheet's geometry. Adding or
            # removing the box does switch between draft and saved drawings.
            if (previous is None) == (change.value is None):
                return
        if self._invalidate:
            self._invalidate(item)

    def resize(self, item: CDXMLElement, box: BoundingBox | None) -> None:
        if self.role(item) is not Role.BOUNDS:
            raise ValueError("a placement or control cannot be resized as a derived frame")
        self.set(item, BOX, box)

    def set_handles(self, item: CDXMLElement, box: BoundingBox) -> None:
        if self.role(item) is not Role.HANDLES:
            raise ValueError("expected directed graphic handles")
        self.set(item, BOX, box)
