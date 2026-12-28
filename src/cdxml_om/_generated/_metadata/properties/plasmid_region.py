# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: plasmid_region."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.plasmidregion.region_end": PropertyMetadata(
            owners=("plasmid_region",),
            name="region_end",
            xml_name="RegionEnd",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="integer",
            codec="integer",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST plasmidregion RegionEnd>"),
                cite(
                    "chemdraw25_n49",
                    ("advanced-plasmid-map.cdxml: plasmidregion id=3 RegionEnd='400000'"),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.plasmidregion.region_offset": PropertyMetadata(
            owners=("plasmid_region",),
            name="region_offset",
            xml_name="RegionOffset",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="float",
            codec="float",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST plasmidregion RegionOffset>"),
                cite(
                    "chemdraw25_n49",
                    (
                        "advanced-plasmid-map.cdxml: plasmidregion id=3 RegionOffset='0' "
                        "in stored units"
                    ),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.plasmidregion.region_start": PropertyMetadata(
            owners=("plasmid_region",),
            name="region_start",
            xml_name="RegionStart",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="integer",
            codec="integer",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST plasmidregion RegionStart>"),
                cite(
                    "chemdraw25_n49",
                    ("advanced-plasmid-map.cdxml: plasmidregion id=3 RegionStart='250000'"),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
