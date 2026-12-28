"""Resolve fixed axes from a branch's pre-motion controls only when needed."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import ExitStack

from cdxml_om._generated.models import Node
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import POSITION
from cdxml_om.geometry.coordinates.inputs import Initial
from cdxml_om.geometry.operations import Selection
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.operations.poses import Pose
from cdxml_om.geometry.visibility import Scope, containers, enclosing

from ..plan import Layout
from .store import Scene


class LocalOrigins:
    """An inherited turn records one basis even for a deeply nested branch.

    An independent atom keeps a reference to its pre-turn input on each
    unmeasured ancestor. Coupled edits settle these axes before changing the
    context needed to measure them.
    """

    def __init__(self, scene: Scene) -> None:
        self.scene = scene
        self.poses = scene.poses
        self.independent: Callable[[Scope], bool] | None = None
        self._anchors: dict[Scope, dict[Node, Initial | LocalControl]] = {}

    def clear(self) -> None:
        self._anchors.clear()

    def discard(self, scope: Scope, undo: ExitStack | None) -> None:
        if (row := self._anchors.pop(scope, None)) is not None and undo is not None:
            undo.callback(self._anchors.__setitem__, scope, row)

    def preserve_points(
        self,
        items: tuple[CDXMLElement, ...],
        independent: Callable[[CDXMLElement], bool],
        undo: ExitStack,
    ) -> bool:
        """Defer the old pivot without copying sibling controls or measuring a page.

        A plain 2D translation can affect only the anchor of an independent
        vertex. The drawing point takes precedence over its spatial fallback.
        Capture the first logical input only, even for repeated movements.
        """
        for item in items:
            if not isinstance(item, Node) or not independent(item):
                return False
            for scope in containers(item):
                if self.poses.origin(scope) is not None or self.poses.basis(scope) is None:
                    continue
                row = self._anchors.get(scope)
                if row is not None and item in row:
                    continue
                anchor: LocalControl | Initial
                if rule := self.scene.get(item, POSITION):
                    if not isinstance(rule.control, LocalControl) or not rule.present:
                        return False
                    anchor = rule.control
                else:
                    if self.scene.inputs.get(item, POSITION) is None:
                        POSITION.input(item)
                    initial = self.scene.inputs.get(item, POSITION)
                    if initial is None or not initial.explicit:
                        return False
                    anchor = initial
                if row is None:
                    undo.callback(self._anchors.pop, scope, None)
                    row = self._anchors[scope] = {}
                undo.callback(row.pop, item, None)
                row[item] = anchor
        return True

    def resolve(self, scope: Scope, undo: ExitStack | None = None) -> None:
        if self.poses.origin(scope) is not None or (basis := self.poses.basis(scope)) is None:
            self.discard(scope, undo)
            return
        parent = self.poses.world(enclosing(scope))
        prior = Pose(basis.then(parent.inverse()))
        view = Layout(self.scene.projected({scope: prior}, anchors=self._anchors.get(scope)))
        selection = Selection((scope,), view, independent_frame=self.independent)
        if (center := selection.frame_anchor(scope)) is not None:
            self.poses.establish(scope, center, undo, basis=basis)
            self.discard(scope, undo)

    def before_motion(self, scope: Scope, turns: bool, undo: ExitStack) -> None:
        if self.poses.unmeasured and (parent := enclosing(scope)) is not None:
            self.before_edit((parent,), undo)
        if turns:
            self.poses.before_turn(scope, undo)
        elif self.poses.basis(scope) is not None:
            self.poses.defer(scope, undo)

    def before_defaults(self, undo: ExitStack) -> None:
        """A new document style may change every unresolved center."""
        if self.poses.unmeasured:
            for item in self.scene.subtrees(self.poses.deferred_roots()):
                if isinstance(item, Scope):
                    self.resolve(item, undo)

    def before_edit(
        self,
        items: Iterable[CDXMLElement],
        undo: ExitStack | None = None,
    ) -> None:
        if self.poses.unmeasured:
            for scope in {s for item in items for s in containers(item)}:
                self.resolve(scope, undo)
