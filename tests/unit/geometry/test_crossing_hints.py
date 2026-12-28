"""A parent gesture, ID changes and failed edits preserve authored crossing slots."""

import pytest
from lxml import etree
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_source_dependencies import check_against_rebuild

from cdxml_om import Bond, CDXMLDocument, MutationError
from cdxml_om.core.registry import ObjectRegistry


def _pair(*, reverse="", nested=False, stale=False):
    # The bonds live outside their endpoints' two fragments. The closest common
    # axes can be inside the owner of the two bonds.
    start = 60 if stale else 10
    atoms = (
        f'<fragment id="7"><n id="1" p="{start} 40"/><n id="2" p="100 40"/></fragment>'
        '<fragment id="8"><n id="3" p="40 20"/><n id="4" p="40 70"/></fragment>'
    )
    if nested:
        atoms = f'<group id="10">{atoms}</group>'
    suffix = "" if reverse is None else f' CrossingBonds="{reverse}"'
    return CDXMLDocument.from_string(
        f'<CDXML><page><group id="9">{atoms}'
        '<b id="5" B="1" E="2" CrossingBonds="6  6"/>'
        f'<b id="6" B="3" E="4"{suffix}/></group></page></CDXML>'
    )


def _check(doc, first, second, expected_left, expected_right):
    for owner, target, count in ((first, second, expected_left), (second, first, expected_right)):
        assert owner.is_explicit(Bond.crossing_bonds) is (count is not None)
        assert owner.crossing_bonds == (target,) * (count or 0)
        assert owner.raw_reference_ids("crossing_bonds") == (
            None if count is None else (target.id,) * count
        )
        sources = tuple(ref.source for ref in doc.references_to(target))
        assert sources == ((owner,) if count else ())
    check_against_rebuild(doc)


@pytest.mark.parametrize("reverse", [None, "", "5 5"])
@pytest.mark.parametrize("sibling", [9, 10])
@pytest.mark.parametrize("stale", [False, True])
def test_crossing_hints_follow_shared_axes_through_a_local_inverse(sibling, reverse, stale):
    doc = _pair(reverse=reverse, nested=sibling == 10, stale=stale)
    first, second = doc.get(5), doc.get(6)
    original = None if reverse is None else len(reverse.split())
    # A uniform gesture can take the inherited or the expanded path. The inference
    # must agree even when both edges have authored, non-geometric directions.
    for operation, args in [("translate", (3.25, -1.875)), ("rotate", (32,)), ("scale", (1.3,))]:
        getattr(doc.get(sibling).geometry, operation)(*args)
        _check(doc, first, second, 2, original)
    atom = doc.get(1)
    atom.geometry.translate(0.1, 0.1)
    if stale:
        _check(doc, first, second, None, 0 if reverse == "" else None)
    else:
        _check(doc, first, second, 2, original or 1)
    doc.clear_geometry_cache()
    atom.geometry.translate(-0.1, -0.1)
    _check(doc, first, second, 2, original)
    assert first.raw_attributes["CrossingBonds"] == "6  6"
    check_save(doc)


@pytest.mark.parametrize("reverse", [None, "", "5 5"])
@pytest.mark.parametrize("observe", ["queued", "point", "links", "saved"])
@pytest.mark.parametrize("entering", [False, True])
def test_rename_reaches_dormant_and_live_slots_across_an_inverse(entering, observe, reverse):
    doc = _pair(reverse=reverse, stale=entering)
    first, second, atom = doc.get(5), doc.get(6), doc.get(1)
    dx = -50 if entering else 50
    atom.geometry.translate(dx, 0)
    if observe == "point":
        assert atom.position.x == (10 if entering else 60)
    if observe == "links":
        assert bool(second.crossing_bonds) is entering
    if observe == "saved":
        check_save(doc)
    doc.rename_id(first, 75)
    doc.rename_id(second, 76)
    if entering:
        _check(doc, first, second, 2, 2 if reverse else 1)
    else:
        _check(doc, first, second, None, 0 if reverse == "" else None)
    doc.clear_geometry_cache()
    atom.geometry.translate(-dx, 0)
    _check(doc, first, second, 2, None if reverse is None else len(reverse.split()))
    assert first.raw_attributes["CrossingBonds"] == "76 76"
    check_save(doc)


@pytest.mark.parametrize("batch", [False, True])
def test_late_rename_failure_restores_dormant_slots_and_reverse_index(monkeypatch, batch):
    doc = _pair(reverse="5 5")
    first, second, atom = doc.get(5), doc.get(6), doc.get(1)
    atom.geometry.translate(50, 0)
    _check(doc, first, second, None, None)
    source, saved = etree.tostring(doc._tree), doc.to_string()
    if batch:
        with pytest.raises(RuntimeError, match="cancel"):
            with doc.__cdxml_batch__():
                doc.rename_id(first, 75)
                doc.rename_id(second, 76)
                raise RuntimeError("cancel")
    else:
        project = ObjectRegistry.project_references

        def reject(*args):
            project(*args)
            raise RuntimeError("cancel")

        with monkeypatch.context() as hooks:
            hooks.setattr(ObjectRegistry, "project_references", reject)
            with pytest.raises(MutationError, match="rolled back"):
                doc.rename_id(second, 76)
    assert doc.to_string() == saved
    assert etree.tostring(doc._tree) == source
    assert doc.get(5) is first and doc.get(6) is second
    _check(doc, first, second, None, None)
    atom.geometry.translate(-50, 0)
    _check(doc, first, second, 2, 2)
    assert first.raw_attributes["CrossingBonds"] == "6  6"
    doc.rename_id(second, 76)
    _check(doc, first, second, 2, 2)
    check_save(doc)
