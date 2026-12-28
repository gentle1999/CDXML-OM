# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the PositioningType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="PositioningType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="AUTO",
            xml_value="auto",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ANGLE",
            xml_value="angle",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="OFFSET",
            xml_value="offset",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ABSOLUTE",
            xml_value="absolute",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST objecttag PositioningType> enumeration"),
        cite("sdk_page_objecttag", "table[2]/row[20]"),
    ),
)
