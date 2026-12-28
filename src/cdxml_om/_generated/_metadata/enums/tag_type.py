# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the TagType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="TagType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNKNOWN",
            xml_value="Unknown",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="STRING",
            xml_value="String",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LONG",
            xml_value="Long",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DOUBLE",
            xml_value="Double",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST objecttag TagType> enumeration"),
        cite("sdk_page_objecttag", "table[2]/row[8]"),
    ),
)
