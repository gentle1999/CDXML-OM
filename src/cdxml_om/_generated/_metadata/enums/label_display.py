# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the LabelDisplay enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="LabelDisplay",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="AUTO",
            xml_value="Auto",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LEFT",
            xml_value="Left",
            cdx_value=None,
        ),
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
            name="ABOVE",
            xml_value="Above",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BELOW",
            xml_value="Below",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BEST",
            xml_value="Best",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n LabelDisplay> enumeration"),
        cite("sdk_page_n", "table[2]/row[32]"),
    ),
)
