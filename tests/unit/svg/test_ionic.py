"""Ionic order retains the display and the charge on each input atom."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om import Bond, BondOrder, CDXMLDocument, Node
from cdxml_om.svg import SVGRenderError

_EXPERIMENTS = FIXTURES / "chemdraw/experiments"
_E82 = _EXPERIMENTS / "02/probes/inputs/E82.cdxml"
_D82 = _EXPERIMENTS / "03/controls/inputs/D82.cdxml"


@pytest.mark.parametrize("source", [_E82, _D82], ids=["solid", "dashed"])
def test_ionic_order_and_label_contact_match_native_export(source) -> None:
    doc = CDXMLDocument.from_file(source)
    before = doc.to_string()
    svg = doc.to_svg(strict=True, raster_size=(691, 114))
    tree = etree.fromstring(svg.encode())
    assert list(tree.itertext()) == ["+", "Na", "Cl", "-"]
    left, right = by_id(tree, 4)[0], by_id(tree, 6)[0]
    assert (left.get("text-anchor"), right.get("text-anchor")) == ("end", "start")
    assert float(left[0].get("dy")) < 0 and float(right[1].get("dy")) < 0
    bond = by_id(tree, 7)
    assert bond.get("data-cdxml-order") == "ionic"
    (line,) = bond
    # End faces measured from the solid stroke and the first and last dashes in EPS.
    assert coords(line) == pytest.approx((224.3175, 260, 270.939, 260), abs=0.01)
    if source == _D82:
        unit = (270.939 - 224.3175) / 13
        assert tuple(map(float, line.get("stroke-dasharray").split())) == pytest.approx(
            (unit, unit), abs=0.001
        )
    else:
        assert line.get("stroke-dasharray") is None
    assert doc.to_string() == before
    assert [n.charge for n in doc.find(Node)] == [1, -1]
    order = doc.get(Bond, 7)
    assert order.order == BondOrder.IONIC
    order.order = BondOrder.SINGLE
    assert doc.to_svg(strict=True, raster_size=(691, 114)) == svg.replace(
        ' data-cdxml-order="ionic"', ""
    )


def test_unboxed_labels_follow_ion_positions_after_a_flip_and_rotation() -> None:
    doc = CDXMLDocument.from_file(_E82)
    sodium, chloride = doc.get(Node, 3), doc.get(Node, 5)
    sodium.position, chloride.position = (276, 260), (220, 260)
    flipped = etree.fromstring(doc.to_svg(strict=True).encode())
    assert list(flipped.itertext()) == ["Na", "+", "-", "Cl"]
    assert coords(by_id(flipped, 7)[0])[0] > coords(by_id(flipped, 7)[0])[2]
    sodium.position, chloride.position = (220, 260), (220, 316)
    vertical = etree.fromstring(doc.to_svg(strict=True, raster_size=(178, 581)).encode())
    assert list(vertical.itertext()) == ["Na", "+", "Cl", "-"]
    assert coords(by_id(vertical, 7)[0]) == pytest.approx((220, 265.95, 220, 310.7335), abs=0.01)
    assert float(vertical.get("viewBox").split()[2]) == pytest.approx(21.16, abs=0.01)


def test_generated_and_literal_charges_keep_distinct_placement() -> None:
    doc = CDXMLDocument.from_file(_E82)
    for node in doc.find(Node):
        node.texts.remove(node.texts[0])
    # ChemDraw 25.5 opening E82 with both n/t records removed.
    generated = etree.fromstring(doc.to_svg(strict=True, raster_size=(691, 114)).encode())
    assert list(generated.itertext()) == ["+", "Na", "Cl", "-"]
    assert coords(by_id(generated, 7)[0]) == pytest.approx((224.3175, 260, 270.939, 260), abs=0.01)
    plain = CDXMLDocument.from_string(_E82.read_text().replace(' face="96"', ""))
    literal = etree.fromstring(plain.to_svg(strict=True, raster_size=(710, 106)).encode())
    assert "".join(literal.itertext()) == "+NaCl-"
    assert not literal.findall(f".//{NS}tspan[@dy]")
    assert float(literal.get("viewBox").split()[2]) == pytest.approx(85, abs=0.01)


def test_ionic_style_is_local_and_query_flags_are_still_diagnosed() -> None:
    svg = render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="25 0"/><n id="3" p="50 0"/>'
        '<b id="4" B="2" E="1" Order="ionic" Display="Bold" BoldWidth="4"/>'
        '<b id="5" B="2" E="3"/></fragment>'
    )
    assert by_id(svg, 4)[0].get("stroke-width") == "4"
    assert by_id(svg, 5).get("data-cdxml-order") is None
    doc = CDXMLDocument.from_file(_E82)
    doc.get(Bond, 7).order = BondOrder.SINGLE | BondOrder.IONIC
    with pytest.raises(SVGRenderError) as caught:
        doc.to_svg(strict=True)
    (issue,) = caught.value.issues
    assert issue.object_id == "7" and "approximated bond order" in issue.message
    assert "data-cdxml-order" not in doc.to_svg()
