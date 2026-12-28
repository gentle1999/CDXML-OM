"""Logical input sets for incremental page queries and private previews."""

from __future__ import annotations

from collections.abc import Callable, Collection, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cdxml_om.core.handles import restore_writer

from .checkpoint import Checkpoint
from .controls import Change, Control

if TYPE_CHECKING:
    from contextlib import ExitStack

    from .coordinates import Space


@dataclass(frozen=True, slots=True)
class PlacementPlan:
    """Logical eligibility for replacing a staged translation, independent of the OM."""

    compatible: frozenset[Control]
    eligible: Callable[[Space], bool]
    inputs: frozenset[Control]
    refit: bool = False

    def accepts(self, item: Space, change: Change | None) -> bool:
        return (not change or change.before.keys() <= self.compatible) and self.eligible(item)


@dataclass(frozen=True, slots=True)
class InputPlan:
    """Logical portion of a component's compiled rules, free of native types."""

    contacts: Mapping[Control, frozenset[Control]]
    paint: frozenset[Control]
    assignments: frozenset[Control] = frozenset()
    translation: PlacementPlan | None = None

    def linked(self, change: Change) -> Change | None:
        """Select just the controls that can affect a caption on another page."""
        selected: set[Control] = set()
        for key in change.before:
            selected.update(self.contacts.get(key, ()))
        return change.only(key for key in change.before if key in selected)


class ProjectionInputs:
    """A second, page-local change cursor at the last successful projection.

    Untouched sheets borrow the authoring journal. A partial query shadows only
    the items it borrowed. Once a complete sheet has been seen, the cursor
    stores just its subsequent writes, including edits to uncommitted children.
    No cursor or logical object holds a reference to an OM or a drawing.
    """

    def __init__(self) -> None:
        self._plans: Mapping[type[Space], InputPlan] = {}
        self._journal: Mapping[Space, Mapping[Space, Change]] = {}
        self._dirty: dict[Space, None] = {}
        self._remaining: dict[Space, dict[Space, Change]] = {}
        self._complete: set[Space] = set()
        self._lent: dict[Space, dict[Space, None]] = {}
        self._issued: dict[Space, frozenset[Control]] = {}
        self._frames: set[Space] = set()
        self._placed: dict[Space, dict[Space, None]] = {}
        self.additions: dict[Space, None] = {}
        self._guard: Checkpoint | None = None
        self.reset = False

    @contextmanager
    def savepoint(self, undo: ExitStack) -> Generator[None, None, None]:
        """A savepoint captures first writes to individual cursor slots."""
        prior, guard = self._guard, Checkpoint()
        undo.callback(setattr, self, "reset", self.reset)
        undo.callback(guard.undo.close)
        with restore_writer(self, "_guard"):
            self._guard = guard
            yield
        if prior is not None:
            guard.undo.enlist(prior.undo)

    def open(
        self,
        pending: Mapping[Space, Mapping[Space, Change]],
        plans: Mapping[type[Space], InputPlan],
    ) -> None:
        self._plans = plans
        self._journal = pending
        self._dirty = dict.fromkeys(pending)

    @property
    def pending_pages(self) -> tuple[Space, ...]:
        return tuple(self._dirty)

    def _observe(self, item: Space, controls: Iterable[Control]) -> None:
        prior = self._issued.get(item)
        if self._guard:
            self._guard.key(self._issued, item)
        self._issued[item] = (prior or frozenset()).union(controls)
        if prior is not None:
            return
        frame = item.parent
        while frame is not None and frame not in self._frames:
            if self._guard:
                self._guard.addition(self._frames, frame)
            self._frames.add(frame)
            frame = frame.parent

    def transformed(self, item: Space, *, pending: bool = False, shifted: bool = False) -> bool:
        """A frame reversal still has to move an already observed child."""
        frame = item.parent
        while frame is not None and frame.definition is item.definition:
            interval = self._remaining.get(frame.sheet, {}).get(frame) if pending else None
            for step in (self.authored(frame), interval):
                if step and step.pose:
                    local = frame.local
                    if shifted or local.angle != step.pose.angle or not local.same_zoom(step.pose):
                        return True
            frame = frame.parent
        return False

    def placement(
        self, item: Space, change: Change | None = None, *, retained: bool = False
    ) -> None:
        """Index direct and inherited absolute targets for subsequent frame edits."""
        plan = self._plans[type(item)].translation
        if not plan or (change is not None and plan.inputs.isdisjoint(change.before)):
            return
        original = self.authored(item)
        active = (
            item in self.additions
            or self.transformed(item, shifted=retained)
            or (original is not None and not plan.inputs.isdisjoint(original.before))
        ) and (
            plan.accepts(item, original)
            or plan.refit
            or (
                original is not None
                and not (plan.inputs - {Control.POSE}).isdisjoint(original.before)
            )
        )
        frame = item.parent
        while (
            frame is not None and frame.parent is not None and frame.definition is item.definition
        ):
            row = self._placed.get(frame)
            if active:
                if row is None:
                    if self._guard:
                        self._guard.key(self._placed, frame)
                    row = self._placed[frame] = {}
                if item not in row:
                    if self._guard:
                        self._guard.key(row, item)
                    row[item] = None
            elif row is not None and item in row:
                if self._guard:
                    self._guard.key(row, item)
                del row[item]
            frame = frame.parent

    def placed(self, parent: Space) -> Iterable[Space]:
        return self._placed.get(parent, ())

    def bind(self, items: Iterable[Space]) -> None:
        """Header allocation alone does not project the contents of a sheet."""
        for item in items:
            if self._guard:
                self._guard.key(self.additions, item)
            self.additions[item] = None
            if item.parent is not None:
                self._observe(item, ())
                self.placement(item)

    def materialize(self, sheet: Space) -> None:
        self._observe(sheet, ())
        self._finish(sheet)

    def observed(self, item: Space) -> bool:
        return item in self._issued

    def unsubmitted(self, item: Space, change: Change | None) -> Change | None:
        if item not in self._issued:
            return change
        return self._remaining.get(item.sheet, {}).get(item)

    def _set(self, item: Space, delta: Change | None) -> None:
        sheet = item.sheet
        if self._guard:
            self._guard.key(self._remaining, sheet)
        remaining = self._remaining.setdefault(sheet, {})
        if self._guard:
            self._guard.key(remaining, item)
        if delta:
            remaining[item] = delta
        else:
            remaining.pop(item, None)

    def changed(self, item: Space, delta: Change | None) -> None:
        """Track one change in its own projection interval, including a reversal."""
        sheet = item.sheet
        if item in self._issued or sheet in self._complete:
            self._set(item, delta)
        if sheet not in self._complete and item in self._issued:
            if self._guard:
                self._guard.key(self._lent, sheet)
            lent = self._lent.setdefault(sheet, {})
            if self._guard:
                self._guard.key(lent, item)
            if item in self._journal.get(sheet, {}):
                lent[item] = None
            else:
                lent.pop(item, None)
        dirty = bool(self._remaining.get(sheet))
        if sheet not in self._complete:
            dirty |= len(self._journal.get(sheet, {})) > len(self._lent.get(sheet, {}))
        if self._guard:
            self._guard.key(self._dirty, sheet)
        if dirty:
            self._dirty[sheet] = None
        else:
            self._dirty.pop(sheet, None)

    def cancel_empty(self) -> bool:
        """A fully cancelled root has no surviving inputs and no dependents."""
        if self._journal or self.additions or self._guard or not self._issued:
            return False
        self._dirty.clear()
        self._remaining.clear()
        self._issued.clear()
        self._lent.clear()
        self._complete.clear()
        self._frames.clear()
        self._placed.clear()
        self.reset = True
        return True

    def pending(self, page: Space, changes: Mapping[Space, Change]) -> Mapping[Space, Change]:
        if page in self._complete:
            return self._remaining.get(page, {})
        if page not in self._lent:
            return changes
        return {
            **{item: change for item, change in changes.items() if item not in self._issued},
            **self._remaining.get(page, {}),
        }

    def _finish(self, page: Space) -> None:
        if self._guard:
            self._guard.key(self._dirty, page)
            self._guard.key(self._remaining, page)
            self._guard.key(self._lent, page)
            self._guard.addition(self._complete, page)
        self._dirty.pop(page, None)
        self._remaining.pop(page, None)
        self._lent.pop(page, None)
        self._complete.add(page)

    def stage(
        self,
        page: Space,
        edits: Mapping[Space, Change],
        *,
        complete: bool,
        retained: Collection[Space] = (),
    ) -> int:
        count = 0
        for item, change in edits.items():
            count += len(change.before)
            current = None
            if not complete:
                authored = self._journal.get(page, {}).get(item)
                current = self.unsubmitted(item, authored)
            self._observe(item, change.before)
            self.placement(item, change, retained=item in retained)
            if not complete:
                self.changed(
                    item,
                    current.only(k for k in current.before if k not in change) if current else None,
                )
        if complete:
            self._finish(page)
        return count

    def independent(self, edits: Mapping[Space, Change]) -> tuple[Space, Control] | None:
        """An isolated first write can be cancelled with its own native inverse."""
        if self._guard or len(edits) != 1:
            return None
        item, change = next(iter(edits.items()))
        if item in self.additions or len(change.before) != 1:
            return None
        key = next(iter(change.before))
        plan = self._plans.get(type(item))
        if not plan or (key not in plan.paint and key not in plan.assignments):
            return None
        if key in self._issued.get(item, ()):
            return None
        return item, key

    def reversed(self, item: Space, key: Control) -> bool:
        """Remove only the inverse of a previously independent draft input."""
        if self._guard:
            return False
        original = self._journal.get(item.sheet, {}).get(item)
        pending = self._remaining.get(item.sheet, {}).get(item)
        if not pending or key not in pending or (original and key in original):
            return False
        self._issued[item] = self._issued[item].difference({key})
        self.placement(item, pending)
        self.changed(item, pending.only(k for k in pending.before if k is not key))
        return True

    def authored(self, item: Space) -> Change | None:
        """The surviving inputs since publication, independent of the preview cursor."""
        return self._journal.get(item.sheet, {}).get(item)

    def withdrawn(self, item: Space, edit: Change) -> frozenset[Control]:
        """Previously observed inputs that now equal their published values."""
        if item in self.additions or not (issued := self._issued.get(item)):
            return frozenset()
        keys = issued.intersection(edit.before)
        original = self.authored(item)
        return keys.difference(original.before) if original else keys

    def rescaled(self, item: Space, change: Change) -> bool:
        """Has an observed local scale now returned to the published frame?"""
        if (
            change.pose is None
            or change.pose.same_zoom(item.local)
            or Control.POSE not in self._issued.get(item, ())
        ):
            return False
        active = self.authored(item)
        return not active or not active.pose or active.pose.same_zoom(item.local)

    def scaled(self, item: Space) -> bool:
        """Only a surviving scale can give an inherited width its own field."""
        current: Space | None = item
        ratio = 1.0
        while current is not None:
            active = self.authored(current)
            if active and active.pose:
                ratio *= current.local.zoom / active.pose.zoom
            current = current.parent
        return ratio != 1

    def baseline(self, item: Space, edit: Change) -> Change | None:
        """Reapply a repeated isolated frame gesture from its first typed inputs.

        Other controls use the last projected interval. Returning to the gesture
        origin must also notify followers, so a reversal is a normal movement.
        """
        if (
            edit.pose is None
            or Control.ATTACH in edit
            or self._issued.get(item) != frozenset({Control.POSE})
            or item in self._frames
        ):
            return None
        original = self._journal.get(item.sheet, {}).get(item)
        if not original or original.pose is None or original.pose == edit.pose:
            return None
        parent = item.parent
        while parent is not None:
            if Control.POSE in self._issued.get(parent, ()):
                # A displacement changes the axes of local positions only. A
                # surviving turn or scale also owns glyph, pen and style fields.
                current = parent.local
                interval = self._remaining.get(parent.sheet, {}).get(parent)
                for step in (self.authored(parent), interval):
                    if (
                        step
                        and step.pose
                        and (current.angle != step.pose.angle or not current.same_zoom(step.pose))
                    ):
                        return None
            parent = parent.parent
        return Change({**edit.before, Control.POSE: original.pose}, original.pose)


class FrameLinks:
    """Pose dependencies that can cross an otherwise independent page boundary.

    Reference targets needing only an ID do not participate. Both the driver
    and the receiver of a geometric correction must see the same input set.
    """

    def __init__(self, plans: Mapping[type[Space], InputPlan]) -> None:
        self._plans = plans
        self._dirty: dict[Space, dict[Space, None]] = {}
        self._incoming: dict[Space, set[Space]] = {}
        self._neighbors: dict[Space, set[Space]] = {}
        self._enclosing: dict[Space, set[Space]] = {}

    def __bool__(self) -> bool:
        return bool(self._neighbors)

    def connect(self, source: Space, target: Space) -> None:
        if source.sheet is target.sheet:
            return
        self._incoming.setdefault(target.sheet, set()).add(source)
        for frame, other in ((source, target), (target, source)):
            if frame not in self._neighbors:
                self._dirty[frame] = {}
                current: Space | None = frame
                while current is not None:
                    self._enclosing.setdefault(current, set()).add(frame)
                    current = current.parent
            self._neighbors.setdefault(frame, set()).add(other)

    def _affected(self, item: Space) -> set[Space]:
        frames = set(self._enclosing.get(item, ()))
        current: Space | None = item
        while current is not None:
            if current in self._neighbors:
                frames.add(current)
            current = current.parent
        return frames

    def crosses(self, item: Space) -> bool:
        """Whether this frame can affect a contact on a second sheet."""
        return bool(self._neighbors and self._affected(item))

    def _drives(self, item: Space, change: Change) -> bool:
        return not self._plans[type(item)].contacts.keys().isdisjoint(change.before)

    def record(self, item: Space, change: Change | None, checkpoint: Checkpoint | None) -> None:
        """Index only geometry or topology that can change a linked caption."""
        if not self._neighbors:
            return
        active = bool(change and self._drives(item, change))
        for frame in self._affected(item):
            pending = self._dirty[frame]
            if active == (item in pending):
                continue
            if checkpoint:
                checkpoint.key(pending, item)
            if active:
                pending[item] = None
            else:
                del pending[item]

    def release(self, undo: ExitStack, edits: Mapping[Space, Change]) -> None:
        if not self._neighbors:
            return
        for item, change in edits.items():
            if self._drives(item, change):
                for frame in self._affected(item):
                    pending = self._dirty[frame]
                    if item in pending:
                        undo.callback(pending.__setitem__, item, None)
                        del pending[item]

    def related(
        self,
        sheet: Space,
        local: Mapping[Space, Change],
        read: Callable[[Space], Change | None],
    ) -> dict[Space, dict[Space, Change]]:
        """Close a query over edited geometry, leaving unrelated controls pending."""
        if not self._neighbors:
            return {}
        todo = list(self._incoming.get(sheet, ()))
        for item, delta in local.items():
            if self._drives(item, delta):
                todo.extend(self._affected(item))
        seen: set[Space] = set()
        selected: dict[Space, dict[Space, Change]] = {}
        while todo:
            frame = todo.pop()
            if frame in seen:
                continue
            seen.add(frame)
            todo.extend(self._neighbors[frame])
            if frame.sheet is not sheet:
                for item in self._dirty[frame]:
                    if (entry := read(item)) and (take := self._plans[type(item)].linked(entry)):
                        selected.setdefault(frame.sheet, {})[item] = take
        return selected
