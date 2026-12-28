# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: text_run."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata, ResourceReferenceMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "text_run.alpha": PropertyMetadata(
            owners=("text_run",),
            name="alpha",
            xml_name="alpha",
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
                cite("revvity_dtd", "s alpha CDATA formatting attribute"),
                cite(
                    "revvity_dtd",
                    (
                        "Shared alpha formatting attribute, following the numeric "
                        "text-run alpha interface"
                    ),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "text_run.content": PropertyMetadata(
            owners=("text_run",),
            name="content",
            xml_name="content",
            storage="text",
            cdx_id=None,
            cdx_constant=None,
            datatype="string",
            codec="string",
            required=True,
            default="",
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(cite("revvity_dtd", "s element character data (#PCDATA)"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "text_run.face": PropertyMetadata(
            owners=("text_run",),
            name="face",
            xml_name="face",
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
                cite("revvity_dtd", "s face CDATA formatting attribute"),
                cite("sdk_page_s", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "text_run.font_id": PropertyMetadata(
            owners=("text_run",),
            name="font_id",
            xml_name="font",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="local_id",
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
                cite("revvity_dtd", "s font CDATA formatting attribute, a FontTable-local ID"),
                cite("sdk_page_s", "table[1]/row[5]"),
            ),
            xml_aliases=(),
            resource_reference=ResourceReferenceMetadata(
                field_name="font_resource",
                target="font",
                scope="font_table",
                selector="local_id",
                index_offset=0,
                provenance=(
                    cite(
                        "sdk_page_fonttable",
                        "Description: other objects use a FontTable entry's ID",
                    ),
                    cite("sdk_page_font", "font id is a table-local identifier"),
                ),
            ),
        ),
        "text_run.size": PropertyMetadata(
            owners=("text_run",),
            name="size",
            xml_name="size",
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
                cite("revvity_dtd", "s size CDATA formatting attribute"),
                cite("sdk_page_s", "table[1]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
