# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Radical enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="Radical",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="VALUE_NONE",
            xml_value="None",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SINGLET",
            xml_value="Singlet",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DOUBLET",
            xml_value="Doublet",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TRIPLET",
            xml_value="Triplet",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n Radical> enumeration"),
        cite("sdk_page_n", "table[2]/row[50]"),
    ),
)
