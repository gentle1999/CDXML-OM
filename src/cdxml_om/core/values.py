"""Immutable typed values for irregular, structured CDXML lexical fields."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal, TypeAlias

# Reserved annotation whose Content is a document-scoped node reference.
LEVEL_REFERENCE_KEY: Final = "cdxml-om.level"


class LineHeightMode(StrEnum):
    AUTO = "auto"
    VARIABLE = "variable"


class EnhancedStereoGroup(StrEnum):
    ABSOLUTE = "Absolute"
    AND = "And"
    OR = "Or"


class RectangleStyle(StrEnum):
    PLAIN = "Plain"
    SHADED = "Shaded"
    SHADOW = "Shadow"
    SHADOW_BOLD = "Shadow Bold"
    SHADOW_SHADED = "Shadow Shaded"
    ROUND_EDGE_SHADED = "RoundEdge Shaded"
    ROUND_EDGE_SHADOW = "RoundEdge Shadow"
    ROUND_EDGE_DASHED_BOLD = "RoundEdge Dashed Bold"
    FILLED = "Filled"
    ROUND_EDGE = "RoundEdge"
    DASHED = "Dashed"
    ROUND_EDGE_DASHED = "RoundEdge Dashed"
    ROUND_EDGE_FILLED = "RoundEdge Filled"
    FILLED_ROUND_EDGE = "Filled RoundEdge"
    FILLED_DASHED = "Filled Dashed"
    ROUND_EDGE_FILLED_DASHED = "RoundEdge Filled Dashed"

    @property
    def rounded(self) -> bool:
        return self in (
            self.ROUND_EDGE,
            self.ROUND_EDGE_SHADED,
            self.ROUND_EDGE_SHADOW,
            self.ROUND_EDGE_DASHED_BOLD,
            self.ROUND_EDGE_DASHED,
            self.ROUND_EDGE_FILLED,
            self.FILLED_ROUND_EDGE,
            self.ROUND_EDGE_FILLED_DASHED,
        )

    @property
    def filled(self) -> bool:
        return self in (
            self.FILLED,
            self.ROUND_EDGE_FILLED,
            self.FILLED_ROUND_EDGE,
            self.FILLED_DASHED,
            self.ROUND_EDGE_FILLED_DASHED,
        )

    @property
    def dashed(self) -> bool:
        return self in (
            self.DASHED,
            self.ROUND_EDGE_DASHED_BOLD,
            self.ROUND_EDGE_DASHED,
            self.FILLED_DASHED,
            self.ROUND_EDGE_FILLED_DASHED,
        )

    @classmethod
    def compose(cls, *, rounded: bool, filled: bool, dashed: bool) -> RectangleStyle:
        if filled:
            if rounded:
                return cls.ROUND_EDGE_FILLED_DASHED if dashed else cls.ROUND_EDGE_FILLED
            return cls.FILLED_DASHED if dashed else cls.FILLED
        if rounded:
            return cls.ROUND_EDGE_DASHED if dashed else cls.ROUND_EDGE
        return cls.DASHED if dashed else cls.PLAIN


class OvalStyle(StrEnum):
    EMPTY = ""
    CIRCLE = "Circle"
    FILLED = "Filled"
    SHADED = "Shaded"
    CIRCLE_FILLED = "Circle Filled"
    CIRCLE_SHADED = "Circle Shaded"


RepresentAttribute: TypeAlias = str | int
"""A CDXML property name or numeric legacy value for ``represent@attribute``."""

# Numeric codes have no assumed correspondence with symbolic CDXML values.
LineHeight: TypeAlias = int | float | Literal[LineHeightMode.AUTO]
CaptionLineHeight: TypeAlias = int | float | LineHeightMode
EnhancedStereoType: TypeAlias = int | EnhancedStereoGroup
RectangleType: TypeAlias = int | RectangleStyle
OvalType: TypeAlias = int | OvalStyle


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


__all__ = [
    "CaptionLineHeight",
    "ElementList",
    "EnhancedStereoGroup",
    "EnhancedStereoType",
    "GenericList",
    "LineHeight",
    "LineHeightMode",
    "OvalStyle",
    "OvalType",
    "RectangleStyle",
    "RectangleType",
    "RepresentAttribute",
]
