"""Placement can remove a cancellation residual without rounding the whole drawing."""

import math
from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.geometry.primitives import Vec


def test_displacement_corrects_an_arithmetic_tie_in_both_directions():
    position = Vec(96.6, -12.75)
    offset = Vec(-40.1625, -0.2343749999999982)
    assert position.displaced(offset) == Vec(56.4375, -12.984375)


@pytest.mark.parametrize(
    ("value", "shift"),
    [
        (1e-12, 1e-12),
        (1.0, math.ulp(1.0)),
        (math.ulp(1.0), 1.0),
        (12.5, 1.000000003116),
        (56.43749999999999, 0.0),
        (0.0, -12.984374999999998),
    ],
)
def test_displacement_preserves_fine_edits_and_untouched_axes(value, shift):
    point = Vec(value, -value)
    movement = Vec(shift, -shift)
    assert point.displaced(movement) == point + movement


@pytest.mark.parametrize(
    "kind,box,goal",
    [
        ("line", "74.385 72.205 2.185 6.375", (29, 7)),
        ("rectangle", "102.905 54.865 7.875 -13.275", (23.009, 35)),
        ("nested", "33.155 51.715 3.515 -16.205", (27.004, 7)),
        ("arrow", "103.845 43.655 12.645 -12.685", (11.009, 0)),
        ("line", "91.635 49.125 -3.245 9.985", (28, 16)),
        ("nested", "91.015 70.565 -16.735 -26.635", (29.005, 71)),
    ],
)
def test_ink_rounding_ties_on_opposite_edges_do_not_skip_the_target(kind, box, goal):
    if kind == "arrow":
        x, y, u, v = box.split()
        item = f'<arrow id="3" Head3D="{x} {y} 0" Tail3D="{u} {v} 0"/>'
    else:
        shape = "Rectangle" if kind == "rectangle" else "Line"
        item = f'<graphic id="3" GraphicType="{shape}" BoundingBox="{box}"/>'
        if kind == "nested":
            item = f'<group id="4">{item}</group>'

    def run(preview):
        doc = CDXMLDocument.from_string(f'<CDXML><page><group id="1">{item}</group></page></CDXML>')
        source = doc.to_string()
        group = doc.get(1)
        if preview:
            tx = doc.begin()
            group.geometry.position = goal
            tx.flush()
            staged = doc.to_string()
            tx.rollback()
            assert doc.to_string() == source
        group.geometry.position = goal
        final = doc.to_string()
        if preview:
            assert final == staged
        for placed in (group, CDXMLDocument.from_string(final).get(1)):
            assert astuple(placed.geometry.position) == pytest.approx(goal, abs=0.005000001, rel=0)
        return final

    assert run(True) == run(False)
