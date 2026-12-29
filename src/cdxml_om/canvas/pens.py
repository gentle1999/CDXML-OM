"""Local stroke dimensions independent of the current projection."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import NamedTuple


class LinePattern(StrEnum):
    SOLID = "solid"
    DASHED = "dashed"
    WAVY = "wavy"
    BOLD = "bold"
    DASHED_BOLD = "dashed-bold"


class HeadSide(StrEnum):
    NONE = "none"
    FULL = "full"
    HALF_LEFT = "half-left"
    HALF_RIGHT = "half-right"

    @property
    def half(self) -> bool:
        return self in (HeadSide.HALF_LEFT, HeadSide.HALF_RIGHT)


class HeadShape(StrEnum):
    STRAIGHT = "straight"
    SOLID = "solid"
    HOLLOW = "hollow"
    ANGLE = "angle"


class FillStyle(StrEnum):
    AUTO = "auto"
    CLEAR = "clear"
    SOLID = "solid"
    SHADED = "shaded"


class ShaftMark(StrEnum):
    AUTO = "auto"
    NONE = "none"
    CROSS = "cross"
    HASH = "hash"


class ArrowPaint(NamedTuple):
    fill: FillStyle | None
    mark: ShaftMark | None
    dipole: bool | None


@dataclass(frozen=True, slots=True)
class ArrowStyle:
    """Decorations aligned with the shaft from tail to head.

    All dimensions except the relative return length are multiples of the
    pen width. An automatic head shortens when a shaft bends. Fixed heads
    keep their length, with optional custom center inset and half width.
    """

    head: HeadSide = HeadSide.FULL
    tail: HeadSide = HeadSide.NONE
    shape: HeadShape = HeadShape.STRAIGHT
    length: float | None = None
    center: float | None = None
    half_width: float | None = None
    gap: float = 0
    ratio: float = 1
    fill: FillStyle | None = None
    mark: ShaftMark | None = None
    dipole: bool | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "head", HeadSide(self.head))
        object.__setattr__(self, "tail", HeadSide(self.tail))
        object.__setattr__(self, "shape", HeadShape(self.shape))
        if self.fill is not None:
            object.__setattr__(self, "fill", FillStyle(self.fill))
        if self.mark is not None:
            object.__setattr__(self, "mark", ShaftMark(self.mark))
        for value in (self.length, self.center, self.half_width, self.gap, self.ratio):
            if value is not None and (not isfinite(value) or value < 0):
                raise ValueError("an arrow dimension must be finite and nonnegative")
        if not self.ratio or self.center == 0 or self.half_width == 0:
            raise ValueError("an arrow ratio, center or half width must be positive")

    @property
    def paint(self) -> ArrowPaint:
        return ArrowPaint(self.fill, self.mark, self.dipole)

    @property
    def headless(self) -> bool:
        return self.head is self.tail is HeadSide.NONE

    @property
    def paired(self) -> bool:
        return self.head.half and self.tail.half

    @property
    def equilibrium(self) -> bool:
        """On a straight shaft these halves share the ordinary pen for spacing."""
        return (
            self.head.half
            and self.head is self.tail
            and self.gap > 0
            and self.length != 0
            and self.shape in (HeadShape.STRAIGHT, HeadShape.SOLID)
        )

    def dimensions(self, curved: bool) -> tuple[float, float, float]:
        length = self.length
        if length is None:
            length = 8 if curved else 10
        return length, self.center or length * 0.875, self.half_width or length / 4


NO_HEADS = ArrowStyle(HeadSide.NONE)
PAIR_HEADS = ArrowStyle(HeadSide.HALF_LEFT, HeadSide.HALF_LEFT, gap=3)


class Depths(NamedTuple):
    """Depth along the page normal is independent of in-plane transforms."""

    head: float = 0
    tail: float = 0
    center: float = 0
    major: float = 0
    minor: float = 0


FLAT = Depths()


@dataclass(frozen=True, slots=True)
class BondPen:
    """A bond's local overrides in centimetres.

    An absent dimension inherits the document style at the source scale.
    This also handles imported groups which already have a non-unit scale.
    """

    line_cm: float | None = None
    bold_cm: float | None = None
    margin_cm: float | None = None
    spacing_cm: float | None = None
    inherited_zoom: float = 1.0


DEFAULT_PEN = BondPen()
