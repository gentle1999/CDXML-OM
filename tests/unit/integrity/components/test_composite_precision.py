"""Equivalent composite geometry must survive a retained or a rebuilt layout."""

from lxml import etree
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, sub


def _svg(drawing):
    return svg_without_cdxml_ids(drawing.to_svg())


def test_caption_stack_crossing_a_half_step_has_one_svg_representation():
    board = Canvas(unit="pt")
    group = board.add_page(width=700, height=520).group(at=(130, 95))
    arrow = group.equilibrium_arrow(at=(100, 80), length=75)
    arrow.label("HCl", gap=4)
    arrow.label("H", sub("2"), "O", gap=2)
    board.layout()
    group.scale(1.27)
    group.scale(1.27)
    board.layout()
    group.translate(4, -5)
    drawing = board.layout()
    assert _svg(drawing) == _svg(board.rebuild())
    assert _svg(drawing) == _svg(Canvas.from_string(drawing.to_cdxml()).rebuild())


def test_transformed_table_paints_each_shared_border_once():
    (path,) = FIXTURES.rglob("table-draft.cdxml")
    board = Canvas.from_file(path, unit="pt")
    table = board.get(14630)
    table.rotate(90, origin=(20, 70))
    table.scale(1.2)
    table.translate(2, 3)
    drawing = board.layout()
    svg = _svg(drawing)
    rows = etree.fromstring(svg.encode()).findall(".//{*}line")
    edges = [tuple(row.get(key) for key in ("x1", "y1", "x2", "y2")) for row in rows]
    assert len(edges) == len(set(edges)) == 12
    assert svg == _svg(board.rebuild())
    assert svg == _svg(Canvas.from_string(drawing.to_cdxml()).rebuild())
