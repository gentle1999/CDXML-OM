"""Spatial dependencies of an explicit crossing read on pending vertices."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import TypeAlias

from cdxml_om._generated.models import Bond, Node
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.geometry.coordinates.bindings import POSITION, XYZ
from cdxml_om.geometry.coordinates.state import Control, ControlKey, Field
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.primitives import Vec, bounds, corners
from cdxml_om.geometry.structure.crossings import incoming_crossings
from cdxml_om.geometry.structure.spatial import BondIndex
from cdxml_om.geometry.visibility import Scope

from .history import Operation, Projection, Request

_Values: TypeAlias = dict[ControlKey, Field]
_Project: TypeAlias = Callable[[Request, _Values], Projection]
_Sweep: TypeAlias = Callable[[list[Request]], dict[Request, tuple[Point2D, Operation | None]]]


def _span(
    bond: Bond, drawing: Drawing, proposed: dict[Node, list[Vec] | None]
) -> BoundingBox | None:
    points: list[Vec] = []
    try:
        for vertex in (bond.begin, bond.end):
            anchor = drawing.coords.anchor(vertex)
            if anchor is None or (moves := proposed.get(vertex, [])) is None:
                return None
            points.append(Vec.of(anchor))
            points.extend(moves)
    except (CodecError, ReferenceResolutionError):
        # The requested write may itself repair the imported coordinate.
        return None
    return bounds(points)


class _Preview:
    """Swept extents of pending strokes on one host, independent of published ink.

    Keep only the predicted values for the next writer of a control. These
    values never enter a Request, a component input or the published drawing.
    Explicit references are looked up live, including one-way links published
    by a cold page.
    """

    def __init__(self, scope: Scope) -> None:
        self.scope = scope
        self.pending: dict[int, tuple[Request, tuple[Node, ...]]] = {}
        self.drivers: dict[int, set[Bond]] = {}
        self._predicted: dict[int, _Values] = {}
        self._deferred: dict[int, Operation] = {}
        self._counts: Counter[Bond] = Counter()
        self._spans: dict[Bond, BoundingBox | None] = {}
        self._uncertain: set[Bond] = set()
        self._index = BondIndex()

    def _predict(self, request: Request, project: _Project) -> _Values:
        """Use exactly the predecessor values of this gesture, never a later control."""
        if request.writes is None:
            return {}
        if request.projection is not None:
            return request.projection.values
        prior: _Values = {}
        for key, previous in request.previous.items():
            if key[1] is XYZ and (trial := self._deferred.pop(previous.order, None)):
                # Swept bounds need only the drawing point. An additional
                # motion can still demand its predecessor's spatial depth.
                origin = replace(previous, command=trial, previous={})
                self._predicted[previous.order] = self._predict(origin, project)
            if not (value := self._predicted.get(previous.order, {}).get(key)):
                # A driver from another host, or a previously failed prediction,
                # needs a normal ordered solve. Its old point cannot substitute.
                return {}
            prior[key] = value
        try:
            return project(request, prior).values
        except (CodecError, MutationError, ReferenceResolutionError):
            # Only ordered publication may reject a logical edit and unwind
            # its dependency closure or poison a transaction.
            return {}

    def extend(
        self,
        moving: Iterable[tuple[Node, Request]],
        incident: Callable[[Node], Iterable[Bond]],
        drawing: Drawing,
        project: _Project,
        sweep: _Sweep,
    ) -> None:
        """Project only newly queued vertices and grow their incident swept boxes."""
        touching: dict[Node, tuple[Bond, ...]] = {}
        drivers: dict[Request, set[Node]] = {}
        for node, request in moving:
            if node not in touching:
                touching[node] = tuple(bond for bond in incident(node) if bond.parent is self.scope)
            if touching[node]:
                drivers.setdefault(request, set()).add(node)

        proposed: dict[Node, list[Vec] | None] = {}
        changed: set[Bond] = set()
        ordered = sorted(drivers, key=lambda r: r.order)
        path = sweep(ordered)
        for request in ordered:
            values: _Values
            if request in path:
                (atom,) = drivers[request]
                anchor, command = path[request]
                values = {(atom, POSITION): Control(atom, POSITION, anchor)}
                if command is not None:
                    self._deferred[request.order] = command
            else:
                values = self._predict(request, project)
            self._predicted[request.order] = values
            bonds = self.drivers.setdefault(request.order, set())
            for node in drivers[request]:
                bonds.update(touching[node])
                points = proposed.setdefault(node, [])
                point = values.get((node, POSITION)) or values.get((node, XYZ))
                if points is not None and point and isinstance(point.value, (Point2D, Point3D)):
                    points.append(Vec(point.value.x, point.value.y))
                else:
                    proposed[node] = None
            self._counts.update(bonds)
            changed.update(bonds)
        for bond in changed:
            if bond in self._uncertain:
                continue
            box = _span(bond, drawing, proposed)
            if (old := self._spans.get(bond)) is not None:
                self._index.remove(bond, *corners(old))
                if box is not None:
                    box = bounds([*corners(old), *corners(box)])
            self._spans[bond] = box
            if box is None:
                self._uncertain.add(bond)
            else:
                self._index.add(bond, *corners(box))

    def __bool__(self) -> bool:
        return bool(self._spans or self.pending)

    def retire(self, order: int) -> None:
        """A shared stroke still covers the published prefix of its trajectory."""
        self.pending.pop(order, None)
        self._predicted.pop(order, None)
        self._deferred.pop(order, None)
        for bond in self.drivers.pop(order, ()):
            self._counts[bond] -= 1
            if self._counts[bond]:
                continue
            del self._counts[bond]
            if (box := self._spans.pop(bond)) is not None:
                self._index.remove(bond, *corners(box))
            self._uncertain.discard(bond)

    def inputs(self, target: Bond, drawing: Drawing, original: Iterable[Bond]) -> set[Bond]:
        selected = {target}
        if not self._spans:
            return selected
        current = self._spans[target] if target in self._spans else _span(target, drawing, {})
        if current is None:
            return selected.union(self._spans)
        linked = set(incoming_crossings(target))
        linked.update(original)
        try:
            linked.update(other for other in target.crossing_bonds if isinstance(other, Bond))
        except (CodecError, ReferenceResolutionError):
            # A dangling reference cannot conceal another valid outgoing edge.
            linked.update(other for other in self._spans if target in incoming_crossings(other))
        selected.update(other for other in linked if other in self._spans)
        selected.update(self._uncertain)
        for other in self._index.candidates(*corners(current), self._spans):
            box = self._spans[other]
            if box is not None and (
                current.left <= box.right
                and current.right >= box.left
                and current.top <= box.bottom
                and current.bottom >= box.top
            ):
                selected.add(other)
        return selected


class CrossingPreviews:
    """The current queue's spatial index, keyed by host and writer revision."""

    def __init__(self) -> None:
        self.domains: dict[Scope, _Preview] = {}
        self._by_writer: dict[int, list[_Preview]] = {}

    def clear(self) -> None:
        self.domains.clear()
        self._by_writer.clear()

    def add(self, preview: _Preview) -> None:
        self.domains[preview.scope] = preview
        for order in preview.drivers:
            self._by_writer.setdefault(order, []).append(preview)

    def append(self, scope: Scope, request: Request, nodes: tuple[Node, ...]) -> None:
        """Delay even a local prediction until the next read of this same host."""
        if preview := self.domains.get(scope):
            preview.pending[request.order] = request, nodes
            self._by_writer.setdefault(request.order, []).append(preview)

    def retire(self, request: Request) -> None:
        if not self.domains:
            return
        if not request.writes or any(
            not isinstance(item, Node) or slot not in (POSITION, XYZ)
            for item, slot in request.writes
        ):
            # A change of geometry mode, inherited frame or shared style can
            # invalidate predictions beyond the explicitly moved vertices.
            self.clear()
            return
        for preview in self._by_writer.pop(request.order, ()):
            preview.retire(request.order)
            if not preview:
                del self.domains[preview.scope]


def crossing_inputs(
    target: Bond,
    moving: Callable[[Scope], Iterable[tuple[Node, Request]]],
    incident: Callable[[Node], Iterable[Bond]],
    drawing: Drawing,
    project: _Project,
    original: Iterable[Bond],
    *,
    previews: CrossingPreviews,
    sweep: _Sweep,
) -> set[Bond]:
    """Select only potential contacts and existing links, including one-way links."""
    host = target.parent
    assert isinstance(host, Scope)
    if (preview := previews.domains.get(host)) is None:
        preview = _Preview(host)
        preview.extend(moving(host), incident, drawing, project, sweep)
        if preview:
            previews.add(preview)
    elif preview.pending:
        added = ((node, request) for request, nodes in preview.pending.values() for node in nodes)
        try:
            preview.extend(added, incident, drawing, project, sweep)
            preview.pending.clear()
        except BaseException:
            previews.clear()
            raise
    return preview.inputs(target, drawing, original)
