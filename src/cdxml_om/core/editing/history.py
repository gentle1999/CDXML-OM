"""First-write origins for amendments to an already projected logical control."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, TypeAlias

from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.operations.context import Follower
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.page.measure import Container
from cdxml_om.geometry.visibility import Scope
from cdxml_om.layout.engine.reflow import Reflow, capture
from cdxml_om.layout.plan import Adjustment, Layout

if TYPE_CHECKING:
    from .layout import GeometrySession

Restore: TypeAlias = Callable[[ExitStack], None]
Entry: TypeAlias = tuple[CDXMLElement, str | None, Restore]
Retain: TypeAlias = Callable[[CDXMLElement, str | None, Restore], None]


def _adjust(actions: list[Follower]) -> Adjustment:
    def apply(layout: Layout) -> None:
        for action in actions:
            action(layout)

    return apply


@contextmanager
def control_history(
    session: GeometrySession,
    undo: ExitStack,
    restore: Iterable[Entry],
    retain: Retain,
    refit: set[CDXMLElement],
) -> Generator[None, None, None]:
    """Return selected inputs to their original axes, leaving all other drafts in place."""
    model = session.model
    changed: dict[CDXMLElement, set[str]] = {}
    moved: dict[Scope, None] = {}
    entries = tuple(restore)
    for owner, key, _ in entries:
        if key is None:
            assert isinstance(owner, Scope)
            moved[owner] = None
        else:
            changed.setdefault(owner, set()).add(key)
    if changed or moved:
        requests: list[tuple[Reflow, list[CDXMLElement]]] = []
        with model.published():
            pages: dict[Scope, list[CDXMLElement]] = {}
            for owner in changed:
                if owner in refit and (page := outer_sheet(owner)) is not None:
                    pages.setdefault(page, []).append(owner)
            for members in pages.values():
                # Restoring a width changes the ink inside its own saved frame,
                # not just its ancestors. Refit both in this one page candidate.
                actions = [
                    follow
                    for owner in members
                    if BOX.property_id not in changed[owner]
                    and (follow := controls_for(owner).follow(model.drawing)) is not None
                ]
                request = capture(model.drawing, members, _adjust(actions) if actions else None)
                if request.ancestors or actions:
                    requests.append((request, members))
        for _, _, reset in entries:
            reset(undo)
        restored = changed.keys() | moved.keys()
        visited: set[CDXMLElement] = set()
        for owner in restored:
            model.state.discard(owner, undo)
            # Restoring a branch also changes the ink used by its enclosing
            # frames. Keep their relative rules, including unaffected siblings.
            # An old preview's envelope would otherwise become a manual margin.
            parent = owner.parent
            while parent is not None and parent not in visited:
                visited.add(parent)
                if isinstance(parent, Container) and parent not in restored:
                    model.state.discard_derived(parent, BOX, undo)
                parent = parent.parent
        session.projection.invalidate()
        model.advance()
        with model.published():
            model.drawing.revise(changed, moved)
            for request, members in requests:
                # Keep captured frame margins, but apply them to the amended
                # graph, including simultaneous changes outside this frame.
                if update := model.drawing.update_for(members[0]):
                    update = replace(update, also_changed=tuple(members[1:]))
                    request = replace(request, update=update)
                model.solver.reflow(request, undo)
    changes = model.scene.changes()
    yield
    if model.pending:
        session.resolve(model.schedule.boundary())
    for owner, key, reset in changes():
        retain(owner, key, reset)
