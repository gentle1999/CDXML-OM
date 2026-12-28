# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the RLogic ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="s",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="rlogicitem",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0001,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="RLogic",
    xml_tag="rlogic",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("page", "group"),
    status="known",
    children=(
        ChildMetadata(
            object_type="text_run",
            collection_name="runs",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="rlogic_item",
            collection_name="r_logic_items",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.CDXML.alpha": PROPERTY_METADATA["dtd.CDXML.alpha"],
            "dtd.page.z": PROPERTY_METADATA["dtd.page.z"],
            "node.position": PROPERTY_METADATA["node.position"],
            "dtd.t.line_height": PROPERTY_METADATA["dtd.t.line_height"],
            "common.id": PROPERTY_METADATA["common.id"],
            "text_run.color": PROPERTY_METADATA["text_run.color"],
            "geometry.bounding_box": PROPERTY_METADATA["geometry.bounding_box"],
        }
    ),
    content_model=_CONTENT_MODEL_0002,
    provenance=(cite("revvity_dtd", "<!ELEMENT rlogic> and declared attributes/children"),),
)
