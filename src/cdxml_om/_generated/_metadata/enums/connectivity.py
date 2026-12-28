# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Connectivity enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="Connectivity",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="LINEAR",
            xml_value="Linear",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BRIDGED",
            xml_value="Bridged",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="STAGGERED",
            xml_value="Staggered",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CYCLIC",
            xml_value="Cyclic",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(cite("revvity_dtd", "<!ATTLIST b Connectivity> enumeration"),),
)
