"""A malformed compound object reports the offending element and keeps its siblings."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGRenderError, render_page

_RING = '<plasmidmap NumberBasePairs="100" RingRadius="6553600" p="120 120">'
_PLATE = '<tlcplate BoundingBox="0 0 30 100"><tlclane>'
_SPECTRUM = '<spectrum id="7" XLow="0" BoundingBox="0 0 100 30"'


@pytest.mark.parametrize(
    ("item", "tag", "message"),
    [
        ('<table id="7"/>', "table", "no positioned cells"),
        (
            '<table><page BoundsInParent="0 0 20 10"><border id="7" Side="top" '
            'LineType="Wavy"/></page></table>',
            "border",
            "wavy",
        ),
        ('<tlcplate id="7"/>', "tlcplate", "no corners"),
        (
            '<tlcplate id="7" BoundingBox="0 0 10 20" OriginFraction="0.9" '
            'SolventFrontFraction="0.2"/>',
            "tlcplate",
            "fraction",
        ),
        (_PLATE + '<tlcspot id="7"/></tlclane></tlcplate>', "tlcspot", "no Rf"),
        (
            _PLATE + '<tlcspot id="7" Width="-1" Rf="0.5"/></tlclane></tlcplate>',
            "tlcspot",
            "dimensions",
        ),
        (_SPECTRUM + ' XSpacing="0">2 3</spectrum>', "spectrum", "XSpacing"),
        (_SPECTRUM + ' XSpacing="1e308">2 3</spectrum>', "spectrum", "X range"),
        ('<bioshape id="7" BioShapeType="2SubstrateEnzyme"/>', "bioshape", "unsupported"),
        (
            '<bioshape id="7" BioShapeType="Receptor" BoundingBox="0 0 0 1"/>',
            "bioshape",
            "degenerate",
        ),
        ('<bioshape id="7" BioShapeType="Receptor" NeckWidth="inf"/>', "bioshape", "NeckWidth"),
        (
            '<plasmidmap id="7" NumberBasePairs="0" p="1 2" RingRadius="1"/>',
            "plasmidmap",
            "positive",
        ),
        (_RING + '<plasmidmarker id="7"/></plasmidmap>', "plasmidmarker", "position"),
        (
            _RING + '<plasmidregion id="7" RegionStart="60" RegionEnd="60"/></plasmidmap>',
            "plasmidregion",
            "interval",
        ),
        (
            _RING + '<plasmidregion id="7" RegionStart="5" RegionEnd="20" '
            'RegionOffset="1e308"/></plasmidmap>',
            "plasmidregion",
            "radius",
        ),
    ],
)
def test_malformed_item(item: str, tag: str, message: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML><page>{item}<t id="99" p="25 14"><s>Preserved</s></t></page></CDXML>'
    )
    before = doc.to_string()
    result = render_page(doc.pages[0])
    (issue,) = result.issues
    assert (issue.tag, issue.object_id) == (tag, "7")
    assert message in issue.message
    assert "Preserved" in result.svg
    with pytest.raises(SVGRenderError) as error:
        doc.to_svg(strict=True)
    assert error.value.issues == result.issues
    assert doc.to_string() == before


@pytest.mark.parametrize("tag", ["table", "tlcplate", "spectrum", "bioshape", "plasmidmap"])
def test_invisible_and_replaced_objects_are_skipped_before_layout(tag: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><{tag} id="3" Visible="no"/><{tag} id="4" SupersededBy="5"/>'
        '<t id="5" p="10 12"><s>Replacement</s></t></page></CDXML>'
    )
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert [e.get("data-cdxml-id") for e in svg.findall(NS + "g")] == ["5"]
