# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the TLCSpot ObjectSpec."""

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
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="embeddedobject",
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
    python_name="TLCSpot",
    xml_tag="tlcspot",
    cdx_id=32805,
    cdx_constant="kCDXObj_TLCSpot",
    category="document_object",
    id_scope="document",
    allowed_parents=("tlc_lane",),
    status="known",
    children=(
        ChildMetadata(
            object_type="object_tag",
            collection_name="object_tags",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="annotation",
            collection_name="annotations",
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
            "dtd.CDXML.alpha": PROPERTY_METADATA["dtd.CDXML.alpha"],
            "dtd.page.z": PROPERTY_METADATA["dtd.page.z"],
            "dtd.page.width": PROPERTY_METADATA["dtd.page.width"],
            "common.visible": PROPERTY_METADATA["common.visible"],
            "dtd.tlcspot.tail_value": PROPERTY_METADATA["dtd.tlcspot.tail_value"],
            "dtd.tlcspot.show_rf": PROPERTY_METADATA["dtd.tlcspot.show_rf"],
            "dtd.tlcspot.rf": PROPERTY_METADATA["dtd.tlcspot.rf"],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.page.height": PROPERTY_METADATA["dtd.page.height"],
            "dtd.curve.curve_type": PROPERTY_METADATA["dtd.curve.curve_type"],
            "text_run.color": PROPERTY_METADATA["text_run.color"],
        }
    ),
    content_model=_CONTENT_MODEL_0004,
    provenance=(cite("revvity_dtd", "<!ELEMENT tlcspot> and declared attributes/children"),),
)
