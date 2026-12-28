"""Preview boundaries must never supply the input to a later placement."""

from math import inf, nextafter

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Canvas, Group, Rectangle, Stroke


def _drawing(board):
    raw = board.to_cdxml()
    root = etree.fromstring(raw.encode())
    fields = [
        (item.tag, {k: v for k, v in item.attrib.items() if k != "id"})
        for item in root.iter()
        if item.tag in {"group", "graphic", "arrow", "t", "s", "annotation"}
    ]
    svg = ink(board.to_svg())
    assert ink(board.rebuild().to_svg()) == svg
    assert ink(Canvas.from_string(raw).to_svg()) == svg
    return fields, svg


def _compare(build):
    def draw(mode):
        board = Canvas(unit="pt")
        steps = build(board)
        # Set up published inputs before starting the private edit interval.
        board = next(steps)
        snapshots = []
        with board.transaction() as tx:
            for _ in steps:
                if mode == "flush":
                    result = tx.flush()
                    assert result is tx.flush()
                    snapshots.append((result, result.to_cdxml()))
                elif mode == "svg":
                    board.to_svg()
        assert all(previous.to_cdxml() == xml for previous, xml in snapshots)
        return _drawing(board)

    direct = draw("direct")
    assert draw("flush") == direct
    assert draw("svg") == direct


@pytest.mark.parametrize("kind", ["arrow", "line", "straight", "rectangle"])
@pytest.mark.parametrize("origin", ["added", "ready", "reopened"])
def test_endpoints_use_the_final_axes_after_a_temporary_turn(kind, origin):
    def add(group):
        if kind == "rectangle":
            return group.rectangle(at=(24, 51), size=(76, 14), radius=2)
        if kind == "line":
            return group.line((24, 51), (100, 51))
        return group.arrow((24, 51), (100, 51), sweep=35 if kind == "arrow" else 0)

    def build(board):
        parent = board.add_page(width=490, height=320).group(at=(80, 72))
        item = None if origin == "added" else add(parent)
        board.layout()
        if origin == "reopened":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (parent,) = board.find(Group)
            (item,) = parent.children
        yield board
        if item is None:
            item = add(parent)
            parent.translate(5, 6)
            yield
        item.rotate(25)
        yield
        item.translate(4, 3)
        yield
        if kind == "rectangle":
            item.size = (79, 18)
        else:
            item.end = (98, 48)
        yield
        item.translate(8, -2)
        yield
        item.rotate(-25)
        yield
        if origin == "added":
            parent.translate(-5, -6)

    _compare(build)


@pytest.mark.parametrize("kind", ["box", "arrow", "label"])
@pytest.mark.parametrize("reopen", [False, True])
def test_frame_translation_carries_only_the_surviving_angular_targets(kind, reopen):
    def build(board):
        group = board.add_page(width=320, height=260).group(at=(15, 16))
        driver = group.line((20, 15), (89, 15))
        if kind == "box":
            group.rectangle(at=(26, 93), size=(67, 25), radius=3)
        elif kind == "arrow":
            group.arrow((25, 60), (85, 60), sweep=35)
        else:
            group.text("test", at=(34, 152), size=13)
        if reopen:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (group,) = board.find(Group)
            driver = group.children[0]
        board.layout()
        yield board
        driver.scale(0.8)
        yield
        group.rotate(15)
        yield
        group.rotate(180)
        yield
        driver.end = (100, 18)
        yield
        group.translate(5, 0)

    _compare(build)


def test_cancelling_direct_controls_preserves_the_parent_only_translation():
    def build(board):
        group = board.add_page(width=490, height=320).group(at=(80, 72))
        box = group.rectangle(at=(24, 51), size=(76, 14), radius=2)
        group.rotate(23)
        group.scale(1.125)
        box.rotate(-19)
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (group,) = board.find(Group)
        (box,) = board.find(Rectangle)
        yield board
        start, size, width = box.position, box.size, box.stroke_width
        group.translate(5, 6)
        yield
        box.translate(4, 3)
        yield
        box.move_to((33, 77))
        yield
        box.move_to(start)
        yield
        box.size = (79, 18)
        yield
        box.size = size
        yield
        box.stroke_width = 1.25
        yield
        box.stroke_width = width

    _compare(build)


@pytest.mark.parametrize("kind", ["arc", "arrow"])
def test_exact_circular_handles_are_derived_but_an_independent_axis_survives(kind):
    board = Canvas(unit="pt")
    page = board.add_page(width=300, height=180)
    draw = page.arc if kind == "arc" else page.arrow
    shaft = draw((55, 140), (75, 130), sweep=120)
    xml = board.to_cdxml()
    reloaded = Canvas.from_string(xml, unit="pt")
    (copy,) = reloaded.find(Stroke)
    assert copy.guide is None
    for item in (shaft, copy):
        item.rotate(37)
        item.scale(1.3)
    assert _drawing(board) == _drawing(reloaded)

    root = etree.fromstring(xml.encode())
    arrow = root.find(".//arrow")
    xyz = arrow.get("MajorAxisEnd3D").split()
    xyz[0] = repr(nextafter(float(xyz[0]), inf))
    arrow.set("MajorAxisEnd3D", " ".join(xyz))
    adjusted = Canvas.from_string(etree.tostring(root), unit="pt")
    (copy,) = adjusted.find(Stroke)
    assert copy.guide is not None
    assert etree.fromstring(adjusted.to_cdxml().encode()).find(".//arrow").get(
        "MajorAxisEnd3D"
    ) == " ".join(xyz)


@pytest.mark.parametrize(
    "frame",
    [
        'BoundingBox="24 51 100 65"',
        'BoundingBox="100 51 24 65" Center3D="62 58 11" LineType="Bold" BoldWidth="4.1"',
    ],
)
@pytest.mark.parametrize("operation", ["resize", "turn", "scale", "drag"])
def test_a_parent_turn_still_owns_the_axes_after_a_child_cancels_its_edit(frame, operation):
    source = (
        '<CDXML LineWidth="0.80"><page id="1" Width="500" Height="300">'
        '<group id="2" BoundingBox="20 42 105 69">'
        f'<graphic id="3" GraphicType="Rectangle" {frame}/></group></page></CDXML>'
    )

    def build(_):
        board = Canvas.from_string(source, unit="pt")
        group, box = board.get(2), board.get(3)
        start, size = box.position, box.size
        yield board
        group.rotate(15)
        yield
        if operation == "turn":
            box.rotate(25)
            yield
            box.rotate(-25)
        if operation == "scale":
            box.scale(2)
            yield
            box.scale(0.5)
        if operation == "drag":
            box.move_to((33, 77))
            yield
            box.move_to(start)
        box.size = (79, 18)
        yield
        box.translate(4, 3)
        yield
        box.size = size
        yield
        box.move_to(start)

    _compare(build)


@pytest.mark.parametrize("kind", ["box", "arrow"])
@pytest.mark.parametrize("changed_pen", [False, True])
def test_an_authored_rotation_survives_ancestor_drags_and_a_temporary_local_pose(kind, changed_pen):
    def build(board):
        parent = board.add_page(width=490, height=320).group(at=(80, 72))
        item = (
            parent.rectangle(at=(24, 51), size=(76, 14), radius=2)
            if kind == "box"
            else parent.arrow((24, 51), (100, 51), sweep=35)
        )
        parent.rotate(23)
        parent.scale(1.125)
        item.rotate(-19)
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (parent,) = board.find(Group)
        (item,) = parent.children
        start = item.position
        yield board
        parent.translate(5, 6)
        yield
        parent.translate(5, 6)
        yield
        item.move_to((33, 77))
        yield
        parent.translate(5, 6)
        yield
        item.rotate(25)
        yield
        if changed_pen:
            item.stroke_width = 1.25
            yield
        item.rotate(-25)
        yield
        item.move_to(start)
        yield
        parent.translate(-5, -6)

    _compare(build)
