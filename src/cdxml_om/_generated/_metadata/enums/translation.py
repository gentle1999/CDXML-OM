# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Translation enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="Translation",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="EQUAL",
            xml_value="Equal",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BROAD",
            xml_value="Broad",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="NARROW",
            xml_value="Narrow",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ANY",
            xml_value="Any",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n Translation> enumeration"),
        cite("sdk_page_n", "table[2]/row[107]"),
    ),
)
