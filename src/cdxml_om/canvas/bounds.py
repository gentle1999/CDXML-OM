"""Local frame choices for drawings with authored whitespace."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EdgeMargins:
    """Signed space beyond each edge of the measured ink, in centimetres."""

    left: float = 0
    top: float = 0
    right: float = 0
    bottom: float = 0
    reverse_x: bool = False
    reverse_y: bool = False


@dataclass(frozen=True, slots=True)
class ReservedFrame:
    """A deliberate rectangle in the initial local axes, only when ink cannot define it."""

    start_cm: tuple[float, float]
    end_cm: tuple[float, float]
    margins: EdgeMargins | None
