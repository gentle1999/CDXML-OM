"""Build native dependency regions once per private transaction, also on failed writes."""

from collections import Counter

import pytest
from tests.unit.geometry.test_source_dependencies import check_against_rebuild

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.core.editing.sources import SourceIndex, _BranchIndex
from cdxml_om.core.models import unwrap


@pytest.mark.parametrize("size", [4, 96])
def test_canvas_indexes_each_placed_region_once_before_the_first_endpoint_edit(monkeypatch, size):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=1200, height=220)
    arrow = page.arrow((10, 20), (40, 20))
    molecule = page.molecule(at=(10, 50))
    profile = page.energy_profile(width=4, at=(10, 100))
    previous = None
    for i in range(size):
        point = 10 * i
        atom = molecule.atom("C", at=(point, i % 2))
        if previous is not None:
            molecule.bond(previous, atom)
        previous = atom
        profile.level(at=(point, i % 2))
        page.line((point, 130), (point + 6, 136))

    visits = Counter()
    inspect = _BranchIndex.inspect

    def observed(index, element):
        visits[element] += 1
        inspect(index, element)

    with monkeypatch.context() as hooks:
        hooks.setattr(_BranchIndex, "inspect", observed)
        original = canvas.to_svg()
        assert len(visits) > size
        assert max(visits.values()) == 1
        visits.clear()
        arrow.end = (56, 24)
        updated = canvas.to_svg()
        assert updated != original
        assert not visits
    assert Canvas.from_string(canvas.to_cdxml()).to_svg() == updated


def test_mid_batch_read_flushes_only_dirty_regions_and_sees_later_topology_changes(monkeypatch):
    doc = CDXMLDocument.new()
    with doc.__cdxml_batch__(), doc.__cdxml_constructing__():
        doc.root.label_size = 10
        page = doc.pages.create()
        fragment = page.fragments.create()
        atom = fragment.nodes.create(position=(1, 2))
        other = fragment.nodes.create(position=(11, 2))
        page.arrows.create(head_3d=(20, 30, 0), tail_3d=(0, 30, 0))
    index = doc._fields.layout._sources
    assert index.component(atom, fragment) is not index.component(other, fragment)
    original = SourceIndex._scan
    visited = []

    def scan(index, root):
        visited.append(root)
        return original(index, root)

    with monkeypatch.context() as hooks, doc.__cdxml_batch__():
        hooks.setattr(SourceIndex, "_scan", scan)
        with doc.__cdxml_constructing__():
            edge = fragment.bonds.create(begin=atom, end=other)
        assert index.component(atom, fragment) is index.component(other, fragment)
        doc.delete(edge)
    assert visited == [unwrap(fragment)] * 2
    assert index.component(atom, fragment) is not index.component(other, fragment)
    check_against_rebuild(doc)


def test_an_index_failure_during_commit_rolls_back_the_whole_private_batch(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 10"/></fragment></page></CDXML>'
    )
    original = doc.to_string()
    fragment = doc.get(1).parent

    def failed(*args):
        raise RuntimeError("indexing failed")

    with monkeypatch.context() as hooks:
        hooks.setattr(SourceIndex, "_scan", failed)
        with pytest.raises(RuntimeError, match="indexing failed"), doc.__cdxml_batch__():
            with doc.__cdxml_constructing__():
                fragment.nodes.create(position=(20, 10))
    assert doc.to_string() == original
    assert not doc._fields.layout._sources._dirty
    check_against_rebuild(doc)
    with doc.__cdxml_batch__(), doc.__cdxml_constructing__():
        created = fragment.nodes.create(position=(24, 10))
        fragment.bonds.create(begin=doc.get(1), end=created)
    assert created.position == Point2D(24, 10)
    check_against_rebuild(doc)
