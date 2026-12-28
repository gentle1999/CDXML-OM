# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the SymbolType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="SymbolType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="LONE_PAIR",
            xml_value="LonePair",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ELECTRON",
            xml_value="Electron",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RADICAL_CATION",
            xml_value="RadicalCation",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RADICAL_ANION",
            xml_value="RadicalAnion",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CIRCLE_PLUS",
            xml_value="CirclePlus",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CIRCLE_MINUS",
            xml_value="CircleMinus",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DAGGER",
            xml_value="Dagger",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DOUBLE_DAGGER",
            xml_value="DoubleDagger",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PLUS",
            xml_value="Plus",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="MINUS",
            xml_value="Minus",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RACEMIC",
            xml_value="Racemic",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ABSOLUTE",
            xml_value="Absolute",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RELATIVE",
            xml_value="Relative",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LONE_PAIR_BAR",
            xml_value="LonePairBar",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic SymbolType> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[74]"),
    ),
)
