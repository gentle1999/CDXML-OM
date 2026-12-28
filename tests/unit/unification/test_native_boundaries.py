"""Independent acceptance cases for native layout, contact maintenance and rollback.

All inputs are synthetic valid CDXML. Narrower read boundaries and isolation of
independent edits within a failed full read are target-architecture checks.
"""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.layout.logical import LogicalGeometry


def _doc(body):
    doc = CDXMLDocument.from_string(f"<CDXML><page>{body}</page></CDXML>")
    assert not doc.validate().errors
    return doc


def _drawing(entering=True, *, first="", other="", spare=False):
    p, q = ("60 50", "20 70") if entering else ("20 70", "60 50")
    extra = f'<n id="8" p="{q}"/>' if spare else ""
    return _doc(
        f'<fragment id="7"><n id="1" p="{p}"/><n id="2" p="60 90"/>'
        f'<b id="3" B="1" E="2" Z="3"{first}/>'
        '<n id="4" p="40 70"/><n id="5" p="40 90"/>'
        f'<b id="6" B="4" E="5" Z="4"{other}/>{extra}</fragment>'
    )


def _snapshot(doc):
    xml = doc.to_string()
    assert not doc.validate().errors
    svg = doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert doc.to_svg(strict=True) == svg
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg
    tree = ElementTree.fromstring(xml)
    refs = [e.attrib.pop("CrossingBonds", None) for e in tree.iter("b")]
    return ElementTree.tostring(tree), refs, svg


def _visibility(hidden, entering=True, observation=None):
    fields = {} if entering else dict(first=' CrossingBonds="6"', other=' CrossingBonds="3"')
    doc = _drawing(entering, **fields)
    if hidden:
        doc.get(hidden).visible = False
    doc.get(1).geometry.translate(*((-40, 20) if entering else (40, -20)))
    if observation == "point":
        assert doc.get(1).position == Point2D(20, 70)
    if observation == "svg":
        doc.to_svg(strict=True)
    if hidden:
        doc.get(hidden).visible = True
    return _snapshot(doc)


def test_reading_a_point_while_the_stationary_bond_is_hidden_cannot_change_the_final_drawing():
    views = [_visibility(6, observation=read) for read in (None, "svg", "point")]
    assert len({shape for shape, _, _ in views}) == 1
    assert len({tuple(links) for _, links, _ in views}) == 1, [v[1] for v in views]
    assert len({svg for _, _, svg in views}) == 1


@pytest.mark.parametrize("entering", [True, False], ids=["enter", "leave"])
def test_restoring_a_hidden_moving_stroke_uses_its_final_endpoints(entering):
    _, expected, svg = _visibility(None, entering)
    _, links, shown = _visibility(3, entering)
    assert links == expected
    assert shown == svg


@pytest.mark.parametrize("entering", [True, False], ids=["enter", "leave"])
def test_reconnecting_the_begin_atom_invalidates_the_old_and_new_contact(entering):
    def edit(detour):
        fields = {} if entering else dict(first=' CrossingBonds="6"', other=' CrossingBonds="3"')
        doc = _drawing(entering, spare=True, **fields)
        dx, dy = (-40, 20) if entering else (40, -20)
        if detour:
            doc.get(1).geometry.translate(dx, dy)
        doc.get(3).begin = doc.get(8)
        if detour:
            doc.get(1).geometry.translate(-dx, -dy)
        assert doc.get(3).begin is doc.get(8)
        return _snapshot(doc)

    direct, via_old_point = edit(False), edit(True)
    assert direct[0] == via_old_point[0]
    assert direct[1] == via_old_point[1] == (["6", "3"] if entering else [None, None])
    assert direct[2] == via_old_point[2]


@pytest.mark.parametrize(
    "first,other",
    [("", ""), (' CrossingBonds="6 6"', ""), (' CrossingBonds="6"', ' CrossingBonds="3"')],
    ids=["absent", "directional-repeat", "mutual"],
)
def test_one_rigid_selection_preserves_the_same_links_as_its_parent(first, other):
    def edit(ids):
        doc = _drawing(False, first=first, other=other)
        doc.geometry(*(doc.get(i) for i in ids)).rotate(90, origin=(40, 80))
        return _snapshot(doc)

    fragment, nodes, bonds = [edit(ids) for ids in ((7,), (1, 2, 4, 5), (3, 6))]
    assert fragment[0] == nodes[0] == bonds[0]
    assert fragment[1] == nodes[1] == bonds[1]
    assert fragment[2] == nodes[2] == bonds[2]


@pytest.mark.parametrize("member", ["caption", "graphic", "island"])
def test_a_point_read_can_leave_a_disjoint_fragment_member_pending(monkeypatch, member):
    other = "".join(
        {
            "caption": f'<t id="{i}" p="{i} 70"><s>Test</s></t>',
            "graphic": f'<graphic id="{i}" GraphicType="Line" BoundingBox="{i} 70 {i + 2} 70"/>',
            "island": f'<n id="{i}" p="{i} 70"/><n id="{i + 1}" p="{i + 2} 70"/>'
            f'<b id="{i + 2}" B="{i}" E="{i + 1}"/>',
        }[member]
        for i in range(100, 160, 4)
    )
    doc = _doc(
        '<fragment><n id="1" p="10 10"/><n id="2" p="30 10"/><b id="3" B="1" E="2"/>'
        f"{other}</fragment>"
    )
    doc.to_svg(strict=True)
    doc.get(1).geometry.translate(3, 2)
    for i in range(100, 160, 4):
        doc.get(i).geometry.translate(1, 2)
    calls = []
    apply = LogicalGeometry.apply

    def trace(model, command, *args, **kwargs):
        calls.append(command)
        return apply(model, command, *args, **kwargs)

    monkeypatch.setattr(LogicalGeometry, "apply", trace)
    assert doc.get(1).position == Point2D(13, 12)
    assert len(calls) == 1
    assert doc.layout_pending


@pytest.mark.parametrize("action", ["rename", "note"])
def test_a_warm_local_edit_keeps_other_pages_dependency_index(monkeypatch, action):
    unrelated = "".join(
        f'<graphic id="{i}" GraphicType="Line" BoundingBox="20 {i} 50 {i}" SupersededBy="{i + 1}"/>'
        f'<arrow id="{i + 1}" Head3D="20 {i} 0" Tail3D="50 {i} 0"/>'
        for i in range(100, 132, 2)
    )
    doc = _doc(
        '<fragment><n id="1" p="10 10"/><n id="2" p="50 10"/><b id="3" B="1" E="2"/></fragment>'
        f'<arrow id="4" Head3D="60 10 0" Tail3D="80 10 0"/></page><page>{unrelated}'
    )
    doc.to_svg(page=1, strict=True)
    doc.get(1).geometry.translate(1, 2)
    assert doc.get(1).position == Point2D(11, 12)
    visits = []
    links = SourceIndex.links

    def trace(index):
        for edge in links(index):
            visits.append(edge[0].id)
            yield edge

    monkeypatch.setattr(SourceIndex, "links", trace)
    if action == "rename":
        doc.rename_id(doc.get(4), 15)
    else:
        doc.pages[0].annotations.create(keyword="local", content="note")
    doc.get(1).geometry.translate(3, 4)
    assert doc.get(1).position == Point2D(14, 16)
    assert visits == []


def _book(separate=True):
    return _doc(
        '<arrow id="1" Head3D="10 20 0" Tail3D="30 40 0"/>'
        + ("</page><page>" if separate else "")
        + '<group id="2"><arrow id="3" Visible="no" Head3D="100 200 0" Tail3D="300 400 0"/></group>'
    )


@pytest.mark.parametrize("trigger", ["whole-book", "same-sheet", "separate-sheet"])
def test_an_unrelated_bad_pivot_does_not_erase_a_good_edit_when_a_read_fails(trigger):
    def attempt(peek):
        doc = _book(separate=trigger != "same-sheet")
        arrow, group = doc.get(1), doc.get(2)
        arrow.geometry.translate(15, 0)
        group.geometry.rotate(25)
        if peek:
            assert arrow.geometry.head == Point2D(25, 20)
        with pytest.raises(MutationError, match="transform origin"):
            if trigger == "whole-book":
                doc.to_string()
            else:
                doc.to_svg(page=len(doc.pages), strict=True)
        group.geometry.rotate(25, origin=(300, 400))
        saved = CDXMLDocument.from_string(doc.to_string())
        assert not doc.validate().errors
        return saved.get(1).geometry.head

    assert attempt(False) == attempt(True) == Point2D(25, 20)


def test_an_explicit_batch_abort_keeps_the_preexisting_pending_motion_once():
    doc = _book()
    arrow = doc.get(1)
    arrow.geometry.translate(15, 0)
    with pytest.raises(RuntimeError, match="abort"), doc.__cdxml_batch__():
        arrow.geometry.translate(2, 3)
        assert arrow.geometry.head == Point2D(27, 23)
        doc.rename_id(arrow, 88)
        raise RuntimeError("abort")
    assert doc.get(1) is arrow and doc.get(88) is None
    assert doc.layout_pending
    assert arrow.geometry.head == Point2D(25, 20)
    assert not doc.layout_pending
