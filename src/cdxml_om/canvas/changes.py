"""Page-local edits in logical units. No document, renderer or storage keys."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from functools import wraps
from types import MappingProxyType
from typing import TYPE_CHECKING, Concatenate, ParamSpec, Protocol, TypeVar, cast
from weakref import ReferenceType

from cdxml_om.core.handles import LiveHandle, restore_writer

from .checkpoint import Checkpoint
from .controls import Change as Change
from .controls import Control as Control
from .observations import FrameLinks, InputPlan, ProjectionInputs

if TYPE_CHECKING:
    from .coordinates import RelativeFrame, Space, Transform


T = TypeVar("T")
K = TypeVar("K")
S = TypeVar("S", bound="Space")
P = ParamSpec("P")
_UNMANAGED = nullcontext(None)


def edit(method: Callable[Concatenate[S, P], T]) -> Callable[Concatenate[S, P], T]:
    """Keep the component, its journal and related handles in one editor operation."""

    @wraps(method)
    def run(item: S, /, *args: P.args, **kwargs: P.kwargs) -> T:
        with item.units.__cdxml_changes__.operation():
            item.check_active()
            return method(item, *args, **kwargs)

    return run


def additions(
    change: Change | None, key: Control, read: Callable[[int], tuple[T, ...]]
) -> tuple[T, ...]:
    """Read a collection's whole initial value or just its newly authored suffix."""
    if change is None:
        return read(0)
    return read(change.start(key, 0)) if key in change else ()


class Reader(Protocol):
    """The editor may guard live values without owning the logical components."""

    generation: int

    def check(self) -> None: ...

    def observed(self, generation: int, value: T) -> T: ...

    def operation(self) -> AbstractContextManager[None]: ...


class LinkedHandle(LiveHandle):
    """An immutable link to live members shares the owning canvas's read barrier."""

    __slots__ = ("_journal",)
    _journal: Journal

    def _bind(self, owner: Space) -> None:
        object.__setattr__(self, "_journal", owner.units.__cdxml_changes__)

    def __getattribute__(self, name: str) -> object:
        if name.startswith("_"):
            return object.__getattribute__(self, name)
        return self._journal.attribute(self, name)


class Publication(LiveHandle):
    """Only the projection session can accept changes or enroll new handles."""

    def __init__(self) -> None:
        self._undo: ExitStack | None = None

    @contextmanager
    def writing(self, undo: ExitStack) -> Generator[None, None, None]:
        if self._undo is not None:
            raise RuntimeError("a publication is already active")
        release = ExitStack()
        release.callback(setattr, self, "_undo", None)
        try:
            self._undo = undo
            yield
            release.close()
        except BaseException:
            release.close()
            raise

    def require(self, undo: ExitStack | None) -> None:
        if self._undo is None or (undo is not None and self._undo is not undo):
            raise RuntimeError("only the layout session can publish changes")


@dataclass(frozen=True, slots=True, repr=False)
class PendingChanges(LiveHandle):
    """Live, read-only inspection of authored inputs and the current preview."""

    _journal: Journal

    @property
    def last_layer(self) -> int:
        with self._journal.reading():
            return self._journal.last_layer

    @property
    def edited_pages(self) -> tuple[Space, ...]:
        with self._journal.reading():
            return self._journal.edited_pages

    @property
    def outstanding_pages(self) -> tuple[Space, ...]:
        with self._journal.reading():
            return self._journal.outstanding_pages

    def pending(self, page: Space) -> Mapping[Space, Change]:
        with self._journal.reading():
            return self._journal.pending(page)

    def outstanding(self, page: Space) -> Mapping[Space, Change]:
        with self._journal.reading():
            return self._journal.outstanding(page)

    def change(self, item: Space) -> Change | None:
        with self._journal.reading():
            return self._journal.change(item)


class Journal(LiveHandle):
    """Only materialized items require deltas. New subtrees start at their final pose."""

    def __init__(
        self,
        plans: Mapping[type[Space], InputPlan] | None = None,
        *,
        access: ReferenceType[Reader] | None = None,
        publication: ReferenceType[Publication] | None = None,
    ) -> None:
        self._plans = plans or {}
        self._watching: set[Space] = set()
        self._pages: dict[Space, dict[Space, Change]] = {}
        self._mixed: set[tuple[Space, Control]] = set()
        self._references: dict[Space, Transform | None] = {}
        self._relative_changes: dict[Space, int] = {}
        self._dependents: dict[Space, set[Space]] = {}
        self._companions: dict[Space, list[tuple[RelativeFrame, bool]]] = {}
        self._links = FrameLinks(self._plans)
        self._preview: ProjectionInputs | None = None
        self._sequence = 0
        self._checkpoint: Checkpoint | None = None
        self._solving = False
        self._access = access
        self._publication = publication

    @contextmanager
    def editing(self, undo: ExitStack, preview: ProjectionInputs) -> Generator[None, None, None]:
        """Keep logical inverses apart from the per-flush acceptance journal."""
        self.check_writable()
        if self._checkpoint is not None:
            raise RuntimeError("a transaction is already active")
        preview.open(self._pages, self._plans)
        checkpoint = Checkpoint()
        checkpoint.undo.callback(setattr, self, "_sequence", self._sequence)
        undo.callback(checkpoint.undo.close)
        undo.callback(setattr, self, "_checkpoint", None)
        undo.callback(setattr, self, "_preview", None)
        self._checkpoint = checkpoint
        self._preview = preview
        yield
        self._preview = None
        self._checkpoint = None

    @contextmanager
    def savepoint(self, undo: ExitStack) -> Generator[None, None, None]:
        """Retain first writes in this scope without consuming its parent's journal."""
        self.check_writable()
        parent = self._checkpoint
        if parent is None or self._preview is None:
            raise RuntimeError("a canvas savepoint requires a transaction")
        current = Checkpoint()
        undo.callback(setattr, self, "_sequence", self._sequence)
        undo.callback(current.undo.close)
        with restore_writer(self, "_checkpoint"):
            self._checkpoint = current
            yield
        current.undo.enlist(parent.undo)

    def solving(self, release: ExitStack) -> None:
        """Reject edits for exactly the lifetime of the solver's read guard."""
        self.check_writable()
        release.callback(setattr, self, "_solving", False)
        self._solving = True

    def check_access(self) -> None:
        if self._access is not None and (reader := self._access()) is not None:
            reader.check()

    def attribute(self, item: object, name: str) -> object:
        """Reject a value assembled across editor claims, even after a rollback."""
        if self._access is None or (reader := self._access()) is None:
            return object.__getattribute__(item, name)
        generation = reader.generation
        reader.check()
        return reader.observed(generation, object.__getattribute__(item, name))

    def reading(self) -> AbstractContextManager[None]:
        """A retained public query can span more than one versioned mapping."""
        if self._access is not None and (reader := self._access()) is not None:
            return reader.operation()
        return _UNMANAGED

    def operation(self) -> AbstractContextManager[None]:
        """A logical setter can touch more than one field or container."""
        self.check_writable()
        return self.reading()

    def check_writable(self) -> None:
        self.check_access()
        if self._solving:
            raise RuntimeError("cannot edit the canvas during layout")

    def created(self, item: Space) -> None:
        self.check_writable()
        if self._checkpoint:
            self._checkpoint.created(item)

    def remember(self, item: Space) -> None:
        self.check_writable()
        if self._checkpoint:
            self._checkpoint.remember(item)

    def append(self, items: list[T], value: T) -> None:
        self.check_writable()
        if self._checkpoint:
            self._checkpoint.suffix(items)
        items.append(value)

    def remove_at(self, items: list[T], index: int) -> None:
        self.check_writable()
        if self._checkpoint:
            self._checkpoint.removal(items, index)
        items.pop(index)

    def preserve(self, table: dict[K, T], key: K) -> None:
        self.check_writable()
        if self._checkpoint:
            self._checkpoint.key(table, key)

    def assign(self, table: dict[K, T], key: K, value: T) -> None:
        self.preserve(table, key)
        table[key] = value

    @property
    def last_layer(self) -> int:
        self.check_access()
        return self._sequence

    def draw(self, count: int = 1) -> int:
        """Order drawing commands independently of when the layout is observed."""
        self.check_writable()
        first = self._sequence + 1
        self._sequence += count
        return first

    def _require_publication(self, undo: ExitStack | None = None) -> None:
        self.check_access()
        if self._publication is not None:
            gate = self._publication()
            if gate is None:
                raise RuntimeError("the layout session is closed")
            gate.require(undo)

    def guard_watches(self, undo: ExitStack, additions: Iterable[Space]) -> None:
        """A failed publication must leave newly bound items unobserved."""
        self._require_publication(undo)
        fresh = tuple(item for item in additions if item not in self._watching)
        undo.callback(self._watching.difference_update, fresh)

    def guard_accept(self, undo: ExitStack, page: Space) -> None:
        """Retain only the entries that accepting this sheet can remove or replace."""
        self._require_publication(undo)
        if not (edits := self._pages.get(page)):
            return
        if self._checkpoint:
            self._checkpoint.key(self._pages, page)
        undo.callback(self._pages.__setitem__, page, edits)
        self._guard_entries(undo, edits)

    def _guard_entries(self, undo: ExitStack, edits: Mapping[Space, Change]) -> None:
        self._links.release(undo, edits)
        if self._references:
            origins = {
                item: None
                for item, change in edits.items()
                if change.pose and item in self._references and self._references[item] is None
            }
            if origins:
                undo.callback(self._references.update, origins)
        if self._mixed:
            mixed = {
                (item, key)
                for item, change in edits.items()
                for key in change.before
                if (item, key) in self._mixed
            }
            if mixed:
                undo.callback(self._mixed.update, mixed)

    def watch(self, item: Space) -> None:
        self._require_publication()
        self._watching.add(item)

    def retain_frame(self, item: Space) -> None:
        """Register a relative-placement dependency without copying any pose."""
        self.check_access()
        frame: Space | None = item
        while frame is not None and frame not in self._references:
            self.assign(self._references, frame, None)
            frame = frame.parent

    def reference_pose(self, item: Space) -> Transform | None:
        """The undeformed local frame of a changed driver, if one is needed."""
        self.check_access()
        if item not in self._references:
            return None
        if baseline := self._references[item]:
            return baseline
        change = self._pages.get(item.sheet, {}).get(item)
        return change.pose if change else None

    def connect(self, source: Space, target: Space) -> None:
        """Declare a cross-frame geometry dependency when recovering a graph."""
        self.check_access()
        self._links.connect(source, target)

    def related(
        self, sheet: Space, local: Mapping[Space, Change]
    ) -> dict[Space, dict[Space, Change]]:
        self.check_access()

        def outstanding(item: Space) -> Change | None:
            change = self.change(item)
            if self._preview:
                change = self._preview.unsubmitted(item, change)
            return change

        return self._links.related(sheet, local, outstanding)

    def follow_ancestors(self, item: Space) -> None:
        """Index only components that need work beyond a rigid parent motion."""
        self.check_access()
        parent = item.parent
        while parent and parent is not item.definition:
            self.preserve(self._dependents, parent)
            items = self._dependents.setdefault(parent, set())
            if self._checkpoint:
                self._checkpoint.addition(items, item)
            items.add(item)
            parent = parent.parent

    def follow_branch(self, link: RelativeFrame, shared: Space) -> None:
        """Only motions below the shared frame can change an attachment offset."""
        self.check_access()
        self._index_branch(link.driver, shared, (link, False))
        self._index_branch(link.storage, shared, (link, True))

    def extend_branch(self, item: Space, previous_parent: Space) -> None:
        """A leaf adopted below its original surface gains intervening drivers."""
        self.check_access()
        for entry in self._companions.get(item, ()):
            self._index_branch(item.parent, previous_parent, entry)

    def _index_branch(
        self, current: Space | None, stop: Space, entry: tuple[RelativeFrame, bool]
    ) -> None:
        while current is not None and current is not stop:
            self.preserve(self._companions, current)
            self.append(self._companions.setdefault(current, []), entry)
            current = current.parent

    def before_motion(self, driver: Space) -> tuple[tuple[RelativeFrame, Transform, bool], ...]:
        self.check_access()
        if not (immediate := self._companions.get(driver)):
            return ()
        # A moved storage frame may also be reached through a separate driver
        # branch. Keep its explicit carry operation and visit each member once.
        affected = {link.member: (link, carry) for link, carry in immediate}
        members = list(affected)
        for member in members:
            for link, carry in self._companions.get(member, ()):
                if link.member not in affected:
                    affected[link.member] = link, carry
                    members.append(link.member)

        # Apply carries before their dependents inspect the new driver pose.
        # A driver can acquire its own attachment after a child was registered.
        ordered: list[tuple[RelativeFrame, Transform, bool]] = []
        for member in members:
            branch: list[tuple[RelativeFrame, Transform, bool]] = []
            while pair := affected.pop(member, None):
                link, carry = pair
                if carry and self._checkpoint:
                    self._checkpoint.offset(link)
                branch.append((link, link.local, carry))
                member = link.driver
            ordered.extend(reversed(branch))
        return tuple(ordered)

    def dependents(self, item: Space) -> tuple[Space, ...]:
        self.check_access()
        return tuple(self._dependents.get(item, ()))

    def deformed(self, parent: Space) -> bool:
        """Whether at least one monitored child left its reference pose."""
        self.check_access()
        return parent in self._relative_changes

    def mixed(self, item: Space, key: Control) -> None:
        """A displayed value represents multiple different source values.

        The first explicit assignment must reach all owners, even if it equals
        the representative. A rejected transaction keeps this requirement.
        """
        self.check_access()
        if self._checkpoint:
            self._checkpoint.addition(self._mixed, (item, key))
        self._mixed.add((item, key))

    def _change(self, item: Space, delta: Change | None) -> None:
        self.preserve(self._pages, item.sheet)
        page = self._pages.setdefault(item.sheet, {})
        self.preserve(page, item)
        if delta:
            page[item] = delta
        else:
            page.pop(item, None)
            if not page:
                del self._pages[item.sheet]

    def _notify(self, item: Space, delta: Change | None) -> None:
        if self._preview:
            self._preview.changed(item, delta)
            if self._preview.cancel_empty():
                delta = None
        self._links.record(item, delta, self._checkpoint)

    def withdraw(self, parent: Space, index: int, remaining: int) -> None:
        """Adjust both append boundaries if an earlier child left this container."""
        preview = self._preview
        original = self.change(parent)
        pending = preview.unsubmitted(parent, original) if preview else original
        if original and Control.CHILDREN in original:
            self._change(parent, original.without_child(index, remaining))
        if pending and Control.CHILDREN in pending:
            self._notify(parent, pending.without_child(index, remaining))

    def record(self, item: Space, key: Control, old: object, new: object) -> None:
        self.remember(item)
        mixed = (item, key) in self._mixed
        if not mixed and old == new:
            return
        preview = self._preview
        observed = preview is not None and preview.observed(item)
        watched = item in self._watching
        if not watched and not observed:
            return
        pose = (
            cast("Transform", old)
            if key is Control.POSE
            else item.local
            if key is Control.ATTACH
            else None
        )
        change = self.change(item)
        if watched and key is Control.POSE and item in self._references and item.parent:
            reference = self._references[item] or (change.pose if change else None) or old
            delta = int(new != reference) - int(old != reference)
            if delta:
                self.preserve(self._relative_changes, item.parent)
                count = self._relative_changes.get(item.parent, 0) + delta
                if count:
                    self._relative_changes[item.parent] = count
                else:
                    self._relative_changes.pop(item.parent, None)
        current = Change.accumulate(change, key, old, new, pose, force=mixed)
        if watched:
            self._change(item, current)
        if preview and observed:
            pending = preview.unsubmitted(item, change)
            current = Change.accumulate(pending, key, old, new, pose)
        self._notify(item, current)

    def projected(self, items: Mapping[Space, Change]) -> None:
        """An already lent contact need not be visited by the next remote query."""
        if self._preview and self._links:
            for item in items:
                remaining = self._preview.unsubmitted(item, self.change(item))
                self._links.record(item, remaining, self._checkpoint)

    @property
    def edited_pages(self) -> tuple[Space, ...]:
        self.check_access()
        return tuple(self._pages)

    @property
    def outstanding_pages(self) -> tuple[Space, ...]:
        """Include amendments to items first materialized inside this transaction."""
        self.check_access()
        return self._preview.pending_pages if self._preview else self.edited_pages

    def outstanding(self, sheet: Space) -> Mapping[Space, Change]:
        if self._preview is None:
            return self.pending(sheet)
        self.check_access()
        selected = self._preview.pending(sheet, self._pages.get(sheet, {}))
        return MappingProxyType(dict(selected))

    def change(self, item: Space) -> Change | None:
        """Look up one immutable control delta without copying its page."""
        self.check_access()
        return self._pages.get(item.sheet, {}).get(item)

    def pending(self, page: Space) -> Mapping[Space, Change]:
        """Return a snapshot. A retained mapping must never expose later edits."""
        self.check_access()
        return MappingProxyType(self._pages.get(page, {}).copy())

    def consume(
        self, undo: ExitStack, page: Space, edits: Mapping[Space, Change], *, complete: bool
    ) -> None:
        """A linked page can lend just a few controls to the current query."""
        self._require_publication(undo)
        if complete:
            self.guard_accept(undo, page)
            self.accept(page)
            return
        current = self._pages[page]
        self._guard_entries(undo, edits)
        undo.callback(current.update, {item: current[item] for item in edits})
        for item, change in edits.items():
            delta = current[item]
            if keep := delta.only(key for key in delta.before if key not in change):
                current[item] = keep
            else:
                del current[item]
        if not current:
            undo.callback(self._pages.__setitem__, page, current)
            del self._pages[page]
        self._accept_entries(edits)

    def accept(self, page: Space) -> None:
        self._require_publication()
        if edits := self._pages.pop(page, None):
            self._accept_entries(edits)

    def _accept_entries(self, edits: Mapping[Space, Change]) -> None:
        if self._mixed or self._references:
            for item, change in edits.items():
                if change.pose and item in self._references and self._references[item] is None:
                    self._references[item] = change.pose
                if self._mixed:
                    for key in change.before:
                        self._mixed.discard((item, key))
