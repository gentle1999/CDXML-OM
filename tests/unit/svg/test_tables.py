"""Tables render independent, clipped cell pages under a single grid."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, by_id, coords, render

from cdxml_om import BoundingBox, CDXMLDocument, Page
from cdxml_om.svg import SVGRenderError, render_page


def test_n37_cell_translations_and_shared_edges() -> None:
    doc = CDXMLDocument.from_file(COLLECTED / "document-tables.cdxml")
    before = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert len(doc.pages) == 1
    table = by_id(svg, 37)
    assert list(table.itertext()) == list("ABCD")
    edges = [coords(e) for e in table.findall(NS + "line")]
    assert len(set(edges)) == len(edges) == 12
    assert (253.77, 72.9, 253.77, 181.79) in edges
    assert (253.77, 181.79, 442.14, 181.79) in edges
    cell = by_id(table, 57)
    assert cell.get("transform") == "translate(253.77 181.79)"
    bg, clip = cell
    assert bg.get("fill") == "#ffffff"
    assert clip.tag == NS + "svg" and clip.get("overflow") == "hidden"
    assert (clip.get("width"), clip.get("height")) == ("188.37", "108.88")
    text = by_id(clip, 49)[0]
    assert (text.get("x"), text.get("y")) == ("39", "25.5")
    assert doc.to_string() == before
    doc.get(Page, 57).bounds_in_parent = (210, 204, 250, 230)
    moved = etree.fromstring(doc.to_svg(strict=True).encode())
    assert by_id(moved, 57).get("transform") == "translate(210 204)"
    assert by_id(moved, 57)[1].get("width") == "40"
    assert by_id(moved, 49)[0].get("x") == "39"


def test_local_bond_page_styles_and_grid_overrides() -> None:
    svg = render(
        '<table id="1" LineWidth="1">'
        '<page id="2" BoundsInParent="10 20 50 40" bgcolor="2" bgalpha="0.3">'
        '<border Side="right" LineType="Dashed" LineWidth="2" color="2"/>'
        '<border Side="top" LineWidth="0"/>'
        '<fragment><n id="10" p="4 12"/><n id="11" p="50 12"/>'
        '<b id="12" B="10" E="11" Display="Dash"/></fragment></page>'
        '<page id="3" BoundingBox="50 20 150 40" color="2">'
        '<t id="13" p="8 10"><s>Cell</s></t></page></table>',
        resources='<colortable><color r="1" g="0" b="0"/></colortable>',
    )
    table = by_id(svg, 1)
    rules = table.findall(NS + "line")
    assert len(rules) == 6
    (shared,) = [e for e in rules if coords(e) == (50, 20, 50, 40)]
    assert shared.get("stroke-width") == "2" and shared.get("stroke") == "#ff0000"
    assert shared.get("stroke-dasharray")
    bg, view = by_id(svg, 2)
    assert bg.get("fill") == "#ff0000" and bg.get("opacity") == "0.3"
    line = by_id(view, 12)[0]
    assert coords(line) == (4, 12, 50, 12) and line.get("stroke-dasharray")
    assert by_id(svg, 3).get("transform") == "translate(50 20)"
    assert by_id(svg, 13)[0][0].get("fill") == "#ff0000"


def test_cell_bonds_cannot_link_to_the_outer_page() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="20 20"/></fragment>'
        '<table id="2"><page BoundsInParent="10 20 50 40"><fragment>'
        '<n id="3" p="4 10"/><b id="4" B="3" E="1"/></fragment></page>'
        '<page id="5"/><page id="6" BoundsInParent="0 0 0 10"/></table>'
        '<t p="70 60"><s>Intact</s></t></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert [(i.tag, i.object_id) for i in result.issues] == [
        ("b", "4"),
        ("page", "5"),
        ("page", "6"),
    ]
    assert "Intact" in result.svg and 'data-cdxml-tag="table"' in result.svg
    with pytest.raises(SVGRenderError) as error:
        doc.to_svg(strict=True)
    assert error.value.issues == result.issues


@pytest.mark.parametrize(
    ("width", "pen", "y"),
    [(0.2, 0.24, 43.56), (0.6, 0.72, 43.56), (0.75, 0.96, 43.44), (1.0, 1.2, 43.56)],
)
def test_300_dpi_cell_origins_and_border_pens_use_separate_pixel_rounding(width, pen, y):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><table id="1" LineWidth="{width}">'
        '<page id="2" BoundsInParent="12.15 43.50 88.5 83.5">'
        '<t id="3" p="8 22.26"><s size="10">H</s></t>'
        "</page></table></page></CDXML>"
    )
    before = doc.to_string()

    def artwork(size):
        return etree.fromstring(
            doc.to_svg(
                frame=BoundingBox(0, 0, 120, 96), raster_size=size, padding=0, strict=True
            ).encode()
        )

    svg = artwork((500, 400))
    assert by_id(svg, 2).get("transform") == "translate(12.24 43.44)"
    top, left, right, bottom = by_id(svg, 1).findall(NS + "line")
    assert coords(top)[1::2] == (y, y)
    for line in (top, left, right, bottom):
        assert float(line.get("stroke-width")) == pytest.approx(pen)
    label = by_id(svg, 3)[0][0]
    assert float(label.get("dy")) == pytest.approx(0.0)
    for other in (artwork(None), artwork((1000, 800))):
        assert by_id(other, 2).get("transform") == "translate(12.15 43.5)"
        edge = by_id(other, 1).find(NS + "line")
        assert float(edge.get("stroke-width")) == width
        assert coords(edge)[1::2] == (43.5, 43.5)
    assert doc.to_string() == before
