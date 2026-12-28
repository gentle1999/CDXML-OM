"""Geometry source audit using valid documents and the public drawing API.

No edited reference file or preexisting ad hoc script is required.
"""

from __future__ import annotations

from dataclasses import astuple
from xml.etree import ElementTree

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Text
from cdxml_om.canvas import Canvas


def _svg(drawing, frame="page"):
    return svg_without_cdxml_ids(drawing.to_svg(frame=frame, strict=True))


def _view(drawing):
    return tuple(map(float, ElementTree.fromstring(_svg(drawing, "auto")).get("viewBox").split()))


def _book(symbol):
    canvas = Canvas(unit="pt")
    graph = canvas.add_page(width=300, height=180).molecule()
    a = graph.atom(symbol, at=(24, 33))
    graph.bond(a, graph.atom("C", at=(100, 33)))
    return canvas.to_document()


def _atom(drawing):
    doc = drawing.to_document()
    assert not doc.validate().errors
    return doc.pages[0].fragments[0].nodes[0]


@pytest.mark.parametrize("marker", [False, True], ids=["plain", "authored"])
def test_typed_isotope_edit_survives_reconstruction(marker):
    doc = _book("C")
    node = doc.pages[0].fragments[0].nodes[0]
    if not marker:
        (annotation,) = [x for x in node.annotations if x.keyword == "cdxml-om.atom-label"]
        doc.delete(annotation)
    node.isotope = 13
    assert not doc.validate().errors
    board = Canvas.from_document(doc, unit="pt")
    board.get(node.id).translate(3, 2)
    fresh, saved = board.rebuild(), board.layout()
    assert _atom(saved).isotope == 13
    assert "13C" in "".join(ElementTree.fromstring(_svg(saved)).itertext())
    assert _atom(fresh).isotope == 13
    assert _svg(fresh) == _svg(saved)


def test_implicit_carbon_changed_to_nh2_keeps_hydrogens_after_xml_reopen():
    doc = _book("C")
    node = doc.pages[0].fragments[0].nodes[0]
    doc.update_atom(node, element=7, num_hydrogens=2)
    assert not doc.validate().errors
    board = Canvas.from_string(doc.to_string(), unit="pt")
    saved, fresh = board.layout(), board.rebuild()
    assert _atom(saved).num_hydrogens == 2
    assert "".join(ElementTree.fromstring(_svg(saved)).itertext()) == "H2N"
    assert (_atom(fresh).element, _atom(fresh).num_hydrogens) == (7, 2)
    assert _svg(fresh) == _svg(saved)


@pytest.mark.parametrize("edit", ["hide", "turn", "move"])
def test_native_label_overrides_win_after_cache_clear(edit):
    doc = _book("N")
    label = doc.pages[0].fragments[0].nodes[0].texts[0]
    previous = doc.to_svg()
    if edit == "hide":
        label.visible = False
    elif edit == "turn":
        label.rotation_angle = 90 * 65536
    else:
        label.geometry.position = (36, 54)
    result = doc.to_svg()
    doc.clear_geometry_cache()
    assert result == doc.to_svg() != previous
    assert not doc.validate().errors
    board = Canvas.from_document(doc, unit="pt")
    saved, fresh = board.layout(), board.rebuild()
    assert saved.to_cdxml() == doc.to_string()
    assert _svg(saved) == _svg(fresh)


@pytest.mark.parametrize(
    "kind,content,gesture",
    [
        ("Rectangle", "nested", "rotate"),
        ("Line", "nested", "scale"),
        ("Rectangle", "tag", "scale_group"),
        ("Rectangle", "fixed", "scale_group"),
        ("Rectangle", "nested", "move"),
        ("Oval", "nested", "rotate"),
    ],
)
def test_graphic_labels_obey_owner_and_tracking_mode(kind, content, gesture):
    label = '<t id="4" p="45 30"><s size="10">TS</s></t>'
    if content != "nested":
        mode = ' Tracking="no"' if content == "fixed" else ""
        label = f'<objecttag Name="tag"{mode}>{label}</objecttag>'
    body = f'<graphic id="2" GraphicType="{kind}" BoundingBox="20 30 80 60">{label}</graphic>'
    if gesture == "scale_group":
        body = f'<group id="3">{body}</group>'
    xml = f'<CDXML><page id="1" BoundingBox="0 0 300 200">{body}</page></CDXML>'
    assert not CDXMLDocument.from_string(xml).validate().errors
    board = Canvas.from_string(xml, unit="pt")
    assert _svg(board.layout()) == _svg(board.rebuild())
    if gesture == "rotate":
        board.get(2).rotate(45)
    elif gesture == "scale_group":
        board.get(3).scale(2)
    elif gesture == "scale":
        board.get(2).scale(2)
    else:
        board.get(2).translate(7, 11)
    fresh, saved = board.rebuild(), board.layout()
    assert not fresh.to_document().validate().errors
    assert not saved.to_document().validate().errors
    assert _svg(Canvas.from_string(saved.to_cdxml()).layout()) == _svg(saved)

    def values(drawing):
        text = drawing.to_document().find(Text)[0]
        return *astuple(text.position), (text.rotation_angle or 0) / 65536, text.runs[0].size

    if content == "fixed":
        assert values(saved) == pytest.approx((45, 30, 0, 10))
    if gesture == "rotate" and kind == "Rectangle":
        assert values(saved) == pytest.approx((37.67766953, 47.67766953, 45, 10))
    assert values(fresh) == pytest.approx(values(saved), abs=1e-8)
    assert _svg(fresh) == _svg(saved)


@pytest.mark.parametrize("figure", ["FigS27", "FigS31"])
def test_auto_view_contains_added_line_even_with_fresh_projection(figure):
    path = FIXTURES / "literature/feng-2026" / (figure + ".cdxml")
    board = Canvas.from_file(path, unit="pt")
    crop = board.to_document().root.bounding_box
    assert _view(board.layout()) == _view(board.rebuild())
    board.pages[0].line((crop.right + 10, crop.bottom + 10), (crop.right + 32, crop.bottom + 25))
    fresh, saved = board.rebuild(), board.layout()
    assert _svg(fresh) == _svg(saved)
    assert _svg(fresh, "content") == _svg(saved, "content")
    left, top, width, height = _view(saved)
    assert left + width >= crop.right + 32 and top + height >= crop.bottom + 25
    assert _view(fresh) == pytest.approx(_view(saved))


@pytest.mark.parametrize(
    "width,height", [(80, 100), (400, 300)], ids=["full_paper", "crop_inside_paper"]
)
def test_page_dimensions_and_crop_are_separate_inputs(width, height):
    xml = (
        '<CDXML BoundingBox="10 20 90 120">'
        f'<page Width="{width}" Height="{height}" BoundingBox="10 20 90 120">'
        '<graphic GraphicType="Line" BoundingBox="15 30 70 60" id="2"/>'
        "</page></CDXML>"
    )
    assert not CDXMLDocument.from_string(xml).validate().errors
    original = Canvas.from_string(xml, unit="pt")
    recovered = Canvas.from_document(original.rebuild().to_document(), unit="pt")
    assert _view(original.layout()) == _view(recovered.layout())
    for board in (original, recovered):
        board.pages[0].children[0].translate(120, 40)
    assert _view(original.layout()) == _view(recovered.layout())
    sheet = recovered.to_document().pages[0]
    assert (sheet.width, sheet.height) == (width, height)
