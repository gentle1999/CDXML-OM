# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the PolymerFlipType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="PolymerFlipType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="NO_FLIP",
            xml_value="NoFlip",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="FLIP",
            xml_value="Flip",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic PolymerFlipType> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[92]"),
    ),
)
