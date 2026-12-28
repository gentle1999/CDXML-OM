"""A preview or a rigid turn must not change the number of marks on a stroke."""

from __future__ import annotations

from math import inf, nextafter

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Group
from cdxml_om.geometry import primitives


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize(
    "tie,step",
    [(20, 2.49), (81.5, 1 / 20), (-32768, 1 / 65536), (32768, 1 / 65536)],
)
def test_grid_ties_use_an_absolute_point_tolerance(tie, step, sign):
    exact = tie * step
    limit = exact + sign * 1e-11
    inside = nextafter(limit, exact)
    outside = nextafter(limit, sign * inf)
    assert primitives.grid_units(inside, step) == tie
    assert primitives.grid_units(outside, step) == outside / step != tie


def _plot(shape, length, kind, read):
    board = Canvas(unit="pt")
    group = board.add_page(width=400, height=300).group(at=(45, 120))
    if shape in ("line", "arrow"):
        draw = group.line if shape == "line" else group.arrow
        item = draw((25, 60), (25 + length, 60))
        item.pattern = "wavy"
    else:
        item = group.molecule(at=(25, 60))
        a = item.atom("C", at=(0, 0))
        b = item.atom("C", at=(length, 0))
        item.bond(a, b, style=shape)

    if kind == "open":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        group = board.find(Group)[0]
        item = group.children[0]
    elif kind == "ready":
        board.layout()

    with board.transaction() as tx:
        if kind != "new":
            item.translate(3, 1)
        group.rotate(15 if kind == "new" else -45)
        if read == "flush":
            tx.flush()
        elif read == "svg":
            board.to_svg()
        elif read == "xml":
            board.to_cdxml()
        delta = (3, 2) if kind == "new" else (6, -1)
        item.translate(*delta)
    return board


@pytest.mark.parametrize(
    "shape,length,kind,mark,count",
    [
        ("line", 49.8, "new", " Q ", 20),
        ("arrow", 49.8, "new", " Q ", 20),
        ("line", 49.8, "ready", " Q ", 20),
        ("arrow", 49.8, "open", " Q ", 20),
        ("hash", 50.4, "new", "<line ", 21),
        ("hashed-wedge", 50.4, "new", "<path ", 21),
        ("wavy-wedge", 40.2, "new", " Q ", 20),
    ],
)
def test_whole_periods_survive_preview_rebuild_and_reopen(shape, length, kind, mark, count):
    images = set()
    for read in (None, "flush", "svg", "xml"):
        board = _plot(shape, length, kind, read)
        for view in (board, board.rebuild(), Canvas.from_string(board.to_cdxml())):
            svg = svg_without_cdxml_ids(view.to_svg())
            assert svg.count(mark) == count
            images.add(svg)
    assert len(images) == 1


@pytest.mark.parametrize(
    "delta,waves,bars",
    [(-1e-9, 20, 20), (-1e-12, 20, 21), (0, 20, 21), (1e-12, 20, 21), (1e-9, 21, 21)],
)
def test_ceil_and_truncation_keep_opposite_sides_of_the_same_boundary(delta, waves, bars):
    wave = _plot("line", 49.8 + delta, "new", "flush")
    hashes = _plot("hash", 50.4 + delta, "new", None)
    assert wave.to_svg().count(" Q ") == waves
    assert hashes.to_svg().count("<line ") == bars


def _turn(content, angle):
    canvas = Canvas.from_string(
        '<CDXML LineWidth="0.6" HashSpacing="2.5"><page Width="400" Height="300">'
        f'<group id="1">{content}</group></page></CDXML>',
        unit="pt",
    )
    with canvas.transaction():
        canvas.find(Group)[0].rotate(angle)
    return canvas.to_svg()


@pytest.mark.parametrize("angle", [0, 30, 80])
@pytest.mark.parametrize("delta,dash", [(-1e-9, "3.71429"), (0, "2.88889"), (1e-9, "2.88889")])
def test_dashed_bond_keeps_native_fixed_point_truncation_at_a_whole_gap(angle, delta, dash):
    svg = _turn(
        f'<fragment><n id="2" p="70 180"/><n id="3" p="{96 + delta} 180"/>'
        '<b id="4" B="2" E="3" Display="Dash"/></fragment>',
        angle,
    )
    assert f'stroke-dasharray="{dash} {dash}"' in svg


@pytest.mark.parametrize("angle", [0, 15, 45])
@pytest.mark.parametrize(
    "length,radius",
    [(9.05625, "4.24"), (9.16875 - 1e-9, "4.29"), (9.16875, "4.34"), (9.16875 + 1e-9, "4.34")],
)
def test_charge_radius_keeps_round_to_even_at_half_a_twip(angle, length, radius):
    svg = _turn(
        '<graphic id="2" GraphicType="Symbol" SymbolType="CircleMinus" '
        f'BoundingBox="10 20 {10 + length} 20"/>',
        angle,
    )
    assert f' r="{radius}"' in svg
