"""Authored crossing slots and reversible typed projections of the current contacts."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, replace
from typing import cast
from weakref import ReferenceType, ref

from cdxml_om._generated.models import Bond, Node
from cdxml_om.core.geometry import Point2D, Point3D
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.registry.links import LinkIndex
from cdxml_om.geometry.coordinates.bindings import POSITION, XYZ
from cdxml_om.geometry.coordinates.state import Parameter, Source
from cdxml_om.geometry.operations.relations import Reconnection
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.crossings import ordered_crossings, same_shape
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.logical import LogicalGeometry

CROSSINGS = Bond.crossing_bonds.property_id


@dataclass(frozen=True, slots=True)
class _CrossingRow(Parameter):
    """The authored list can contain repeated slots, even for one geometric pair."""

    original: tuple[int, ...] | None


@dataclass(frozen=True, slots=True)
class CrossingEdit:
    bond: Bond
    before: tuple[CDXMLElement, ...]
    after: tuple[CDXMLElement, ...]
    field: _CrossingRow | None


class CrossingHints:
    """Keep dormant original directions separate from live indexed references."""

    def __init__(self, objects: ObjectRegistry, model: LogicalGeometry) -> None:
        self.objects = objects
        self.model = model
        self._hints = LinkIndex()
        self._rewired: dict[Bond, tuple[ReferenceType[Node], ReferenceType[Node]]] = {}

    def clear(self) -> None:
        self._hints.clear()
        self._rewired.clear()

    def retire(self, bond: Bond, undo: ExitStack) -> None:
        if previous := self._rewired.pop(bond, None):
            undo.callback(self._rewired.__setitem__, bond, previous)

    def reconnect(self, edit: Reconnection, undo: ExitStack) -> None:
        """Only the original pair of vertices may restore an authored direction.

        Retain identity through ID changes. A deleted, formerly connected atom
        need not be kept alive for the lifetime of the bond.
        """
        bond = edit.bond
        previous = self._rewired.get(bond)
        if previous is None:
            self._rewired[bond] = ref(edit.begin), ref(edit.end)
            undo.callback(self._rewired.pop, bond, None)
        elif previous[0]() is bond.begin and previous[1]() is bond.end:
            self.retire(bond, undo)

    def projected(self, bond: Bond) -> _CrossingRow | None:
        prior = self.model.scene.get(bond, CROSSINGS)
        return (
            prior.control if prior is not None and isinstance(prior.control, _CrossingRow) else None
        )

    def materializing(self, item: CDXMLElement, key: str, undo: ExitStack) -> None:
        """An explicit relationship write supersedes the previous authored row."""
        if key == CROSSINGS:
            raw = unwrap(item)
            self._hints.preserve(raw, key, undo)
            self._hints.remove_property(raw, key)

    def peers(self, bond: Bond) -> Iterator[Bond]:
        if bond.id is not None:
            for raw, _ in self._hints.incoming(bond.id):
                if isinstance(source := self.objects.wrap(raw), Bond):
                    yield source
        for target in self._hints.outgoing(unwrap(bond)):
            if isinstance(peer := self.objects.by_id(target, Bond), Bond):
                yield peer

    def _original(self, bond: Bond) -> tuple[int, ...] | None:
        if (prior := self.projected(bond)) is not None:
            return prior.original
        targets = bond.crossing_bonds
        if targets or bond.is_explicit(Bond.crossing_bonds):
            return self.objects.reference_ids(targets)
        return None

    def authored(self, graph: Network, one: Bond, other: Bond) -> tuple[bool, bool] | None:
        """Ignore common frame motions. Only a local deformation changes direction."""
        if one in self._rewired or other in self._rewired:
            return None
        inputs = self.model.inputs
        endpoints = one.begin, one.end, other.begin, other.end
        pose = self.model.poses.shared(endpoints)
        points: list[tuple[tuple[float, float], tuple[float, float]]] = []
        current = *graph.segment(one), *graph.segment(other)
        for node, point in zip(endpoints, current, strict=True):
            fact = inputs.get(node, POSITION)
            if fact is None or fact.value is None:
                fact = inputs.get(node, XYZ)
            if fact is None or not isinstance(fact.value, (Point2D, Point3D)):
                return None
            reference = pose.apply(Vec.of(fact.value))
            points.append(((point.x, point.y), (reference.x, reference.y)))
        if not same_shape(points):
            return None
        return other.id in (self._original(one) or ()), one.id in (self._original(other) or ())

    def row(self, bond: Bond, targets: tuple[CDXMLElement, ...]) -> CrossingEdit:
        """Returning to the authored contacts restores even the original XML spelling."""
        before = bond.crossing_bonds
        original = self._original(bond)
        current = self.objects.reference_ids(targets)
        ordered = ordered_crossings(current, original)
        by_id = dict(zip(current, targets, strict=True))
        after = tuple(by_id[key] for key in ordered or ())
        field = (
            None if ordered == original else _CrossingRow(bond, CROSSINGS, after or None, original)
        )
        return CrossingEdit(bond, before, after, field)

    @staticmethod
    def targets(field: Parameter) -> tuple[CDXMLElement, ...]:
        """Projected rows keep typed endpoints until IDs are explicitly requested."""
        return cast(tuple[CDXMLElement, ...] | None, field.value) or ()

    def _remember(self, bond: Bond, ids: tuple[int, ...], undo: ExitStack) -> None:
        raw = unwrap(bond)
        self._hints.preserve(raw, CROSSINGS, undo)
        self._hints.add_targets(raw, CROSSINGS, tuple(dict.fromkeys(ids)))

    def publish(self, change: CrossingEdit, undo: ExitStack) -> None:
        """A return to the original relation also restores the original XML spelling."""
        self.objects.preserve_property(unwrap(change.bond), CROSSINGS, undo)
        if change.field is None:
            self.materializing(change.bond, CROSSINGS, undo)
            self.model.scene.release(change.bond, CROSSINGS, undo)
        else:
            if change.field.original and self.projected(change.bond) is None:
                self._remember(change.bond, change.field.original, undo)
            binding = self.model.scene.bind(change.field, Source.TRANSFORM, self.model.drawing)
            self.model.scene.publish(*binding, undo)

    def renaming(
        self, target: CDXMLElement, old_id: int, new_id: int
    ) -> tuple[list[ObjectReference], Callable[[ExitStack], None] | None]:
        """Rename original IDs in XML and keep live projections bound to the same targets."""
        raw: list[ObjectReference] = []
        projected: dict[Bond, _CrossingRow] = {}
        for reference in self.objects.__cdxml_references_to__(target):
            if (
                reference.property_id == CROSSINGS
                and isinstance(reference.source, Bond)
                and (field := self.projected(reference.source)) is not None
            ):
                projected[reference.source] = field
            else:
                raw.append(reference)
        for element, key in self._hints.incoming(old_id):
            # The old slot can be absent from all current contacts.
            bond = self.objects.wrap(element)
            assert isinstance(bond, Bond)
            saved = self.projected(bond)
            assert saved is not None
            projected[bond] = saved
            raw.append(ObjectReference(bond, key, old_id))
        if not projected:
            return raw, None

        def rebind(undo: ExitStack) -> None:
            for bond, field in projected.items():
                if field.original and old_id in field.original:
                    ids = tuple(new_id if key == old_id else key for key in field.original)
                    self.materializing(bond, CROSSINGS, undo)
                    self._remember(bond, ids, undo)
                    updated = replace(field, original=ids)
                    binding = self.model.scene.bind(updated, Source.TRANSFORM, self.model.drawing)
                    self.model.scene.publish(*binding, undo)
                    self.model.state.discard(bond, undo)
                self.objects.preserve_property(unwrap(bond), CROSSINGS, undo)
                self.objects.project_references(unwrap(bond), CROSSINGS, self.targets(field))

        return raw, rebind
