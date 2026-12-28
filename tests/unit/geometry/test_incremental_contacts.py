"""Structural contact changes, sparse page dependencies and their reversible edits."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_cleanup_dependencies import reaction
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_sparse_geometry import IndexedOnly

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.core.models import unwrap
from cdxml_om.layout.schedule import Topology


def _scene(enter=True, *, annotated=False):
    start, spare = ("60 50", "20 70") if enter else ("20 70", "60 50")
    first = ' CrossingBonds="6  6"' if annotated else ("" if enter else ' CrossingBonds="6"')
    last = "" if annotated or enter else ' CrossingBonds="3"'
    return CDXMLDocument.from_string(
        f'<CDXML><page><fragment id="7"><n id="1" p="{start}"/><n id="2" p="60 90"/>'
        f'<b id="3" B="1" E="2" Z="3"{first}/><n id="4" p="40 70"/>'
        f'<n id="5" p="40 90"/><b id="6" B="4" E="5" Z="4"{last}/>'
        f'<n id="8" p="{spare}"/></fragment></page></CDXML>'
    )


def _topology(doc):
    live = doc._fields.layout.model.schedule.topology
    fresh = Topology(SourceIndex(doc.objects))
    live.ensure()
    fresh.ensure()
    for attr in ("pages", "crossed", "neighbors", "participants", "_controllers"):
        assert getattr(live, attr) == getattr(fresh, attr), attr
    for page in doc.pages:
        assert set(live.remote_cleanup(page)) == set(fresh.remote_cleanup(page))


@pytest.mark.parametrize("explicit", [True, False])
def test_reindexing_a_fragment_preserves_a_pending_ring_edit(explicit):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="9">'
        '<n id="1" p="20 10"/><n id="2" p="40 10"/><n id="3" p="30 30"/>'
        '<n id="4" p="80 10"/><n id="5" p="100 10"/>'
        '<b id="21" B="1" E="2"/><b id="22" B="1" E="3"/><b id="23" B="2" E="3"/>'
        "</fragment></page></CDXML>"
    )
    atom = doc.get(1)
    atom.geometry.translate(5, 1)
    with doc.transaction() if explicit else nullcontext():
        doc.get(5).element = 8
        assert doc.layout_pending
        assert atom.position == Point2D(25, 11)
    check_save(doc)


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("warm", [True, False])
def test_local_reconnection_observes_both_endpoints_without_flushing_a_sibling(explicit, warm):
    def scene():
        drawing = _scene()
        drawing.get(7).nodes.create(id=10, position=(170, 220))
        if warm:
            drawing.to_svg(strict=True)
        return drawing

    def move(drawing):
        for index in (1, 8, 10):
            drawing.get(index).geometry.translate(2, 1)

    doc, expected = scene(), scene()
    move(expected)
    expected.flush()
    expected.get(3).begin = expected.get(8)
    with doc.transaction() if explicit else nullcontext():
        move(doc)
        doc.get(3).begin = doc.get(8)
        assert doc.get(1).position == Point2D(62, 51)
        assert doc.get(3).begin.position == Point2D(22, 71)
        assert doc.layout_pending
        assert doc.get(10).position == Point2D(172, 221)
    assert doc.to_string() == expected.to_string()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)
    _topology(doc)


@pytest.mark.parametrize("enter", [True, False])
@pytest.mark.parametrize("suppress", [3, 6])
@pytest.mark.parametrize("peek", [True, False])
def test_hidden_structural_contacts_survive_save_without_affecting_visible_adjacency(
    enter, suppress, peek
):
    doc = _scene(enter)
    hidden = doc.get(suppress)
    hidden.visible = False
    if peek:
        assert not doc.to_svg(strict=True).count(f'data-cdxml-id="{suppress}"')
    doc.get(1).geometry.translate(*((-40, 20) if enter else (40, -20)))
    if peek:
        assert doc.get(1).position == (Point2D(20, 70) if enter else Point2D(60, 50))
    reopened = CDXMLDocument.from_string(doc.to_string())
    graph = doc.__cdxml_drawing__().page(hidden).graph
    assert hidden not in graph.edges and graph.has_segment(hidden)
    assert not graph.incident[hidden.begin]
    assert doc.to_svg(strict=True) == reopened.to_svg(strict=True)
    for current in doc, reopened:
        assert bool(current.get(3).crossing_bonds) is enter
        assert bool(current.get(6).crossing_bonds) is enter
        current.get(suppress).visible = True
    assert doc.to_string() == reopened.to_string()
    assert doc.to_svg(strict=True) == reopened.to_svg(strict=True)
    _topology(doc)


@pytest.mark.parametrize("hide", [None, 3, 6])
def test_reconnecting_and_restoring_the_original_endpoint_reactivates_its_authored_slots(hide):
    doc = _scene(False, annotated=True)
    if hide:
        doc.get(hide).visible = False
    initial = doc.to_string()
    original, moving, stationary = doc.get(1), doc.get(3), doc.get(6)
    assert moving.crossing_bonds == (stationary, stationary)
    moving.begin = doc.get(8)
    assert moving.crossing_bonds == stationary.crossing_bonds == ()
    _topology(doc)
    doc.clear_geometry_cache()
    doc.rename_id(original, 18)
    moving.begin = original
    assert moving.crossing_bonds == (stationary, stationary)
    assert not stationary.crossing_bonds
    expected = CDXMLDocument.from_string(initial)
    expected.rename_id(expected.get(1), 18)
    assert doc.to_string() == expected.to_string()
    _topology(doc)


@pytest.mark.parametrize("abort", [True, False])
@pytest.mark.parametrize("peek", [True, False])
def test_rewire_and_visibility_share_one_journal_with_the_contact_index(abort, peek):
    doc = _scene()
    initial = doc.to_string()
    doc.to_svg(strict=True)
    _topology(doc)
    with doc.transaction() as tx:
        doc.get(6).visible = False
        doc.get(3).begin = doc.get(8)
        if peek:
            tx.flush()
            assert doc.get(6).crossing_bonds == (doc.get(3),)
            _topology(doc)
        doc.get(6).visible = True
        if abort:
            tx.rollback()
    if abort:
        assert doc.to_string() == initial
        assert not doc.get(6).crossing_bonds and doc.get(3).begin is doc.get(1)
    else:
        assert doc.get(6).crossing_bonds == (doc.get(3),)
        assert doc.get(3).begin is doc.get(8)
    _topology(doc)
    check_save(doc)


@pytest.mark.parametrize("transaction", ["implicit", "commit", "abort"])
def test_replacing_a_local_link_keeps_unrelated_link_rows_and_their_sources(
    monkeypatch, transaction
):
    def pair(index):
        return (
            f'<graphic id="{index}" GraphicType="Line" BoundingBox="10 10 20 10" '
            f'SupersededBy="{index + 1}"/>'
            f'<arrow id="{index + 1}" Head3D="10 10 0" Tail3D="20 10 0"/>'
        )

    doc = CDXMLDocument.from_string(
        "<CDXML><page>"
        + pair(10)
        + pair(20)
        + "</page><page>"
        + "".join(pair(i) for i in range(100, 250, 2))
        + "</page></CDXML>"
    )
    _topology(doc)
    session = doc._fields.layout
    source = session._sources
    topology = session.model.schedule.topology
    distant = doc.get(100)
    remote = topology.neighbors[distant]
    local_peer = topology.neighbors[doc.get(20)]
    forbidden = source._linked[unwrap(distant)]
    links = SourceIndex._links

    def trace(index, parts):
        for part in parts:
            assert index is not source or part is not forbidden
            yield from links(index, (part,))

    with monkeypatch.context() as hooks:
        hooks.setattr(SourceIndex, "_links", trace)
        guards = ((source, "_linked"), (topology, "_links"), (topology, "neighbors"))
        for obj, name in guards:
            setattr(obj, name, IndexedOnly(getattr(obj, name)))
        with doc.transaction() if transaction != "implicit" else nullcontext() as tx:
            doc.get(10).superseded_by = doc.get(21)
            topology.ensure()
            assert doc.get(21) in topology.neighbors[doc.get(10)]
            assert doc.get(11) not in topology.neighbors[doc.get(10)]
            if transaction == "abort":
                tx.rollback()
        assert topology is session.model.schedule.topology
        assert topology.neighbors[distant] is remote
        assert topology.neighbors[doc.get(20)] is local_peer
        assert (doc.get(11) in topology.neighbors[doc.get(10)]) is (transaction == "abort")
        for obj, name in guards:
            setattr(obj, name, dict(dict.items(getattr(obj, name))))
    _topology(doc)


@pytest.mark.parametrize("abort", [True, False])
def test_reaction_cleanup_is_recompiled_when_a_remote_label_becomes_inactive(abort):
    doc = reaction()
    _topology(doc)
    topology = doc._fields.layout.model.schedule.topology
    assert set(topology.remote_cleanup(doc.get(100))) == {doc.get(201)}
    with doc.transaction() as tx:
        doc.get(201).needs_clean = False
        assert not set(topology.remote_cleanup(doc.get(100)))
        if abort:
            tx.rollback()
    _topology(doc)
    assert bool(set(topology.remote_cleanup(doc.get(100)))) is abort


@pytest.mark.parametrize("action", ["turn", "scale"])
@pytest.mark.parametrize("origin", [None, (0, 0)])
@pytest.mark.parametrize("read_selected", [True, False])
def test_an_atom_similarity_reads_only_the_requested_molecular_control(
    action, origin, read_selected, monkeypatch
):
    from tests.unit.geometry.test_control_dependencies import track

    from cdxml_om.geometry.structure.network import Network
    from cdxml_om.layout.logical import LogicalGeometry

    def queued():
        doc = CDXMLDocument.from_string(
            '<CDXML><page><fragment><n id="1" p="10 10" Element="8" LabelSize="10"/>'
            '<n id="2" p="30 10"><t p="30 10"><s size="10">Me</s></t></n>'
            '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
        )
        doc.get(1).geometry.translate(1, 2)
        atom = doc.get(2)
        if action == "turn":
            atom.geometry.rotate(90, origin=origin)
        else:
            atom.geometry.scale(1.5, origin=origin)
        doc.clear_geometry_cache()
        return doc

    expected, doc = queued(), queued()
    expected.flush()
    point = expected.get(2 if read_selected else 1).position
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (Network, "add_node"))
        assert doc.get(2 if read_selected else 1).position == point
        assert calls[LogicalGeometry] == 1 and not calls[Network]
        assert doc.layout_pending
    assert doc.get(2).texts[0].runs[0].size == expected.get(2).texts[0].runs[0].size
    assert doc.to_string() == expected.to_string()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)
