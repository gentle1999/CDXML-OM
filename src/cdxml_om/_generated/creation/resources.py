# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from typing import Required, TypedDict


class ColorTableValues(TypedDict, total=False):
    xml_id: int | None


class ColorValues(TypedDict, total=False):
    r: Required[float]
    b: Required[float]
    g: Required[float]


class FontTableValues(TypedDict, total=False):
    xml_id: int | None


class FontValues(TypedDict, total=False):
    charset: str | None
    name: Required[str]
    id: int | None
