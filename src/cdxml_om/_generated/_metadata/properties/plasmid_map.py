# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: plasmid_map."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.plasmidmap.number_base_pairs": PropertyMetadata(
            owners=("plasmid_map",),
            name="number_base_pairs",
            xml_name="NumberBasePairs",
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
                cite("revvity_dtd", "<!ATTLIST plasmidmap NumberBasePairs>"),
                cite(
                    "chemdraw25_n49",
                    ("advanced-plasmid-map.cdxml: plasmidmap id=37 NumberBasePairs='1000000'"),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.plasmidmap.ring_radius": PropertyMetadata(
            owners=("plasmid_map",),
            name="ring_radius",
            xml_name="RingRadius",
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
                cite("revvity_dtd", "<!ATTLIST plasmidmap RingRadius>"),
                cite(
                    "chemdraw25_n49",
                    (
                        "advanced-plasmid-map.cdxml: plasmidmap id=37 "
                        "RingRadius='6626755' in stored units"
                    ),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
