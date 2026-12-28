from __future__ import annotations

import math
from pathlib import Path

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, artwork, by_id, coords, render

from cdxml_om import BondOrder, BoundingBox, CDXMLDocument, CDXMLElement, Node
from cdxml_om.svg import SVGRenderError, render_page


def test_create_and_redraw_an_object_graph_without_cdxml_io(monkeypatch) -> None:
    def unexpected(*args, **kwargs):
        pytest.fail("drawing a live page must not use the CDXML escape hatches")

    for name in ("from_string", "from_file", "to_string"):
        monkeypatch.setattr(CDXMLDocument, name, unexpected)
    monkeypatch.setattr(CDXMLDocument, "tree", property(unexpected))
    for name in ("raw_element", "raw_attributes"):
        monkeypatch.setattr(CDXMLElement, name, property(unexpected))

    doc = CDXMLDocument.new()
    page = doc.pages.create()
    fragment = page.fragments.create()
    a, b, c = fragment.nodes.create_many(
        [{"position": (0, 0)}, {"position": (20, 0)}, {"position": (0, 20)}]
    )
    bond = fragment.bonds.create(begin=a, end=b)
    title = page.texts.create(position=(10, 35)).runs.create(content="first")
    original = etree.fromstring(doc.to_svg(strict=True).encode())
    assert coords(by_id(original, bond.id)[0]) == (0, 0, 20, 0)

    bond.end = c
    bond.order = BondOrder.DOUBLE
    c.position = (0, 24)
    title.content = "second"
    assert bond.begin is a and bond.end is c
    updated = render_page(page, strict=True).svg
    assert doc.to_svg(strict=True) == updated
    assert "second" in updated and "first" not in updated
    left, right = by_id(etree.fromstring(updated.encode()), bond.id)
    assert coords(left) == (2.16, 0, 2.16, 24)
    assert coords(right) == (-2.16, 0, -2.16, 24)


def test_zero_opacity_takes_precedence_over_nonzero_document_opacity() -> None:
    doc = CDXMLDocument.new()
    doc.root.bgcolor = 0
    doc.root.bgalpha = 0.75
    page = doc.pages.create(bgalpha=0)
    text = page.texts.create(position=(12, 12), alpha=0)
    text.runs.create(content="label")
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert svg.find(NS + "rect").get("opacity") == "0"
    assert by_id(svg, text.id).get("opacity") == "0"
    page.bgalpha = None
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert svg.find(NS + "rect").get("opacity") == "0.75"


def test_document_frame_is_distinct_from_logical_and_physical_pages() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="-5 2 55 32"><page BoundingBox="0 0 1080 720" WidthPages="2">'
        '<t id="5" p="5 12"><s>x</s></t></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert not result.issues
    assert result.bounds == BoundingBox(-7, 0, 57, 34)
    assert doc.to_svg(strict=True) == result.svg
    svg = etree.fromstring(result.svg.encode())
    assert svg.tag == NS + "svg"
    assert dict(svg.attrib) == {"width": "64pt", "height": "34pt", "viewBox": "-7 0 64 34"}
    assert by_id(svg, 5)[0].get("y") == "12"
    assert 'viewBox="0 0 1080 720"' in doc.to_svg(frame="page", padding=0)
    assert "1080" not in doc.to_svg(frame="content")
    with pytest.raises(ValueError, match="page 2"):
        doc.to_svg(page=2)


def test_multiple_pages_and_hidden_items_stay_separate() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 200 200"><page Width="10" Height="20">'
        '<t p="2 6"><s>first</s></t></page><page BoundingBox="20 20 -20 -20">'
        '<group><t p="-2 5"><s>second</s></t><t Visible="no" p="1 1"><s>hidden</s></t>'
        "</group></page></CDXML>"
    )
    assert 'viewBox="0 0 10 20"' in doc.to_svg(padding=0)
    second = doc.to_svg(page=2, padding=0, strict=True)
    assert 'viewBox="-20 -20 40 40"' in second and "second" in second
    assert "first" not in second and "hidden" not in second
    for index in (0, -1, 3):
        with pytest.raises(ValueError, match="page"):
            doc.to_svg(page=index)
    with pytest.raises(ValueError, match="0 pages"):
        CDXMLDocument.from_string("<CDXML/>").to_svg()


@pytest.mark.parametrize("padding", [math.inf, math.nan, -1])
def test_invalid_padding(padding: float) -> None:
    with pytest.raises(ValueError, match="padding"):
        CDXMLDocument.from_string("<CDXML><page/></CDXML>").to_svg(padding=padding)


def test_export_is_read_only_and_tracks_live_edits() -> None:
    doc = CDXMLDocument.from_string(
        '<!DOCTYPE CDXML><CDXML><page><fragment><n id="2" p="10 0"/>'
        '<n id="3" p="25 0"/><b id="4" B="2" E="3"/></fragment></page></CDXML>'
    )
    before = doc.to_string()
    node = doc.get(Node, 3)
    assert node is not None
    first = doc.to_svg()
    assert doc.to_svg(strict=True) == first
    assert doc.to_string() == before and doc.get(Node, 3) is node
    node.position = (32, 5)
    assert coords(by_id(etree.fromstring(doc.to_svg().encode()), 4)[0]) == (10, 0, 32, 5)
    assert doc.to_svg() == CDXMLDocument.from_string(doc.to_string()).to_svg()


def test_unknown_xml_and_malformed_links_are_diagnosed_without_executing_them() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><script id="9" onload="alert(1)"/><fragment>'
        '<n id="3" p="1 1"/><b id="4" B="3" E="8"/></fragment>'
        '<t p="10 10" id="5"><s>&lt;/text&gt;&lt;script&gt; &amp; test</s></t></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert {(x.tag, x.object_id) for x in result.issues} == {("script", "9"), ("b", "4")}
    assert "onload" not in result.svg and "<script" not in result.svg
    assert "</text><script> & test" in "".join(etree.fromstring(result.svg.encode()).itertext())
    with pytest.raises(SVGRenderError) as error:
        doc.to_svg(strict=True)
    assert error.value.issues == result.issues


def test_non_drawing_metadata_and_superseded_objects() -> None:
    svg = render(
        '<graphic id="2" SupersededBy="3" GraphicType="Line" BoundingBox="30 0 0 0"/>'
        '<arrow id="3" Head3D="30 0 0" Tail3D="0 0 0" Z="3"/>'
        '<graphic id="4" GraphicType="Line" BoundingBox="30 5 0 5" Z="1"/>'
        '<graphic id="5" SupersededBy="6" GraphicType="Line" BoundingBox="30 2 0 2" Z="2"/>'
        '<arrow id="6" Head3D="30 2 0" Tail3D="0 2 0" Visible="no"/>'
        '<scheme id="7"><step id="8"/></scheme>'
    )
    assert [g.get("data-cdxml-id") for g in svg] == ["4", "5", "3"]
    assert all(child.tag.startswith(NS) for child in svg.iter())


def test_hidden_and_empty_pages_have_a_positive_viewbox() -> None:
    doc = CDXMLDocument.from_string("<CDXML><page/></CDXML>")
    assert 'viewBox="0 0 1 1"' in doc.to_svg(padding=0)
    with pytest.raises(ValueError, match="frame"):
        doc.to_svg(frame="unknown")  # type: ignore[arg-type]


@pytest.mark.parametrize("automatic", [False, True])
def test_content_frame_follows_moved_objects_with_stale_saved_boxes(automatic: bool) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 50 25"><page>'
        '<t id="1" p="10 12" BoundingBox="10 2 30 12"><s>Title</s></t>'
        '<arrow id="2" Tail3D="10 10 0" Head3D="40 10 0" BoundingBox="10 10 40 10"/>'
        "</page></CDXML>"
    )
    doc.auto_layout = automatic
    page = doc.pages[0]
    page.texts[0].position = (210, 212)
    page.arrows[0].head_3d = (240, 210, 0)
    page.arrows[0].tail_3d = (210, 210, 0)
    before = doc.to_string()
    result = render_page(page, frame="content", strict=True)
    box = result.bounds
    assert 200 < box.left < 210 and 240 < box.right < 250
    assert 195 < box.top < 204 and 212 < box.bottom < 220
    if automatic:
        auto = render_page(page, padding=0, strict=True)
        assert auto.bounds.right >= 240 and auto.bounds.bottom >= 212
    else:
        assert 'viewBox="0 0 50 25"' in doc.to_svg(padding=0)
    fixed = BoundingBox(0, 0, 50, 25)
    assert 'viewBox="0 0 50 25"' in doc.to_svg(frame=fixed, padding=0)
    assert doc.to_string() == before


def test_content_frame_does_not_depend_on_invalid_page_dimensions() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page BoundingBox="bad"><t p="0 0"><s>test</s></t></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert [x.tag for x in result.issues] == ["page"]
    assert result.svg == doc.to_svg(frame="content", strict=True)
    with pytest.raises(SVGRenderError):
        doc.to_svg(strict=True)


def test_replacement_must_be_visible_on_this_page_and_not_form_a_cycle() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic id="1" GraphicType="Line" BoundingBox="20 0 0 0" SupersededBy="2"/>'
        '<graphic id="3" GraphicType="Line" BoundingBox="20 1 0 1" SupersededBy="3"/>'
        '<objecttag Visible="wrong"><t p="10 10"><s>query</s></t></objecttag></page>'
        '<page><arrow id="2" Tail3D="0 0 0" Head3D="20 0 0"/></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert {x.tag for x in result.issues} == {"graphic", "objecttag"}
    assert [g.get("data-cdxml-id") for g in artwork(result.svg)] == [
        "1",
        "3",
        None,
    ]


@pytest.mark.parametrize("path", sorted(SAVED.glob("B*.cdxml")), ids=lambda path: path.stem)
def test_saved_experiment_pages_export_as_standalone_svg(path: Path) -> None:
    doc = CDXMLDocument.from_file(path)
    before = doc.to_string()
    result = render_page(doc.pages[0], strict=True)
    svg = artwork(result.svg)
    assert svg.tag == NS + "svg" and len(svg) > 0
    assert all(child.tag.startswith(NS) for child in svg.iter())
    assert doc.to_string() == before
