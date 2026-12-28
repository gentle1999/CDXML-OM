"""Interacting owners, storage conventions and the resulting SVG."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords

from cdxml_om import Arrow, Bond, BoundingBox, CDXMLDocument, Fragment, Node, Point2D, Text
from cdxml_om.geometry import Role, coordinates_of, resolve_page
from cdxml_om.layout import measure_fragment
from cdxml_om.svg import render_page


def _doc(children: str, box: str, settings: str = "") -> CDXMLDocument:
    return CDXMLDocument.from_string(
        f'<CDXML BoundingBox="{box}" {settings}>'
        f'<page id="1000" BoundingBox="0 0 612 792">{children}</page></CDXML>'
    )


@pytest.mark.parametrize("group_bond", [True, False])
def test_all_three_tracks_fit_an_expanded_frame_regardless_of_the_bonds_owner(group_bond):
    a = '<n id="3" p="10 25"/>'
    b = '<n id="5" p="90 25"/>'
    link = '<b id="6" B="3" E="5" Order="3" BondSpacingAbs="5" LineWidth="1"/>'
    children = (
        f'<fragment id="2">{a}</fragment><fragment id="4">{b}</fragment>{link}'
        if group_bond
        else f'<fragment id="2">{a}{b}{link}</fragment>'
    )
    doc = _doc(f'<group id="1" BoundingBox="10 17 90 33">{children}</group>', "5 17 95 33")
    bond = doc.get(Bond, 6)
    bond.bond_spacing_abs = 18
    page = doc.pages[0]
    view = resolve_page(page)
    assert not view.issues and not doc.validate().errors
    assert view[bond].container is bond.parent
    assert view[bond].ink == page.groups[0].bounding_box == BoundingBox(10, 6.5, 90, 43.5)
    assert doc.root.bounding_box == BoundingBox(5, 6.5, 95, 43.5)
    svg = render_page(page, strict=True)
    lines = by_id(etree.fromstring(svg.svg.encode()), 6).findall(NS + "line")
    assert sorted(coords(line)[1] for line in lines) == [7, 25, 43]
    for line in lines:
        _, y1, _, y2 = coords(line)
        assert svg.bounds.top <= y1 == y2 <= svg.bounds.bottom


def test_change_a_group_bond_between_three_fragments_then_hide_delete_and_recreate_it():
    doc = _doc(
        '<group id="10" BoundingBox="0 -4.9 43.65 6.4">'
        '<fragment id="1" BoundingBox="0 0 0 0"><n id="2" p="0 0"/></fragment>'
        '<fragment id="3" BoundingBox="20 0 20 0"><n id="4" p="20 0"/></fragment>'
        '<fragment id="5" BoundingBox="36.35 -4.9 43.65 6.4"><n id="6" p="40 0"/></fragment>'
        '<b id="7" B="2" E="4"/></group>',
        "0 -4.9 43.65 6.4",
        'LineWidth="2"',
    )
    a, b, c = doc.find(Node)
    group = doc.pages[0].groups[0]
    bond = doc.get(Bond, 7)

    def check(free, left, right):
        assert not doc.validate().errors
        view = resolve_page(doc.pages[0])
        assert not view.issues
        assert [n for n in doc.find(Node) if view[n].text] == free
        for frag in doc.find(Fragment):
            assert measure_fragment(frag) == frag.bounding_box
        assert doc.root.bounding_box == group.bounding_box == BoundingBox(left, -4.9, right, 6.4)
        assert doc.to_svg(strict=True).count(">C</tspan>") == len(free)

    check([c], 0, 43.65)
    a.visible = False
    assert doc.root.bounding_box.left == 16.35
    assert a.parent.bounding_box == BoundingBox(0, 0, 0, 0)
    a.visible = True
    check([c], 0, 43.65)
    bond.end = c
    check([b], 0, 40)
    bond.visible = False
    check([a, b, c], -3.65, 43.65)
    bond.visible = True
    check([b], 0, 40)
    group.bonds.remove(bond)
    check([a, b, c], -3.65, 43.65)
    group.bonds.create(begin=a, end=b)
    check([c], 0, 43.65)


@pytest.mark.parametrize("nested", [True, False])
def test_attached_and_page_captions_inherit_the_same_document_defaults(nested):
    graphic = '<graphic id="1" GraphicType="Rectangle" BoundingBox="10 10 30 40">'
    caption = '<t id="2" p="50 20" BoundingBox="50 11 72 23"><s>ABC</s></t>'
    children = (caption + "</graphic>") if nested else ("</graphic>" + caption)
    doc = _doc(graphic + children, "8 8 72 42", 'CaptionSize="10"')
    doc.root.caption_size = 32
    text = doc.get(Text, 2)
    assert text.position == Point2D(50, 20)
    assert text.bounding_box == BoundingBox(50, -8.7, 117.24, 28.4)
    assert doc.root.bounding_box == BoundingBox(8, -8.7, 117.24, 42)
    assert doc.to_svg(strict=True).count(">ABC</tspan>") == 1
    again = CDXMLDocument.from_string(doc.to_string())
    again.root.caption_size = 10
    assert again.get(Text, 2).bounding_box == BoundingBox(50, 11, 72, 23)


@pytest.mark.parametrize("explicit", [False, True])
def test_text_can_be_positioned_only_by_its_upper_left_corner(explicit):
    position = ' p="10 18"' if explicit else ""
    doc = _doc(
        f'<t id="3" BoundingBox="10 10 30 30"{position}><s size="10">XX</s></t>',
        "10 10 30 30",
    )
    text = doc.get(Text, 3)
    text.runs[0].content = "ABCDE 12345"
    box = next(c for c in coordinates_of(text) if c.name == "bounding_box")
    assert box.role is (Role.BOUNDS if explicit else Role.PLACEMENT)
    assert text.position == (Point2D(10, 18) if explicit else None)
    assert box.value.left == 10 and box.value.top == (9.05 if explicit else 10)
    assert box.value.right == doc.root.bounding_box.right == 75.04
    page = doc.pages[0]
    assert resolve_page(page)[text].anchor == Point2D(10, 18)
    assert render_page(page, strict=True).bounds.right > box.value.right


def test_s31_head_motion_retains_the_original_stroke_and_document_frame_conventions():
    doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026/FigS31.cdxml")
    arrow = doc.get(Arrow, 87241)
    initial = (arrow.head_3d, arrow.bounding_box, doc.root.bounding_box, doc.to_svg(strict=True))
    arrow.head_3d = (176.24, 178.08, 0)
    assert arrow.bounding_box == BoundingBox(174.24, 178.08, 177.74, 327)
    assert doc.root.bounding_box.top == 178.08
    copy = CDXMLDocument.from_string(doc.to_string())
    for drawing in (doc, copy):
        item = drawing.get(Arrow, 87241)
        item.head_3d = initial[0]
        assert (
            item.head_3d,
            item.bounding_box,
            drawing.root.bounding_box,
            drawing.to_svg(strict=True),
        ) == initial


def test_size_and_rotation_of_a_box_only_caption_never_move_its_controlling_corner():
    doc = _doc('<t id="3" BoundingBox="10 10 30 30"><s size="10">XX</s></t>', "10 10 30 30")
    doc.get(Text, 3).runs[0].size = 62
    copy = CDXMLDocument.from_string(doc.to_string())
    text = copy.get(Text, 3)
    text.runs[0].size = 10
    assert copy.root.bounding_box == text.bounding_box == BoundingBox(10, 10, 30, 30)
    text.rotation_angle = -90 * 65536
    assert text.position is None and text.bounding_box.left == text.bounding_box.top == 10
    view = resolve_page(copy.pages[0])
    assert view[text].anchor == Point2D(10, 18)
    assert copy.root.bounding_box.left == pytest.approx(view[text].frame.left, abs=0.0051)
    assert copy.root.bounding_box.top < 10
