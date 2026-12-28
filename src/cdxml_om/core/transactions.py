"""The common lifecycle of a document or canvas unit of work."""

from __future__ import annotations

from asyncio import Task, current_task
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from functools import wraps
from threading import Lock, Thread, current_thread
from types import TracebackType
from typing import Concatenate, Generic, ParamSpec, Protocol, TypeVar
from weakref import ref

from cdxml_om.core.handles import LiveHandle

T = TypeVar("T")
V = TypeVar("V")
P = ParamSpec("P")
S = TypeVar("S", bound="_Editor")
_JOINED = nullcontext(None)


def _task() -> Task[object] | None:
    try:
        return current_task()
    except RuntimeError:  # The synchronous API needs no running event loop.
        return None


class _Editor(Protocol):
    def __cdxml_operation__(self) -> AbstractContextManager[None]: ...


def operation(method: Callable[Concatenate[S, P], T]) -> Callable[Concatenate[S, P], T]:
    """Hold an editor for a complete operation, including argument conversion."""

    @wraps(method)
    def run(editor: S, /, *args: P.args, **kwargs: P.kwargs) -> T:
        with editor.__cdxml_operation__():
            return method(editor, *args, **kwargs)

    return run


class Caller:
    """The task and thread of one live editor operation or borrowed drawing."""

    __slots__ = ("thread", "task")

    def __init__(self) -> None:
        # A prepared or closed handle can outlive the task that produced it.
        # Retaining the task here would also retain its result and context.
        self.thread = ref(current_thread())
        self.task = ref(task) if (task := _task()) is not None else None

    @property
    def local(self) -> bool:
        if self.thread() is not current_thread():
            return False
        if self.task is None:
            return _task() is None
        # A dead task is distinct from an owner outside an event loop.
        return (task := self.task()) is not None and task is _task()

    @property
    def finished(self) -> bool:
        # A loop can resume a suspended task on another thread. Its original
        # writer has still ended, so only an explicit discard can recover it.
        thread = self.thread()
        if thread is None or not thread.is_alive():
            return True
        if self.task is None:
            return False
        task = self.task()
        return task is None or task.done() or task.get_loop().is_closed()

    def matches(self, other: Caller) -> bool:
        if self.thread() is not other.thread():
            return False
        if self.task is None or other.task is None:
            return self.task is other.task
        return self.task() is other.task()


class Access(LiveHandle, Generic[T]):
    """Bind a live editor to its writer for the lifetime of a transaction.

    Tasks created inside a transaction inherit context variables. Compare the
    actual task and thread identities so a child cannot acquire the parent's
    writer. Independent snapshots do not share this gate.
    """

    def __init__(self) -> None:
        self.current: Transaction[T] | None = None
        self.block: Transaction[T] | None = None
        self.claim = Lock()
        self.generation = 0
        self._last: Caller | None = None
        self._since = 0
        self._caller: Caller | None = None
        self._reader: Thread | None = None
        self.recovery: Caller | None = None

    def check(self) -> None:
        writer = self.current or self.block
        owner = self.recovery or writer or self._caller
        if owner is None:
            return
        if not owner.local:
            raise RuntimeError("the active editor belongs to a different thread or task")
        block = self.block
        if block is not None and block is not self.current and not block.active:
            raise RuntimeError("transaction is closed inside this context")

    def advance(self, caller: Caller) -> None:
        # Remember consecutive claims by one owner without retaining completed
        # tasks, their return values or their thread's context.
        if self._last is None or not self._last.matches(caller):
            self._last = caller
            self._since = self.generation
        self.generation += 1

    def observed(self, generation: int, value: V) -> V:
        """Validate an optimistic scalar read without taking a lock per field.

        Comparing owners alone would miss a write that has already rolled
        back. Nested measurements may acquire and release this same editor
        during a read, so only another owner's intervening claims conflict.
        """
        if generation != self.generation:
            if self._since > generation or self._last is None or not self._last.local:
                raise RuntimeError("the active editor changed during a read")
        return value

    def borrow(self, release: ExitStack) -> None:
        """A synchronous reader holds the live projection under its history lock."""
        release.callback(setattr, self, "_reader", self._reader)
        self._reader = current_thread()

    def check_publication(self) -> None:
        self.check()
        # The history lock serializes other threads, but is reentrant here.
        if self._reader is current_thread():
            raise RuntimeError("cannot change a live revision during a read")
        if self._caller is not None:
            raise RuntimeError("cannot publish during another uncommitted operation")

    def operation(self) -> AbstractContextManager[None]:
        """Protect a whole live operation, including callbacks into the same editor.

        Never wait on another user's work. A nested call by the owner can
        reuse the outer operation without a new lock.
        """
        if (caller := self._caller) is not None:
            if not caller.local:
                raise RuntimeError("the active editor belongs to a different thread or task")
            return _JOINED
        return self._occupy()

    @contextmanager
    def _occupy(self) -> Generator[None, None, None]:
        with ExitStack() as release:
            try:
                claim = ExitStack()
                release.callback(claim.close)
                claim.enter_context(self.claim)
                self.check()
                if self._caller is None:
                    release.callback(setattr, self, "_caller", None)
                    self._caller = Caller()
                    self.advance(self._caller)
                claim.close()
                yield
            finally:
                release.close()


class _Rollback(Exception):
    """Signal an explicit rollback to a context manager without surfacing an error."""


class _Reentry(RuntimeError):
    """A rejected second entry must leave the enclosing block in control."""


class Transaction(LiveHandle, Generic[T]):
    """A single-use handle. An old handle never acts on a subsequent transaction."""

    def __init__(
        self, owner: Transactions[T], *, start: bool = False, nested: bool = False
    ) -> None:
        self._owner = owner
        self._scope: ExitStack
        self._opened = False
        self._nested = nested
        self._previous_block: Transaction[T] | None = None
        self._entered = False
        self._closed = False
        self._caller = Caller()
        self._lifetime = ref(self)
        if start:
            self._start()

    @property
    def active(self) -> bool:
        """Whether this level remains open, including while a child is current."""
        return self._opened and not self._closed

    @property
    def nested(self) -> bool:
        """Whether this handle was opened as a savepoint."""
        return self._nested

    @property
    def local(self) -> bool:
        """Whether this is the thread and task that opened the transaction."""
        return self._caller.local

    @property
    def owner_finished(self) -> bool:
        """Whether the originating thread or task has finished."""
        return self._caller.finished

    def _start(self) -> None:
        access = self._owner.access
        claim = ExitStack()
        # Two callers can race to enter the same prepared context. Until a
        # claim succeeds, its cleanup must never touch the winner's stack.
        scope = ExitStack()
        try:
            # Serialize only the claim, never the user's work. Keep its
            # release registered until ownership has crossed the handoff.
            claim.enter_context(access.claim)
            access.check_publication()
            if self._closed:
                raise RuntimeError("transaction is closed")
            parent = access.current
            if self._nested:
                if self._owner.flushing:
                    raise RuntimeError("cannot open a savepoint during flush")
                if parent is None or not parent.active:
                    raise RuntimeError("a savepoint requires an active transaction")
            elif parent is not None:
                raise RuntimeError("a transaction is already active")
            scope.callback(setattr, access, "current", parent)
            scope.callback(setattr, self, "_closed", True)
            # A context can be prepared in one task and entered in another.
            self._caller = Caller()
            self._scope = scope
            access.current = self
            access.advance(self._caller)
            claim.close()
            scope.enter_context(self._owner.open_scope(self._nested))
            self._opened = True
        except BaseException as exc:
            try:
                scope.__exit__(type(exc), exc, exc.__traceback__)
            finally:
                claim.close()
            raise

    def __enter__(self) -> Transaction[T]:
        # A handle from begin() already owns a writer on the first line.
        # Keep that line inside the cleanup region, even for a cancellation
        # on entry (a stand-alone "try" emits a separate line on CPython).
        try: return self._enter()  # noqa: E701  # fmt: skip
        except _Reentry:
            raise
        except BaseException:
            self._release()
            raise

    def _enter(self) -> Transaction[T]:
        if self._entered:
            raise _Reentry("cannot re-enter a transaction")
        if self.active:
            # A callback may hold a manual handle. Rejected entry must not
            # consume its with-block or alter the caller's active level.
            try:
                self._owner.access.check_publication()
            except RuntimeError as error:
                raise _Reentry(str(error)) from error
            if self._owner.flushing:
                raise _Reentry("cannot enter a transaction during flush")
            if self._owner.current is not self:
                raise _Reentry("cannot enter a transaction with an active savepoint")
        else:
            self._start()
        self._entered = True
        self._previous_block = self._owner.access.block
        self._owner.access.block = self
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try: self._exit(exc_type, exc, tb)  # noqa: E701  # fmt: skip
        except BaseException:
            self._release()
            raise

    def _exit(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._owner.access.block is self and not self.local:
            self._owner.access.check()
        if self.active and self._owner.current is not self:
            self._owner.access.check_publication()
            # Clean up manual descendants inside the recovery region, so
            # even an interrupted unwind can finish releasing its levels.
            self._release()
            if exc_type is None:
                raise RuntimeError("close the active savepoint before its parent")
            return
        self._finish(exc_type, exc, tb)
        self._leave()

    def _leave(self) -> None:
        """Unlock a block only at lexical exit, even after an early rollback."""
        if self._owner.access.block is self and not self.active and self.local:
            self._owner.access.block = self._previous_block
            self._previous_block = None

    def _release(self) -> None:
        """Recover an interrupted handoff without closing another caller's block."""
        if self.local and not self._owner.flushing:
            try:
                if self.active:
                    while self._owner.current is not self:
                        child = self._owner.current
                        if child is None or not child.active:
                            return
                        child.rollback()
                        child._leave()
                    self.rollback()
            finally:
                self._leave()

    def __del__(self) -> None:
        # An open manual stack can die with its editor. Its weak references
        # are cleared before GC finalizes the suspended generators, whose
        # order is unspecified. Never take over a reachable writer.
        if not hasattr(self, "_lifetime") or self._lifetime() is not None or not self.active:
            return
        self._owner.access.block = None
        while (current := self._owner.current) is not None and current.active:
            # Collection may run on a different thread from the last edit.
            current._caller = Caller()
            current.rollback()

    def _finish(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if not self.active:
            return
        self._owner.access.check_publication()
        if self._owner.current is not self:
            raise RuntimeError("close the active savepoint before its parent")
        try:
            if self._owner.flushing:
                raise RuntimeError("cannot close a transaction during flush")
            self._closed = True
            self._scope.__exit__(exc_type, exc, tb)
        except BaseException as error:
            # Cancellation can also arrive while entering the closing phase.
            # A nested close during a flush must leave its caller in charge.
            if not self._owner.flushing and self._owner.current is self:
                self._scope.__exit__(type(error), error, error.__traceback__)
            raise

    def flush(self) -> T:
        """Solve pending edits while retaining their inverses. A failed flush aborts."""
        if not self.active:
            raise RuntimeError("transaction is not active")
        if self._owner.current is not self:
            self._owner.access.check()
            raise RuntimeError("flush through the active savepoint")
        return self._owner.flush()

    def commit(self) -> None:
        """Merge a savepoint, or solve and publish the root transaction."""
        self._finish(None, None, None)

    def rollback(self) -> None:
        """Discard changes since begin, including changes already flushed."""
        self._finish(_Rollback, _Rollback(), None)


class Transactions(LiveHandle, Generic[T]):
    """One writer per owner. Context exit performs its final solve and publication."""

    def __init__(
        self,
        context: Callable[[bool], AbstractContextManager[None]],
        flush: Callable[[], T],
        *,
        access: Access[T] | None = None,
    ) -> None:
        self.open_scope = context
        self.solve = flush
        self.access: Access[T] = access or Access()
        self.flushing = False

    @property
    def current(self) -> Transaction[T] | None:
        return self.access.current

    @property
    def in_transaction(self) -> bool:
        return self.current is not None

    def begin(self) -> Transaction[T]:
        return Transaction(self, start=True)

    def begin_nested(self) -> Transaction[T]:
        """Open a reversible child level without forcing pending work."""
        return Transaction(self, start=True, nested=True)

    @property
    def in_nested_transaction(self) -> bool:
        current = self.current
        return current is not None and current.nested

    def transaction(self) -> AbstractContextManager[Transaction[T]]:
        """Open lazily. Both entry points share ownership, recovery and release."""
        return Transaction(self)

    def flush(self, solve: Callable[[], T] | None = None) -> T:
        self.access.check_publication()
        request = solve or self.solve
        active = self.current
        if active is None:
            with self.access.operation():
                return request()
        if not active.active:
            raise RuntimeError("transaction is closing")
        if self.flushing:
            raise RuntimeError("cannot re-enter a flush")
        try:
            self.flushing = True
            result = request()
            self.flushing = False
            return result
        except BaseException:
            self.flushing = False
            active.rollback()
            raise

    def commit(self) -> None:
        if (current := self.current) is not None:
            current.commit()

    def rollback(self) -> None:
        access = self.access
        current = access.current or access.block
        if current is None:
            return
        if current.local or not current.owner_finished:
            current.rollback()
            return
        # An abandoned manual writer can no longer close its own levels.
        # Only an explicit editor rollback can discard them. Never admit a
        # reader, a commit or a stale handle to an abandoned draft.
        with ExitStack() as release:
            try:
                claim = ExitStack()
                release.callback(claim.close)
                claim.enter_context(access.claim)
                if access.recovery is not None:
                    access.check()
                    return
                if (access.current or access.block) is not current:
                    return
                release.callback(setattr, access, "recovery", None)
                access.recovery = Caller()
                access.advance(access.recovery)
                access.block = None
                claim.close()
                while (level := access.current) is not None and level.active:
                    level.rollback()
            finally:
                release.close()
