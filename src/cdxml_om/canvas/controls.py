"""Immutable inputs shared by the authoring journal and projection cursors."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum, auto
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .coordinates import Transform


class Control(Enum):
    POSE = auto()
    DEPTH = auto()
    OFFSET = auto()
    FOLLOW = auto()
    END = auto()
    SWEEP = auto()
    LENGTH = auto()
    SIZE = auto()
    STROKE_WIDTH = auto()
    PATTERN = auto()
    HEADS = auto()
    ARROW_PAINT = auto()
    RADIUS = auto()
    DASHED = auto()
    FILLED = auto()
    COLOR = auto()
    CONTENT = auto()
    ATTACH = auto()
    CHILDREN = auto()
    LINKS = auto()
    LABELS = auto()
    LABEL_LAYOUT = auto()
    ELEMENT = auto()


@dataclass(frozen=True, slots=True, init=False)
class Change:
    """Keep the first value of each edited control, coalescing intermediate poses."""

    before: Mapping[Control, object]
    pose: Transform | None

    def __init__(
        self, before: Mapping[Control, object] | None = None, pose: Transform | None = None
    ) -> None:
        object.__setattr__(self, "before", MappingProxyType(dict(before or {})))
        object.__setattr__(self, "pose", pose)

    @staticmethod
    def accumulate(
        previous: Change | None,
        key: Control,
        old: object,
        new: object,
        pose: Transform | None,
        *,
        force: bool = False,
    ) -> Change | None:
        """The authoring journal and each projection interval use the same algebra.

        A transfer and a direct gesture share one initial frame. In particular
        the second operation cannot substitute the destination parent's axes.
        """
        before = dict(previous.before) if previous else {}
        start = before.setdefault(key, old)
        frame = (previous.pose if previous else None) or pose
        if not force and new == start:
            del before[key]
            if Control.POSE not in before and Control.ATTACH not in before:
                frame = None
        return Change(before, frame) if before else None

    def without_child(self, index: int, remaining: int) -> Change | None:
        """Correct the first pending append when a caption leaves this container."""
        if Control.CHILDREN not in self:
            return self
        start = self.start(Control.CHILDREN, remaining)
        if index < start:
            return Change({**self.before, Control.CHILDREN: start - 1}, self.pose)
        if start == remaining:
            return self.only(key for key in self.before if key is not Control.CHILDREN)
        return self

    def only(self, controls: Iterable[Control]) -> Change | None:
        """Carry the previous frame only with the controls that actually changed it."""
        before = {key: self.before[key] for key in controls}
        if not before:
            return None
        if len(before) == len(self.before):
            return self
        pose = self.pose if Control.POSE in before or Control.ATTACH in before else None
        return Change(before, pose)

    def start(self, key: Control, length: int) -> int:
        """First newly appended child, or the end of an unchanged collection."""
        index = self.before.get(key, length)
        assert isinstance(index, int)
        return index

    def __contains__(self, key: Control) -> bool:
        return key in self.before
