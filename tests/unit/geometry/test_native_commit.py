"""Late failures cannot publish a partial gesture or retire a live subtree."""

from contextlib import contextmanager, nullcontext

import pytest
from lxml import etree
from tests.unit.geometry.test_control_dependencies import document
from tests.unit.geometry.test_projected_crossings import _strokes
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_source_dependencies import check_against_rebuild
from tests.unit.geometry.test_sparse_geometry import IndexedOnly

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.schedule import Schedule


def _reject_exit(hooks, cls, name):
    """Raise only after the outermost writer released its temporary state."""
    manager = getattr(cls, name)
    depth = 0

    @contextmanager
    def reject(*args, **kwargs):
        nonlocal depth
        depth += 1
        try:
            with manager(*args, **kwargs) as result:
                yield result
            if depth == 1:
                raise RuntimeError("late rejection")
        finally:
            depth -= 1

    hooks.setattr(cls, name, reject)


def _scene():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><fragment id="2">'
        '<n id="3" p="30 10"/><n id="4" p="60 15"/><b id="5" B="3" E="4"/>'
        "</fragment></group></page>"
        '<page><arrow id="8" Head3D="1 2 0" Tail3D="5 5 0"/></page></CDXML>'
    )
    group = doc.get(1)
    group.geometry.rotate(25)
    group.geometry.scale(1.25)
    doc.to_svg(strict=True)
    doc.get(3).geometry.translate(4, 1)
    doc.get(8).geometry.translate(-8, 3)
    doc.get(4).geometry.translate(5, -7)
    return doc


@pytest.mark.parametrize("delete", [False, True])
@pytest.mark.parametrize(
    "writer,method",
    [
        (Solver, "metadata_owner"),
        (GeometrySession, "recording"),
        (Schedule, "isolate"),
    ],
)
def test_batch_exit_keeps_prior_writers_in_their_original_slots(
    monkeypatch, writer, method, delete
):
    doc = _scene()
    group = doc.get(1)
    model = doc._fields.layout.model
    schedule = model.schedule
    schedule._requests = IndexedOnly(schedule._requests)
    pending = tuple(dict.__iter__(schedule._requests))
    source = etree.tostring(doc._tree)
    revision = doc.geometry_version
    original = model.poses.world(group)
    with monkeypatch.context() as hooks:
        _reject_exit(hooks, writer, method)
        with pytest.raises(RuntimeError, match="late rejection"), doc.__cdxml_batch__():
            if delete:
                doc.delete(group)
            else:
                doc.ungroup(group)
            assert doc.get(1) is None
    assert tuple(dict.__iter__(schedule._requests)) == pending
    schedule._requests = dict(dict.items(schedule._requests))
    assert doc.get(1) is group and doc.get(2).parent is group
    assert revision == doc.geometry_version and etree.tostring(doc._tree) == source
    assert model.poses.world(group) == original
    assert doc.objects.transaction is None and model.solver.native_metadata
    assert doc.to_string() == _scene().to_string()
    with doc.__cdxml_batch__():
        handle = doc.objects.transaction
        doc.delete(group)
    # A writer retaining its temporary handle cannot undo the finished commit.
    handle.close()
    assert doc.get(1) is None
    assert model.poses.world(group).identity
    check_save(doc)


@pytest.mark.parametrize("batch", [False, True])
@pytest.mark.parametrize("failure", ["recording", "discard"])
def test_subtree_retirement_is_part_of_the_index_transaction(monkeypatch, batch, failure):
    doc = _scene()
    expected = doc.to_string()
    revision = doc.geometry_version
    original = etree.tostring(doc._tree)
    group, node = doc.get(1), doc.get(3)
    model = doc._fields.layout.model
    pose = model.poses.world(group)
    scale = model.poses.scales._paths[group]
    before = node.position

    discard = LogicalGeometry.discard

    def reject(*args):
        discard(*args)
        if args[1] is node:
            raise RuntimeError("late rejection")

    with doc.__cdxml_batch__() if batch else nullcontext(), monkeypatch.context() as hooks:
        if failure == "discard":
            hooks.setattr(LogicalGeometry, "discard", reject)
        else:
            _reject_exit(hooks, GeometrySession, "recording")
        with pytest.raises(MutationError, match="rolled back") as raised:
            doc.delete(group)
        assert str(raised.value.__cause__) == "late rejection"
        assert doc.get(3) is node
    assert revision == doc.geometry_version and etree.tostring(doc._tree) == original
    assert model.poses.world(group) == pose and model.poses.scales._paths[group] == scale
    doc.clear_geometry_cache()
    assert node.position == before and doc.to_string() == expected
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("deferred", [False, True])
def test_failed_point_trial_discards_only_its_selected_writer(monkeypatch, deferred):
    doc = document(4, "label")
    atom = doc.get(1)
    atom.geometry.translate(3, 7)
    if deferred:
        doc.get(2).geometry.translate(3, 7)
    with monkeypatch.context() as hooks:
        _reject_exit(hooks, Drawing, "tracking")
        with pytest.raises(MutationError, match="rolled back"):
            _ = atom.position
    assert doc.layout_pending is deferred
    assert atom.position == Point2D(0, 2)
    assert doc.get(2).position == (Point2D(23, 9) if deferred else Point2D(20, 2))
    check_save(doc)


def test_cold_crossing_publication_can_retry_after_a_late_failure(monkeypatch):
    doc = _strokes()
    node, moving, other = doc.get(5), doc.get(9), doc.get(14)
    node.geometry.translate(-40, 20)
    assert node.position == Point2D(20, 70)
    links = doc._fields.layout._links
    assert links
    with monkeypatch.context() as hooks:
        _reject_exit(hooks, Drawing, "tracking")
        with pytest.raises(MutationError, match="previous links restored"):
            _ = other.crossing_bonds
    assert links
    assert not doc.objects.__cdxml_references_to__(moving)
    assert not doc.objects.__cdxml_references_to__(other)
    assert node.position == Point2D(20, 70)
    assert other.crossing_bonds == (moving,) and moving.crossing_bonds == (other,)
    assert not links
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("handoff", ["tree", "element", "registry", "reindex", "disable", "enable"])
@pytest.mark.parametrize("commit", [False, True])
def test_batch_does_not_lose_ownership_of_pending_controls(handoff, commit):
    doc = _scene()
    doc.auto_layout = handoff != "enable"
    node = doc.get(3)
    source = etree.tostring(doc._tree)
    saved = doc.to_string()
    mode = doc.auto_layout
    with nullcontext() if commit else pytest.raises(RuntimeError, match="cancel"):
        with doc.__cdxml_batch__():
            node.position = (9, 17)
            with pytest.raises(MutationError, match="layout batch"):
                match handoff:
                    case "tree":
                        _ = doc.tree
                    case "element":
                        _ = node.raw_element
                    case "registry":
                        _ = doc.objects.tree
                    case "reindex":
                        doc.reindex()
                    case "disable":
                        doc.auto_layout = False
                    case "enable":
                        doc.auto_layout = True
            assert doc.auto_layout is mode and not doc.objects.raw_exposed
            assert node.position == Point2D(9, 17)
            assert node.raw_attributes["p"].split() == ["9.0", "17.0"]
            assert doc.copy().get(3).position == node.position
            if not commit:
                raise RuntimeError("cancel")
    assert doc.auto_layout is mode and not doc.objects.raw_exposed
    if commit:
        assert node.position == Point2D(9, 17)
    else:
        assert etree.tostring(doc._tree) == source and doc.to_string() == saved
    check_save(doc)
    # The ordinary public XML escape hatch is still available after the batch.
    node.raw_element.set("p", "21 33")
    doc.reindex()
    assert node.position == Point2D(21, 33)
