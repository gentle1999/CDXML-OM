"""Retain one typed document. Only an outstanding reader needs a detached snapshot."""

from __future__ import annotations

from collections.abc import Callable, Generator, Mapping
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from threading import RLock
from typing import TypeVar
from weakref import ref

from cdxml_om._generated.models import Annotation, Bond, Fragment, Group, Node, ReactionScheme
from cdxml_om._generated.models import Page as Sheet
from cdxml_om.core.document import CDXMLDocument, MemberOrder
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.transactions import Access

from ..changes import Change, Control, Journal, Publication
from ..coordinates import Space
from ..drawing import Page
from ..observations import ProjectionInputs
from ..parts import Part
from . import bounds, page_links
from .context import Handle, Projection
from .edits import Submission
from .graph.captions import synchronize_labels
from .history import Amendments, Origins
from .illustrations import complete
from .illustrations.assembly import Assembly
from .protocol import accept_bindings, page_header
from .revisions import Drawing as Drawing
from .revisions import Frame as Frame
from .revisions import LayoutStats as LayoutStats

R = TypeVar("R")


@dataclass(frozen=True, slots=True)
class _Revision:
    """One publication point, including requests that reused the last drawing."""

    projection: Projection | None
    frames: tuple[BoundingBox, ...]
    stats: LayoutStats = LayoutStats()
    latest: ref[Drawing] | None = None


@dataclass(frozen=True, slots=True)
class _Mark:
    """A parent revision plus the boundary of its native undo log."""

    head: _Revision
    steps: int
    loan: object | None = None


@dataclass(slots=True)
class _Work:
    """Projections are amended in place. Only an abort closes their undo logs."""

    head: _Revision
    inputs: ProjectionInputs
    undo: ExitStack = field(default_factory=ExitStack)
    reader: ExitStack = field(default_factory=ExitStack)
    loan: object | None = None
    steps: list[ExitStack] = field(default_factory=list[ExitStack])
    observations: ExitStack = field(default_factory=ExitStack)
    projections: ExitStack = field(default_factory=ExitStack)
    origins: Origins = field(default_factory=Origins)
    # The same member order as the component factories use on a single flush.
    order: MemberOrder = field(
        default_factory=lambda: MemberOrder(
            {
                Group: (None, ReactionScheme, Annotation),
                Fragment: (Node, Bond, None, Annotation),
            }
        )
    )
    inverse: tuple[Space, Control, _Mark] | None = None

    def borrow(self) -> ExitStack:
        """Only the newest drawing can still borrow this mutable projection.

        A previous reader has either been released or detached before another
        view is created. Replace its rollback action instead of accumulating
        callbacks for every transient export.
        """
        self.reader.close()
        self.loan = object()
        return self.reader

    def mark(self) -> _Mark:
        return _Mark(self.head, len(self.steps), self.loan)

    def observe(self, ctx: Projection, undo: ExitStack) -> None:
        """Cold reads after a flush belong to the same scope as its writes."""
        self.observations.close()
        step = ExitStack()
        self.projections.callback(step.close)
        self.steps.append(step)
        self.observations.enter_context(ctx.doc.__cdxml_recording__(step))
        step.callback(undo.close)

    def restore(self, mark: _Mark) -> None:
        """Only writes after a rolled back savepoint lose their native bindings."""
        if self.loan is not mark.loan:
            self.reader.close()
            self.loan = None
        self.observations.close()
        while len(self.steps) > mark.steps:
            self.steps[-1].close()
            self.steps.pop()
        self.head = mark.head
        self.inverse = None
        if self.steps:
            ctx = self.head.projection
            assert ctx is not None
            self.observations.enter_context(ctx.doc.__cdxml_recording__(self.steps[-1]))

    def cancel_empty(self, published: _Revision) -> None:
        """A net-zero root can retain the exact original publication and spelling."""
        if self.inputs.reset or self.inputs.cancel_empty():
            if self.head.latest and (result := self.head.latest()):
                result.detach()
            self.restore(_Mark(published, 0))
            self.inputs.reset = False
        elif self.inverse:
            item, key, before = self.inverse
            if self.inputs.reversed(item, key):
                if self.head.latest and (result := self.head.latest()):
                    result.detach()
                self.restore(before)

    def remember(self, requests: Mapping[int, Mapping[Space, Change]]) -> None:
        self.inverse = None
        if len(requests) == 1:
            if target := self.inputs.independent(next(iter(requests.values()))):
                self.inverse = (*target, self.mark())

    def publish(self, journal: Journal, ready: Mapping[Space, int]) -> None:
        """Transfer watches and consume the original changes exactly once."""
        if self.inputs.additions:
            journal.guard_watches(self.undo, self.inputs.additions)
            for item in self.inputs.additions:
                journal.watch(item)
        if any(journal.outstanding(sheet) for sheet in journal.outstanding_pages):
            raise RuntimeError("cannot publish a partial preview")
        active = {ready[sheet] for sheet in journal.edited_pages}
        active.update(ready[item.sheet] for item in self.inputs.additions if item.sheet in ready)
        for sheet in journal.edited_pages:
            journal.guard_accept(self.undo, sheet)
            journal.accept(sheet)
        if active:
            stats = replace(self.head.stats, pages=tuple(sorted(active)))
            self.head = replace(self.head, stats=stats)


class Session(LiveHandle):
    def __init__(
        self,
        projection: Projection | None = None,
        *,
        managed: bool = False,
        publication: Publication | None = None,
        access: Access[Drawing] | None = None,
    ) -> None:
        self._access = ref(access) if access is not None else None
        self.publication = publication or Publication()
        self._managed = managed or projection is not None
        if projection is not None:
            accept_bindings(projection, imported=True)
            with self.publication.writing(ExitStack()):
                projection.open()
        self._ready: dict[Space, int] = (
            {page: number for number, page in enumerate(projection.frames, 1)} if projection else {}
        )
        self._deferred: set[int] = set()
        self._published = _Revision(
            projection, tuple(projection.frames.values()) if projection else ()
        )
        self._history = RLock()
        self._solving = False
        self._work: _Work | None = None

    @property
    def _current(self) -> _Revision:
        return self._work.head if self._work is not None else self._published

    @contextmanager
    def transaction(self, journal: Journal) -> Generator[ExitStack, None, None]:
        """Publish a single revision after all flushes and the final solve succeed."""
        self._check_read()
        if self._work is not None:
            raise RuntimeError("a transaction is already active")
        base = self._published
        work = _Work(replace(base), ProjectionInputs())
        work.undo.callback(setattr, self, "_work", None)
        work.undo.callback(work.projections.close)
        work.undo.callback(work.observations.close)
        # Arm the lock and its release together before exposing a draft.
        # Readers can use the history throughout the user's transaction.
        abort, guard = ExitStack(), ExitStack()
        abort.callback(guard.close)
        abort.callback(work.undo.close)
        abort.callback(work.reader.close)
        abort.callback(guard.enter_context, self._history)
        try:
            self._work = work
            with work.observations, journal.editing(work.undo, work.inputs):
                yield work.undo
                with self.publication.writing(work.undo):
                    work.publish(journal, self._ready)
            self._work = None
            self._published = work.head
        except BaseException:
            if self._published is base:
                abort.close()
            raise
        finally:
            # Even an interruption in the abort handler drains each inverse
            # once. A completed publication can only release its undo log.
            if self._published is base:
                abort.close()
            else:
                work.undo.pop_all()

    @contextmanager
    def savepoint(self, journal: Journal) -> Generator[ExitStack, None, None]:
        """A child can flush without publishing or consuming the parent's inputs."""
        self._check_read()
        work = self._work
        if work is None:
            raise RuntimeError("a savepoint requires an active canvas transaction")
        # Returning to the original controls can rewind the native projection
        # before this child opens. A historical reader may still be branching
        # from it even after the most recent drawing was released.
        with ExitStack() as entry:
            try:
                entry.enter_context(self._history)
                work.cancel_empty(self._published)
            finally:
                entry.close()
        work.inverse = None
        mark = work.mark()
        restore = ExitStack()

        # Arm a second drain before entering any Python cleanup code. Even
        # interruption on the first line of revert must leave a usable parent.
        recovery = ExitStack()
        recovery.callback(work.restore, mark)

        def revert() -> None:
            work.restore(mark)
            recovery.pop_all()

        rollback = ExitStack()
        rollback.callback(recovery.close)
        rollback.callback(revert)
        rollback.callback(restore.close)
        guard, release = ExitStack(), ExitStack()
        release.callback(guard.close)
        release.callback(rollback.close)
        release.callback(guard.enter_context, self._history)
        try:
            with work.inputs.savepoint(restore), journal.savepoint(restore):
                yield restore
            rollback.pop_all()
            release.close()
        except BaseException:
            release.close()
            raise
        finally:
            release.close()

    @property
    def stats(self) -> LayoutStats:
        return self._published.stats

    @property
    def _ctx(self) -> Projection | None:
        return self._current.projection

    @property
    def _frames(self) -> tuple[BoundingBox, ...]:
        return self._current.frames

    def _check_read(self) -> None:
        if self._solving:
            raise RuntimeError("cannot read an uncommitted canvas revision")

    def get(self, object_id: int) -> Handle | None:
        self._check_read()
        if self._ctx is None:
            return None
        obj = self._ctx.doc.get(object_id)
        return self._ctx.logical.get(obj) if obj is not None else None

    def object_id(self, item: Handle) -> int | None:
        self._check_read()
        if self._ctx is None or item not in self._ctx.objects:
            return None
        return getattr(self._ctx.objects[item], "id", None)

    def _commit(
        self,
        ctx: Projection,
        pages: tuple[Page, ...],
        requests: Mapping[int, Mapping[Space, Change]],
        transaction: ExitStack,
        requested: int | None,
    ) -> tuple[LayoutStats, tuple[BoundingBox, ...]]:
        """A new page is one children change, applied by the usual component rules.

        Earlier headers may be needed to address a later page. Their contents
        remain pending until requested. Only document resources and sheet
        dimensions need bootstrapping before the first control can run.
        """
        controls = 0
        count = len(ctx.objects)
        first = not self._managed or self._ctx is None
        work = self._work
        changed = tuple(requests)
        restore = Amendments()
        if work:
            requests = restore.prepare(work.inputs, requests, work.origins)
        with (
            self.publication.writing(transaction),
            ctx.doc.__cdxml_ordering__(work.order) if work else nullcontext(),
            ctx.batch(
                validate=first,
                watch=self._managed and not work,
                transaction=transaction,
            ) as undo,
            work.origins.tracking(ctx, undo, restore) if work else nullcontext(),
        ):
            if first:
                with ctx.doc.__cdxml_constructing__():
                    ctx.defaults(pages[0].units)
            imported: list[Page] = []
            submission = Submission(ctx, work.inputs if work else None)
            for number in changed:
                if len(ctx.frames) < number:
                    with ctx.doc.__cdxml_constructing__():
                        for added in pages[len(ctx.frames) : number]:
                            page_header().create(ctx, added, len(pages) == 1)
                source = pages[number - 1]
                initial = source not in self._ready
                edits = requests[number]
                if initial and work:
                    work.inputs.materialize(source)
                if not initial:
                    if work:
                        controls += work.inputs.stage(
                            source,
                            edits,
                            complete=requested in (None, number),
                            retained=work.origins.retained,
                        )
                        source.units.__cdxml_changes__.projected(edits)
                    else:
                        controls += sum(len(delta.before) for delta in edits.values())
                submission.apply(edits, initial=initial)
                if initial and source.parts:
                    with ctx.doc.__cdxml_constructing__():
                        assembly = Assembly(ctx)
                        assembly.add(
                            ctx.native(source, Sheet), Part("page", (), source.parts), (0, 0)
                        )
                        assembly.finish()
                if initial and source.units.presentation is not None:
                    imported.append(source)
            submission.finish()
            if imported:
                complete(ctx, imported, first=first)
            # A freshly attached graph can already contain edited chemical
            # labels, on a new sheet as well as on an imported one. Resolve
            # just the new handles after their contacts have been installed.
            if ctx.stage:
                for number in changed:
                    synchronize_labels(ctx, pages[number - 1])
            for source in imported:
                bounds.restore(ctx, source)
            if imported:
                bounds.restore_crop(ctx, imported[0])
            for number in changed:
                ctx.doc.__cdxml_drawing__(ctx.native(pages[number - 1], Sheet))
            accept_bindings(ctx)
            if work:
                work.inputs.bind(ctx.additions)
            for number in changed:
                source = pages[number - 1]
                if self._managed and source not in self._ready:
                    undo.callback(self._ready.pop, source, None)
                    self._ready[source] = number
                    if number in self._deferred:
                        undo.callback(self._deferred.add, number)
                        self._deferred.remove(number)
            # Headers are append-only. A local change reuses the immutable page index.
            frames = () if first else self._frames
            if first or len(frames) != len(ctx.frames):
                if self._managed:
                    deferred = set(range(len(frames) + 1, len(ctx.frames) + 1)).difference(changed)
                    undo.callback(self._deferred.difference_update, deferred)
                    self._deferred.update(deferred)
                frames = tuple(ctx.frames.values())
            additions = len(ctx.objects) - count
            prior = self._current.stats
            if work:
                # Expose one immutable, ordered set of pages at publication.
                # A repeat edit need not copy or sort earlier preview pages.
                if prior.revision > self.stats.revision:
                    controls += prior.controls
                    additions += prior.additions
            stats = LayoutStats(self.stats.revision + 1, changed, controls, additions)
            return stats, frames

    def solve(self, pages: tuple[Page, ...], *, page: int | None = None) -> Drawing:
        return self.request(pages, page, lambda drawing: drawing)

    def request(self, pages: tuple[Page, ...], page: int | None, read: Callable[[Drawing], R]) -> R:
        """Complete the requested output before accepting its implicit layout."""
        self._check_read()
        with ExitStack() as release:
            try:
                release.enter_context(self._history)
                self._check_read()
                release.callback(setattr, self, "_solving", False)
                self._solving = True
                if pages:
                    pages[0].units.__cdxml_changes__.solving(release)
                return self._solve(pages, page, read)
            finally:
                release.close()

    def _changes(
        self, pages: tuple[Page, ...], page: int | None
    ) -> dict[int, Mapping[Space, Change]]:
        """Freeze the selected control deltas before touching the native projection."""

        def initial(number: int) -> Mapping[Space, Change]:
            return {pages[number - 1]: Change({Control.CHILDREN: 0})}

        if not self._managed:
            numbers = page_links.dependencies(pages, page) if page else range(1, len(pages) + 1)
            return {n: initial(n) for n in numbers}
        if not pages:
            return {}
        journal = pages[0].units.__cdxml_changes__
        if page is not None:
            sheet = pages[page - 1]
            if sheet not in self._ready:
                return {page: initial(page)}
            local = journal.outstanding(sheet)
            requests: dict[int, Mapping[Space, Change]] = {
                self._ready[owner]: edits for owner, edits in journal.related(sheet, local).items()
            }
            if local:
                requests[page] = local
            return dict(sorted(requests.items()))

        dirty = {
            self._ready[sheet]: edits
            for sheet in journal.outstanding_pages
            if sheet in self._ready and (edits := journal.outstanding(sheet))
        }
        numbers = (
            *sorted(dirty.keys() | self._deferred),
            *range(len(self._frames) + 1, len(pages) + 1),
        )
        return {n: dirty[n] if n in dirty else initial(n) for n in numbers}

    def _view(
        self, ctx: Projection, frames: tuple[BoundingBox, ...], stats: LayoutStats
    ) -> Drawing:
        return Drawing.__cdxml_borrow__(
            ctx.doc,
            frames,
            stats.revision,
            history=self._history,
            rollback=self._work.borrow() if self._work else None,
            access=self._access,
        )

    def _solve(self, pages: tuple[Page, ...], page: int | None, read: Callable[[Drawing], R]) -> R:
        if not pages and self._ctx is None:
            raise ValueError("add a page before exporting the canvas")
        if page is not None and not 1 <= page <= len(pages):
            raise ValueError(f"page {page} is unavailable")
        work = self._work
        if work:
            work.cancel_empty(self._published)
        current = self._current
        previous = current.latest() if current.latest and self._managed else None
        ctx = current.projection if self._managed else None
        changed = self._changes(pages, page)
        if not changed:
            assert ctx is not None
            stats = current.stats if work else LayoutStats(current.stats.revision)
            result = previous or self._view(ctx, current.frames, stats)
            value = read(result)
            clean = _Revision(ctx, current.frames, stats, ref(result))
            if work:
                work.head = clean
            else:
                self._published = clean
            return value
        if previous:
            previous.detach()

        ctx = ctx or Projection(CDXMLDocument.new())
        # Keep the same inverses across *all* native and adapter context exits.
        # A cancellation either sees the old pointer and rolls everything back
        # or sees the complete new revision, including its consumed page edits.
        undo = ExitStack()
        if work:
            work.remember(changed)
            work.observe(ctx, undo)
        try:
            stats, frames = self._commit(ctx, pages, changed, undo, page)
            result = self._view(ctx, frames, stats)
            candidate = _Revision(ctx, frames, stats, ref(result))
            if work:
                work.head = candidate
                return read(result)
            # A failed renderer can have filled a cold page or projection cache.
            # Keep those reads in the same undo log as the tentative changes.
            with ctx.doc.__cdxml_recording__(undo):
                value = read(result)
            if self._managed:
                # The encoder may observe pending inputs. Keep them visible until
                # the output has succeeded and the revision is ready to publish.
                with self.publication.writing(undo):
                    for number, edits in changed.items():
                        source = pages[number - 1]
                        source.units.__cdxml_changes__.consume(
                            undo, source, edits, complete=page in (None, number)
                        )
            self._published = candidate
            return value
        except BaseException:
            if self._current is current:
                undo.close()
            raise
        finally:
            if self._current is current:
                undo.close()
            elif not work:
                undo.pop_all()
