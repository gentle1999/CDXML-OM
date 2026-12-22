"""Regression coverage for generated public API names."""

from __future__ import annotations

import keyword
import re
from enum import Enum
from pathlib import Path

from cdxml_om import BioShapeType, CDXMLDocument
from cdxml_om._generated import MODEL_REGISTRY
from cdxml_om._generated import enums as generated_enums
from cdxml_om._generated.models import Bond, BracketedGroup, CDXMLRoot, Curve, Page, TextRun
from cdxml_om._generated.schema_metadata import PROPERTY_METADATA
from cdxml_om.core.fields import (
    ChildCollection,
    Field,
    RefField,
    RefListField,
    ResourceRefField,
)

SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*\Z")
OLD_GENERATED_NAMES = {
    "altgroups",
    "bioshapes",
    "bracketattachments",
    "bracketedgroups",
    "chemicalpropertys",
    "coloredmolecularareas",
    "crossreferences",
    "crossingbonds",
    "embeddedobjects",
    "gepbands",
    "geplanes",
    "gepplates",
    "geometrys",
    "objecttags",
    "plasmidmarkers",
    "plasmidmaps",
    "plasmidregions",
    "regnums",
    "represents",
    "rlogicitems",
    "rlogics",
    "schemes",
    "sgcomponents",
    "sgdatums",
    "spectrums",
    "steps",
    "stoichiometrygrids",
    "tlclanes",
    "tlcplates",
    "tlcspots",
    "chem_propt_psa",
    "crossing_bondss",
    "curve_points3_d",
    "bracketed_object_i_ds",
    "immunoglobin_width",
    "immunoglobin_height",
}


def test_all_generated_model_fields_and_collections_are_python_identifiers() -> None:
    assert len(MODEL_REGISTRY) == 53
    for model in MODEL_REGISTRY.values():
        assert model.__name__.isidentifier()
        for name, descriptor in vars(model).items():
            if not isinstance(
                descriptor,
                (Field, RefField, RefListField, ResourceRefField, ChildCollection),
            ):
                continue
            assert SNAKE_CASE.fullmatch(name), (model.__name__, name)
            assert not keyword.iskeyword(name), (model.__name__, name)
            assert name not in OLD_GENERATED_NAMES, (model.__name__, name)
            if isinstance(descriptor, ChildCollection):
                assert descriptor.collection_name == name


def test_bilingual_migration_tables_cover_retired_names_and_resolve_to_current_api() -> None:
    docs = Path(__file__).resolve().parents[2] / "docs"
    rows = re.compile(r"^\| `([\w.]+)` \| `([\w.]+)` \|(?: `(\w+)` \|)?$", re.MULTILINE)
    english = rows.findall((docs / "api-naming.md").read_text(encoding="utf-8"))
    chinese = rows.findall((docs / "zh-CN/api-naming.md").read_text(encoding="utf-8"))
    assert english == chinese
    assert {old.rsplit(".", 1)[-1] for old, _, _ in english} == OLD_GENERATED_NAMES | {
        "IMMUNOGLOBIN"
    }

    models = {model.__name__: model for model in MODEL_REGISTRY.values()}
    for old, current, xml in english:
        if not xml:
            assert any(
                isinstance(vars(model).get(current), ChildCollection) for model in models.values()
            )
            continue
        owner, name = current.split(".")
        assert old.startswith(owner + ".")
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


def test_document_reaction_scheme_name_keeps_legacy_alias() -> None:
    document = CDXMLDocument.from_string('<CDXML><page id="1"><scheme id="2"/></page></CDXML>')

    assert document.reaction_schemes[0] is document.schemes[0]


def test_generated_enum_class_and_member_names_are_identifiers() -> None:
    for enum_type in vars(generated_enums).values():
        if not isinstance(enum_type, type) or not issubclass(enum_type, Enum):
            continue
        assert enum_type.__name__.isidentifier()
        for member_name in enum_type.__members__:
            assert member_name.isidentifier(), (enum_type.__name__, member_name)
            assert not keyword.iskeyword(member_name), (enum_type.__name__, member_name)
