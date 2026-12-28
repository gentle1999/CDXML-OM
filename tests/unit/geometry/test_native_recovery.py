"""Native rollback is a local write, including the original typed input identities."""

from contextlib import ExitStack, contextmanager, nullcontext

import pytest
from lxml import etree
from tests.unit.geometry.test_control_dependencies import document, track
from tests.unit.geometry.test_native_isolation import _HIDDEN
from tests.unit.geometry.test_projected_crossings import _strokes
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_source_dependencies import check_against_rebuild
from tests.unit.geometry.test_sparse_geometry import IndexedOnly

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.editing.sources import _BranchIndex
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.registry.links import LinkIndex
from cdxml_om.geometry import resolve_page


@contextmanager
def _guard(doc, hooks):
    """Disallow both scanning an old index and silently replacing it with an empty one."""
    session = doc._fields.layout
    model = session.model
    registry = doc.objects
    guards = []
    for owner, keys in (
        (registry.ids._objects, ("_single", "_keys")),
        (registry._references, ("_incoming", "_outgoing")),
        (session._controls, ("_keys",)),
        (model.inputs.basis, ("rows",)),
        (model.inputs, ("_values",)),
        (session._sources, ("_parts", "_limits", "_incoming")),
        (model.schedule, ("_requests", "_inside", "_direct", "_inputs")),
        (model.state, ("_values", "_revisions", "projections")),
        (model.drawing, ("_plans", "_snapshots")),
    ):
        for key in keys:
            guard = IndexedOnly(getattr(owner, key))
            setattr(owner, key, guard)
            guards.append((owner, key, guard))
    calls = track(
        hooks,
        (ObjectRegistry, "__cdxml_reindex__"),
        (ObjectRegistry, "__cdxml_candidates__"),
    )
    visits = []
    inspect = _BranchIndex.inspect

    def watched(index, item):
        visits.append(item)
        inspect(index, item)

    hooks.setattr(_BranchIndex, "inspect", watched)
    yield visits
    assert not calls[ObjectRegistry]
    for owner, key, prior in guards:
        assert getattr(owner, key) is prior
        setattr(owner, key, dict(dict.items(prior)))


def _source(size):
    remote = "".join(
        f'<group id="{i + 100}"><arrow Head3D="10 4 0" Tail3D="2 3 0"/></group>'
        for i in range(size)
    )
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment id="11"><n id="1" p="5 10"/>'
        '<n id="3" p="25 10"/><b id="4" B="1" E="3"/></fragment></page>'
        '<page><group id="22"><fragment id="23"><n id="24" p="1 9"/></fragment></group>'
        f"{remote}{_HIDDEN}</page></CDXML>"
    )


@pytest.mark.parametrize("size", [1, 128])
@pytest.mark.parametrize("flush", [False, True])
def test_private_abort_keeps_input_keys_page_plans_and_unrelated_writers(monkeypatch, size, flush):
    doc = _source(size)
    session = doc._fields.layout
    model = session.model
    atom, fragment, page = doc.get(1), doc.get(11), doc.pages[1]
    doc.get(22).geometry.translate(2, 5)
    assert doc.get(24).position == Point2D(3, 14)
    doc.to_svg(page=1, strict=True)
    snapshot = resolve_page(page)
    doc.to_string()
    peers = page.groups.all()
    for group in peers[1:]:
        group.geometry.rotate(20)
    atom.geometry.translate(4, 0)
    revision, xml = doc.geometry_version, etree.tostring(doc._tree)
    schedule = model.schedule
    pending = tuple(schedule._requests)
    plan = model.drawing.page(page)
    original = dict(model.inputs.basis.rows)
    source = session._sources
    part = source._parts[unwrap(fragment)]
    topology = schedule.topology
    remote = model.state.projections[doc.get(24)]
    row = doc.objects.__cdxml_collections__.members(unwrap(page), "group")
    with monkeypatch.context() as hooks, _guard(doc, hooks) as visits:
        with pytest.raises(RuntimeError, match="cancel"), doc.__cdxml_batch__():
            atom.position = (12, 20)
            atom.element = 8
            child = fragment.nodes.create(position=(30, 40))
            edge = fragment.bonds.create(begin=atom, end=child)
            if flush:
                assert source.component(atom, fragment) is source.component(child, fragment)
                doc.delete(edge)
                doc.delete(child)
            assert atom.position == Point2D(12, 20)
            assert atom.element == 8
            raise RuntimeError("cancel")
        touched = {*unwrap(fragment).iter(), unwrap(child), unwrap(edge)}
        assert set(visits) <= touched
        assert revision == doc.geometry_version and xml == etree.tostring(doc._tree)
        assert len(model.inputs.basis.rows) == len(original)
        assert all(model.inputs.basis.rows[k] is v for k, v in original.items())
        assert all(request in schedule._requests for request in pending)
        assert len(schedule._requests) == len(pending)
        assert schedule.topology is topology and source._parts[unwrap(fragment)] is part
        assert model.drawing.page(page) is plan and model.drawing._snapshots[page] is snapshot
        assert model.state.projections[doc.get(24)] is remote
        assert doc.objects.__cdxml_collections__.members(unwrap(page), "group") is row
        assert child not in model.inputs._values and child not in model.state._values
        assert child not in model.state.projections
        assert doc.get(child.id) is None and doc.get(edge.id) is None
    assert tuple(schedule._requests) == pending
    assert atom.position == Point2D(9, 10) and atom.element == 6
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("stage", [True, False])
def test_restoring_old_writers_keeps_chronological_input_and_staged_ink(warm, stage):
    def queued():
        doc = document(4, "label")
        if warm:
            doc.to_svg(strict=True)
        doc.get(1).geometry.translate(3, 7)
        doc.get(2).geometry.translate(5, 6)
        doc.get(41).geometry.translate(3, 7)
        if stage:
            assert doc.get(1).position == Point2D(3, 9)
        return doc

    doc = queued()
    atom = doc.get(1)
    original = doc._fields.layout.model.inputs.basis.rows.copy()
    with pytest.raises(RuntimeError, match="cancel"), doc.__cdxml_batch__():
        assert atom.position == Point2D(3, 9)
        _ = atom.parent.bounding_box
        doc.rename_id(atom, 5000)
        other = atom.parent.nodes.create(position=(30, 15))
        atom.parent.bonds.create(begin=atom, end=other)
        check_against_rebuild(doc)
        raise RuntimeError("cancel")
    assert doc._fields.layout.model.inputs.basis.rows == original
    assert doc.to_string() == queued().to_string()
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("flush", [False, True])
def test_crossing_and_dirty_region_undo_share_the_original_topology(flush):
    doc = _strokes()
    node, moving, stationary = doc.get(5), doc.get(9), doc.get(14)
    node.geometry.translate(-40, 20)
    session = doc._fields.layout
    topology = session.model.schedule.topology
    topology.ensure()
    index = session._sources
    old = index._parts[unwrap(node.parent)]
    with pytest.raises(RuntimeError, match="cancel"), doc.__cdxml_batch__():
        assert stationary.crossing_bonds == (moving,)
        doc.rename_id(moving, 91)
        if flush:
            check_against_rebuild(doc)
        raise RuntimeError("cancel")
    assert session.model.schedule.topology is topology
    assert index._parts[unwrap(node.parent)] is old and not index._dirty
    assert not doc.objects.__cdxml_references_to__(stationary)
    check_against_rebuild(doc)
    assert stationary.crossing_bonds == (moving,) and moving.id == 9
    check_against_rebuild(doc)
    check_save(doc)


@pytest.mark.parametrize("nested", [True, False])
@pytest.mark.parametrize("operation", ["insert", "relink", "delete", "rename", "group"])
def test_last_publication_failure_restores_the_region_and_version(monkeypatch, nested, operation):
    doc = _source(2)
    atom, fragment = doc.get(1), doc.get(11)
    session = doc._fields.layout
    doc.get(24).geometry.translate(3, 4)
    text = doc.to_string()
    version = doc.geometry_version
    projected = session.projection._cached
    assert projected is not None
    remote = resolve_page(doc.pages[1])
    part = session._sources._parts[unwrap(fragment)]
    original = session.model.inputs.basis.rows.copy()
    changed = GeometrySession.changed

    def reject(*args, **kwargs):
        changed(*args, **kwargs)
        raise RuntimeError("injected after publication")

    with doc.__cdxml_batch__() if nested else nullcontext():
        with monkeypatch.context() as hooks, _guard(doc, hooks):
            hooks.setattr(GeometrySession, "changed", reject)
            with pytest.raises(MutationError) as failure:
                match operation:
                    case "insert":
                        fragment.nodes.create(position=(35, 10))
                    case "relink":
                        doc.get(4).end = doc.get(24)
                    case "delete":
                        doc.delete(fragment)
                    case "rename":
                        doc.rename_id(atom, 40)
                    case "group":
                        doc.group(fragment)
            assert str(failure.value.__cause__) == "injected after publication"
            assert doc.geometry_version == version and session.projection._cached is projected
            assert session._sources._parts[unwrap(fragment)] is part
            assert all(session.model.inputs.basis.rows[k] is row for k, row in original.items())
            assert doc.get(1) is atom and doc.get(4).end is doc.get(3)
            assert resolve_page(doc.pages[1]) is remote
        assert doc.to_string() == text
        check_against_rebuild(doc)
        atom.position = (6, 15)
    assert atom.position == Point2D(6, 15)
    check_save(doc)


def test_aborting_one_document_cannot_revert_a_nested_document_commit():
    first, other = _source(1), _source(1)
    original = first.to_string()
    with pytest.raises(RuntimeError, match="cancel"), first.__cdxml_batch__():
        first.get(1).position = (12, 25)
        with other.__cdxml_batch__():
            other.get(1).position = (19, 1)
            child = other.get(11).nodes.create(position=(12, 17))
        with pytest.raises(MutationError, match="different document"):
            first.get(4).end = child
        first.get(11).nodes.create(position=(12, 30))
        raise RuntimeError("cancel")
    assert first.to_string() == original
    assert other.get(1).position == Point2D(19, 1)
    assert other.get(child.id) is child and child.position == Point2D(12, 17)
    for doc in (first, other):
        check_against_rebuild(doc)
        check_save(doc)


def test_rollback_does_not_reacquire_a_projected_tree_given_to_another_document():
    doc = _source(1)
    atom = doc.get(1)
    atom.geometry.translate(2, 5)
    saved = doc.to_string()
    with pytest.raises(RuntimeError, match="cancel"), doc.__cdxml_batch__():
        branch = doc.copy()
        branch.rename_id(branch.get(1), 8)
        doc.get(3).geometry.translate(7, 0)
        raise RuntimeError("cancel")
    assert doc.to_string() == saved and doc.get(1) is atom
    assert branch.get(8).position == Point2D(7, 15) and branch.get(1) is None
    check_saved = CDXMLDocument.from_string(doc.to_string())
    assert check_saved.get(1).position == atom.position
    assert check_saved.get(8) is None


@pytest.mark.parametrize("key", ["bond.begin", "text_run.font_id", "text_run.color"])
def test_restoring_one_reverse_link_does_not_scan_the_other_users(key):
    links = LinkIndex()
    elements = [etree.Element("b") for _ in range(128)]
    for element in elements:
        links.add_targets(element, key, (7,))
    prior = tuple(links.incoming(7))
    guard = links._incoming[7] = IndexedOnly(links._incoming[7])
    with ExitStack() as undo:
        links.preserve(elements[3], key, undo)
        links.remove_property(elements[3], key)
        links.add_targets(elements[3], key, (8,))
    assert links._incoming[7] is guard and len(guard) == len(elements)
    links._incoming[7] = dict(dict.items(guard))
    assert not links.incoming(8) and tuple(links.incoming(7)) == prior


def test_only_explicit_reindex_reimports_all_typed_component_identities():
    doc = _source(4)
    atom = doc.get(1)
    basis = doc._fields.layout.model.inputs.basis
    original = set(basis.rows)
    with pytest.raises(RuntimeError, match="cancel"), doc.__cdxml_batch__():
        doc.delete(atom.parent)
        raise RuntimeError("cancel")
    assert set(basis.rows) == original
    atom.raw_element.set("p", "4 24")
    doc.reindex()
    assert original.isdisjoint(basis.rows)
    assert doc.get(1) is atom and atom.position == Point2D(4, 24)
