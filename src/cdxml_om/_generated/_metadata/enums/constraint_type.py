# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ConstraintType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="ConstraintType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNKNOWN",
            xml_value="Unknown",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DISTANCE",
            xml_value="Distance",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="ANGLE",
            xml_value="Angle",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="EXCLUSION_SPHERE",
            xml_value="ExclusionSphere",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST constraint ConstraintType> enumeration"),
        cite("sdk_page_constraint", "table[2]/row[35]"),
    ),
)
