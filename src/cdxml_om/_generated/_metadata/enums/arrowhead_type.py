# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ArrowheadType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="ArrowheadType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="SOLID",
            xml_value="Solid",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HOLLOW",
            xml_value="Hollow",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ANGLE",
            xml_value="Angle",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(cite("revvity_dtd", "<!ATTLIST arrow ArrowheadType> enumeration"),),
)
