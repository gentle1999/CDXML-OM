"""An automatic label inherits its node's ink, including after changing elements."""

from contextlib import nullcontext
from xml.etree import ElementTree as ET

import pytest

from cdxml_om.canvas import Canvas


def source(red, explicit, linked):
    root = 'LabelColor="2"' if red else ""
    node = 'color="0"' if explicit else ""
    reactant = (
        '<page BoundingBox="0 0 300 200"><scheme><step id="11" '
        'ReactionStepReactants="100" ReactionStepProducts="2"/></scheme>'
        '<fragment id="100"><n id="101" p="10 10"/><n id="102" p="50 10"/>'
        '<b id="103" B="101" E="102"/></fragment></page>'
    )
    return (
        f'<CDXML {root}><colortable><color r="1" g="0" b="0"/>'
        '<color r="0" g="0" b="1"/></colortable>'
        f'{reactant if linked else ""}<page id="1" BoundingBox="0 0 220 150">'
        f'<fragment id="2"><n id="3" p="45 65" {node}/></fragment></page></CDXML>'
    )


def label_color(svg):
    (glyph,) = ET.fromstring(svg).findall(".//{*}tspan")
    assert glyph.text == "N"
    return glyph.get("fill")


@pytest.mark.parametrize("red", [True, False])
@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("linked", [True, False])
@pytest.mark.parametrize("stage", ["none", "svg", "flush", "implicit-svg", "implicit-flush"])
def test_generated_label_tracks_the_node_color(red, explicit, linked, stage):
    board = Canvas.from_string(source(red, explicit, linked), unit="pt")
    atom = board.get(3)
    with nullcontext() if stage.startswith("implicit") else board.transaction():
        if linked:
            board.get(101).translate(5, 1)
        atom.symbol = "N"
        if stage.endswith("svg"):
            board.to_svg(page=1)
        if stage.endswith("flush"):
            board.flush()
        atom.color = "blue"
    assert not board.to_document().validate().errors
    page = 2 if linked else 1
    for drawing in board.layout(), board.rebuild(), Canvas.from_string(board.to_cdxml()):
        assert label_color(drawing.to_svg(page=page)) == "#0000ff"


@pytest.mark.parametrize("red", [True, False])
@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("staged", [True, False])
@pytest.mark.parametrize("order", ["element", "color"])
def test_partial_page_does_not_use_unsubmitted_color_for_a_new_label(red, explicit, staged, order):
    board = Canvas.from_string(source(red, explicit, True), unit="pt")
    atom = board.get(3)
    original = atom.color
    with board.transaction() if staged else nullcontext():
        board.get(101).translate(5, 1)
        if order == "element":
            atom.symbol = "N"
        atom.color = "blue"
        atom.symbol = "N"
        board.to_svg(page=1)
        atom.color = original
    expected = "#ff0000" if red and not explicit else "#000000"
    for drawing in board.layout(), board.rebuild(), Canvas.from_string(board.to_cdxml()):
        assert label_color(drawing.to_svg(page=2)) == expected
    if not explicit:
        doc = board.to_document()
        doc.root.label_color = 3
        assert label_color(doc.to_svg(page=2, strict=True)) == "#0000ff"
