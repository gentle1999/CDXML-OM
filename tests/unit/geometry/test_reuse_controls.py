"""Observe the real work of local geometry edits, including the next render."""

from __future__ import annotations

from collections import Counter

import pytest
from tests.unit.geometry.test_incremental import ISLANDS
from tests.unit.geometry.test_sparse_geometry import _guard
from tests.unit.layout.faults import observe_placements

from cdxml_om import CDXMLDocument, LabelJustification, MutationError, Point3D
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine.solver import Solver


def observe(monkeypatch):
    visits = Counter()
    compute = PagePlan._compute

    def measure(plan, member):
        visits[member] += 1
        return compute(plan, member)

    def unexpected(*args, **kwargs):
        pytest.fail("a non-spatial change reprojected an atom or reconnected a bond")

    monkeypatch.setattr(PagePlan, "_compute", measure)
    monkeypatch.setattr(Network, "add_node", unexpected)
    monkeypatch.setattr(Network, "connect", unexpected)
    return visits


def check_fresh(doc):
    page = doc.pages[0]
    xml = doc.to_string()
    svg = doc.to_svg(strict=True)
    drawing = doc._fields.layout.model.drawing
    view = drawing.page(page).layers()
    doc.clear_geometry_cache()
    assert drawing.page(page).layers() == view
    assert doc.to_svg(strict=True) == svg
    assert doc.to_string() == xml
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg


@pytest.mark.parametrize("action", ["size", "rotation", "face", "content", "add", "remove"])
def test_one_run_in_a_large_sheet_keeps_the_chemical_graph(action, monkeypatch):
    captions = "".join(
        f'<t p="{i * 40} 90"><s size="10">TX</s><s size="9">2</s></t>' for i in range(100)
    )
    doc = CDXMLDocument.from_string(ISLANDS.replace("</page>", captions + "</page>"))
    page = doc.pages[0]
    text = doc.texts[42]
    run = text.runs[0]
    before = doc.to_svg(strict=True)
    drawing = doc._fields.layout.model.drawing
    plan = drawing.page(page)
    graph = plan.graph
    _guard(plan)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        if action == "size":
            run.size = 14
        elif action == "rotation":
            text.rotation_angle = 25
        elif action == "face":
            run.face = 1
        elif action == "content":
            run.content = "X"
        elif action == "add":
            text.runs.create(content="A")
        else:
            text.runs.remove(run)
        after = doc.to_svg(strict=True)
        assert after != before
        assert drawing.page(page).graph is graph
        assert after == doc.to_svg(strict=True)
        assert calls == {text: 1}
    check_fresh(doc)


@pytest.mark.parametrize("action", ["element", "charge", "margin"])
def test_atom_label_ink_only_changes_its_own_contact_planes(action, monkeypatch):
    doc = CDXMLDocument.from_string(ISLANDS.replace('id="1" p=', 'id="1" Element="8" p='))
    page, vertex, shaft = doc.pages[0], doc.get(1), doc.get(3)
    before = doc.to_svg(strict=True)
    drawing = doc._fields.layout.model.drawing
    plan = drawing.page(page)
    edge = plan.graph.edges[shaft]
    _guard(plan)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        if action == "element":
            vertex.element = 7
        elif action == "charge":
            vertex.charge = 1
        else:
            vertex.margin_width = 3
        assert doc.to_svg(strict=True) != before
        assert calls == {vertex: 1, shaft: 1}
        assert drawing.page(page).graph.edges[shaft] is edge
    check_fresh(doc)


def test_retarget_an_indexed_glyph_when_its_label_is_added_resized_and_removed(monkeypatch):
    doc = CDXMLDocument.from_string(
        ISLANDS.replace('B="1"', 'B="1" BeginAttach="1"').replace('p="30 10"', 'p="90 10"')
    )
    page, node, bond = doc.pages[0], doc.get(1), doc.get(3)
    drawing = doc._fields.layout.model.drawing
    before = doc.to_svg(strict=True)
    sibling = drawing.page(page).graph.edges[doc.get(6)]
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        label = node.texts.create(
            position=(7, 14), bounding_box=(7, 6, 19, 16), label_alignment=LabelJustification.LEFT
        )
        label.runs.create(content="Fe")
        assert doc.to_svg(strict=True) != before
        graph = drawing.page(page).graph
        assert list(graph.labeled(node.parent)) == [node]
        assert graph.edges[bond].a.x == 16
        label.bounding_box = (7, 6, 27, 16)
        doc.to_svg(strict=True)
        assert drawing.page(page).graph.edges[bond].a.x == 20
        label.runs[0].content = "N"
        doc.to_svg(strict=True)
        assert drawing.page(page).graph.edges[bond].a.x == 10
        node.texts.remove(label)
        assert doc.to_svg(strict=True) == before
        graph = drawing.page(page).graph
        assert not tuple(graph.labeled(node.parent))
        assert graph.edges[doc.get(6)] is sibling
        assert set(calls) == {node, bond}
    check_fresh(doc)


@pytest.mark.parametrize("keep_position", [True, False])
def test_inactive_spatial_control_and_annotation_edits_keep_the_same_page(
    keep_position, monkeypatch
):
    control = 'p="10 10" xyz="12 15 1"' if keep_position else 'xyz="10 10 1"'
    doc = CDXMLDocument.from_string(ISLANDS.replace('p="10 10"', control))
    page, vertex = doc.pages[0], doc.get(1)
    previous = resolve_page(page)
    before = doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        vertex.xyz = (20, 30, 9) if keep_position else (10, 10, 9)
        annotation = vertex.annotations.create(keyword="origin", content="temporary")
        annotation.content = "edited"
        vertex.annotations.remove(annotation)
        assert vertex.xyz == (Point3D(20, 30, 9) if keep_position else Point3D(10, 10, 9))
        assert resolve_page(page) is previous
        assert doc.to_svg(strict=True) == before
        assert not calls
    check_fresh(doc)


def test_late_page_header_and_contents_leave_the_previewed_sheet_intact(monkeypatch):
    doc = CDXMLDocument.from_string(ISLANDS)
    page = doc.pages[0]
    before = resolve_page(page)
    svg = doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        with doc.__cdxml_batch__(), doc.__cdxml_constructing__():
            added = doc.pages.create(width=250, height=150)
            added.texts.create(position=(40, 80)).runs.create(content="second")
        assert "second" in doc.to_svg(page=2, strict=True)
        assert doc.to_svg(page=1, strict=True) == svg
        assert resolve_page(page) is before
        assert calls == {added.texts[0]: 1}


def test_pen_parameters_share_one_measurement_and_preserve_ordered_frames(monkeypatch):
    source = ISLANDS.replace("<CDXML>", '<CDXML BoundingBox="0 0 65 115">')
    source = source.replace('<b id="3"', '<n id="7" p="50 26"/><b id="8" B="2" E="7"/><b id="3"')

    def edit(doc, flush):
        for bond in (doc.get(3), doc.get(8)):
            for name, value in (("line_width", 2.1), ("bold_width", 4), ("margin_width", 2)):
                setattr(bond, name, value)
                if flush:
                    doc.to_string()
        return doc.to_string(), doc.to_svg(strict=True)

    ordered = edit(CDXMLDocument.from_string(source), True)
    doc = CDXMLDocument.from_string(source)
    doc.to_svg(strict=True)
    solver = Solver._publish
    publications = []

    def count(*args, **kwargs):
        publications.append(args[0])
        return solver(*args, **kwargs)

    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        hooks.setattr(Solver, "_publish", count)
        assert edit(doc, False) == ordered
        assert calls == {doc.get(3): 1, doc.get(8): 1}
        assert len(publications) == 1
    check_fresh(doc)


def test_pen_group_rollback_restores_the_original_graph_and_each_parameter(monkeypatch):
    doc = CDXMLDocument.from_string(ISLANDS)
    bond = doc.get(3)
    before = doc.to_string(), doc.to_svg(strict=True)

    def reject(owner, key):
        if owner is bond and key == type(bond).bold_width.property_id:
            raise RuntimeError("second pen write failed")

    with monkeypatch.context() as hooks:
        observe_placements(hooks, reject)
        bond.line_width = 4
        bond.bold_width = 7
        with pytest.raises(MutationError):
            doc.to_svg(strict=True)
    assert (doc.to_string(), doc.to_svg(strict=True)) == before
    check_fresh(doc)
