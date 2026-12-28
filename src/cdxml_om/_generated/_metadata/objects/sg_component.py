# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the SGComponent ObjectSpec."""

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
    name="sgdatum",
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
    python_name="SGComponent",
    xml_tag="sgcomponent",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("stoichiometry_grid",),
    status="known",
    children=(
        ChildMetadata(
            object_type="object_tag",
            collection_name="object_tags",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="sg_datum",
            collection_name="sg_data",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.sgcomponent.component_is_header": PROPERTY_METADATA[
                "dtd.sgcomponent.component_is_header"
            ],
            "dtd.page.width": PROPERTY_METADATA["dtd.page.width"],
            "common.visible": PROPERTY_METADATA["common.visible"],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.sgcomponent.component_reference_id": PROPERTY_METADATA[
                "dtd.sgcomponent.component_reference_id"
            ],
            "dtd.sgcomponent.component_is_reactant": PROPERTY_METADATA[
                "dtd.sgcomponent.component_is_reactant"
            ],
        }
    ),
    content_model=_CONTENT_MODEL_0002,
    provenance=(cite("revvity_dtd", "<!ELEMENT sgcomponent> and declared attributes/children"),),
)
