"""The hydrogen order and the display of a dotted contact are independent."""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import by_id, coords, render

from cdxml_om import Bond, BondOrder, CDXMLDocument, Node
from cdxml_om.svg import SVGRenderError

_EXPERIMENTS = FIXTURES / "chemdraw/experiments"
_E83 = _EXPERIMENTS / "02/probes/inputs/E83.cdxml"
_D83 = _EXPERIMENTS / "03/controls/inputs/D83.cdxml"


@pytest.mark.parametrize("source", [_E83, _D83], ids=["solid", "dashed"])
def test_hydrogen_uses_the_requested_display_and_preserves_order(source: Path) -> None:
    doc = CDXMLDocument.from_file(source)
    before = doc.to_string()
    svg = doc.to_svg(strict=True, raster_size=(929, 124))
    tree = etree.fromstring(svg.encode())
    left, right = by_id(tree, 4)[0], by_id(tree, 8)[0]
    assert ("".join(left.itertext()), "".join(right.itertext())) == ("HO", "OH2")
    assert (left.get("text-anchor"), right.get("text-anchor")) == ("end", "start")
    assert float(right[-1].get("dy")) > 0
    # ChemDraw export before resaving. EPS end faces are in document points.
    assert coords(by_id(tree, 9)[0]) == pytest.approx((199.439, 260, 219.239, 260), abs=0.01)
    edge = by_id(tree, 10)
    assert edge.get("data-cdxml-order") == "hydrogen"
    (line,) = edge
    assert coords(line) == pytest.approx((228.789, 260, 269.611, 260), abs=0.01)
    assert line.get("stroke-linecap") is None
    if source == _D83:
        unit = (269.611 - 228.789) / 11  # six dashes and five gaps
        assert tuple(map(float, line.get("stroke-dasharray").split())) == pytest.approx(
            (unit, unit), abs=0.001
        )
    else:
        assert line.get("stroke-dasharray") is None
    assert doc.to_string() == before
    bond = doc.get(Bond, 10)
    assert bond.order == BondOrder.HYDROGEN
    bond.order = BondOrder.SINGLE
    assert doc.to_svg(strict=True, raster_size=(929, 124)) == svg.replace(
        ' data-cdxml-order="hydrogen"', ""
    )


@pytest.mark.parametrize("attr", ["Display", "Display2"])
def test_explicit_dots_are_still_used_with_hydrogen_order(attr: str) -> None:
    svg = render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="30 0"/>'
        f'<b id="3" B="1" E="2" Order="hydrogen" {attr}="DottedHydrogen"/></fragment>'
    )
    assert by_id(svg, 3)[0].get("stroke-linecap") == "round"
    doc = CDXMLDocument.from_file(_E83)
    doc.get(Bond, 10).order = BondOrder.HYDROGEN | BondOrder.SINGLE
    with pytest.raises(SVGRenderError, match="approximated bond order"):
        doc.to_svg(strict=True)


def test_unboxed_label_follows_the_neighbor_and_preserves_the_subscript() -> None:
    doc = CDXMLDocument.from_file(_E83)
    doc.get(Node, 3).position = (275, 260)
    doc.get(Node, 7).position = (194, 260)
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert list(by_id(svg, 8).itertext()) == ["H", "2", "O"]
    assert "".join(by_id(svg, 4).itertext()) == "OH"
    assert by_id(svg, 8)[0].get("text-anchor") == "end"
    assert float(by_id(svg, 8)[0][1].get("dy")) > 0
    assert float(by_id(svg, 8)[0][2].get("dy")) < 0
    doc.get(Node, 3).position = (224, 230)
    doc.get(Node, 7).position = (224, 305)
    vertical = etree.fromstring(doc.to_svg(strict=True, raster_size=(194, 749)).encode())
    assert "".join(by_id(vertical, 8).itertext()) == "OH2"
    assert coords(by_id(vertical, 10)[0]) == pytest.approx((224, 265.858, 224, 299.734), abs=0.02)


def test_implicit_terminal_hydrogen_faces_outward_and_custom_labels_stay_literal() -> None:
    doc = CDXMLDocument.from_file(_E83)
    for node in doc.find(Node):
        node.texts.remove(node.texts[0])
    # ChemDraw 25.5 opening E83 with both n/t records removed.
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(929, 124)).encode())
    assert "".join(by_id(svg, 3).itertext()) == "HO"
    assert coords(by_id(svg, 9)[0])[0] == pytest.approx(199.439, abs=0.02)
    renamed = CDXMLDocument.from_string(_E83.read_text().replace(">OH<", ">ROH<"))
    edited = etree.fromstring(renamed.to_svg(strict=True).encode())
    assert by_id(edited, 4)[0].get("x") == "191"
    assert "".join(by_id(edited, 4).itertext()) == "ROH"


def test_larger_draft_font_keeps_the_native_crop_separate_from_the_page() -> None:
    doc = CDXMLDocument.from_string(_E83.read_text().replace('"10.0"', '"14.0"'))
    tight = etree.fromstring(doc.to_svg(strict=True, raster_size=(1017, 159)).encode())
    assert float(tight.get("viewBox").split()[2]) == pytest.approx(122, abs=0.1)
    assert float(by_id(tight, 8)[0][0].get("font-size")) == 14
    sheet = etree.fromstring(doc.to_svg(strict=True, raster_size=(504, 244)).encode())
    assert sheet.get("viewBox") == "58 148 504 244"
