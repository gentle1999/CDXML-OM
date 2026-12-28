# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the NodeGeometry enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="NodeGeometry",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNKNOWN",
            xml_value="Unknown",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_1",
            xml_value="1",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="LINEAR",
            xml_value="Linear",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BENT",
            xml_value="Bent",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TRIGONAL_PLANAR",
            xml_value="TrigonalPlanar",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TRIGONAL_PYRAMIDAL",
            xml_value="TrigonalPyramidal",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SQUARE_PLANAR",
            xml_value="SquarePlanar",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TETRAHEDRAL",
            xml_value="Tetrahedral",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="TRIGONAL_BIPYRAMIDAL",
            xml_value="TrigonalBipyramidal",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="SQUARE_PYRAMIDAL",
            xml_value="SquarePyramidal",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_5",
            xml_value="5",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="OCTAHEDRAL",
            xml_value="Octahedral",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_6",
            xml_value="6",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_7",
            xml_value="7",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_8",
            xml_value="8",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_9",
            xml_value="9",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_10",
            xml_value="10",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n Geometry> enumeration"),
        cite("sdk_page_n", "table[2]/row[83]"),
    ),
)
