# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the BracketType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="BracketType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="ROUND_PAIR",
            xml_value="RoundPair",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SQUARE_PAIR",
            xml_value="SquarePair",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CURLY_PAIR",
            xml_value="CurlyPair",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SQUARE",
            xml_value="Square",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CURLY",
            xml_value="Curly",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ROUND",
            xml_value="Round",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic BracketType> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[71]"),
    ),
)
