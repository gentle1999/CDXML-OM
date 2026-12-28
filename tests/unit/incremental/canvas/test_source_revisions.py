"""A private preview cannot convert inherited values to explicit document data."""

from xml.etree.ElementTree import fromstring

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Group, Rectangle

FRAMES = (
    "",
    'Center3D="62 58 11"',
    'Center3D="62 58 11" MajorAxisEnd3D="100 58 2" MinorAxisEnd3D="62 65 1"',
)


def imported(frame="", *, precise=False):
    right = "100.12345678901237" if precise else "100"
    return Canvas.from_string(
        f'<CDXML LineWidth="0.80"><page id="1" Width="500" Height="300">'
        f'<group id="2" BoundingBox="20 42 105 69">'
        f'<graphic id="3" GraphicType="Rectangle" BoundingBox="24 51 {right} 65" '
        f'CustomHint="preserve" {frame}/></group></page>'
        '<page id="4" Width="500" Height="300"><graphic id="5" GraphicType="Line" '
        'BoundingBox="201 30 121 30"/></page></CDXML>',
        unit="pt",
    )


def physical(board):
    xml = fromstring(board.to_cdxml())
    group = xml.find(".//group")
    box = group.find("graphic")
    assert box.get("CustomHint") == "preserve"
    return {**box.attrib, "group": group.get("BoundingBox")}


def same_fields(expected, actual):
    assert actual.keys() == expected.keys()
    for key in expected:
        if key.endswith("3D") or key in ("group", "BoundingBox", "LineWidth"):
            assert tuple(map(float, actual[key].split())) == pytest.approx(
                tuple(map(float, expected[key].split())), abs=1e-9, rel=0
            ), key
        else:
            assert actual[key] == expected[key], key


def sequence(frame, ops, reads, nested, precise):
    board = imported(frame, precise=precise)
    group = board.find(Group)[0]
    shape = board.find(Rectangle)[0]
    size, width = shape.size, shape.stroke_width
    views = []
    with board.transaction() as tx:
        for index, op in enumerate(ops):
            if op == "a":
                shape.translate(4, 3)
            elif op == "b":
                shape.translate(8, -2)
            elif op == "g":
                group.translate(5, 6)
            elif op == "G":
                group.translate(-5, -6)
            elif op in "dD":
                group.rotate(15 if op == "d" else -15)
            elif op in "hH":
                group.scale(2 if op == "h" else 0.5)
            elif op in "tT":
                shape.rotate(25 if op == "t" else -25)
            elif op in "zZ":
                shape.scale(2 if op == "z" else 0.5)
            elif op in "wW":
                shape.stroke_width = 1.25 if op == "w" else width
            elif op in "fF":
                shape.filled = op == "f"
            elif op in "cC":
                shape.color = "red" if op == "c" else "black"
            elif op in "eE":
                shape.size = (79, 18) if op == "e" else size
            else:
                raise AssertionError(op)
            if nested and index == 2:
                branch = board.begin_nested()
                shape.size = (33, 8)
                shape.color = "blue"
                shape.stroke_width = 2
                held = branch.flush()
                views.append((held, held.to_cdxml(), held.to_svg()))
                branch.rollback()
            match reads[index % len(reads)]:
                case "f":
                    held = tx.flush()
                    views.append((held, held.to_cdxml(), held.to_svg()))
                case "r":
                    board.to_svg(page=2)
                case "s":
                    board.to_svg(page=1)
                case "c":
                    board.to_cdxml()
    for held, raw, image in views:
        assert held.to_cdxml() == raw
        assert held.to_svg() == image
    result = svg_without_cdxml_ids(board.to_svg())
    assert result == svg_without_cdxml_ids(Canvas.from_string(board.to_cdxml()).to_svg())
    return result, physical(board)


@pytest.mark.parametrize("frame", FRAMES)
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize(
    "ops,reads,precise",
    [
        ("aebEab", "f", False),
        ("geabEG", "rrsfc", True),
        ("aewWbe", "f", False),
        ("awbfFea", "f", False),
        ("aecCEb", "rrsfc", False),
        ("gazbZG", "f", False),
        ("ahebaH", "f", False),
        ("gtabT", "f", False),
        ("gdaDbGeE", "f", False),
        ("gdaDbGeE", "rrsfc", True),
    ],
)
def test_component_revert_preserves_surviving_controls(frame, ops, reads, nested, precise):
    expected, original = sequence(frame, ops, "-", False, precise)
    rendered, fields = sequence(frame, ops, reads, nested, precise)
    assert rendered == expected
    same_fields(original, fields)
