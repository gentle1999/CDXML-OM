# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: template_grid."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.templategrid.extent": PropertyMetadata(
            owners=("template_grid",),
            name="extent",
            xml_name="extent",
            storage="attribute",
            cdx_id=514,
            cdx_constant="kCDXProp_2DExtent",
            datatype="point_2d",
            codec="point_2d",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST templategrid extent>"),
                cite("sdk_page_templategrid", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.templategrid.num_columns": PropertyMetadata(
            owners=("template_grid",),
            name="num_columns",
            xml_name="NumColumns",
            storage="attribute",
            cdx_id=4098,
            cdx_constant="kCDXProp_Template_NumColumns",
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
                cite("revvity_dtd", "<!ATTLIST templategrid NumColumns>"),
                cite("sdk_page_templategrid", "table[1]/row[11]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.templategrid.num_rows": PropertyMetadata(
            owners=("template_grid",),
            name="num_rows",
            xml_name="NumRows",
            storage="attribute",
            cdx_id=4097,
            cdx_constant="kCDXProp_Template_NumRows",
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
                cite("revvity_dtd", "<!ATTLIST templategrid NumRows>"),
                cite("sdk_page_templategrid", "table[1]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.templategrid.pane_height": PropertyMetadata(
            owners=("template_grid",),
            name="pane_height",
            xml_name="PaneHeight",
            storage="attribute",
            cdx_id=4096,
            cdx_constant="kCDXProp_Template_PaneHeight",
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
                cite("revvity_dtd", "<!ATTLIST templategrid PaneHeight>"),
                cite("sdk_page_templategrid", "table[1]/row[5]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
