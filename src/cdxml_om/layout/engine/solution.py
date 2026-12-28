"""Select the fields and references to publish from one completed layout pass."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from cdxml_om._generated.models import CDXMLRoot
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import ComponentCoordinate, Coordinates
from cdxml_om.geometry.coordinates.bindings import BOX, Binding
from cdxml_om.geometry.coordinates.state import Assignment, Control, Field, Source
from cdxml_om.geometry.operations import GeometryEdit
from cdxml_om.geometry.visibility import Scope

from ..plan import Layout
from ..scene import Rule, Scene
from .reflow import Reflow

Explicit = Assignment | tuple[Field, ...]


@dataclass(slots=True)
class Solution:
    """Unpublished writes and their dependencies, valid only for the current pass."""

    writes: list[tuple[Field, Source]]
    invalidated: set[CDXMLElement]
    drivers: set[CDXMLElement]
    motions: set[Scope]

    @classmethod
    def collect(
        cls,
        request: Reflow | None,
        result: Layout | None,
        explicit: Explicit | None,
        edit: GeometryEdit | None,
        inherited: tuple[Scope, ...],
    ) -> Solution:
        """Distinguish authored controls, transformed inputs and derived placements."""
        writes: list[tuple[Field, Source]] = []
        invalidated: set[CDXMLElement] = set()
        invalidated.update(inherited)
        supplied = (
            explicit if isinstance(explicit, tuple) else (() if explicit is None else (explicit,))
        )
        for command in supplied:
            # Logical targets own coordinates, but never prescribe XML spelling.
            # Only direct OM assignments opt in to the codec's canonical spelling.
            source = (
                Source.TRANSFORM if isinstance(command, ComponentCoordinate) else Source.AUTHORED
            )
            writes.append((command, source))
            if request is None or request.geometry_affected:
                invalidated.add(command.owner)
        assigned = {
            (f.owner, f.slot) for f in supplied if isinstance(f, (Control, ComponentCoordinate))
        }
        if request is not None and request.update is not None:
            # Indexed inputs (e.g. run content) have already changed in the
            # candidate tree. They can alter ink without writing any coordinate.
            invalidated.add(request.update.target)
        if request is not None and request.reconnected is not None:
            # Rewiring a shaft changes its graph even when every point is stationary.
            invalidated.add(request.reconnected.bond)
        if request is not None and result is not None:
            controls = request.controls
            inputs: set[tuple[CDXMLElement, Binding]] = (
                {(v.owner, v.slot) for v in controls.changes()}
                if isinstance(controls, Coordinates)
                else set()
            )
            for value in result:
                if (value.owner, value.slot) in assigned:
                    continue
                transformed = (value.owner, value.slot) in inputs
                writes.append((value, Source.TRANSFORM if transformed else Source.DERIVED))
                # A new crop changes the viewport, not the marks on every page.
                if (
                    isinstance(value.owner, CDXMLRoot)
                    and value.slot is BOX
                    and value.value is not None
                ):
                    continue
                invalidated.add(value.owner)

        # An implicit translation already carries local rules with its axes.
        # Only explicit component edits can have stationary followers to pin.
        motions: set[Scope] = (
            {o for o in edit.transforms if isinstance(o, Scope)}
            if edit is not None and not inherited
            else set()
        )
        drivers = {field.owner for field, _ in writes}
        drivers.update(motions)
        if request is not None:
            drivers.update(frame.owner for frame in request.ancestors)
            if request.reconnected is not None:
                drivers.add(request.reconnected.bond)
        if result is not None:
            drivers.update(result.measured)
        return cls(writes, invalidated, drivers, motions)

    def preserved(self, scene: Scene) -> Iterator[tuple[CDXMLElement, Binding, Rule]]:
        """A reference can change while the dependent mark stays in place."""
        updated = {(field.owner, field.property_id) for field, _ in self.writes}
        for item, key, rule in scene.followers(self.drivers, self.motions):
            if not isinstance(key, str) and (item, key.property_id) not in updated:
                yield item, key, rule
