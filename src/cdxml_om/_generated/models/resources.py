# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Statically generated classes for the canonical CDXML schema subset."""

from __future__ import annotations

from typing import ClassVar

from cdxml_om.core.fields import (
    ChildCollection,
    Field,
)
from cdxml_om.core.models import CDXMLElement


class ColorTable(CDXMLElement):
    __spec_id__: ClassVar[str] = "color_table"
    __slots__ = ()
    xml_id: Field[int | None] = Field(property_id="dtd.colortable.xml_id")
    colors: ChildCollection[Color] = ChildCollection(
        object_type="color",
        collection_name="colors",
    )


class Color(CDXMLElement):
    __spec_id__: ClassVar[str] = "color"
    __slots__ = ()
    r: Field[float] = Field(property_id="color.r")
    b: Field[float] = Field(property_id="color.b")
    g: Field[float] = Field(property_id="color.g")


class FontTable(CDXMLElement):
    __spec_id__: ClassVar[str] = "font_table"
    __slots__ = ()
    xml_id: Field[int | None] = Field(property_id="dtd.colortable.xml_id")
    fonts: ChildCollection[Font] = ChildCollection(
        object_type="font",
        collection_name="fonts",
    )


class Font(CDXMLElement):
    __spec_id__: ClassVar[str] = "font"
    __slots__ = ()
    charset: Field[str | None] = Field(property_id="font.charset")
    name: Field[str] = Field(property_id="font.name")
    id: Field[int] = Field(property_id="font.id")
