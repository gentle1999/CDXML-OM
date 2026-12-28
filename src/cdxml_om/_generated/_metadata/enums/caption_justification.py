# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the CaptionJustification enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="CaptionJustification",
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
            name="FULL",
            xml_value="Full",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST CDXML CaptionJustification> enumeration"),
        cite("sdk_document", "table[2]/row[98]"),
    ),
)
