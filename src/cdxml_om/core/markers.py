"""Typed, nonprinting component metadata shared by the OM and its adapters."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from .values import LEVEL_REFERENCE_KEY


class Hint(StrEnum):
    ROLE = "cdxml-om.role"
    ATOM_LABEL = "cdxml-om.atom-label"
    ATOM_MAP = "cdxml-om.atom-map"
    STEREO_CENTER = "cdxml-om.stereo-center"
    STEREO_ORDER = "cdxml-om.stereo-order"
    ATROPISOMER = "cdxml-om.atropisomer"
    LETTERING = "cdxml-om.lettering"
    HEAD_SIZING = "cdxml-om.head-sizing"
    CORNER_ROUNDING = "cdxml-om.corner-rounding"
    LEVEL = LEVEL_REFERENCE_KEY
    FOLLOW = "cdxml-om.follow"
    SIDE = "cdxml-om.side"
    SECTOR = "cdxml-om.sector"
    AXES = "cdxml-om.local-cm"
    ZOOM = "cdxml-om.scale"
    TURN = "cdxml-om.angle"
    WIDTH = "cdxml-om.default-width-cm"
    PROPORTIONAL_ARMS = "cdxml-om.proportional-arms"
    PATHS = "cdxml-om.path-lengths"
    PATH_ORDER = "cdxml-om.path-order"


class Role(StrEnum):
    MOLECULE = "molecule"
    PROFILE = "energy-profile"
    START = "level-start"
    DIVIDER = "stage-divider"
    FLEXIBLE_SHAFT = "flexible-shaft"
    MANUAL_LABEL = "manual-label"


def magnification(value: float) -> float:
    """Both the determinant and its inverse must be finite and nonzero."""
    square = value * value
    if value <= 0 or not square or not isfinite(square) or not isfinite(1 / square):
        raise ValueError("invalid local scale")
    return value


@dataclass(frozen=True, slots=True)
class LocalAxes:
    """An origin in parent centimetres, clockwise turn and dimensionless scale."""

    x: float = 0.0
    y: float = 0.0
    angle: float = 0.0
    zoom: float = 1.0

    def __post_init__(self) -> None:
        if not all(map(isfinite, (self.x, self.y, self.angle))):
            raise ValueError("invalid local axes")
        magnification(self.zoom)

    @classmethod
    def parse(cls, value: str | None, *, parent_zoom: float = 1) -> LocalAxes | None:
        """Opaque, incomplete or non-invertible data never supplies a frame."""
        if not value:
            return None
        try:
            x, y, angle, zoom = map(float, value.split())
            magnification(parent_zoom * zoom)
            return cls(x, y, angle % 360, zoom)
        except ValueError:
            return None

    def encode(self) -> str:
        return " ".join(str(float(v)) for v in (self.x, self.y, self.angle, self.zoom))

    def relative_to(self, parent_zoom: float) -> LocalAxes | None:
        """A valid local transform can still overflow when composed with its ancestors."""
        try:
            magnification(self.zoom * parent_zoom)
        except ValueError:
            return None
        return self


@dataclass(frozen=True, slots=True)
class Sector:
    count: int
    left: int
    right: int

    def encode(self) -> str:
        return f"{self.count} {self.left} {self.right}"


@dataclass(frozen=True, slots=True)
class Scalar:
    value: float

    def encode(self) -> str:
        return str(self.value)


MarkerValue = LocalAxes | Scalar | Sector


def scalar(key: Hint, value: str | float | None) -> float:
    """Interpret a dimensionless local pose in the same units as its author."""
    if key is Hint.ZOOM:
        return 1.0 if value in (None, "") else magnification(float(value))
    if key is Hint.TURN and isfinite(angle := float(value or "0")):
        return angle % 360
    raise ValueError("invalid local pose")


def decode_marker(keyword: str | None, value: str | None) -> MarkerValue | None:
    """Only recognized, valid geometric annotations can supply typed controls."""
    try:
        if keyword == Hint.AXES:
            return LocalAxes.parse(value)
        if keyword in (Hint.TURN, Hint.ZOOM):
            return Scalar(scalar(Hint(keyword), value))
        if keyword == Hint.WIDTH and value:
            width = float(value)
            if isfinite(width) and width > 0:
                return Scalar(width)
        if keyword == Hint.SECTOR and value:
            size, left, right = map(int, value.split())
            if left != right and 0 <= left < size and 0 <= right < size:
                return Sector(size, left, right)
    except ValueError:
        pass
    return None
