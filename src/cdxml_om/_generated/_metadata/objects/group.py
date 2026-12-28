# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Group ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="b",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="t",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="fragment",
    children=(),
)
_CONTENT_MODEL_0003: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="group",
    children=(),
)
_CONTENT_MODEL_0004: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="graphic",
    children=(),
)
_CONTENT_MODEL_0005: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="altgroup",
    children=(),
)
_CONTENT_MODEL_0006: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="curve",
    children=(),
)
_CONTENT_MODEL_0007: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="step",
    children=(),
)
_CONTENT_MODEL_0008: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="scheme",
    children=(),
)
_CONTENT_MODEL_0009: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="spectrum",
    children=(),
)
_CONTENT_MODEL_0010: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="objecttag",
    children=(),
)
_CONTENT_MODEL_0011: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0012: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="plasmidmap",
    children=(),
)
_CONTENT_MODEL_0013: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="rlogic",
    children=(),
)
_CONTENT_MODEL_0014: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="arrow",
    children=(),
)
_CONTENT_MODEL_0015: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="bioshape",
    children=(),
)
_CONTENT_MODEL_0016: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0014,
        _CONTENT_MODEL_0015,
    ),
)
_CONTENT_MODEL_0017: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0013,
        _CONTENT_MODEL_0016,
    ),
)
_CONTENT_MODEL_0018: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0012,
        _CONTENT_MODEL_0017,
    ),
)
_CONTENT_MODEL_0019: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0011,
        _CONTENT_MODEL_0018,
    ),
)
_CONTENT_MODEL_0020: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0010,
        _CONTENT_MODEL_0019,
    ),
)
_CONTENT_MODEL_0021: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0009,
        _CONTENT_MODEL_0020,
    ),
)
_CONTENT_MODEL_0022: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0008,
        _CONTENT_MODEL_0021,
    ),
)
_CONTENT_MODEL_0023: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0007,
        _CONTENT_MODEL_0022,
    ),
)
_CONTENT_MODEL_0024: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0006,
        _CONTENT_MODEL_0023,
    ),
)
_CONTENT_MODEL_0025: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0005,
        _CONTENT_MODEL_0024,
    ),
)
_CONTENT_MODEL_0026: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0004,
        _CONTENT_MODEL_0025,
    ),
)
_CONTENT_MODEL_0027: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0003,
        _CONTENT_MODEL_0026,
    ),
)
_CONTENT_MODEL_0028: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0002,
        _CONTENT_MODEL_0027,
    ),
)
_CONTENT_MODEL_0029: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0001,
        _CONTENT_MODEL_0028,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="Group",
    xml_tag="group",
    cdx_id=32770,
    cdx_constant="kCDXObj_Group",
    category="document_object",
    id_scope="document",
    allowed_parents=("page", "group", "alt_group"),
    status="known",
    children=(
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
            object_type="fragment",
            collection_name="fragments",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="group",
            collection_name="groups",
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
            object_type="alt_group",
            collection_name="alt_groups",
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
            object_type="reaction_step",
            collection_name="reaction_steps",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="reaction_scheme",
            collection_name="reaction_schemes",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="spectrum",
            collection_name="spectra",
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
            object_type="plasmid_map",
            collection_name="plasmid_maps",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="rlogic",
            collection_name="r_logics",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="arrow",
            collection_name="arrows",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="bio_shape",
            collection_name="bio_shapes",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "geometry.bounding_box": PROPERTY_METADATA["geometry.bounding_box"],
            "dtd.page.z": PROPERTY_METADATA["dtd.page.z"],
            "group.integral": PROPERTY_METADATA["group.integral"],
            "common.id": PROPERTY_METADATA["common.id"],
        }
    ),
    content_model=_CONTENT_MODEL_0029,
    provenance=(
        cite("revvity_dtd", "<!ELEMENT group> and declared attributes/children"),
        cite(
            "chemdraw25_h02",
            (
                "tests/fixtures/chemdraw/experiments/03/controls/saved/"
                "H02.cdxml: group/b links two fragments"
            ),
        ),
    ),
)
