"""Immutable typed values for irregular, structured CDXML lexical fields."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

RepresentAttribute: TypeAlias = str | int
"""A CDXML property name or numeric legacy value for ``represent@attribute``."""

LineHeight: TypeAlias = int | Literal["auto"]
"""An integer line height or ChemDraw's literal automatic-height token."""


@dataclass(frozen=True, slots=True)
class ElementList:
    """A CDX element-list payload represented by atomic-number values."""

    elements: tuple[int, ...]
    negated: bool = False


@dataclass(frozen=True, slots=True)
class GenericList:
    """A generic string list, optionally representing a NOT-list."""

    values: tuple[str, ...]
    negated: bool = False


__all__ = ["ElementList", "GenericList", "LineHeight", "RepresentAttribute"]
