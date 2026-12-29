# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: arrow."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.arrow.arrow_equilibrium_ratio": PropertyMetadata(
            owners=("arrow",),
            name="arrow_equilibrium_ratio",
            xml_name="ArrowEquilibriumRatio",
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
            provenance=(cite("revvity_dtd", "<!ATTLIST arrow ArrowEquilibriumRatio>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.arrow.arrow_source": PropertyMetadata(
            owners=("arrow",),
            name="arrow_source",
            xml_name="ArrowSource",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="object_id",
            codec="object_id",
            required=False,
            default=None,
            cardinality="one",
            reference_target="*",
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples",
                    (
                        "Samples/Carbon Hybridization.cdxml: arrow 10926 "
                        "ArrowSource=9276 (lone pair graphic)"
                    ),
                ),
                cite("revvity_dtd", "<!ATTLIST arrow ArrowSource>"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.arrow.arrow_target": PropertyMetadata(
            owners=("arrow",),
            name="arrow_target",
            xml_name="ArrowTarget",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="object_id",
            codec="object_id",
            required=False,
            default=None,
            cardinality="one",
            reference_target="*",
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples",
                    (
                        "Samples/Carbon Hybridization.cdxml: arrow 10926 "
                        "ArrowTarget=9271 (double bond)"
                    ),
                ),
                cite("revvity_dtd", "<!ATTLIST arrow ArrowTarget>"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.arrow.dipole": PropertyMetadata(
            owners=("arrow",),
            name="dipole",
            xml_name="Dipole",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="boolean",
            codec="bool",
            required=False,
            default=False,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(cite("revvity_dtd", "<!ATTLIST arrow Dipole>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.arrow.no_go": PropertyMetadata(
            owners=("arrow",),
            name="no_go",
            xml_name="NoGo",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="string",
            codec="string",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum="dtd.no_go.dbf92440",
            status="known",
            provenance=(cite("revvity_dtd", "<!ATTLIST arrow NoGo>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
