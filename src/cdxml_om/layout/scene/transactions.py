"""Shared commit boundary for indexed mutations and geometry publications."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import ExitStack, contextmanager

from cdxml_om.core.handles import UndoLog


@contextmanager
def savepoint(
    parent: ExitStack | None = None, *, nested: bool = False
) -> Generator[ExitStack, None, None]:
    """Keep every inverse live until all enclosed writers have exited.

    A successful nested operation transfers its callbacks to the parent in
    one step. A failed one leaves the enclosing edit free to continue.
    """
    undo = UndoLog() if nested else ExitStack()
    actions = undo
    transferred = False
    try:
        yield undo
        # The writer may retain its temporary stack. Empty that handle and
        # keep the new owner protected until the parent accepts the transfer.
        actions = undo.pop_all()
        if parent is not None and isinstance(actions, UndoLog):
            actions.enlist(parent)
        elif parent is not None:
            parent.callback(actions.close)
        transferred = True
    except BaseException as error:
        actions.__exit__(type(error), error, error.__traceback__)
        raise
    finally:
        # A cancellation can interrupt the exception handler itself. ExitStack
        # consumes each callback once, so this drains only outstanding inverses.
        if not transferred:
            actions.close()
