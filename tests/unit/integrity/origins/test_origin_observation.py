"""Inspecting axes must leave the next edit identical to an unobserved edit."""

import pytest
from tests.unit.authority.test_independent_targets import marked_molecule
from tests.unit.geometry.test_origin_dependencies import SCENE
from tests.unit.observation.native.test_observed_axes import DRAWING

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.layout.engine import Solver

CELL = DRAWING.replace("<page>", '<page><table><page BoundsInParent="100 50 300 150">').replace(
    "</page>", "</page></table></page>"
)


@pytest.mark.parametrize("source", [DRAWING, CELL], ids=["page", "cell"])
@pytest.mark.parametrize("read", ["local_space", "parent_space", "relative_position"])
def test_reading_between_pending_edits_cannot_change_the_first_relative_write(source, read):
    def run(observe):
        doc = CDXMLDocument.from_string(source)
        group, child, peer = (doc.get(i) for i in (1, 2, 3))
        peer.geometry.translate(20, 0)
        if observe:
            version = doc.geometry_version
            editor = group.geometry if read == "local_space" else child.geometry
            first = getattr(editor, read)
            doc.clear_geometry_cache()
            assert getattr(editor, read) == first
            assert doc.geometry_version == version
        peer.geometry.translate(20, 0)
        child.geometry.relative_position = (5, 8)
        assert child.geometry.position == Point2D(85, 8)
        fixed = group.geometry.local_space
        assert fixed.origin == group.geometry.page_space.to_absolute((80, 0))
        peer.geometry.translate(20, 0)
        doc.flush()
        assert child.geometry.parent_space == fixed
        assert child.geometry.relative_position == Point2D(5, 8)
        return (
            doc.geometry_version,
            child.geometry.absolute_position,
            doc.to_string(),
            doc.to_svg(strict=True),
        )

    assert run(True) == run(False)


@pytest.mark.parametrize("method", ["snapshot", "freeze", "write-back"])
def test_saved_space_and_explicit_session_origin_have_distinct_lifetimes(method):
    doc = CDXMLDocument.from_string(DRAWING)
    group, child, peer = (doc.get(i) for i in (1, 2, 3))
    original, before = doc.to_string(), doc.geometry_version
    saved = child.geometry.parent_space
    if method == "freeze":
        assert group.geometry.set_local_origin() == saved
    elif method == "write-back":
        child.geometry.relative_position = child.geometry.relative_position
    pin = method != "snapshot"
    assert doc.to_string() == original
    assert doc.geometry_version == before + int(pin)
    peer.geometry.translate(40, 0)
    child.geometry.set_position_in(saved, (5, 8))
    assert child.geometry.position == Point2D(65, 8)
    assert child.geometry.in_space(saved).position == Point2D(5, 8)
    assert saved.origin == Point2D(60, 0)
    current = group.geometry.local_space
    assert current.origin == (saved.origin if pin else group.geometry.position)
    assert (current == saved) is pin
    child.geometry.relative_position = (3, 4)
    assert child.geometry.position == current.to_absolute((3, 4))
    assert child.geometry.parent_space == current


def test_observing_a_selection_cannot_choose_the_shared_fragment_origin():
    doc = CDXMLDocument.from_string(SCENE)
    a, b, peer = (doc.get(i) for i in (1, 2, 3))
    pair = doc.geometry(a, b)
    first = pair.parent_space
    assert first == a.parent.geometry.local_space
    assert pair.relative_position == pair.position_in(first)
    peer.geometry.translate(0, 40)
    pair.relative_position = (8, 3)
    assert pair.parent_space == first.at((0, 20))
    assert pair.position == first.to_absolute((8, 23))
    assert pair.relative_position == Point2D(8, 3)


def test_failed_first_relative_write_releases_its_origin(monkeypatch):
    doc = CDXMLDocument.from_string(DRAWING)
    group, child, peer = (doc.get(i) for i in (1, 2, 3))
    before = doc.to_string(), doc.geometry_version

    def reject(*args, **kwargs):
        assert doc._fields.layout.model.poses.origin(group) is not None
        raise MutationError("reject placement")

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "motion", reject)
        child.geometry.relative_position = (5, 8)
        with pytest.raises(MutationError, match="reject placement"):
            doc.flush()
    assert (doc.to_string(), doc.geometry_version) == before
    peer.geometry.translate(40, 0)
    child.geometry.relative_position = (5, 8)
    assert child.geometry.position == Point2D(85, 8)


@pytest.mark.parametrize("rebase", [False, True])
def test_repeated_local_reads_and_writes_retain_declared_axes(rebase):
    xml, host_id, atom_id = marked_molecule()
    doc = CDXMLDocument.from_string(xml)
    group, atom = doc.get(host_id), doc.get(atom_id)
    declared = group.geometry.local_space
    assert declared.origin == Point2D(100, 40)
    axes = group.geometry.set_local_origin((95, 45)) if rebase else declared
    assert (axes.degrees, axes.factor) == (90, 2)
    for point in ((15, 20), (10, 20), (15, 20), (15, 20)):
        atom.geometry.relative_position = point
        version = doc.geometry_version
        assert atom.geometry.position == axes.to_absolute(point)
        doc.clear_geometry_cache()
        assert atom.geometry.relative_position == Point2D(*point)
        assert atom.geometry.parent_space == group.geometry.local_space == axes
        assert doc.geometry_version == version
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(host_id).geometry.local_space.origin == declared.origin
