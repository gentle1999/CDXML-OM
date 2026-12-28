"""Reading a subset of native controls must preserve the ordered document and SVG."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Point2D, Point3D

CELLS = (
    "<CDXML><page><table>"
    '<page id="4" BoundsInParent="30 15 130 115"><fragment id="6"><n id="1" p="75 75"/>'
    "</fragment></page>"
    '<page id="10" BoundsInParent="150 15 250 115"><fragment><n id="11" p="25 25"/>'
    "</fragment></page></table></page></CDXML>"
)


def cells(read, *, trail=True, warm=False, kind="turn", field="bounds_in_parent"):
    xml = CELLS if field == "bounds_in_parent" else CELLS.replace("BoundsInParent", "BoundingBox")
    document = CDXMLDocument.from_string(xml)
    if warm:
        document.to_svg(strict=True)
    first, last = document.get(1), document.get(11)
    setattr(document.get(4), field, (50, 15, 150, 115))
    if read == "ordered":
        document.flush()
    pair = document.geometry(first, last)
    if kind == "turn":
        pair.rotate(90)
    elif kind == "zoom":
        pair.scale(0.5)
    elif kind == "drag":
        pair.translate(4, -2)
    if read == "ordered":
        document.flush()
    if trail:
        first.geometry.translate(1, 2)
    observed = None
    if read == "field":
        observed = first.position
    elif read == "anchor":
        observed = first.geometry.position
    elif read == "absolute":
        observed = first.geometry.absolute_position
    elif read == "evict":
        observed = first.position
        document.clear_geometry_cache()
    document.flush()
    return document, observed


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("turn", Point2D(75, 25)),
        ("zoom", Point2D(87.5, 62.5)),
        ("drag", Point2D(79, 73)),
    ],
)
@pytest.mark.parametrize("field", ["bounds_in_parent", "bounding_box"])
def test_pair_read_uses_the_prior_cell_placement(kind, expected, field):
    # World points are (125,90) and (175,40), so the common pivot is (150,65).
    doc, observed = cells("field", trail=False, kind=kind, field=field)
    assert doc.get(1).position == expected
    assert observed == expected


@pytest.mark.parametrize("read", ["none", "absolute", "field", "anchor", "evict"])
@pytest.mark.parametrize("warm", [False, True])
def test_partial_point_query_does_not_change_the_next_motion_or_its_export(read, warm):
    baseline, _ = cells("ordered", warm=warm)
    assert baseline.get(1).position == Point2D(76, 27)
    assert baseline.get(11).position == Point2D(25, 75)
    actual, _ = cells(read, warm=warm)
    assert not actual.validate().errors
    saved = actual.to_string()
    svg = actual.to_svg(strict=True)
    assert CDXMLDocument.from_string(saved).to_svg(strict=True) == svg
    assert (actual.get(1).position, saved, svg) == (
        baseline.get(1).position,
        baseline.to_string(),
        baseline.to_svg(strict=True),
    )


def legacy(*, kind="spatial", action="endpoint", warm=False):
    storage = {
        "handles": ' BoundingBox="80 40 40 40"',
        "spatial": ' Head3D="80 40 2" Tail3D="40 40 3"',
        "framed": ' Head3D="80 40 2" Tail3D="40 40 3" BoundingBox="40 39.7 80 40.3"',
        "distinct": ' Head3D="70 40 2" Tail3D="40 40 3"',
    }[kind]
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="1" GraphicType="Line" SupersededBy="2"{storage}/>'
        '<arrow id="2" Head3D="80 40 2" Tail3D="40 40 3"/></page></CDXML>'
    )
    assert not doc.validate().errors
    if warm:
        doc.to_svg(strict=True)
    shaft = doc.get(2)
    if action == "endpoint":
        shaft.geometry.head = (82, 44)
    elif action == "translate":
        shaft.geometry.translate(2, 4)
    elif action == "assign":
        shaft.head_3d = (82, 44, 2)
    return doc


@pytest.mark.parametrize("kind", ["spatial", "framed", "handles", "distinct"])
@pytest.mark.parametrize("action", ["endpoint", "translate", "assign"])
def test_companion_head_is_current_even_when_it_uses_explicit_3d_endpoints(kind, action):
    doc = legacy(kind=kind, action=action)
    follower = doc.get(1)
    observed = follower.geometry.head
    doc.flush()
    expected = Point2D(70, 40) if kind == "distinct" else Point2D(82, 44)
    assert follower.geometry.head == expected
    assert observed == expected


def test_explicit_companion_field_and_its_preserved_depth_are_current():
    doc = legacy(warm=True)
    observed = doc.get(1).head_3d
    doc.flush()
    assert doc.get(1).head_3d == Point3D(82, 44, 2)
    assert observed == doc.get(1).head_3d


@pytest.mark.parametrize("host", ["groups", "cell", "separate"])
@pytest.mark.parametrize("coincide", [False, True])
def test_companion_control_links_follow_the_sheet_and_each_intermediate_shaft(host, coincide):
    def edit(stepped):
        start = 70 if coincide else 80
        old = (
            f'<graphic id="1" GraphicType="Line" SupersededBy="2" Head3D="{start} 40 2" '
            'Tail3D="40 40 3"/>'
        )
        new = '<arrow id="2" Head3D="80 40 2" Tail3D="40 40 3"/>'
        if host == "groups":
            body = f"<group>{old}</group><group>{new}</group>"
        elif host == "cell":
            body = f'<table><page BoundsInParent="20 20 220 220">{old}{new}</page></table>'
        else:
            body = old + "</page><page>" + new
        doc = CDXMLDocument.from_string(f"<CDXML><page>{body}</page></CDXML>")
        doc.to_svg(strict=True)
        if coincide:
            doc.get(2).geometry.head = (70, 40)
            if stepped:
                doc.flush()
        doc.get(2).geometry.head = (82, 44)
        if stepped:
            doc.flush()
        return doc

    doc, expected = edit(False), edit(True)
    active = host != "separate"
    target = Point2D(82, 44) if active else Point2D(70 if coincide else 80, 40)
    assert doc.get(1).geometry.head == expected.get(1).geometry.head == target
    assert doc.layout_pending is not active
    assert doc.to_string() == expected.to_string()
    for number in range(1, len(doc.pages) + 1):
        assert doc.to_svg(page=number, strict=True) == expected.to_svg(page=number, strict=True)


@pytest.mark.parametrize("old", [None, 1.5e17])
@pytest.mark.parametrize("kind", ["turn", "scale", "position"])
def test_a_shared_outer_cell_is_irrelevant_to_inner_pivots(old, kind):
    initial = "" if old is None else f' BoundsInParent="{old} {old} {old + 300} {old + 200}"'
    inner = CELLS.removeprefix("<CDXML><page>").removesuffix("</page></CDXML>")
    source = f'<CDXML><page><table><page id="30"{initial}>{inner}</page></table></page></CDXML>'

    def edit(stepped):
        doc = CDXMLDocument.from_string(source)
        first = doc.get(1)
        doc.get(30).bounds_in_parent = (20, 30, 320, 230)
        doc.get(4).bounds_in_parent = (50, 15, 150, 115)
        if stepped:
            doc.flush()
        pair = doc.geometry(first, doc.get(11))
        if kind == "turn":
            pair.rotate(90)
        elif kind == "scale":
            pair.scale(0.5)
        else:
            pair.position = (155, 60)
        if stepped:
            doc.flush()
        first.geometry.translate(1, 2)
        if stepped:
            doc.flush()
        observed = first.position
        if not stepped:
            assert doc.layout_pending
        doc.flush()
        assert first.position == observed
        return observed, doc.to_string(), doc.to_svg(strict=True)

    actual = edit(False)
    assert actual == edit(True)
    assert (
        actual[0]
        == {
            "turn": Point2D(76, 27),
            "scale": Point2D(88.5, 64.5),
            "position": Point2D(81, 72),
        }[kind]
    )


@pytest.mark.parametrize("old", [None, 1.5e17])
def test_relative_placement_cannot_read_a_stale_outer_cell_translation(old):
    def edit(stepped):
        doc = CDXMLDocument.from_string(CELLS)
        doc.get(6).geometry.set_local_origin((15, 18))
        cell = doc.get(4)
        cell.bounds_in_parent = None if old is None else (old, old, old + 100, old + 100)
        doc.flush()
        cell.bounds_in_parent = (30, 15, 130, 115)
        doc.get(11).geometry.translate(1, 1)
        if stepped:
            doc.flush()
        first = doc.get(1)
        first.geometry.relative_position = (9, 12)
        first.geometry.translate(1, 1)
        assert first.position == Point2D(25, 31)
        assert first.geometry.relative_position == Point2D(10, 13)
        assert first.geometry.absolute_position == Point2D(55, 46)
        return doc.to_string(), doc.to_svg(strict=True)

    assert edit(False) == edit(True)
