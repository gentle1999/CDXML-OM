# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the GraphicType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="GraphicType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNDEFINED",
            xml_value="Undefined",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LINE",
            xml_value="Line",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ARC",
            xml_value="Arc",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RECTANGLE",
            xml_value="Rectangle",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="OVAL",
            xml_value="Oval",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ORBITAL",
            xml_value="Orbital",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BRACKET",
            xml_value="Bracket",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SYMBOL",
            xml_value="Symbol",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(cite("revvity_dtd", "graphic GraphicType enumeration"),),
)
