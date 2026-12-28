"""New architecture checks. Distinguish public results from the explicit independent-model goal."""

from __future__ import annotations

from dataclasses import astuple
from xml.etree import ElementTree as ET

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.session import Session

FENG = FIXTURES / "literature/feng-2026"


@pytest.mark.parametrize(
    ("figure", "primary", "fallback"), [(27, 104212, 104137), (31, 87241, 87184)]
)
def test_registered_arrow_and_alternative_with_identical_endpoints_stay_colocated(
    figure, primary, fallback
):
    root = FENG / f"FigS{figure}.cdxml"
    c = Canvas.from_file(root, unit="pt")
    retained = c.get(primary)
    assert retained is not None and c.get(fallback) is retained
    before = CDXMLDocument.from_file(root)
    original = before.get(primary).geometry
    legacy = before.get(fallback).geometry
    assert (original.head, original.tail) == (legacy.head, legacy.tail)
    retained.translate(10, 7)
    doc = CDXMLDocument.from_string(c.to_cdxml())
    assert not doc.validate().errors
    arrow = doc.get(primary)
    assert astuple(arrow.geometry.head) == pytest.approx(
        (original.head.x + 10, original.head.y + 7)
    )
    assert f'data-cdxml-id="{fallback}"' not in doc.to_svg(strict=True)
    moved = arrow.geometry.head, arrow.geometry.tail
    arrow.visible = False
    assert f'data-cdxml-id="{fallback}"' in doc.to_svg(strict=True)
    backup = doc.get(fallback).geometry
    assert (backup.head, backup.tail) == moved


@pytest.mark.parametrize("kind,x", [("line", 98), ("line", 120), ("label", 110)])
def test_auto_frame_depends_on_final_canvas_and_not_preview(kind, x):
    def build(preview):
        canvas = Canvas(unit="pt")
        page = canvas.add_page(width=120, height=80)
        item = page.line((10, 10), (65, 44)) if kind == "line" else page.text("AB", at=(65, 44))
        if preview:
            canvas.to_svg()
        if kind == "line":
            item.end = (x, 44)
        else:
            item.move_to((x, 44))
        return canvas

    direct, warm = build(False), build(True)
    assert not direct.to_document().validate().errors and not warm.to_document().validate().errors
    for frame in ("page", "content", "auto"):
        assert svg_without_cdxml_ids(direct.to_svg(frame=frame)) == svg_without_cdxml_ids(
            warm.to_svg(frame=frame)
        )


def test_second_page_does_not_depend_on_an_intermediate_read_of_page_one():
    def build(preview):
        canvas = Canvas(unit="pt")
        first = canvas.add_page(width=120, height=80)
        first.line((10, 10), (65, 44))
        if preview:
            canvas.to_svg()
        canvas.add_page(width=420, height=310).text("B", at=(20, 27))
        return canvas

    direct, warm = build(False), build(True)
    assert [p.size for p in direct.pages] == [p.size for p in warm.pages]

    assert svg_without_cdxml_ids(direct.to_svg(page=2)) == svg_without_cdxml_ids(
        warm.to_svg(page=2)
    )
    assert direct.to_document().root.bounding_box == warm.to_document().root.bounding_box


@pytest.mark.parametrize(("width", "side"), [(250, "Head"), (800, "Head"), (250, "Tail")])
def test_independent_projection_recovers_arrow_geometry_without_retaining_the_old_om(width, side):
    """Sufficiency test for the proposed target, deliberately using the internal Session."""
    xml = f"""<CDXML><page id="1" BoundingBox="0 0 220 100">
      <arrow id="2" Head3D="170 50 0" Tail3D="20 50 0" HeadSize="1000"
             Arrowhead{side}="Full" LineWidth="1" ArrowheadCenterSize="875"
             ArrowheadWidth="{width}"/>
      </page></CDXML>"""
    c = Canvas.from_string(xml, unit="pt")
    c.get(2).translate(8, 4)
    kept = c.to_svg()
    assert Canvas.from_string(c.to_cdxml()).to_svg() == kept
    new = Session().solve(c.pages).to_svg()

    def shape(svg):
        return ET.fromstring(svg).find(".//{*}path").attrib["d"]

    assert shape(new) == shape(kept)
    assert svg_without_cdxml_ids(new) == svg_without_cdxml_ids(kept)
