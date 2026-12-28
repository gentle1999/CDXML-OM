"""A native drawing with two authored endpoints can carry a nonzero sweep."""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("tag", ["arrow", "graphic"])
def test_opposite_arcs_remain_distinct_without_the_source_tree(tag):
    def paths(angle):
        attrs = ' GraphicType="Line"' if tag == "graphic" else ""
        doc = CDXMLDocument.from_string(
            '<CDXML><page id="1" BoundingBox="0 0 300 200">'
            f'<{tag} id="2"{attrs} Head3D="170 80 0" Tail3D="50 80 0" AngularSize="{angle}"/>'
            "</page></CDXML>"
        )
        assert not doc.validate().errors
        canvas = Canvas.from_document(doc, unit="pt")
        result = []
        for view in (canvas.layout(), canvas.rebuild()):
            assert not view.to_document().validate().errors
            svg = view.to_svg(strict=True)
            assert ET.fromstring(svg).find(".//{*}g") is not None
            result.append(svg_without_cdxml_ids(svg))
        return result

    up, down = paths(90), paths(-90)
    assert up[0] != down[0]
    assert "<path" in up[0] and "<path" in down[0]
    assert up[1] != down[1]
    assert up[0] == up[1] and down[0] == down[1]
