"""Interrupt on the first instruction of each publication phase, once per test."""

import inspect
import sys
from contextlib import contextmanager

from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.canvas.adapters.session import Session
from cdxml_om.core.transactions import Transaction

STOPS = {
    "after-commits": (Projection.batch, "for native in self._retired:"),
    "before-revision": (Session._solve, "self._published = candidate"),
    "begin-close": (Transaction._exit, "if self._owner.access.block is self and not self.local:"),
    "before-final-revision": (Session.transaction, "self._published = work.head"),
    "after-final-revision": (Session.transaction, "work.undo.pop_all()"),
}


def target(name):
    fn, text = STOPS[name]
    fn = inspect.unwrap(fn)
    lines, pos = inspect.getsourcelines(fn)
    (line,) = [pos + i for i, s in enumerate(lines) if s.strip() == text]
    return fn.__code__, line


@contextmanager
def interrupt(when, hook=None):
    code, line = target(when)
    found = []
    old = sys.gettrace()

    def trace(frame, event, arg):
        if frame.f_code is not code:
            return None
        if event == "line" and frame.f_lineno == line and not found:
            found.append(line)
            if hook:
                hook()
            raise KeyboardInterrupt(when)
        return trace

    try:
        sys.settrace(trace)
        yield
    finally:
        sys.settrace(old)
        assert found
