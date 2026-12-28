# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the DoublePosition enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="DoublePosition",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="CENTER",
            xml_value="Center",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RIGHT",
            xml_value="Right",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LEFT",
            xml_value="Left",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST b DoublePosition> enumeration"),
        cite("sdk_page_b", "table[2]/row[32]"),
    ),
)
