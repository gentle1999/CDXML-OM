# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Fragment ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="n",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="b",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="t",
    children=(),
)
_CONTENT_MODEL_0003: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="graphic",
    children=(),
)
_CONTENT_MODEL_0004: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="curve",
    children=(),
)
_CONTENT_MODEL_0005: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="objecttag",
    children=(),
)
_CONTENT_MODEL_0006: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0007: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="regnum",
    children=(),
)
_CONTENT_MODEL_0008: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="coloredmoleculararea",
    children=(),
)
_CONTENT_MODEL_0009: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0007,
        _CONTENT_MODEL_0008,
    ),
)
_CONTENT_MODEL_0010: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0006,
        _CONTENT_MODEL_0009,
    ),
)
_CONTENT_MODEL_0011: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0005,
        _CONTENT_MODEL_0010,
    ),
)
_CONTENT_MODEL_0012: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0004,
        _CONTENT_MODEL_0011,
    ),
)
_CONTENT_MODEL_0013: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0003,
        _CONTENT_MODEL_0012,
    ),
)
_CONTENT_MODEL_0014: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0002,
        _CONTENT_MODEL_0013,
    ),
)
_CONTENT_MODEL_0015: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0001,
        _CONTENT_MODEL_0014,
    ),
)
_CONTENT_MODEL_0016: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0015,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="Fragment",
    xml_tag="fragment",
    cdx_id=32771,
    cdx_constant="kCDXObj_Fragment",
    category="chemical_structure",
    id_scope="document",
    allowed_parents=("page", "group", "node", "alt_group"),
    status="known",
    children=(
        ChildMetadata(
            object_type="node",
            collection_name="nodes",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="bond",
            collection_name="bonds",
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
            object_type="graphic",
            collection_name="graphics",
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
            object_type="registry_number",
            collection_name="registry_numbers",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="colored_molecular_area",
            collection_name="colored_molecular_areas",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "chemdraw.number_residue_blocks": PROPERTY_METADATA["chemdraw.number_residue_blocks"],
            "dtd.fragment.absolute": PROPERTY_METADATA["dtd.fragment.absolute"],
            "dtd.page.z": PROPERTY_METADATA["dtd.page.z"],
            "dtd.fragment.weight": PROPERTY_METADATA["dtd.fragment.weight"],
            "dtd.fragment.sequence_type": PROPERTY_METADATA["dtd.fragment.sequence_type"],
            "dtd.fragment.racemic": PROPERTY_METADATA["dtd.fragment.racemic"],
            "dtd.fragment.relative": PROPERTY_METADATA["dtd.fragment.relative"],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.fragment.formula": PROPERTY_METADATA["dtd.fragment.formula"],
            "dtd.fragment.connection_order": PROPERTY_METADATA["dtd.fragment.connection_order"],
            "geometry.bounding_box": PROPERTY_METADATA["geometry.bounding_box"],
        }
    ),
    content_model=_CONTENT_MODEL_0016,
    provenance=(cite("revvity_dtd", "<!ELEMENT fragment> and declared attributes/children"),),
)
