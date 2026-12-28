# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the GEPBand ObjectSpec."""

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
    name="embeddedobject",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="marker",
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
    python_name="GEPBand",
    xml_tag="gepband",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("gep_lane",),
    status="known",
    children=(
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
        ChildMetadata(
            object_type="marker",
            collection_name="markers",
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
            "dtd.gepband.show_value": PROPERTY_METADATA["dtd.gepband.show_value"],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.page.height": PROPERTY_METADATA["dtd.page.height"],
            "dtd.curve.curve_type": PROPERTY_METADATA["dtd.curve.curve_type"],
            "text_run.color": PROPERTY_METADATA["text_run.color"],
            "dtd.gepband.band_value": PROPERTY_METADATA["dtd.gepband.band_value"],
        }
    ),
    content_model=_CONTENT_MODEL_0004,
    provenance=(cite("revvity_dtd", "<!ELEMENT gepband> and declared attributes/children"),),
)
