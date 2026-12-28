"""The submitted driver path governs native edits, observation and replay."""

import pytest
from tests.unit.integrity.components.test_component_follow import _SOURCE, _link
from tests.unit.integrity.ids.test_marker_links import SOURCE
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.canvas import Canvas


def _chain():
    board = Canvas.from_string(_SOURCE, unit="pt")
    _link(board)
    return board


def _points(doc):
    return [(p.x, p.y) for key in (3, 4, 6, 7, 8) if (p := doc.get(key).geometry.position)]


@pytest.mark.parametrize("key", [3, 6, 7, 11, 12])
@pytest.mark.parametrize("method", ["translate", "rotate", "scale", "position"])
def test_gestures_match_the_same_linked_canvas_without_double_moving_storage(key, method):
    board = _chain()
    document = board.to_document()
    native = document.get(key).geometry
    item = board.get(key)
    if method == "position":
        item.page_position = native.position = (36, 42)
    elif method == "translate":
        native.translate(5, 8)
        item.translate(5, 8)
    else:
        amount = 30 if method == "rotate" else 1.1
        getattr(native, method)(amount, origin=(0, 0))
        getattr(item, method)(amount, origin=item.parent.from_page((0, 0)))
    expected = board.to_document()
    for actual, projected in zip(_points(document), _points(expected), strict=True):
        assert actual == pytest.approx(projected)
    if key == 11 and method == "scale":
        # This source has no authored group axes. The native API leaves its bond
        # pen inherited. Match that explicit style policy before comparing ink.
        assert document.get(5).line_width is None
        assert expected.get(5).line_width == pytest.approx(0.66)
        document.get(5).line_width = expected.get(5).line_width
    svg = svg_without_cdxml_ids(board.to_svg())
    assert svg_without_cdxml_ids(document.to_svg(frame="page", padding=0, strict=True)) == svg
    document.clear_geometry_cache()
    reopened = Canvas.from_string(document.to_string(), unit="pt")
    assert svg_without_cdxml_ids(reopened.to_svg()) == svg


@pytest.mark.parametrize("read", ["deferred", "position", "svg", "flush", "clear"])
@pytest.mark.parametrize("driver", ["node", "atom-field", "bond-tail", "box", "component"])
def test_point_edit_and_rollback_move_only_the_right_descendants(driver, read):
    document = _chain().to_document()
    original = document.to_string()
    document.begin()
    if driver == "node":
        document.get(3).geometry.position = (11, 64)
    elif driver == "atom-field":
        document.get(3).position = (11, 64)
    elif driver == "bond-tail":
        document.get(5).geometry.tail = (11, 64)
    elif driver == "box":
        document.get(6).bounding_box = (19, 22, 29, 32)
    else:
        document.get(6).geometry.position = (24, 27)
    if read == "position":
        # Read a distant leaf before observing either of its drivers.
        assert document.get(7).geometry.position.x == 63
    elif read == "flush":
        document.flush()
    elif read == "svg":
        document.to_svg()
    elif read == "clear":
        document.clear_geometry_cache()
    document.get(5).geometry.head = (31, 70)
    root = (10, 60) if driver in ("box", "component") else (11, 64)
    assert _points(document) == [root, (31, 70), (24, 27), (63, 29), (21.5, 97.5)]
    document.flush()
    assert _points(CDXMLDocument.from_string(document.to_string())) == _points(document)
    document.rollback()
    assert document.to_string() == original
    document.get(3).geometry.translate(1, 4)
    assert _points(document) == [(11, 64), (30, 60), (24, 27), (63, 29), (21.5, 97.5)]


@pytest.mark.parametrize(
    "change", ["retarget", "disable", "enable", "duplicate", "activate-duplicate", "delete", "raw"]
)
@pytest.mark.parametrize("warm", [True, False])
def test_motion_membership_is_captured_at_submission_and_invalidated_on_rebinding(change, warm):
    doc = CDXMLDocument.from_string(SOURCE)
    old, follower, marker, new = (doc.get(i) for i in (3, 4, 5, 6))
    if change == "enable":
        marker.keyword = "vendor"
    if change == "activate-duplicate":
        duplicate = follower.annotations.create(keyword="vendor", content="bad")
    old.geometry.translate(1, 0)
    start = 25 if change == "enable" else 26
    if warm:
        assert follower.geometry.position.x == start
    if change == "retarget":
        marker.content = "6"
    elif change == "disable":
        marker.keyword = "vendor"
    elif change == "enable":
        marker.keyword = "cdxml-om.follow"
    elif change == "duplicate":
        follower.annotations.create(keyword="cdxml-om.follow", content="3")
    elif change == "activate-duplicate":
        duplicate.keyword = "cdxml-om.follow"
    elif change == "raw":
        marker.raw_element.set("Content", "6")
        doc.reindex()
        old, follower, new = (doc.get(i) for i in (3, 4, 6))
    else:
        doc.delete(marker)
    old.geometry.translate(2, 0)
    new.geometry.translate(4, 0)
    expected = start + {"enable": 2, "retarget": 4, "raw": 4}.get(change, 0)
    assert follower.geometry.position.x == expected
    doc.clear_geometry_cache()
    assert CDXMLDocument.from_string(doc.to_string()).get(4).geometry.position.x == expected


@pytest.mark.parametrize("slot", ["p", "xyz", "p-then-xyz", "xyz-only-depth"])
def test_projected_anchor_uses_only_the_effective_two_dimensional_control(slot):
    source = SOURCE.replace(
        '<graphic id="3" GraphicType="Oval" BoundingBox="0 0 10 10"/>',
        '<fragment id="2"><n id="3" p="5 5" xyz="9 8 0"/></fragment>',
    )
    if slot in ("xyz", "xyz-only-depth"):
        source = source.replace(' p="5 5"', "")
    doc = CDXMLDocument.from_string(source)
    atom, follower = doc.get(3), doc.get(4)
    if slot == "p":
        atom.xyz = (13, 17, 1)
        assert follower.geometry.position.x == 25
        atom.position = (8, 10)
    elif slot == "p-then-xyz":
        atom.position = None
        atom.xyz = (8, 10, 5)
    elif slot == "xyz":
        atom.xyz = (12, 13, 2)
    else:
        atom.xyz = (9, 8, 5)
    expected = (25, 5) if slot == "xyz-only-depth" else (28, 10)
    point = follower.geometry.position
    assert (point.x, point.y) == expected


def test_cycle_from_source_is_inert_in_the_native_model():
    doc = CDXMLDocument.from_string(
        SOURCE.replace(
            'BoundingBox="0 0 10 10"/>',
            'BoundingBox="0 0 10 10"><annotation Keyword="cdxml-om.follow" Content="4"/></graphic>',
        ).replace(
            'BoundingBox="40 0 50 10"/>',
            'BoundingBox="40 0 50 10">'
            '<annotation Keyword="cdxml-om.follow" Content="3"/></graphic>',
        )
    )
    doc.get(3).geometry.translate(5, 0)
    assert doc.get(4).geometry.position.x == 25 and doc.get(6).geometry.position.x == 45


@pytest.mark.parametrize("method", ["translate", "position", "node", "fragment"])
def test_charge_and_explicit_followers_form_a_single_motion_path(method):
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 160">'
        '<fragment id="2"><n id="3" p="10 15" Element="11" NumHydrogens="0" Charge="1"/></fragment>'
        '<graphic id="4" BoundingBox="19 7 14 7" GraphicType="Symbol" SymbolType="Plus">'
        '<represent attribute="Charge" object="3"/></graphic>'
        '<graphic id="5" GraphicType="Oval" BoundingBox="24 39 32 44"/></page></CDXML>',
        unit="pt",
    )
    board.get(5).follow(board.get(4))
    doc = board.to_document()
    if method == "translate":
        doc.get(3).geometry.translate(7, 5)
    elif method == "position":
        doc.get(3).geometry.position = (17, 20)
    elif method == "node":
        doc.get(3).position = (17, 20)
    else:
        doc.get(2).geometry.translate(7, 5)
    board.get(3).translate(7, 5)
    assert doc.get(5).geometry.position.x == 35
    assert doc.to_string().count("cdxml-om.follow") == 1
    assert svg_without_cdxml_ids(doc.to_svg(frame="page", padding=0)) == svg_without_cdxml_ids(
        board.to_svg()
    )


@pytest.mark.parametrize("box", ["", 'BoundingBox="x 0 0 0"'])
def test_damaged_follower_does_not_block_the_driver_or_move_downstream_items(box):
    doc = CDXMLDocument.from_string(
        SOURCE.replace('BoundingBox="20 0 30 10"', box).replace(
            'BoundingBox="40 0 50 10"/>',
            'BoundingBox="40 0 50 10">'
            '<annotation Keyword="cdxml-om.follow" Content="4"/></graphic>',
        )
    )
    doc.get(3).geometry.translate(1, 0)
    assert doc.get(3).geometry.position.x == 6
    assert doc.get(6).geometry.position.x == 45
    assert "cdxml-om.follow" in doc.to_string()


@pytest.mark.parametrize("mode", ["curve", "curve-field", "arrow", "arrow-field", "label"])
def test_follow_a_partial_control_edit_without_treating_it_as_a_whole_body_motion(mode):
    element = {
        "curve": '<curve id="3" CurvePoints="0 0 10 0 20 0 30 0 40 0 50 0"/>',
        "arrow": '<arrow id="3" Tail3D="0 0 0" Head3D="10 10 0"/>',
        "label": '<t id="3" p="10 10"><s>A</s></t>',
    }[mode.split("-")[0]]
    doc = CDXMLDocument.from_string(
        SOURCE.replace('<graphic id="3" GraphicType="Oval" BoundingBox="0 0 10 10"/>', element)
    )
    driver = doc.get(3)
    if mode == "arrow":
        driver.geometry.head = (20, 14)
    elif mode == "arrow-field":
        driver.head_3d = (20, 14, 0)
    elif mode == "label":
        driver.position = (15, 12)
    else:
        points = [(5 + i * 10, 2) for i in range(6)]
        if mode == "curve":
            driver.geometry.points = points
        else:
            driver.curve_points = tuple(Point2D(*p) for p in points)
    point = doc.get(4).geometry.position
    assert (point.x, point.y) == (30, 7)
    if mode.startswith("arrow"):
        assert driver.geometry.tail.x == driver.geometry.tail.y == 0
    doc.clear_geometry_cache()
    assert doc.get(4).geometry.position == point
