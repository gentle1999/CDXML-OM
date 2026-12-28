"""Simultaneous selections, authored whitespace and fixed caption constraints."""

from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.geometry import resolve_page

LABEL = (
    '<CDXML><page><group id="5">'
    '<graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>'
    '<objecttag id="10" Name="T" Tracking="yes" PositioningType="offset" '
    'PositioningOffset="2 4"><t id="8" p="27 4"><s>A</s></t></objecttag>'
    "</group></page></CDXML>"
)


def check_save(document):
    assert not document.validate().errors
    svg = document.to_svg(strict=True)
    xml = document.to_string()
    document.clear_geometry_cache()
    assert document.to_string() == xml
    assert document.to_svg(strict=True) == svg
    reopened = CDXMLDocument.from_string(xml)
    assert reopened.to_svg(strict=True) == svg


@pytest.mark.parametrize("selection", ["group", "line+tag", "tag+line", "line+text", "text+line"])
@pytest.mark.parametrize("operation", ["translate", "rotate", "scale"])
def test_caption_follows_a_joint_selection_once(selection, operation):
    doc = CDXMLDocument.from_string(LABEL)
    ids = {"line": 1, "text": 8, "tag": 10, "group": 5}
    chosen = doc.geometry(*(doc.get(ids[key]) for key in selection.split("+")))
    if operation == "translate":
        chosen.translate(40, 0)
        expected = (67, 4)
    elif operation == "rotate":
        chosen.rotate(90, origin=(0, 0))
        expected = (-4, 27)
    else:
        chosen.scale(1.5, origin=(0, 0))
        expected = (40.5, 6)
    check_save(doc)
    tag, text = doc.get(10), doc.get(8)
    drawn = resolve_page(doc.pages[0])[text].anchor
    assert astuple(tag.geometry.position) == pytest.approx(expected, abs=0.01)
    assert astuple(text.position) == pytest.approx(expected, abs=0.01)
    assert astuple(drawn) == pytest.approx(expected, abs=0.01)


def content(scope, annotation=""):
    if scope == "fragment":
        children = '<n id="1" p="60 10"/><n id="2" p="40 40"/><b id="3" B="1" E="2"/>'
    else:
        children = '<graphic id="1" GraphicType="Line" BoundingBox="20 20 80 20"/>'
    children += annotation
    extent = ' BoundingBox="0 0 100 100"' if not annotation else ""
    if scope == "page":
        src = f"<CDXML{extent}><page>{children}</page></CDXML>"
    else:
        src = f'<CDXML><page><{scope} id="5"{extent}>{children}</{scope}></page></CDXML>'
    doc = CDXMLDocument.from_string(src)
    return doc, doc.pages[0] if scope == "page" else doc.get(5)


@pytest.mark.parametrize("scope", ["page", "group", "fragment"])
@pytest.mark.parametrize("sequence", ["aA", "bB", "abBA", "abAB"])
def test_manual_frame_survives_balanced_owner_and_content_moves(scope, sequence):
    doc, scope_object = content(scope)
    frame = doc.root if scope == "page" else scope_object
    original = frame.bounding_box
    child = doc.get(1)
    point = child.geometry.position
    svg = doc.to_svg(strict=True)
    for command in sequence:
        sign = 1 if command.islower() else -1
        if command.lower() == "a":
            child.geometry.translate(100 * sign, 0)
        else:
            scope_object.geometry.translate(10 * sign, 7 * sign)
    check_save(doc)
    assert child.geometry.position == point
    assert frame.bounding_box == original
    assert doc.to_svg(strict=True) == svg


@pytest.mark.parametrize("scope", ["page", "group", "fragment"])
@pytest.mark.parametrize("placement", ["absolute", "auto"])
@pytest.mark.parametrize("attribute", ["position", "absolute_position"])
def test_target_is_reached_or_conflict_reported(scope, placement, attribute):
    tag = (
        f'<objecttag id="10" Name="T" Tracking="yes" PositioningType="{placement}">'
        '<t id="8" p="100 100" BoundingBox="100 90 110 104"><s>A</s></t></objecttag>'
    )
    doc, host = content(scope, tag)
    original = doc.to_string()
    caption = doc.get(8).position
    x, y = astuple(getattr(host.geometry, attribute))
    target = x + 40, y + 20
    try:
        setattr(host.geometry, attribute, target)
        actual = astuple(getattr(host.geometry, attribute))
    except MutationError:
        assert placement == "absolute"
        assert doc.to_string() == original
        return
    check_save(doc)
    if placement == "absolute":
        assert doc.get(8).position == caption
    assert actual == pytest.approx(target, abs=0.01)
