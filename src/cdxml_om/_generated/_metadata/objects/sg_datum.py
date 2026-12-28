# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the SGDatum ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="objecttag",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="embeddedobject",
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
    python_name="SGDatum",
    xml_tag="sgdatum",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("sg_component",),
    status="known",
    children=(
        ChildMetadata(
            object_type="object_tag",
            collection_name="object_tags",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="embedded_object",
            collection_name="embedded_objects",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "common.visible": PROPERTY_METADATA["common.visible"],
            "dtd.sgdatum.sg_property_type": PROPERTY_METADATA["dtd.sgdatum.sg_property_type"],
            "dtd.sgdatum.sg_data_value": PROPERTY_METADATA["dtd.sgdatum.sg_data_value"],
            "dtd.sgdatum.sg_data_type": PROPERTY_METADATA["dtd.sgdatum.sg_data_type"],
            "dtd.sgdatum.is_read_only": PROPERTY_METADATA["dtd.sgdatum.is_read_only"],
            "dtd.sgdatum.is_hidden": PROPERTY_METADATA["dtd.sgdatum.is_hidden"],
            "dtd.sgdatum.is_edited": PROPERTY_METADATA["dtd.sgdatum.is_edited"],
        }
    ),
    content_model=_CONTENT_MODEL_0002,
    provenance=(cite("revvity_dtd", "<!ELEMENT sgdatum> and declared attributes/children"),),
)
