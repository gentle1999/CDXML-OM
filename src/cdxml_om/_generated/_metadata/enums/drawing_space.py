# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the DrawingSpace enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="DrawingSpace",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="POSTER",
            xml_value="poster",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PAGES",
            xml_value="pages",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST page DrawingSpace> enumeration"),
        cite("sdk_page_page", "table[2]/row[17]"),
    ),
)
