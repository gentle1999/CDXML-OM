"""Ownership rules shared by live editor handles."""

from __future__ import annotations

from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from types import TracebackType
from typing import ClassVar, Never, ParamSpec, Self, SupportsIndex, TypeVar, final

P = ParamSpec("P")
T = TypeVar("T")
E = TypeVar("E", bound=AbstractContextManager[object] | Callable[..., bool | None])


@final
class UndoLog(ExitStack):
    """Keep savepoint boundaries in O(1) and roll back without Python recursion."""

    def __init__(self, *, deferred: bool = False) -> None:
        super().__init__()
        self._earlier: list[UndoLog] = []
        self._transfer = not deferred

    def defer(self) -> None:
        """Keep setup guards for local rollback, but skip transfer on empty release."""
        self._transfer = False

    def changed(self) -> None:
        """An existing inverse acquired additional mutable state."""
        self._transfer = True

    def callback(
        self, callback: Callable[P, T], /, *args: P.args, **kwds: P.kwargs
    ) -> Callable[P, T]:
        self._transfer = True
        return super().callback(callback, *args, **kwds)

    def push(self, exit: E) -> E:
        self._transfer = True
        return super().push(exit)

    def enter_context(self, cm: AbstractContextManager[T]) -> T:
        self._transfer = True
        return super().enter_context(cm)

    def enlist(self, parent: ExitStack) -> None:
        """Place this log between the parent's earlier and later writes."""
        if not self._transfer and not self._earlier:
            return
        if isinstance(parent, UndoLog):
            parent._include(self)
        else:
            parent.callback(self.close)

    def _include(self, child: UndoLog) -> None:
        self._earlier.extend((super().pop_all(), child))

    def pop_all(self) -> Self:
        target = None
        try:
            target = super().pop_all()
            target._transfer = self._transfer
            target._earlier, self._earlier = self._earlier, []
            return target
        except BaseException:
            # The caller still owns this log if the handoff was interrupted.
            if target is not None:
                self._earlier.append(target)
            raise

    def _ordered(self) -> ExitStack:
        # Visit the latest writes first, then let ExitStack itself handle
        # errors and suppression for the resulting sequence of plain stacks.
        order: list[UndoLog] = []
        pending: list[UndoLog] = [self]
        while pending:
            block = pending.pop()
            order.append(block)
            pending.extend(block._earlier)
        stack = ExitStack()
        for block in reversed(order):
            stack.push(super(UndoLog, block).__exit__)
        return stack

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        tb: TracebackType | None,
        /,
    ) -> bool | None:
        # A cancellation during traversal must not strand a consumed callback.
        try: return self._ordered().__exit__(kind, error, tb)  # noqa: E701  # fmt: skip
        except BaseException:
            self._ordered().close()
            raise
        finally:
            self._earlier.clear()


@contextmanager
def restore_writer(owner: object, attribute: str) -> Generator[None, None, None]:
    """Return a writer slot to its enclosing journal on every exit.

    Register the inverse before installing a child. Drain it explicitly as
    well as via the surrounding context, since cancellation can interrupt
    the release itself while a child is already rolling back.
    """
    with ExitStack() as restore:
        restore.callback(setattr, owner, attribute, getattr(owner, attribute))
        try:
            yield
        finally:
            restore.close()


class LiveHandle:
    """A live handle belongs to one editor and cannot be copied independently."""

    __slots__ = ()

    __cdxml_copy_hint__: ClassVar[str] = "Copy the document or take a drawing snapshot instead."

    def __reduce_ex__(self, protocol: SupportsIndex, /) -> Never:
        # copy, deepcopy and pickle all use this reconstruction protocol.
        # Defining __copy__ instead would advertise live cursors as clonable
        # to itertools.tee and prevent its normal buffering of a single cursor.
        raise TypeError(f"cannot copy live {type(self).__name__}. {self.__cdxml_copy_hint__}")
