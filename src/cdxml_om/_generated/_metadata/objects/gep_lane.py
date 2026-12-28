# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the GEPLane ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="gepband",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="t",
    children=(),
)
_CONTENT_MODEL_0003: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0001,
        _CONTENT_MODEL_0002,
    ),
)
_CONTENT_MODEL_0004: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0003,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="GEPLane",
    xml_tag="geplane",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("gep_plate",),
    status="known",
    children=(
        ChildMetadata(
            object_type="annotation",
            collection_name="annotations",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="gep_band",
            collection_name="gep_bands",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="text",
            collection_name="texts",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "common.visible": PROPERTY_METADATA["common.visible"],
            "dtd.gepplate.label_text": PROPERTY_METADATA["dtd.gepplate.label_text"],
        }
    ),
    content_model=_CONTENT_MODEL_0004,
    provenance=(cite("revvity_dtd", "<!ELEMENT geplane> and declared attributes/children"),),
)
