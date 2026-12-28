"""An explicit target for shared Canvas/OM layout, independent of XML label placement."""

from __future__ import annotations

from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("kind", ["geometry", "field"])
@pytest.mark.parametrize("motion", ["enter", "leave"])
def test_same_fragment_edges_share_crossing_policy_between_apis(kind, motion):
    start, link, back = (
        ("60 50", "", "")
        if motion == "enter"
        else ("20 70", ' CrossingBonds="14"', ' CrossingBonds="9"')
    )
    xml = f"""<CDXML><page id="1" BoundingBox="0 0 140 120"><fragment id="2">
    <n id="5" p="{start}"/><n id="8" p="60 90"/><b id="9" B="5" E="8" Z="3"{link}/>
    <n id="11" p="40 70"/><n id="13" p="40 90"/><b id="14" B="11" E="13" Z="4"{back}/>
    </fragment></page></CDXML>"""
    doc = CDXMLDocument.from_string(xml)
    c = Canvas.from_string(xml, unit="pt")
    assert not doc.validate().errors and doc.auto_layout
    assert c.to_svg(frame="auto", padding=2) == doc.to_svg(strict=True)
    dx, dy = (-40, 20) if motion == "enter" else (40, -20)
    c.get(5).translate(dx, dy)
    if kind == "geometry":
        doc.get(5).geometry.translate(dx, dy)
    else:
        x, y = astuple(doc.get(5).position)
        doc.get(5).position = (x + dx, y + dy)
    expected = c.to_document()

    def links(d):
        return [[other.id for other in d.get(k).crossing_bonds] for k in (9, 14)]

    assert links(expected) == ([[14], [9]] if motion == "enter" else [[], []])
    assert not doc.validate().errors and not expected.validate().errors
    for node in (5, 8, 11, 13):
        assert doc.get(node).position == expected.get(node).position
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)
    assert links(doc) == links(expected)
