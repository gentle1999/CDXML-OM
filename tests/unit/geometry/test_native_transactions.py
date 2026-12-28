"""Native requests already queued when an exclusive adapter transaction begins."""

import pytest
from lxml import etree
from tests.unit.geometry.test_cleanup_dependencies import check_saved, reaction
from tests.unit.geometry.test_control_dependencies import document, track
from tests.unit.geometry.test_native_isolation import _ARROW, _HIDDEN
from tests.unit.geometry.test_projected_crossings import _strokes
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_source_dependencies import check_against_rebuild
from tests.unit.geometry.test_sparse_geometry import IndexedOnly

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.sources import _BranchIndex
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry


@pytest.mark.parametrize("owner", [4, 95, 96])
@pytest.mark.parametrize("abort", [True, False])
def test_private_nickname_writers_leave_with_their_host_and_survive_rollback(owner, abort):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="95"><n id="96" p="2 5" NodeType="Nickname">'
        '<fragment id="4"><n id="5" p="30 50"/></fragment></n></fragment>'
        f"{_HIDDEN}</page></CDXML>"
    )
    assert not doc.validate().issues
    atom, host = doc.get(5), doc.get(owner)
    atom.geometry.translate(6, 9)
    doc.get(2).geometry.rotate(25)
    revision, source = doc.geometry_version, etree.tostring(doc._tree)
    if abort:
        with pytest.raises(RuntimeError, match="abort"), doc.__cdxml_batch__():
            doc.delete(host)
            assert atom.position == Point2D(36, 59)
            raise RuntimeError("abort")
        assert doc.geometry_version == revision and etree.tostring(doc._tree) == source
        assert doc.get(5) is atom
    else:
        doc.delete(host)
        assert doc.get(5) is None
    assert atom.position == Point2D(36, 59)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert atom.position == Point2D(36, 59)
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("count", [1, 128])
@pytest.mark.parametrize("constructing", [True, False])
def test_private_commit_visits_only_its_requests_and_their_predecessors(
    count, constructing, monkeypatch
):
    siblings = "".join(
        f'<group id="{i + 10}"><arrow Head3D="4 3 0" Tail3D="1 1 0"/></group>'
        for i in range(count - 1)
    )
    doc = CDXMLDocument.from_string(
        f"<CDXML><page>{_ARROW}</page><page>{siblings}{_HIDDEN}</page></CDXML>"
    )
    arrow = doc.get(1)
    for group in doc.pages[1].groups:
        group.geometry.rotate(30)
    arrow.geometry.head = (5, 6)
    schedule = doc._fields.layout.model.schedule
    schedule._requests = IndexedOnly(schedule._requests)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"))
        with doc.__cdxml_batch__():
            assert not calls
            arrow.geometry.translate(3, 5)
            if constructing:
                with doc.__cdxml_constructing__():
                    doc.pages[0].arrows.create(head_3d=(5, 10, 0), tail_3d=(2, 6, 0))
        assert calls[LogicalGeometry] == 2
        assert arrow.geometry.head == Point2D(8, 11)
        assert doc.layout_pending and len(schedule._requests) == count
    schedule._requests = {r: None for r in dict.__iter__(schedule._requests)}
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert arrow.geometry.head == Point2D(8, 11)
    check_save(doc)


def _linked_sheets(siblings=0):
    extra = "".join(
        f'<group id="{i + 100}"><arrow Head3D="4 3 0" Tail3D="1 1 0"/></group>'
        for i in range(siblings)
    )
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment id="11"><n id="1" p="5 10"/>'
        '<b id="12" B="1" E="3" Visible="no"/></fragment></page>'
        '<page><fragment id="13"><n id="3" p="25 10"/>'
        '<b id="14" B="3" E="5" Visible="no"/></fragment></page>'
        f'<page><fragment id="15"><n id="5" p="45 10"/></fragment>{extra}{_HIDDEN}</page></CDXML>'
    )


@pytest.mark.parametrize("siblings", [1, 128])
@pytest.mark.parametrize("batch", [True, False])
def test_valid_hidden_links_do_not_reindex_other_sheets_after_an_append(
    siblings, batch, monkeypatch
):
    doc = _linked_sheets(siblings)
    doc.get(2).geometry.rotate(30)
    page = doc.pages[0]

    def append():
        page.arrows.create(head_3d=(50, 24, 0), tail_3d=(20, 0, 0))

    with monkeypatch.context() as hooks:
        calls = track(hooks, (_BranchIndex, "inspect"), (ObjectRegistry, "__cdxml_candidates__"))
        if batch:
            with doc.__cdxml_batch__(), doc.__cdxml_constructing__():
                append()
        else:
            append()
        assert doc.get(1).position == Point2D(5, 10)
        assert not calls[ObjectRegistry] and calls[_BranchIndex] == 2
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_against_rebuild(doc)
    check_saved(doc)


@pytest.mark.parametrize(
    "action", ["add", "replace", "append", "retarget", "clear", "delete", "scheme"]
)
def test_earlier_motion_uses_the_participants_of_the_previous_reaction(action):
    doc = reaction()
    step = doc.get(11)
    if action == "delete":
        step.parent.reaction_steps.create(reactants=(doc.get(300),))
    doc.get(101).geometry.translate(5, 0)
    doc.get(230).geometry.rotate(30)
    match action:
        case "add":
            step.parent.reaction_steps.create(reactants=[doc.get(100)], products=(doc.get(300),))
        case "replace":
            step.products = (doc.get(300),)
        case "append":
            step.products = (doc.get(200), doc.get(300))
        case "retarget":
            step.reactants = [doc.get(300)]
        case "clear":
            step.reactants = ()
        case "delete":
            doc.delete(step)
        case "scheme":
            step.parent.parent.reaction_schemes.remove(step.parent)
    assert doc.get(202).position == Point2D(46, 13.9)
    assert doc.get(302).position == Point2D(44, 13.9)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_against_rebuild(doc)
    check_saved(doc)


@pytest.mark.parametrize("create", [True, False])
def test_descriptive_reaction_links_do_not_observe_their_targets(create):
    doc = reaction()
    step = doc.get(11)
    doc.get(230).geometry.rotate(30)
    if create:
        step.parent.reaction_steps.create(reaction_step_objects_above_arrow=[doc.get(230)])
    else:
        step.reaction_step_objects_above_arrow = (doc.get(230),)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_saved(doc)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("fail", [True, False])
def test_private_commit_follows_hidden_controllers_across_two_sheet_boundaries(
    warm, fail, monkeypatch
):
    doc = _linked_sheets()
    if warm:
        for page in (1, 2, 3):
            doc.to_svg(page=page, strict=True)
    doc.get(5).geometry.translate(3, 6)
    doc.get(2).geometry.rotate(30)
    revision, source = doc.geometry_version, etree.tostring(doc._tree)
    seen = []
    publish = Solver._publish

    def observe(solver, *args):
        publish(solver, *args)
        seen.append(doc.get(5).position)
        if fail and len(seen) == 2:
            raise RuntimeError("second publication rejected")

    def edit():
        with doc.__cdxml_batch__():
            assert not seen
            doc.get(1).geometry.translate(3, 5)

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "_publish", observe)
        if fail:
            with pytest.raises(MutationError, match="rolled back"):
                edit()
            assert doc.geometry_version == revision
        else:
            edit()
    assert seen == [Point2D(48, 16)] * 2
    assert etree.tostring(doc._tree) == source
    assert doc.get(5).position == Point2D(48, 16)
    assert doc.get(1).position == (Point2D(5, 10) if fail else Point2D(8, 15))
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("prior_read", [True, False])
def test_failed_structure_after_point_and_frame_reads_restores_the_old_writers(prior_read):
    def source():
        doc = document(3, "label")
        doc.get(1).geometry.translate(3, 7)
        doc.get(2).geometry.translate(5, 6)
        if prior_read:
            assert doc.get(1).position == Point2D(3, 9)
        return doc

    doc, expected = source(), source().to_string()
    original, revision = etree.tostring(doc._tree), doc.geometry_version
    first = doc.get(1)
    with pytest.raises(RuntimeError, match="abort"), doc.__cdxml_batch__():
        assert first.position == Point2D(3, 9)
        _ = first.parent.bounding_box
        doc.rename_id(first, 899)
        third = first.parent.nodes.create(position=(50, 60))
        first.parent.bonds.create(begin=first, end=third)
        check_against_rebuild(doc)
        raise RuntimeError("abort")
    assert etree.tostring(doc._tree) == original
    assert doc.geometry_version == revision and doc.layout_pending
    assert first is doc.get(1) and doc.objects.by_id(899) is None
    assert doc.to_string() == expected
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("prior_read", [True, False])
def test_projected_pair_uses_the_original_native_policy_inside_a_batch(prior_read):
    doc = _strokes()
    doc.get(5).geometry.translate(-40, 20)
    if prior_read:
        assert doc.get(5).position == Point2D(20, 70)
    with pytest.raises(RuntimeError, match="abort"), doc.__cdxml_batch__():
        assert doc.get(14).crossing_bonds == (doc.get(9),)
        doc.rename_id(doc.get(9), 19)
        assert doc.get(14).raw_attributes["CrossingBonds"] == "19"
        raise RuntimeError("abort")
    assert doc.objects.by_id(19) is None
    assert doc.get(14).crossing_bonds == (doc.get(9),)
    assert doc.get(9).crossing_bonds == (doc.get(14),)
    check_against_rebuild(doc)
    check_save(doc)


def test_unrelated_private_batch_cannot_publish_a_deferred_crossing(monkeypatch):
    doc = _strokes()
    doc.get(5).geometry.translate(-40, 20)
    assert doc.get(5).position == Point2D(20, 70)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Network, "__init__"), (ObjectRegistry, "project_references"))
        with doc.__cdxml_batch__():
            doc.get(2).annotations.create(keyword="memo", content="private metadata")
        assert not calls
    assert doc.get(14).crossing_bonds == (doc.get(9),)
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("entering", [True, False])
def test_failed_deferred_pair_reverts_both_indexes_and_can_be_retried(entering, monkeypatch):
    doc = _strokes(entering=entering)
    original = etree.tostring(doc._tree)
    doc.get(5).geometry.translate(*((-40, 20) if entering else (40, -20)))
    assert doc.get(5).position.x == (20 if entering else 60)
    project = ObjectRegistry.project_references
    calls = 0

    def reject(index, *args):
        nonlocal calls
        project(index, *args)
        calls += 1
        if calls == 2:
            raise RuntimeError("lost second reference")

    with monkeypatch.context() as hooks:
        hooks.setattr(ObjectRegistry, "project_references", reject)
        with pytest.raises(MutationError, match="previous links restored"):
            _ = doc.get(14).crossing_bonds
    assert etree.tostring(doc._tree) == original
    for identifier in (9, 14):
        assert bool(doc.objects.__cdxml_references_to__(doc.get(identifier))) is not entering
    check_against_rebuild(doc)
    assert bool(doc.get(14).crossing_bonds) is entering
    assert bool(doc.get(9).crossing_bonds) is entering
    check_against_rebuild(doc)
    check_save(doc)
