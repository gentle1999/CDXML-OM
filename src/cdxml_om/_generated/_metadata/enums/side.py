# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Side enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="Side",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNDEFINED",
            xml_value="undefined",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TOP",
            xml_value="top",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LEFT",
            xml_value="left",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BOTTOM",
            xml_value="bottom",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RIGHT",
            xml_value="right",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST border Side> enumeration"),
        cite("sdk_page_border", "table[1]/row[11]"),
    ),
)
