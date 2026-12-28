"""A rotation cannot change the displayed radius of a circle at a decimal tie."""

from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Component


def _radii(svg):
    (ellipse,) = ET.fromstring(svg).iterfind(".//{*}ellipse")
    return ellipse.get("rx"), ellipse.get("ry")


@pytest.mark.parametrize("turn", [0, 15, 21, 45, 63, 90])
def test_radius_survives_three_scales_and_a_rotated_rebuild(turn):
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 160">'
        '<graphic id="6" GraphicType="Oval" BoundingBox="18 18 28 28"/></page></CDXML>',
        unit="pt",
    )
    (circle,) = board.find(Component)
    circle.rotate(turn)
    for _ in range(3):
        circle.scale(1.07)
        board.flush()
    # 5 * 1.07³ = 6.125215 exactly. The last retained digit rounds to even.
    expected = str(round(Decimal(5) * Decimal("1.07") ** 3, 5))
    reopened = Canvas.from_string(board.to_cdxml(), unit="pt")
    for state in board.layout(), board.rebuild(), reopened.layout(), reopened.rebuild():
        assert _radii(state.to_svg()) == (expected, expected)


@pytest.mark.parametrize(
    "radius,expected",
    [
        ("6.125205", "6.1252"),
        ("6.125215", "6.12522"),
        ("6.125205000005", "6.12521"),
        ("6.125214999995", "6.12521"),
    ],
)
def test_rotated_axes_respect_decimal_ties_and_real_offsets(radius, expected):
    r = Decimal(radius)
    x, y = r * 3 / 5, r * 4 / 5
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1" BoundingBox="-20 -20 20 20">'
        '<graphic id="2" GraphicType="Oval" BoundingBox="-6.13 -6.13 6.13 6.13" '
        f'Center3D="0 0 0" MajorAxisEnd3D="{x} {y} 0" MinorAxisEnd3D="-{y} {x} 0"/>'
        "</page></CDXML>"
    )
    before = doc.to_string()
    assert _radii(doc.to_svg()) == (expected, expected)
    assert doc.to_string() == before
