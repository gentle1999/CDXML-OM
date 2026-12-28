"""Preserve controls and their drivers across containment and reference changes."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import ExitStack

from cdxml_om._generated.models import Group
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.state import ComponentState, Control, Placement, Source
from cdxml_om.geometry.operations import Transform
from cdxml_om.geometry.operations.controls import INHERITANCE
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.operations.relations import ancestors
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.page.measure import Container
from cdxml_om.geometry.visibility import Scope, containers

from .constraints import Relative, Suspended
from .rules import Key, Rule
from .store import Scene


class Membership:
    """Capture the old placement, then rebind only touched controls after the tree edit."""

    def __init__(
        self,
        scene: Scene,
        state: ComponentState,
        drawing: Drawing,
        placement: Callable[[CDXMLElement, Key, Rule], Placement],
    ) -> None:
        self.scene = scene
        self.poses = scene.poses
        self.origins = scene.origins
        self.state = state
        self.drawing = drawing
        self._placement = placement

    def inherits_pose(self, parent: CDXMLElement) -> bool:
        """Do newly supplied sheet coordinates need rebasing for this parent?"""
        return bool(self.poses.inherited) and any(
            p in self.poses.inherited for p in containers(parent)
        )

    def joining(
        self, parent: CDXMLElement, members: Iterable[CDXMLElement]
    ) -> Callable[[ExitStack], None] | None:
        """Inserted coordinates are already in sheet axes. Rebase just these controls."""
        inherited = self.inherits_pose(parent)
        if not inherited and not self.poses.unmeasured:
            return None
        inserted = tuple(members)
        later = [item for item in inserted if self.poses.unmeasured and isinstance(item, Scope)]
        supplied = [
            Control(item, slot, slot.input(item))
            for item in inserted
            if inherited and (policy := INHERITANCE.get(type(item)))
            for slot in policy.slots
            if slot.explicit(item)
        ]
        if not supplied and not later:
            return None

        def bind(undo: ExitStack) -> None:
            for child in later:
                self.poses.joining(child, undo)
            for field in supplied:
                rule = self.scene.bind(field, Source.TRANSFORM, self.drawing)
                self.scene.publish(*rule, undo)

        return bind

    def reconnect(self, sources: Iterable[CDXMLElement]) -> Callable[[ExitStack], None]:
        """Read old anchors before changing a link, then rebind any unchanged outputs."""
        drivers = {obj for item in sources for obj in (item, *ancestors(item))}
        dependencies = list(self.scene.followers(drivers, set()))
        for owner, key, rule in dependencies:
            self._placement(owner, key, rule)

        def apply(undo: ExitStack) -> None:
            if not dependencies:
                return
            # A changed link can alter a reference without moving the mark.
            # Measure that case with the new topology, never the old page plan.
            view = Drawing()
            with self.state.tracking(undo):
                for owner, key, prior in dependencies:
                    if self.scene.get(owner, key) is prior:
                        placement = self._placement(owner, key, prior)
                        binding = self.scene.bind(placement.field, placement.source, view)
                        self.scene.publish(*binding, undo)

        return apply

    def reparent(
        self, members: Iterable[CDXMLElement], removed: Group | None
    ) -> Callable[[ExitStack], None]:
        """Freeze controls before membership changes, bind them to the new local axes after."""
        poses = self.poses.promoted(removed) if removed else {}
        # A promoted branch may not have requested its descendants' origins
        # yet. Keep their original basis even if the enclosing turn is undone.
        bases: dict[Scope, Transform | None] = {}
        if removed is not None and self.poses.unmeasured:
            for child in removed.children:
                if isinstance(child, Scope):
                    bases[child] = self.poses.basis(child)
        preserved: list[Placement] = []
        if removed is not None and self.poses.inherited:
            moving: set[Scope] = (
                {removed}
                if removed in self.poses.inherited
                else self.poses.inherited & poses.keys()
            )
            if moving:
                preserved.extend(
                    entry
                    for entry in self.scene.inherited(scopes=moving)
                    if entry.field.owner is not removed
                )
        frames: dict[Container, Transform] = {}
        moved = dict.fromkeys(members)
        for member in moved:
            if isinstance(member, Container) and (manual := self.origins.get(member)):
                frames[member] = self.poses.world(manual.reference(member))
            for owner, key, rule in self.scene.entries(member):
                if isinstance(rule.control, (LocalControl, Suspended)) or (
                    isinstance(rule.control, Relative) and any(d not in moved for d in rule.drivers)
                ):
                    preserved.append(self._placement(owner, key, rule))

        def apply(undo: ExitStack) -> None:
            self.poses.install(poses, undo)
            for child, basis in bases.items():
                if basis is None:
                    self.poses.joining(child, undo)
                else:
                    self.poses.defer(child, undo, basis=basis)
            for member in moved:
                if isinstance(member, Scope):
                    self.poses.reparent(member, undo)
                self.scene.restrictions.reparent(member, undo)
            for owner, prior in frames.items():
                saved = self.origins[owner]
                updated = saved.reparent(prior, self.poses.world(saved.reference(owner)))
                if updated is not saved:
                    undo.callback(self.origins.__setitem__, owner, saved)
                    self.origins[owner] = updated
            view = Drawing()
            for value in preserved:
                rule = self.scene.bind(value.field, value.source, view)
                self.scene.publish(*rule, undo)

        return apply
