# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the FillType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="FillType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_NONE",
            xml_value="None",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SOLID",
            xml_value="Solid",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SHADED",
            xml_value="Shaded",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST arrow FillType> enumeration"),
        cite("sdk_page_curve", "table[2]/row[53]"),
    ),
)
