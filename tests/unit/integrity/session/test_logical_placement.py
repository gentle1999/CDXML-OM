"""Observation must not turn rounded native positions into subsequent logical inputs."""

from xml.etree.ElementTree import fromstring

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Group, Rectangle

_FIELDS = {"p", "BoundingBox", "Head3D", "Tail3D", "Center3D", "MajorAxisEnd3D", "MinorAxisEnd3D"}


def _geometry(board):
    # Compare the numbers exactly, independently of spelling and object numbering.
    drawing = fromstring(board.to_cdxml())
    rows = [
        (element.tag, key, tuple(map(float, element.attrib[key].split())))
        for element in drawing.iter()
        for key in sorted(_FIELDS.intersection(element.attrib))
    ]
    assert rows
    return rows, svg_without_cdxml_ids(board.to_svg())


def _scene(state):
    board = Canvas(unit="cm")
    group = board.add_page(width=55, height=52).group(at=(3.077, 2.516))
    group.line((2.873, 3.417), (5.287, 8.211)).pattern = "wavy"
    group.arrow((1.972, 4.165), (6.885, 4.437), sweep=32)
    group.rectangle(at=(4.743, 5.797), size=(3.723, 1.411))
    group.text("B", at=(3.315, 6.273))
    if state == "open":
        board = Canvas.from_string(board.to_cdxml(), unit="cm")
        (group,) = board.find(Group)
    elif state == "ready":
        board.layout()
    return board, group


def _shift(state, index, resize, preview):
    board, group = _scene(state)
    part = group if index == "group" else group.children[index]
    snapshots = []
    with board.transaction() as tx:
        for step, delta in enumerate(((1.117, 1.843), (1.105, 2.601), (3.995, 2.261))):
            part.translate(*delta)
            if step == resize:
                if isinstance(part, Rectangle):
                    part.size = (5.407, 3.739)
                else:
                    x, y = part.end
                    part.end = (x + 1.117, y - 0.033)
            if preview:
                staged = tx.flush()
                snapshots.append((staged, staged.to_cdxml()))
    for view, original in snapshots:
        assert view.to_cdxml() == original
    return _geometry(board)


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("index", [0, 1, 2, 3, "group"])
def test_repeated_fractional_shifts_project_the_final_logical_pose(state, index):
    assert _shift(state, index, None, True) == _shift(state, index, None, False)


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("resize", [0, 2])
def test_endpoint_or_size_and_translation_share_one_target(state, index, resize):
    assert _shift(state, index, resize, True) == _shift(state, index, resize, False)


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("index", [0, 1, 2, 3])
@pytest.mark.parametrize("first", ["parent", "child", "both"])
def test_staged_rotation_never_becomes_the_baseline_for_a_later_shift(state, index, first):
    def draw(preview):
        board, group = _scene(state)
        part = group.children[index]
        with board.transaction() as tx:
            if first in {"child", "both"}:
                part.translate(0.238, 1.105)
            if first in {"parent", "both"}:
                group.rotate(-45)
            else:
                part.rotate(15)
            if preview:
                tx.flush()
                board.to_svg()
            part.translate(0.17, 0.34)
        return _geometry(board)

    assert draw(True) == draw(False)


@pytest.mark.parametrize(
    "extra, expected",
    [
        ("", {}),
        ('Center3D="3 2 7"', {"Center3D": "6 6 7"}),
        (
            'Center3D="3 2 7" MajorAxisEnd3D="7 2 6"',
            {"Center3D": "6 6 7", "MajorAxisEnd3D": "10 6 6"},
        ),
        ('Head3D="5 5 2"', {"Head3D": "8 9 2"}),
    ],
)
def test_drag_preserves_partial_or_inactive_rectangle_handles(extra, expected):
    xml = (
        '<CDXML><page id="1" BoundingBox="0 0 200 200">'
        '<graphic id="5" GraphicType="Rectangle" BoundingBox="20 50 70 90" '
        f"{extra}/></page></CDXML>"
    )
    board = Canvas.from_string(xml, unit="pt")
    (rectangle,) = board.find(Rectangle)
    with board.transaction() as tx:
        rectangle.translate(1, 1)
        tx.flush()
        rectangle.translate(2, 3)
    graphic = fromstring(board.to_cdxml()).find(".//graphic")
    assert graphic is not None
    assert {key: value for key, value in graphic.attrib.items() if key in _FIELDS} == {
        "BoundingBox": "23 54 73 94",
        **expected,
    }
