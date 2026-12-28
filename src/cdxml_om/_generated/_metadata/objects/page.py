# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Page ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="t",
    children=(),
)
_CONTENT_MODEL_0001: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="fragment",
    children=(),
)
_CONTENT_MODEL_0002: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="group",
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
    name="altgroup",
    children=(),
)
_CONTENT_MODEL_0005: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="curve",
    children=(),
)
_CONTENT_MODEL_0006: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="step",
    children=(),
)
_CONTENT_MODEL_0007: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="scheme",
    children=(),
)
_CONTENT_MODEL_0008: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="spectrum",
    children=(),
)
_CONTENT_MODEL_0009: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="embeddedobject",
    children=(),
)
_CONTENT_MODEL_0010: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="sequence",
    children=(),
)
_CONTENT_MODEL_0011: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="crossreference",
    children=(),
)
_CONTENT_MODEL_0012: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="splitter",
    children=(),
)
_CONTENT_MODEL_0013: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="table",
    children=(),
)
_CONTENT_MODEL_0014: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="bracketedgroup",
    children=(),
)
_CONTENT_MODEL_0015: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="border",
    children=(),
)
_CONTENT_MODEL_0016: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="geometry",
    children=(),
)
_CONTENT_MODEL_0017: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="constraint",
    children=(),
)
_CONTENT_MODEL_0018: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="tlcplate",
    children=(),
)
_CONTENT_MODEL_0019: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="gepplate",
    children=(),
)
_CONTENT_MODEL_0020: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="chemicalproperty",
    children=(),
)
_CONTENT_MODEL_0021: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="arrow",
    children=(),
)
_CONTENT_MODEL_0022: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="bioshape",
    children=(),
)
_CONTENT_MODEL_0023: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="stoichiometrygrid",
    children=(),
)
_CONTENT_MODEL_0024: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="plasmidmap",
    children=(),
)
_CONTENT_MODEL_0025: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="objecttag",
    children=(),
)
_CONTENT_MODEL_0026: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="annotation",
    children=(),
)
_CONTENT_MODEL_0027: ContentModel = ContentModel(
    kind="element",
    occurrence="once",
    name="rlogic",
    children=(),
)
_CONTENT_MODEL_0028: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0026,
        _CONTENT_MODEL_0027,
    ),
)
_CONTENT_MODEL_0029: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0025,
        _CONTENT_MODEL_0028,
    ),
)
_CONTENT_MODEL_0030: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0024,
        _CONTENT_MODEL_0029,
    ),
)
_CONTENT_MODEL_0031: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0023,
        _CONTENT_MODEL_0030,
    ),
)
_CONTENT_MODEL_0032: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0022,
        _CONTENT_MODEL_0031,
    ),
)
_CONTENT_MODEL_0033: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0021,
        _CONTENT_MODEL_0032,
    ),
)
_CONTENT_MODEL_0034: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0020,
        _CONTENT_MODEL_0033,
    ),
)
_CONTENT_MODEL_0035: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0019,
        _CONTENT_MODEL_0034,
    ),
)
_CONTENT_MODEL_0036: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0018,
        _CONTENT_MODEL_0035,
    ),
)
_CONTENT_MODEL_0037: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0017,
        _CONTENT_MODEL_0036,
    ),
)
_CONTENT_MODEL_0038: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0016,
        _CONTENT_MODEL_0037,
    ),
)
_CONTENT_MODEL_0039: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0015,
        _CONTENT_MODEL_0038,
    ),
)
_CONTENT_MODEL_0040: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0014,
        _CONTENT_MODEL_0039,
    ),
)
_CONTENT_MODEL_0041: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0013,
        _CONTENT_MODEL_0040,
    ),
)
_CONTENT_MODEL_0042: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0012,
        _CONTENT_MODEL_0041,
    ),
)
_CONTENT_MODEL_0043: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0011,
        _CONTENT_MODEL_0042,
    ),
)
_CONTENT_MODEL_0044: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0010,
        _CONTENT_MODEL_0043,
    ),
)
_CONTENT_MODEL_0045: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0009,
        _CONTENT_MODEL_0044,
    ),
)
_CONTENT_MODEL_0046: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0008,
        _CONTENT_MODEL_0045,
    ),
)
_CONTENT_MODEL_0047: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0007,
        _CONTENT_MODEL_0046,
    ),
)
_CONTENT_MODEL_0048: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0006,
        _CONTENT_MODEL_0047,
    ),
)
_CONTENT_MODEL_0049: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0005,
        _CONTENT_MODEL_0048,
    ),
)
_CONTENT_MODEL_0050: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0004,
        _CONTENT_MODEL_0049,
    ),
)
_CONTENT_MODEL_0051: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0003,
        _CONTENT_MODEL_0050,
    ),
)
_CONTENT_MODEL_0052: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0002,
        _CONTENT_MODEL_0051,
    ),
)
_CONTENT_MODEL_0053: ContentModel = ContentModel(
    kind="or",
    occurrence="once",
    name=None,
    children=(
        _CONTENT_MODEL_0001,
        _CONTENT_MODEL_0052,
    ),
)
_CONTENT_MODEL_0054: ContentModel = ContentModel(
    kind="or",
    occurrence="mult",
    name=None,
    children=(
        _CONTENT_MODEL_0000,
        _CONTENT_MODEL_0053,
    ),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="Page",
    xml_tag="page",
    cdx_id=32769,
    cdx_constant="kCDXObj_Page",
    category="drawing_space",
    id_scope="document",
    allowed_parents=("cdxml_root", "table"),
    status="known",
    children=(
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
            object_type="embedded_object",
            collection_name="embedded_objects",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="sequence",
            collection_name="sequences",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="cross_reference",
            collection_name="cross_references",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="splitter",
            collection_name="splitters",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="table",
            collection_name="tables",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="bracketed_group",
            collection_name="bracketed_groups",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="border",
            collection_name="borders",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="geometry",
            collection_name="geometries",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="constraint",
            collection_name="constraints",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="tlc_plate",
            collection_name="tlc_plates",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="gep_plate",
            collection_name="gep_plates",
            min_occurs=0,
            max_occurs=None,
        ),
        ChildMetadata(
            object_type="chemical_property",
            collection_name="chemical_properties",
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
        ChildMetadata(
            object_type="stoichiometry_grid",
            collection_name="stoichiometry_grids",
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
            object_type="rlogic",
            collection_name="r_logics",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.CDXML.alpha": PROPERTY_METADATA["dtd.CDXML.alpha"],
            "dtd.page.z": PROPERTY_METADATA["dtd.page.z"],
            "dtd.page.width": PROPERTY_METADATA["dtd.page.width"],
            "dtd.page.splitter_positions": PROPERTY_METADATA["dtd.page.splitter_positions"],
            "dtd.page.print_trim_marks": PROPERTY_METADATA["dtd.page.print_trim_marks"],
            "dtd.page.page_overlap": PROPERTY_METADATA["dtd.page.page_overlap"],
            "dtd.page.page_definition": PROPERTY_METADATA["dtd.page.page_definition"],
            "dtd.page.height_pages": PROPERTY_METADATA["dtd.page.height_pages"],
            "dtd.page.header_position": PROPERTY_METADATA["dtd.page.header_position"],
            "dtd.page.header": PROPERTY_METADATA["dtd.page.header"],
            "dtd.page.width_pages": PROPERTY_METADATA["dtd.page.width_pages"],
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.page.height": PROPERTY_METADATA["dtd.page.height"],
            "dtd.page.footer_position": PROPERTY_METADATA["dtd.page.footer_position"],
            "dtd.page.footer": PROPERTY_METADATA["dtd.page.footer"],
            "dtd.page.drawing_space": PROPERTY_METADATA["dtd.page.drawing_space"],
            "text_run.color": PROPERTY_METADATA["text_run.color"],
            "dtd.page.bounds_in_parent": PROPERTY_METADATA["dtd.page.bounds_in_parent"],
            "geometry.bounding_box": PROPERTY_METADATA["geometry.bounding_box"],
            "dtd.CDXML.bgcolor": PROPERTY_METADATA["dtd.CDXML.bgcolor"],
            "dtd.CDXML.bgalpha": PROPERTY_METADATA["dtd.CDXML.bgalpha"],
        }
    ),
    content_model=_CONTENT_MODEL_0054,
    provenance=(cite("revvity_dtd", "<!ELEMENT page> and declared attributes/children"),),
)
