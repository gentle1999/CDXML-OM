"""Shared error boundary for partially readable native objects."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from cdxml_om.core.errors import CodecError, ReferenceResolutionError

T = TypeVar("T")


def optional(read: Callable[[], T]) -> T | None:
    """An unreadable typed source remains available through OM validation."""
    try:
        return read()
    except (CodecError, ReferenceResolutionError):
        return None
