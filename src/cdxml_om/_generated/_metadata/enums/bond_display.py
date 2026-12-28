# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the BondDisplay enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="BondDisplay",
    underlying_datatype="integer",
    representation="int",
    values=(
        EnumValueMetadata(
            name="SOLID",
            xml_value="Solid",
            cdx_value=0,
        ),
        EnumValueMetadata(
            name="DASH",
            xml_value="Dash",
            cdx_value=1,
        ),
        EnumValueMetadata(
            name="HASH",
            xml_value="Hash",
            cdx_value=2,
        ),
        EnumValueMetadata(
            name="WEDGED_HASH_BEGIN",
            xml_value="WedgedHashBegin",
            cdx_value=3,
        ),
        EnumValueMetadata(
            name="WEDGED_HASH_END",
            xml_value="WedgedHashEnd",
            cdx_value=4,
        ),
        EnumValueMetadata(
            name="BOLD",
            xml_value="Bold",
            cdx_value=5,
        ),
        EnumValueMetadata(
            name="WEDGE_BEGIN",
            xml_value="WedgeBegin",
            cdx_value=6,
        ),
        EnumValueMetadata(
            name="WEDGE_END",
            xml_value="WedgeEnd",
            cdx_value=7,
        ),
        EnumValueMetadata(
            name="WAVY",
            xml_value="Wavy",
            cdx_value=8,
        ),
        EnumValueMetadata(
            name="HOLLOW_WEDGE_BEGIN",
            xml_value="HollowWedgeBegin",
            cdx_value=9,
        ),
        EnumValueMetadata(
            name="HOLLOW_WEDGE_END",
            xml_value="HollowWedgeEnd",
            cdx_value=10,
        ),
        EnumValueMetadata(
            name="WAVY_WEDGE_BEGIN",
            xml_value="WavyWedgeBegin",
            cdx_value=11,
        ),
        EnumValueMetadata(
            name="WAVY_WEDGE_END",
            xml_value="WavyWedgeEnd",
            cdx_value=12,
        ),
        EnumValueMetadata(
            name="DOT",
            xml_value="Dot",
            cdx_value=13,
        ),
        EnumValueMetadata(
            name="DASH_DOT",
            xml_value="DashDot",
            cdx_value=14,
        ),
        EnumValueMetadata(
            name="DOTTED_HYDROGEN",
            xml_value="DottedHydrogen",
            cdx_value=19,
        ),
    ),
    status="known",
    provenance=(
        cite("sdk_bond_display", "Bond_Display enumerated values"),
        cite(
            "chemdraw25_h02",
            (
                "tests/fixtures/chemdraw/experiments/03/controls/saved/"
                "H02.cdxml: bond 10, Display2='DottedHydrogen'"
            ),
        ),
        cite(
            "chemdraw25_h02_binary",
            (
                "tests/fixtures/chemdraw/experiments/03/controls/binary/H02.cdx: "
                "bond 10, property 0x0602 at byte 1594 has value 19"
            ),
        ),
    ),
)
