"""Regression coverage for generated public API names."""

from __future__ import annotations

import keyword
import re
from enum import Enum

from tests.paths import ROOT

from cdxml_om import BioShapeType, CDXMLDocument
from cdxml_om._generated import enums as generated_enums
from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated.models import Bond, BracketedGroup, CDXMLRoot, Curve, Page, TextRun
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.fields import (
    ChildCollection,
    Field,
    RefField,
    RefListField,
    ResourceRefField,
)

SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*\Z")


def test_all_generated_model_fields_and_collections_are_python_identifiers() -> None:
    assert len(OBJECT_BY_SPEC_ID) == 53
    for model in OBJECT_BY_SPEC_ID.values():
        assert model.__name__.isidentifier()
        for name, descriptor in vars(model).items():
            if not isinstance(
                descriptor,
                (Field, RefField, RefListField, ResourceRefField, ChildCollection),
            ):
                continue
            assert SNAKE_CASE.fullmatch(name), (model.__name__, name)
            assert not keyword.iskeyword(name), (model.__name__, name)
            if isinstance(descriptor, ChildCollection):
                assert descriptor.collection_name == name


def test_bilingual_names_match_all_collections_and_documented_xml_fields() -> None:
    docs = ROOT / "docs"
    rows = re.compile(r"^\| `([\w.]+)` \| `(\w+)` \|$", re.MULTILINE)
    english = rows.findall((docs / "api-naming.md").read_text(encoding="utf-8"))
    chinese = rows.findall((docs / "zh-CN/api-naming.md").read_text(encoding="utf-8"))
    assert english == chinese
    models = {model.__name__: model for model in OBJECT_BY_SPEC_ID.values()}
    expected = {
        (OBJECT_METADATA[descriptor.object_type].xml_tag, name)
        for model in models.values()
        for name, descriptor in vars(model).items()
        if isinstance(descriptor, ChildCollection)
    }
    assert [(tag, name) for tag, name in english if "." not in tag] == sorted(expected)
    examples = {key: value for key, value in english if "." in key}
    assert examples["Node.node_geometry"] == "Geometry"
    assert examples["BioShapeType.IMMUNOGLOBULIN"] == "Immunoglobin"
    for current, xml in examples.items():
        owner, name = current.split(".")
        if owner == "BioShapeType":
            assert BioShapeType[name].value == xml
        else:
            descriptor = vars(models[owner])[name]
            assert PROPERTY_METADATA[descriptor.property_id].xml_name == xml


def test_reviewed_collection_and_field_names_are_generated() -> None:
    assert isinstance(Page.geometries, ChildCollection)
    assert isinstance(Page.chemical_properties, ChildCollection)
    assert isinstance(Page.spectra, ChildCollection)
    assert isinstance(Page.alt_groups, ChildCollection)
    assert isinstance(Page.embedded_objects, ChildCollection)
    assert isinstance(Page.stoichiometry_grids, ChildCollection)
    assert isinstance(Page.plasmid_maps, ChildCollection)

    assert isinstance(Curve.curve_points_3d, Field)
    assert isinstance(BracketedGroup.bracketed_object_ids, RefListField)
    assert isinstance(CDXMLRoot.chem_prop_t_psa, Field)
    assert isinstance(Bond.crossing_bonds_text, Field)
    assert isinstance(Bond.crossing_bonds, RefListField)
    assert isinstance(TextRun.font_resource, ResourceRefField)
    assert isinstance(TextRun.color_resource, ResourceRefField)
    assert BioShapeType.IMMUNOGLOBULIN.value == "Immunoglobin"
    assert "IMMUNOGLOBIN" not in BioShapeType.__members__


def test_reaction_schemes_use_one_name_on_document_and_page() -> None:
    document = CDXMLDocument.from_string('<CDXML><page id="1"><scheme id="2"/></page></CDXML>')

    assert document.reaction_schemes[0] is document.pages[0].reaction_schemes[0]
    assert not hasattr(document, "schemes")


def test_generated_enum_class_and_member_names_are_identifiers() -> None:
    for enum_type in vars(generated_enums).values():
        if not isinstance(enum_type, type) or not issubclass(enum_type, Enum):
            continue
        assert enum_type.__name__.isidentifier()
        for member_name in enum_type.__members__:
            assert member_name.isidentifier(), (enum_type.__name__, member_name)
            assert not keyword.iskeyword(member_name), (enum_type.__name__, member_name)
