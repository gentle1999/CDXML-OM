# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the BondStereochemistry enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="BondStereochemistry",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="U",
            xml_value="U",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="N",
            xml_value="N",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="E",
            xml_value="E",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="Z",
            xml_value="Z",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST b BS> enumeration"),
        cite("sdk_page_b", "table[2]/row[53]"),
    ),
)
