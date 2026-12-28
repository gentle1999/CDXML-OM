# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the PlasmidMarker ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="arrow",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="objecttag",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0003: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="t",
    children=(),
)
_CONTENT_MODEL_0004: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="curve",
    children=(),
)
_CONTENT_MODEL_0005: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0003,
        _CONTENT_MODEL_0004,
    ),
)
_CONTENT_MODEL_0006: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0002,
        _CONTENT_MODEL_0005,
    ),
)
_CONTENT_MODEL_0007: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0001,
        _CONTENT_MODEL_0006,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="PlasmidMarker",
    xml_tag="plasmidmarker",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("plasmid_map", "plasmid_region"),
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
            object_type="text",
            collection_name="texts",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="curve",
            collection_name="curves",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="arrow",
            collection_name="arrows",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.CDXML.caption_justification": PROPERTY_METADATA["dtd.CDXML.caption_justification"],
            "dtd.objecttag.value": PROPERTY_METADATA["dtd.objecttag.value"],
            "dtd.objecttag.tag_type": PROPERTY_METADATA["dtd.objecttag.tag_type"],
            "dtd.objecttag.persistent": PROPERTY_METADATA["dtd.objecttag.persistent"],
            "dtd.objecttag.name": PROPERTY_METADATA["dtd.objecttag.name"],
            "dtd.marker.marker_offset": PROPERTY_METADATA["dtd.marker.marker_offset"],
            "dtd.marker.marker_angle": PROPERTY_METADATA["dtd.marker.marker_angle"],
            "dtd.objecttag.positioning_type": PROPERTY_METADATA["dtd.objecttag.positioning_type"],
            "dtd.objecttag.positioning_offset": PROPERTY_METADATA[
                "dtd.objecttag.positioning_offset"
            ],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.objecttag.display_name": PROPERTY_METADATA["dtd.objecttag.display_name"],
            "text_run.color": PROPERTY_METADATA["text_run.color"],
        }
    ),
    content_model=_CONTENT_MODEL_0007,
    provenance=(
        cite("revvity_dtd", "<!ELEMENT plasmidmarker> and declared attributes/children"),
        cite(
            "chemdraw25_n49",
            (
                "tests/fixtures/chemdraw/experiments/03/collected/"
                "advanced-plasmid-map.cdxml: plasmidmarker/arrow"
            ),
        ),
    ),
)
