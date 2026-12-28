"""Deterministic, single cancellation at each reached line on this interpreter."""

from __future__ import annotations

import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor


def interrupt(operation, module, stop):
    visits = 0

    def trace(frame, event, arg):
        nonlocal visits
        if frame.f_globals["__name__"] != module:
            return None
        if event == "line":
            visits += 1
            if visits == stop:
                raise KeyboardInterrupt("injected cancellation")
        return trace

    old = sys.gettrace()
    try:
        sys.settrace(trace)
        operation()
    except KeyboardInterrupt as exc:
        assert str(exc) == "injected cancellation" and visits == stop
    else:
        assert stop is None
    finally:
        sys.settrace(old)
    return visits


def each_interruption(exercise, *args):
    lines = exercise(*args, stop=None)
    assert lines
    for stop in range(1, lines + 1):
        exercise(*args, stop=stop)


def foreign_read(view):
    def visit():
        # Never block the test thread on a lock left by an interrupted writer.
        for lock in (view._history, view._reader):
            assert lock.acquire(blocking=False), "reader lock leaked"
            lock.release()
        return view.to_cdxml()

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(visit).result(timeout=5)


def foreign(visitor, attempt):
    if visitor == "thread":
        with ThreadPoolExecutor(1) as pool:
            pool.submit(attempt).result(timeout=5)
    else:
        # asyncio.run starts a different task on the same OS thread.
        async def child():
            attempt()

        asyncio.run(child())
