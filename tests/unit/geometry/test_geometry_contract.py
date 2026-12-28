"""Public editing contracts from the independent geometry review (109 cases)."""

from dataclasses import astuple, replace

import pytest
from lxml import etree
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.svg import render_page

LINE = '<graphic id="1" GraphicType="Line" BoundingBox="20 20 80 20"/>'
HORIZONTAL = '<graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>'
MOLECULE = '<n id="1" p="0 0"/><n id="3" p="50 0"/><b id="4" B="1" E="3"/>'
FIELDS = ["position", "absolute_position", "relative_position"]
TOLERANCE = 0.0050001


def snapshot(doc):
    xml = doc.to_string()
    svg = doc.to_svg(strict=True)
    bounds = render_page(doc.pages[0]).bounds
    assert not doc.validate().errors
    return xml, svg, bounds


def verify(doc):
    saved = snapshot(doc)
    doc.clear_geometry_cache()
    assert snapshot(doc) == saved
    assert CDXMLDocument.from_string(saved[0]).to_svg(strict=True) == saved[1]
    return saved


def checkpoint(doc):
    snapshot(doc)
    doc.clear_geometry_cache()


def tagged(level, fixed=True, *, conflict=False):
    body = HORIZONTAL if level == "group" else MOLECULE
    position = (
        'PositioningType="absolute"'
        if fixed
        else ('PositioningType="offset" PositioningOffset="75 100"')
    )
    other = ""
    if conflict:
        body = ""
        other = '<graphic id="3" GraphicType="Line" BoundingBox="5 55 20 55"/>'
    return CDXMLDocument.from_string(
        f'<CDXML><page><{level} id="5">{body}'
        f'<objecttag id="10" Name="T" Tracking="yes" {position}>'
        '<t id="8" p="100 100" BoundingBox="100 90 110 104"><s>A</s></t>'
        f"</objecttag></{level}>"
        '<graphic id="2" GraphicType="Line" BoundingBox="5 5 20 5"/>'
        f"{other}</page></CDXML>"
    )


@pytest.mark.parametrize("level", ["group", "fragment"])
@pytest.mark.parametrize("fixed", [True, False], ids=["fixed", "follower"])
@pytest.mark.parametrize("order", ["single", "both", "reversed"])
@pytest.mark.parametrize("field", FIELDS)
def test_position_reaches_requested_point(level, fixed, order, field):
    doc = tagged(level, fixed)
    ids = {"single": [5], "both": [5, 2], "reversed": [2, 5]}[order]
    handle = doc.geometry(*(doc.get(i) for i in ids))
    start = getattr(handle, field)
    checkpoint(doc)
    goal = start.x + 40, start.y + 20
    caption = doc.get(8).position
    doc.to_string()
    setattr(handle, field, goal)
    checkpoint(doc)
    observed = getattr(handle, field)
    if fixed:
        assert doc.get(8).position == caption
    verify(doc)
    assert astuple(observed) == pytest.approx(goal, abs=TOLERANCE)


@pytest.mark.parametrize("level", ["group", "fragment"])
def test_fixed_multiple_can_reach_the_same_point_by_translation(level):
    doc = tagged(level)
    handle = doc.geometry(doc.get(5), doc.get(2))
    start = handle.position
    handle.translate(69.85 if level == "group" else 70, 40)
    assert doc.get(8).position == Point2D(100, 100)
    assert astuple(handle.position) == pytest.approx((start.x + 40, start.y + 20), abs=TOLERANCE)
    verify(doc)


def framed(level, body):
    if level == "page":
        doc = CDXMLDocument.from_string(
            f'<CDXML BoundingBox="0 0 100 100"><page>{body}</page></CDXML>'
        )
        return doc, doc.pages[0], doc.root
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><{level} id="5" BoundingBox="0 0 100 100">{body}</{level}></page></CDXML>'
    )
    return doc, doc.get(5), doc.get(5)


def transform(actor, op):
    if op == "scale":
        actor.geometry.scale(2, origin=(0, 0))
    elif op in ("quarter", "turn"):
        actor.geometry.rotate(90 if op == "quarter" else 33, origin=(0, 0))
    else:
        actor.geometry.translate(10, 7)


@pytest.mark.parametrize("level", ["group", "fragment", "page"])
@pytest.mark.parametrize("op", ["translate", "scale", "quarter", "turn"])
@pytest.mark.parametrize("history", [0, 1], ids=["blank", "return"])
def test_child_roundtrip_restores_the_transformed_frame(level, op, history):
    body = (
        '<n id="1" p="20 20"/><n id="3" p="80 20"/><b id="4" B="1" E="3"/>'
        if level == "fragment"
        else LINE
    )
    doc, actor, frame = framed(level, body)
    child = doc.get(1)
    start = snapshot(doc)
    if history:
        for dx in (1, -1):
            child.geometry.translate(dx, 0)
            checkpoint(doc)
    assert snapshot(doc) == start
    transform(actor, op)
    checkpoint(doc)
    before = snapshot(doc)
    box = frame.bounding_box
    _ = actor.geometry.local_space, actor.geometry.position
    seed = child.geometry.position
    dx, dy = (0, 1) if op in ("quarter", "turn") else (1, 0)
    child.geometry.translate(dx, dy)
    checkpoint(doc)
    _ = frame.bounding_box
    child.geometry.translate(-dx, -dy)
    checkpoint(doc)
    after = verify(doc)
    assert seed == child.geometry.position
    assert astuple(frame.bounding_box) == pytest.approx(astuple(box), abs=TOLERANCE)
    assert after == before


@pytest.mark.parametrize("kind", ["single", "dupe", "pair"])
@pytest.mark.parametrize("reverse", [True, False], ids=["invalid-first", "valid-first"])
def test_independent_read_excludes_unrelated_invalid_edit(kind, reverse):
    doc = tagged("group", conflict=True)
    a, b, pinned = doc.get(2), doc.get(3), doc.get(5)
    if reverse:
        pinned.geometry.position = (250, 300)
    a.geometry.translate(10, 4)
    if not reverse:
        pinned.geometry.position = (250, 300)
    selection = {"single": (a,), "dupe": (a, a), "pair": (a, b)}[kind]
    assert doc.geometry(*selection).position == (
        Point2D(17.5, 32) if kind == "pair" else Point2D(22.5, 9)
    )
    with pytest.raises(MutationError):
        doc.to_string()
    assert a.geometry.position == Point2D(22.5, 9)
    verify(doc)


def drawing(kind):
    body = ""
    for k, x in ((1, 0), (2, 80), (3, 140)):
        key = k + 10 if kind == "subgroups" else k
        chunk = f'<graphic id="{key}" GraphicType="Line" BoundingBox="{x} 0 {x + 40} 0"/>'
        if kind == "subgroups":
            chunk = f'<group id="{k}">{chunk}</group>'
        if kind in ("bonds", "fragments"):
            b = k if kind == "bonds" else k + 30
            chunk = (
                f'<n id="{k + 10}" p="{x} 0"/>'
                f'<n id="{k + 20}" p="{x + 40} 0"/>'
                f'<b id="{b}" B="{k + 10}" E="{k + 20}"/>'
            )
            if kind == "fragments":
                chunk = f'<fragment id="{k}">{chunk}</fragment>'
        body += chunk
    parent = "fragment" if kind == "bonds" else "group"
    body = f'<{parent} id="5">{body}</{parent}>'
    if kind == "nested":
        body = '<group id="6">' + body + "</group>"
    return CDXMLDocument.from_string("<CDXML><page>" + body + "</page></CDXML>")


@pytest.mark.parametrize("kind", ["group", "nested", "subgroups", "fragments", "bonds"])
@pytest.mark.parametrize("mode", ["both", "single"])
@pytest.mark.parametrize("order", ["first", "last"])
def test_component_preview_must_not_change_export(kind, mode, order):
    def edit(preview):
        doc = drawing(kind)
        a, b, c = doc.get(1), doc.get(2), doc.get(3)
        handle = doc.geometry(a, b) if mode == "both" else doc.geometry(a)
        if order == "first":
            c.geometry.translate(40, 0)
        handle.relative_position = (5, 8)
        if order == "last":
            c.geometry.translate(40, 0)
        if preview:
            _ = (a if order == "first" else c).geometry.position
        saved = verify(doc)
        return handle.absolute_position, saved

    reference, expected = edit(False)
    observed, result = edit(True)
    assert astuple(observed) == pytest.approx(astuple(reference), abs=TOLERANCE)
    assert result == expected


@pytest.mark.parametrize("name", ["FigS27", "FigS31"])
@pytest.mark.parametrize("op", ["translate", "scale", "turn"])
@pytest.mark.parametrize("margin", [0, 20], ids=["original-margin", "extra-margin"])
def test_real_document_keeps_crop_after_edge_returns(name, op, margin):
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{name}.cdxml")
    edge = doc.get({"FigS27": 81930, "FigS31": 82246}[name])
    if margin:
        box = doc.root.bounding_box
        doc.root.bounding_box = replace(box, right=box.right + margin)
    first = snapshot(doc)
    for dx in (40, -40):
        edge.geometry.translate(dx, 0)
        _ = doc.root.bounding_box
    assert snapshot(doc) == first
    transform(doc.pages[0], "quarter" if op == "turn" else op)
    before = snapshot(doc)
    box = doc.root.bounding_box
    pos = edge.geometry.position
    dx, dy = (0, 40) if op == "turn" else (40, 0)
    edge.geometry.translate(dx, dy)
    _ = doc.root.bounding_box
    edge.geometry.translate(-dx, -dy)
    after = verify(doc)
    assert edge.geometry.position == pos
    left, right = (etree.fromstring(data[0].encode()) for data in (before, after))
    for tree in (left, right):
        tree.attrib.pop("BoundingBox")
    assert etree.tostring(left) == etree.tostring(right)
    assert astuple(doc.root.bounding_box) == pytest.approx(astuple(box), abs=TOLERANCE)
    assert before == after


@pytest.mark.parametrize("level", ["group", "fragment", "page"])
@pytest.mark.parametrize("content", ["visible", "empty", "hidden"])
def test_inverse_turn_restores_frame_even_when_no_ink(level, content):
    body = {
        "empty": "",
        "hidden": LINE.replace("<graphic", '<graphic Visible="no"'),
        "visible": LINE,
    }[content]
    doc, actor, frame = framed(level, body)
    first = snapshot(doc)
    box = frame.bounding_box
    for angle in (45, -45, 45, -45):
        actor.geometry.rotate(angle, origin=(0, 0))
    after = verify(doc)
    assert astuple(frame.bounding_box) == pytest.approx(astuple(box), abs=TOLERANCE)
    assert first[1] == after[1]
