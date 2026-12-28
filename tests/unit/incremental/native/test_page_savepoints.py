"""Rolling back a preview restores its parent's measured rows and network."""

from __future__ import annotations

import gc
from weakref import ref

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_reuse_cells import table_document
from tests.unit.incremental.native.test_intergroup_frames import _SOURCE
from tests.unit.integrity.transactions.interruption import each_interruption, interrupt

from cdxml_om import BondDisplay, BondOrder, CDXMLDocument
from cdxml_om.canvas import Canvas
from cdxml_om.core.revisions import RevisionMap
from cdxml_om.geometry import cache, resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine.frames import Frame

_COUNTERS = ((Network, "__init__"), (PagePlan, "_compute"), (Frame, "update"))


def _board(canvas):
    if canvas:
        return Canvas.from_string(_SOURCE, unit="pt")
    return CDXMLDocument.from_string(_SOURCE)


def _document(owner):
    return owner._session._ctx.doc if isinstance(owner, Canvas) else owner


def _geometry(owner, number):
    item = owner.get(number)
    return item if isinstance(owner, Canvas) else item.geometry


def _view(owner):
    doc = _document(owner)
    xml = owner.to_cdxml() if isinstance(owner, Canvas) else doc.to_string()
    return xml, owner.to_svg(strict=True), resolve_page(doc.pages[0])


def _warm(owner, expected, monkeypatch):
    with monkeypatch.context() as hooks:
        calls = track(hooks, *_COUNTERS)
        assert _view(owner) == expected
        assert not calls


@pytest.mark.parametrize("canvas", [False, True])
@pytest.mark.parametrize("release", [False, True])
@pytest.mark.parametrize("observe", [False, True])
def test_inner_abort_restores_the_graph_before_the_next_drag(monkeypatch, canvas, release, observe):
    def run(nested):
        board = _board(canvas)
        initial = _view(board)
        with board.transaction() as root:
            _geometry(board, 20).translate(5, 2)
            if canvas:
                _geometry(board, 22).move_to((20, 23))
            else:
                _geometry(board, 22).position = (163, 101)
            root.flush()
            parent = _view(board)
            if nested:
                with board.begin_nested() as child:
                    _geometry(board, 20).scale(1.4)
                    _geometry(board, 10).rotate(40)
                    held = child.flush()
                    changed = _view(board)
                    assert changed != parent
                    with board.begin_nested() as leaf:
                        _geometry(board, 22).translate(-8, 4)
                        leaf.flush()
                        assert _view(board) != changed
                        if canvas:
                            # The historical reader owns a separate document
                            # while the leaf is active. Exercise both versions.
                            assert (held.to_cdxml(), held.to_svg()) == changed[:2]
                        if not release:
                            leaf.rollback()
                    if not release:
                        _warm(board, changed, monkeypatch)
                    child.rollback()
                if canvas:
                    assert (held.to_cdxml(), held.to_svg()) == changed[:2]
                if observe:
                    _warm(board, parent, monkeypatch)
            _geometry(board, 20).translate(7, 4)
            with monkeypatch.context() as hooks:
                calls = track(hooks, *_COUNTERS)
                root.flush()
                final = _view(board)
            root.rollback()
        _warm(board, initial, monkeypatch)
        return calls, final[:2]

    expected = run(False)
    assert expected[0][Network] == 1
    assert run(True) == expected


def _network():
    nodes = [(0, 0), (30, 0), (32, 22), (0, 20), (-4, -10), (12, -27), (31, -17)]
    edges = [(2, 3), (3, 4), (4, 1), (1, 5), (5, 6), (6, 7), (7, 2)]
    shape = "".join(f'<n id="{i}" p="{x} {y}"/>' for i, (x, y) in enumerate(nodes, 1))
    links = "".join(f'<b id="{i}" B="{a}" E="{b}"/>' for i, (a, b) in enumerate(edges, 22))
    return CDXMLDocument.from_string(
        "<CDXML><page><fragment>"
        f'{shape}<b id="21" B="1" E="2" Order="2"/>{links}</fragment>'
        '<fragment id="40"><n id="41" p="100 0"><t id="48" p="97 4" '
        'BoundingBox="97 -5 109 6" LabelAlignment="Left">'
        '<s size="9">Fe</s></t></n><n id="42" p="150 5"/><b id="43" B="41" E="42"/>'
        '<n id="51" p="100 20"/><b id="53" B="51" E="41" Visible="no"/></fragment>'
        '<graphic id="46" GraphicType="Line" BoundingBox="140 40 50 40">'
        '<t id="47" p="75 51"><s size="9">Legend</s></t></graphic></page></CDXML>'
    )


def _graph(doc):
    plan = doc._fields.layout.model.drawing.page(doc.pages[0])
    graph = plan.graph
    return (
        graph.side(graph.edges[doc.get(21)]),
        tuple(graph.labeled(doc.get(40))),
        graph.segment(doc.get(53)),
        dict(graph.points),
        dict(graph.edges),
        {key: frozenset(bonds) for key, bonds in graph._spatial._buckets.items()},
    )


def _mutate(doc):
    doc.get(23).display = BondDisplay.DASH
    doc.get(43).begin_attach = 1
    doc.get(51).geometry.translate(60, 40)
    doc.flush()


@pytest.mark.parametrize(
    "operation", ["ring", "append", "label", "attachment", "visibility", "defaults"]
)
@pytest.mark.parametrize("commit", [False, True])
def test_topology_and_attached_ink_are_private_to_the_savepoint(monkeypatch, operation, commit):
    doc = _network()
    initial = _view(doc)
    graph = _graph(doc)
    with doc.transaction() as tx:
        _mutate(doc)
        prior = _view(doc)
        moved = _graph(doc)
        assert moved[0] == -graph[0]
        assert moved[2] != graph[2] and moved[4][doc.get(43)] != graph[4][doc.get(43)]
        with doc.begin_nested() as child:
            if operation == "ring":
                doc.get(23).order = BondOrder.DOUBLE
            elif operation == "append":
                position = doc.get(40).nodes.create(position=(180, 12))
                doc.get(40).bonds.create(begin=doc.get(42), end=position)
            elif operation == "label":
                doc.get(42).texts.create(position=(148, 8)).runs.create(content="N")
            elif operation == "attachment":
                doc.get(46).geometry.translate(5, 4)
            elif operation == "visibility":
                doc.get(46).visible = False
            else:
                doc.root.line_width = 2
            child.flush()
            assert _view(doc) != prior
            if not commit:
                child.rollback()
        if not commit:
            _warm(doc, prior, monkeypatch)
            assert _graph(doc) == moved
        tx.rollback()
    _warm(doc, initial, monkeypatch)
    assert _graph(doc) == graph
    _mutate(doc)
    assert _view(doc) == prior


@pytest.mark.parametrize("diagnostic", [True, False])
def test_rollback_drops_cell_diagnostics_but_retains_unchanged_table_measurements(
    monkeypatch, diagnostic
):
    doc = table_document()
    initial = _view(doc)
    with doc.transaction() as root:
        doc.get(213).runs[0].size = 14
        root.flush()
        first = _view(doc)
        with doc.begin_nested() as child:
            doc.get(278).runs[0].color = 278 if diagnostic else 2
            child.flush()
            snapshot = resolve_page(doc.pages[0])
            assert bool(snapshot.issues) == diagnostic
            assert doc.to_svg() != first[1] or diagnostic
            child.rollback()
        _warm(doc, first, monkeypatch)
        root.rollback()
    _warm(doc, initial, monkeypatch)


@pytest.mark.parametrize("canvas", [True, False])
def test_preview_history_does_not_retain_full_render_sequences(canvas):
    board = _board(canvas)
    before = _view(board)
    doc = _document(board)
    page = doc.pages[0]
    plans = doc._fields.layout.model.drawing
    layers = []
    with board.transaction() as tx:
        for i in range(12):
            layers.append(ref(plans.page(page)._layers))
            _geometry(board, 20).translate(1 + i % 2, 1)
            tx.flush()
            board.to_svg(strict=True)
        gc.collect()
        assert all(entry() is None for entry in layers)
        tx.rollback()
    assert _view(board) == before


def test_private_cache_checkpoints_rewind_only_their_own_interval():
    rows = RevisionMap()
    rows[1] = 0
    reader = rows.pin()
    undo = rows.checkpoint()
    rows[1] = 2
    rows[3] = 4
    child = rows.checkpoint()
    del rows[1]
    rows[3] = 5
    rows[6] = 7
    child()
    assert rows == {1: 2, 3: 4}
    rows[1] = 9
    undo()
    assert rows == {1: 0}
    rows[1] = 10
    assert reader() == {1: 0}


def _exercise(module, *, stop):
    doc = _network()
    with doc.transaction() as root:
        initial = _view(doc)
        before = _graph(doc)
        point = doc.begin_nested()
        _mutate(doc)
        assert _view(doc) != initial
        visits = interrupt(point.rollback, module, stop)
        assert root.active and not doc.in_nested_transaction
        assert _view(doc) == initial
        assert _graph(doc) == before
        _mutate(doc)
        after = _view(doc)
        doc.clear_geometry_cache()
        assert _view(doc) == after
    return visits


@pytest.mark.parametrize("module", [Drawing.__module__, cache.__name__, RevisionMap.__module__])
def test_interrupted_cache_rollback_finishes_before_the_parent_resumes(module):
    each_interruption(_exercise, module)
