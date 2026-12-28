# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the FontTable ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="plus",
    name="font",
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="FontTable",
    xml_tag="fonttable",
    cdx_id=None,
    cdx_constant=None,
    category="resource_table",
    id_scope="none",
    allowed_parents=("cdxml_root",),
    status="known",
    children=(
        ChildMetadata(
            object_type="font",
            collection_name="fonts",
            min_occurs=1,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.colortable.xml_id": PROPERTY_METADATA["dtd.colortable.xml_id"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT fonttable> and declared attributes/children"),),
)
