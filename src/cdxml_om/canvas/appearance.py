"""Appearance and sheet defaults independent of font, colour and object indices."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, NamedTuple, TypeAlias

if TYPE_CHECKING:
    from .bounds import EdgeMargins, ReservedFrame
    from .coordinates import Space
    from .parts import Part
    from .style import RGB


class Offset(NamedTuple):
    x_cm: float
    y_cm: float


class Frame(NamedTuple):
    left_cm: float
    top_cm: float
    right_cm: float
    bottom_cm: float


@dataclass(frozen=True, slots=True)
class Paper:
    """Physical sheet lengths, independent of the drawing's working rectangle."""

    width_cm: float | None
    height_cm: float | None
    framed: bool = True

    @property
    def width(self) -> bool:
        return self.width_cm is not None

    @property
    def height(self) -> bool:
        return self.height_cm is not None


@dataclass(frozen=True, slots=True)
class Length:
    cm: float


@dataclass(frozen=True, slots=True)
class Typeface:
    family: str


@dataclass(frozen=True, slots=True)
class Ink:
    color: RGB


Value: TypeAlias = Length | Ink | Typeface | Enum | bool | int | float | str
SettingValue: TypeAlias = Value | Offset | Frame | bytes


@dataclass(frozen=True, slots=True)
class Setting:
    """An explicit override. Absence preserves inheritance."""

    name: str
    value: SettingValue


@dataclass(frozen=True, slots=True)
class Presentation:
    """Shared input recovered once from the source, with no native identities."""

    defaults: tuple[Setting, ...]
    swatches: Mapping[RGB, tuple[float, float, float]]
    paper: bool
    crop: EdgeMargins | ReservedFrame | None
    grids: tuple[Part, ...]
    settings: Mapping[Space, tuple[Setting, ...]]
    layers: Mapping[object, int]
    layer_offset: int
    frames: Mapping[Space, EdgeMargins | ReservedFrame]
    linked_pages: Mapping[int, tuple[int, ...]]
