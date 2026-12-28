"""Derived crossing links stay typed until a tree or field explicitly takes ownership."""

import pytest
from lxml import etree
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_native_isolation import _HIDDEN
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_source_dependencies import check_against_rebuild

from cdxml_om import (
    Bond,
    CDXMLDocument,
    MutationError,
    ObjectDeletionError,
    Point2D,
    ReferenceResolutionError,
)
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.logical import LogicalGeometry


def _strokes(*, entering=True):
    start, link, back = (
        ("60 50", "", "") if entering else ("20 70", ' CrossingBonds="14"', ' CrossingBonds="9"')
    )
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment id="4">'
        f'<n id="5" p="{start}"/><n id="8" p="60 90"/><b id="9" B="5" E="8" Z="3"{link}/>'
        f'<n id="11" p="40 70"/><n id="13" p="40 90"/><b id="14" B="11" E="13" Z="4"{back}/>'
        '<n id="15" p="400 70"/><n id="16" p="400 90"/><b id="17" B="15" E="16"/>'
        f"</fragment>{_HIDDEN}</page></CDXML>"
    )


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("authored", ["", "  ", "14  14", "  14 14 14 "])
def test_inverse_move_restores_authored_empty_or_repeated_crossing_slots(warm, authored):
    crossing = bool(authored.strip())
    text = _strokes(entering=not crossing).to_string()
    if crossing:
        text = text.replace('CrossingBonds="14"', f'CrossingBonds="{authored}"')
    else:
        text = text.replace('Z="3"', f'Z="3" CrossingBonds="{authored}"')
    doc = CDXMLDocument.from_string(text)
    if warm:
        doc.to_svg(strict=True)
    atom, moving, other = doc.get(5), doc.get(9), doc.get(14)
    original = tuple(int(key) for key in authored.split())
    step = (40, -20) if crossing else (-40, 20)
    for _ in range(2):
        atom.geometry.translate(*step)
        assert moving.crossing_bonds == (() if crossing else (other,))
        assert other.crossing_bonds == (() if crossing else (moving,))
        assert len(doc.references_to(other)) == (0 if crossing else 1)
        assert moving.raw_reference_ids("crossing_bonds") == (None if crossing else (14,))
        doc.clear_geometry_cache()
        atom.geometry.translate(-step[0], -step[1])
        assert moving.is_explicit(Bond.crossing_bonds)
        assert moving.raw_attributes["CrossingBonds"] == authored
        assert moving.crossing_bonds == (other,) * len(original)
        assert moving.raw_reference_ids("crossing_bonds") == original
        assert len(doc.references_to(other)) == bool(original)
        assert doc._fields.layout.model.scene.get(moving, Bond.crossing_bonds.property_id) is None
        check_against_rebuild(doc)
        check_save(doc)


def test_returning_contact_keeps_authored_order_around_an_additional_stroke():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="99">'
        '<n id="1" p="40 10"/><n id="2" p="40 90"/>'
        '<b id="3" B="1" E="2" Z="1" CrossingBonds="9  6 9"/>'
        '<n id="4" p="20 30"/><n id="5" p="100 30"/>'
        '<b id="6" B="4" E="5" Z="2" CrossingBonds="3"/>'
        '<n id="7" p="20 70"/><n id="8" p="100 70"/>'
        '<b id="9" B="7" E="8" Z="3" CrossingBonds="3 3"/>'
        '<n id="10" p="70 50"/><n id="11" p="100 50"/>'
        '<b id="12" B="10" E="11" Z="4"/></fragment></page></CDXML>'
    )
    center, top, bottom, middle = (doc.get(i) for i in (3, 6, 9, 12))
    doc.get(7).geometry.translate(50, 0)
    assert center.crossing_bonds == (top,)
    assert bottom.crossing_bonds == ()
    doc.get(10).geometry.translate(-50, 0)
    assert center.crossing_bonds == (top, middle)
    doc.get(7).geometry.translate(-50, 0)
    assert center.crossing_bonds == (bottom, top, bottom, middle)
    assert bottom.crossing_bonds == (center, center)
    doc.get(10).geometry.translate(50, 0)
    assert center.raw_attributes["CrossingBonds"] == "9  6 9"
    assert not middle.is_explicit(Bond.crossing_bonds)
    assert len(doc.references_to(center)) == 2
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("entering", [True, False])
@pytest.mark.parametrize("prior", ["cold", "warm", "point"])
@pytest.mark.parametrize("query", ["field", "attributes", "reverse", "registry", "ids"])
def test_stationary_stroke_observes_crossings_without_consuming_distant_vertices(
    entering, prior, query, monkeypatch
):
    doc = _strokes(entering=entering)
    stationary, moving = doc.get(14), doc.get(9)
    if prior == "warm":
        doc.to_svg(strict=True)
    doc.get(15).geometry.translate(10, 8)
    doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
    if prior == "point":
        with monkeypatch.context() as hooks:
            calls = track(hooks, (Network, "__init__"))
            assert doc.get(5).position.x == (20 if entering else 60)
            assert not calls
    schedule = doc._fields.layout.model.schedule
    schedule.topology.ensure()
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (SourceIndex, "_scan"))
        match query:
            case "field":
                assert bool(stationary.crossing_bonds) is entering
            case "attributes":
                assert ("CrossingBonds" in stationary.raw_attributes) is entering
            case "reverse":
                assert (
                    any(ref.source is moving for ref in doc.references_to(stationary)) is entering
                )
            case "registry":
                assert (
                    any(ref.source is moving for ref in doc.objects.references_to(stationary))
                    is entering
                )
            case "ids":
                assert stationary.raw_reference_ids("crossing_bonds") == (
                    (9,) if entering else None
                )
        assert moving.crossing_bonds == ((stationary,) if entering else ())
        assert stationary.crossing_bonds == ((moving,) if entering else ())
        assert moving.raw_reference_ids(Bond.crossing_bonds.property_id) == (
            (14,) if entering else None
        )
        assert calls[LogicalGeometry] == (0 if prior == "point" else 1)
        assert not calls[SourceIndex]
        assert doc.layout_pending
    check_against_rebuild(doc)
    assert doc.get(15).position == Point2D(410, 78)
    check_save(doc)


@pytest.mark.parametrize("entering", [True, False])
def test_failed_joint_publication_restores_both_crossing_indexes(entering):
    doc = _strokes(entering=entering)
    old = doc.to_string()
    doc.to_svg(strict=True)
    with pytest.raises(MutationError, match="transform origin"), doc.transaction():
        doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
        doc.get(2).geometry.rotate(25)
        doc.to_string()
    assert doc.to_string() == old
    check_against_rebuild(doc)
    assert bool(doc.get(14).crossing_bonds) is not entering
    assert bool(doc.get(9).crossing_bonds) is not entering
    check_save(doc)


@pytest.mark.parametrize("entering", [True, False])
def test_implicit_publication_keeps_independent_crossing_edits(entering):
    doc = _strokes(entering=entering)
    doc.to_svg(strict=True)
    doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
    doc.get(2).geometry.rotate(25)
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.layout_pending
    assert doc.to_string() == _projected(entering).to_string()
    check_against_rebuild(doc)
    check_save(doc)


def _projected(entering):
    doc = _strokes(entering=entering)
    source = etree.tostring(doc._tree)
    doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
    for one, other in ((9, 14), (14, 9)):
        assert doc.get(one).crossing_bonds == ((doc.get(other),) if entering else ())
        assert bool(doc.references_to(doc.get(one))) is entering
    check_save(doc)
    assert etree.tostring(doc._tree) == source
    return doc


@pytest.mark.parametrize("entering", [True, False])
@pytest.mark.parametrize("operation", ["assign", "rename", "delete", "synchronize"])
def test_explicit_edits_use_the_projected_reference(entering, operation):
    doc = _projected(entering)
    first, second = doc.get(9), doc.get(14)
    match operation:
        case "assign":
            first.crossing_bonds = () if entering else (second,)
            assert bool(first.crossing_bonds) is not entering
            assert bool(second.crossing_bonds) is entering
            assert bool(doc.references_to(second)) is not entering
        case "rename":
            doc.rename_id(first, 77)
            assert second.crossing_bonds == ((first,) if entering else ())
            assert second.raw_reference_ids("crossing_bonds") == ((77,) if entering else None)
            assert bool(doc.references_to(first)) is entering
            if entering:
                assert second.raw_attributes["CrossingBonds"] == "77"
        case "delete":
            if entering:
                with pytest.raises(ObjectDeletionError):
                    doc.delete(first)
            else:
                doc.delete(first)
                assert not second.crossing_bonds
        case "synchronize":
            assert bool(second.raw_element.get("CrossingBonds")) is entering
            doc.reindex()
            assert second.crossing_bonds == ((first,) if entering else ())
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("operation", ["rename", "detach"])
def test_unsynchronized_retirement_keeps_the_projected_numeric_target(operation):
    doc = _projected(True)
    first, second = doc.get(9), doc.get(14)
    if operation == "rename":
        doc.rename_id(first, 77, update_references=False)
    else:
        first.parent.bonds.remove(first)
    doc.get(15).geometry.translate(6, 4)
    assert second.raw_attributes["CrossingBonds"] == "9"
    assert second.raw_reference_ids("crossing_bonds") == (9,)
    assert bool(doc.references_to(second)) is (operation == "rename")
    assert doc.layout_pending
    with pytest.raises(ReferenceResolutionError):
        _ = second.crossing_bonds
    assert doc.validate().errors


@pytest.mark.parametrize("entering", [True, False])
@pytest.mark.parametrize("operation", ["paint", "rename", "assign"])
def test_index_recovery_keeps_an_earlier_projected_reference(entering, operation, monkeypatch):
    doc = _projected(entering)
    source, saved = etree.tostring(doc._tree), doc.to_string()
    first, second = doc.get(9), doc.get(14)

    def reject(*args):
        raise RuntimeError("failed index update")

    with monkeypatch.context() as hooks:
        hooks.setattr(ObjectRegistry, "update_property", reject)
        with pytest.raises(MutationError, match="rolled back"):
            match operation:
                case "paint":
                    doc.get(17).color = 2
                case "rename":
                    doc.rename_id(first, 77)
                case "assign":
                    second.crossing_bonds = () if entering else (first,)
    assert etree.tostring(doc._tree) == source
    assert doc.to_string() == saved
    assert bool(doc.references_to(first)) is bool(doc.references_to(second)) is entering
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("outside", [False, True])
@pytest.mark.parametrize("motion", ["fragment", "atom"])
def test_group_stroke_observes_moving_fragment_endpoints(outside, motion):
    vertices = (
        '<fragment id="2"><n id="5" p="60 50"/><n id="8" p="60 90"/></fragment>'
        '<fragment id="3"><n id="11" p="40 70"/><n id="13" p="40 90"/></fragment>'
    )
    group = '<group id="1">'
    body = vertices + group if outside else group + vertices
    hidden = _HIDDEN.replace('id="2"', 'id="20"')
    doc = CDXMLDocument.from_string(
        f'<CDXML><page>{body}<b id="9" B="5" E="8" Z="3"/><b id="14" B="11" E="13" Z="4"/>'
        f"</group>{hidden}</page></CDXML>"
    )
    if motion == "fragment":
        doc.get(2).geometry.rotate(-65, origin=(60, 90))
    else:
        doc.get(5).geometry.translate(-40, 20)
    doc.get(20).geometry.rotate(25)
    assert doc.get(14).crossing_bonds == (doc.get(9),)
    assert doc.get(9).crossing_bonds == (doc.get(14),)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("observe", ["none", "immediate", "reverse", "save"])
def test_crossings_follow_document_order_across_partial_reads_and_rebuilds(warm, observe):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="99">'
        '<n id="1" p="40 10"/><n id="2" p="40 90"/><b id="3" B="1" E="2" Z="1"/>'
        '<n id="4" p="70 30"/><n id="5" p="100 30"/><b id="6" B="4" E="5" Z="2"/>'
        '<n id="7" p="70 70"/><n id="8" p="100 70"/><b id="9" B="7" E="8" Z="3"/>'
        "</fragment></page></CDXML>"
    )
    if warm:
        doc.to_svg(strict=True)
    for key in (7, 4):
        doc.get(key).geometry.translate(-50, 0)
        if observe == "immediate":
            assert doc.get(key).position.x == 20
        if observe == "save":
            doc.to_string()
    if observe == "reverse":
        for key in (4, 7):
            assert doc.get(key).position.x == 20
    center = doc.get(3)
    assert center.raw_attributes["CrossingBonds"] == "6 9"
    assert center.crossing_bonds == (doc.get(6), doc.get(9))
    check_against_rebuild(doc)
    check_save(doc)
    doc.get(7).geometry.translate(50, 0)
    assert center.crossing_bonds == (doc.get(6),)
    assert len(doc.references_to(center)) == 1
    assert doc.get(6).crossing_bonds == (center,)
    assert not doc.get(9).crossing_bonds
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("entering", [True, False])
@pytest.mark.parametrize("protected", [True, False])
def test_retiring_a_stationary_group_stroke_observes_unread_external_endpoints(entering, protected):
    start, link, back = (
        ("60 50", "", "") if entering else ("20 70", ' CrossingBonds="14"', ' CrossingBonds="9"')
    )
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="1"><fragment id="2"><n id="5" p="{start}"/>'
        '<n id="8" p="60 90"/></fragment>'
        '<fragment id="3"><n id="11" p="40 70"/><n id="13" p="40 90"/></fragment>'
        f'<b id="9" B="5" E="8" Z="3"{link}/><b id="14" B="11" E="13" Z="4"{back}/>'
        "</group></page></CDXML>"
    )
    fixed, moving = doc.get(14), doc.get(9)
    doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
    if protected and entering:
        with pytest.raises(ObjectDeletionError):
            doc.delete(fixed)
        assert fixed.parent is doc.get(1)
    elif protected:
        doc.delete(fixed)
    else:
        fixed.parent.bonds.remove(fixed)
    assert moving.raw_reference_ids("crossing_bonds") == ((14,) if entering else None)
    if entering and not protected:
        with pytest.raises(ReferenceResolutionError):
            _ = moving.crossing_bonds
    else:
        check_save(doc)
    check_against_rebuild(doc)
