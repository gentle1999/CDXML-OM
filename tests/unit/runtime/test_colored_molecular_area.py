"""The DTD and ChemDraw spell the same fragment child differently."""

from hashlib import sha256

import pytest
from tests.paths import FIXTURES

from cdxml_om import (
    MODEL_REGISTRY,
    BuiltinColor,
    CDXMLDocument,
    ColoredMolecularArea,
    ObjectDeletionError,
    ReferenceResolutionError,
    ResourceResolutionError,
    UnknownElement,
)
from cdxml_om._generated._metadata import OBJECT_METADATA

MIXED = """<?before test?>
<CDXML xmlns:v="urn:vendor"><page id="1"><fragment id="2">
  <n id="3"/><n id="4"/><b id="5" B="3" E="4"/>
  <ColoredMolecularArea id="6" BasisObjects="5" bgcolor="0"/>
  <v:ColoredMolecularArea id="7" BasisObjects="5"/>
  <!--keep the neighboring extension elements intact-->
  <coloredmoleculararea id="8" BasisObjects="5" v:custom="yes"/>
  <COLOREDMOLECULARAREA id="9" BasisObjects="5"/>
</fragment><scheme id="10"><step id="11" ReactionStepObjectsAboveArrow="6"/></scheme>
</page></CDXML><!--end--><?after test?>"""


def test_only_observed_spellings_dispatch_to_the_area_model() -> None:
    source = FIXTURES / "literature/feng-2026/FigS27.cdxml"
    meta = OBJECT_METADATA["colored_molecular_area"]
    assert meta.xml_tag == "coloredmoleculararea"
    assert meta.chemdraw_tag == "ColoredMolecularArea"
    assert "urn:sha256:" + sha256(source.read_bytes()).hexdigest() in {
        ref.uri for ref in meta.provenance
    }
    assert MODEL_REGISTRY[meta.xml_tag] is MODEL_REGISTRY[meta.chemdraw_tag] is ColoredMolecularArea
    doc = CDXMLDocument.from_string(MIXED)
    areas = doc.pages[0].fragments[0].colored_molecular_areas
    assert areas.all() == doc.find(ColoredMolecularArea) == [doc.get(6), doc.get(8)]
    assert areas[0].bgcolor_resource is BuiltinColor.BLACK
    assert areas[0].basis_objects == areas[1].basis_objects == (doc.get(5),)
    unknown = doc.find(UnknownElement)
    assert [item.id for item in unknown] == [7, 9]
    for item in unknown:
        assert MODEL_REGISTRY.for_tag(item.xml_tag) is None
        assert doc.get(item.id) is None
    assert not doc.validate().issues


def test_edits_preserve_spelling_and_synchronize_references_in_both_directions() -> None:
    doc = CDXMLDocument.from_string(MIXED)
    native, lower = doc.find(ColoredMolecularArea)
    (bond,) = native.basis_objects
    doc.rename_id(bond, 25)
    assert [area.raw_attributes["BasisObjects"] for area in (native, lower)] == ["25", "25"]
    assert all(item.raw_attributes["BasisObjects"] == "5" for item in doc.find(UnknownElement))
    doc.rename_id(native, 26)
    step = doc.get(11)
    assert step.raw_attributes["ReactionStepObjectsAboveArrow"] == "26"
    assert [ref.source for ref in doc.references_to(native)] == [step]
    with pytest.raises(ObjectDeletionError):
        doc.delete(native)
    native.basis_objects = ()
    assert [ref.source for ref in doc.references_to(bond)] == [lower]
    native.basis_objects = (bond,)
    assert {ref.source for ref in doc.references_to(bond)} == {native, lower}
    reloaded = CDXMLDocument.from_string(doc.to_string())
    assert [(a.id, a.xml_tag) for a in reloaded.find(ColoredMolecularArea)] == [
        (26, "ColoredMolecularArea"),
        (8, "coloredmoleculararea"),
    ]
    assert not reloaded.validate().issues


def test_normalization_is_explicit_idempotent_and_preserves_live_wrappers() -> None:
    doc = CDXMLDocument.from_string(MIXED)
    areas = doc.pages[0].fragments[0].colored_molecular_areas
    native, lower = areas
    (bond,) = lower.basis_objects
    before = doc.to_string()
    assert '<coloredmoleculararea id="8"' in before
    assert doc.normalize_chemdraw_tags() == 1
    assert doc.normalize_chemdraw_tags() == 0
    assert doc.to_string() == before.replace("<coloredmoleculararea ", "<ColoredMolecularArea ")
    assert areas.all() == [native, lower]
    assert doc.get(8) is lower and lower.xml_tag == "ColoredMolecularArea"
    assert {ref.source for ref in doc.references_to(bond)} == {native, lower}
    assert not doc.validate().issues


def test_create_and_remove_area_uses_the_chemdraw_spelling_and_live_indexes() -> None:
    doc = CDXMLDocument.from_string(MIXED)
    fragment = doc.pages[0].fragments[0]
    areas = fragment.colored_molecular_areas
    bond = fragment.bonds[0]
    new = areas.create(basis_objects=(bond,), bgcolor=1)
    assert new in areas and new.xml_tag == "ColoredMolecularArea"
    assert new.bgcolor_resource is BuiltinColor.WHITE
    assert new.id is not None and doc.get(new.id) is new
    assert {ref.source for ref in doc.references_to(bond)} == set(areas)
    assert not doc.validate().issues
    areas.remove(new)
    assert doc.get(new.id) is None and new not in areas
    assert {ref.source for ref in doc.references_to(bond)} == set(areas)


def test_native_area_uses_the_dtd_content_model_and_reference_validation() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><ColoredMolecularArea id="6" BasisObjects="404" bgcolor="9"/>'
        '<fragment><b B="6" E="6"/></fragment></page></CDXML>'
    )
    (area,) = doc.find(ColoredMolecularArea)
    with pytest.raises(ReferenceResolutionError):
        _ = area.basis_objects
    with pytest.raises(ResourceResolutionError):
        _ = area.bgcolor_resource
    assert {issue.code for issue in doc.validate().issues} == {
        "invalid-parent",
        "invalid-child-choice",
        "dangling-reference",
        "dangling-resource-reference",
        "wrong-reference-target",
    }


def test_both_spellings_share_the_same_id_scope() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><ColoredMolecularArea id="6"/>'
        '<coloredmoleculararea id="6"/></fragment></page></CDXML>'
    )
    with pytest.raises(ReferenceResolutionError, match="ambiguous"):
        doc.get(6)
    assert [issue.code for issue in doc.validate().issues] == ["duplicate-id", "duplicate-id"]


def test_reindex_reclassifies_only_exact_tag_matches() -> None:
    doc = CDXMLDocument.from_string(MIXED)
    areas = doc.pages[0].fragments[0].colored_molecular_areas
    native, lower = areas
    (bond,) = native.basis_objects
    native.raw_element.tag = "coloredmoleculararea"
    lower.raw_element.tag = "{urn:vendor}ColoredMolecularArea"
    doc.reindex()
    assert areas.all() == [native] and doc.get(6) is native
    assert doc.get(8) is None and isinstance(doc.wrap(lower.raw_element), UnknownElement)
    assert [ref.source for ref in doc.references_to(bond)] == [native]
