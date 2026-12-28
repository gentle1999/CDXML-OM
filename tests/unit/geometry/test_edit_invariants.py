"""Regression cases from the independent review of logical geometry."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple
from math import dist

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, ColoredMolecularArea, LineType, Point2D
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Reflow
from cdxml_om.svg import render_page

OMITTED = {
    "line": '<graphic id="2" Visible="no" GraphicType="Line" BoundingBox="5 5 5 5"/>',
    "arrow": '<arrow id="2" Visible="no"/>',
    "text": '<t id="2" Visible="no"><s>A</s></t>',
    "frame": '<graphic id="2" Visible="no" GraphicType="Rectangle"/>',
    "path": '<curve id="2" Visible="no" CurvePoints="0 0 1 1"/>',
    "replaced": '<graphic id="2" SupersededBy="1" GraphicType="Line" BoundingBox="5 5 5 5"/>',
    "normal": '<graphic id="2" Visible="no" GraphicType="Line" BoundingBox="5 5 75 35"/>',
}


@pytest.mark.parametrize("kind", OMITTED)
def test_inspecting_an_omitted_item_does_not_change_strict_svg(kind):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>'
        + OMITTED[kind]
        + "</page></CDXML>"
    )
    assert not doc.validate().errors
    expected = doc.to_svg(strict=True)
    page = doc.pages[0]
    view = resolve_page(page)
    version = doc.geometry_version
    _ = doc.get(2).geometry.bounds
    assert doc.geometry_version == version and doc.get(2) not in view.items
    result = render_page(page)
    assert result.svg == expected
    assert not result.issues and not resolve_page(page).issues
    assert doc.to_svg(strict=True) == expected


HOR = '<graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>'
VERT = '<graphic id="2" GraphicType="Line" BoundingBox="0 0 0 50"/>'
# Host markup and independently captured initial text baseline (host center + (2, 4)).
HOSTS = {
    "group": ('<group id="5">' + HOR + VERT + "{}</group>", "27 29"),
    "fragment": (
        '<fragment id="5"><n id="1" p="0 0"/><n id="2" p="50 0"/><n id="3" p="0 50"/>'
        '<b id="6" B="1" E="2"/><b id="7" B="1" E="3"/>{}</fragment>',
        "26.85 28.85",
    ),
    "nested": ('<group id="5"><group id="16">' + HOR + VERT + "</group>{}</group>", "27 29"),
    "simple": ('<group id="5">' + HOR + "{}</group>", "27 4"),
    "line": ('<graphic id="5" GraphicType="Line" BoundingBox="0 0 50 0">{}</graphic>', "27 4"),
    "text": ('<t id="5" p="30 20"><s>ABC</s>{}</t>', "32 24"),
    "node": (
        '<fragment><n id="5" p="5 10">{}</n><n id="2" p="45 10"/>'
        '<b id="6" B="5" E="2"/></fragment>',
        "7 14",
    ),
    "arrow": ('<arrow id="5" Tail3D="5 10 0" Head3D="45 10 0">{}</arrow>', "27 14"),
}


def caption_document(kind):
    host, point = HOSTS[kind]
    caption = (
        '<objecttag id="10" Name="T" Tracking="yes" PositioningType="offset" '
        f'PositioningOffset="2 4"><t id="8" p="{point}"><s>A</s></t></objecttag>'
    )
    return CDXMLDocument.from_string("<CDXML><page>" + host.format(caption) + "</page></CDXML>")


def check_caption(doc):
    text, tag = doc.get(8), doc.get(10)
    anchor = resolve_page(doc.pages[0])[text].anchor
    assert dist(astuple(anchor), astuple(tag.geometry.position)) < 0.01
    assert dist(astuple(text.geometry.relative_position), astuple(tag.positioning_offset)) < 0.01
    assert not doc.validate().errors


@pytest.mark.parametrize("kind", HOSTS)
@pytest.mark.parametrize("angle", [30, 90])
def test_tracked_baseline_agrees_with_new_origin(kind, angle):
    doc = caption_document(kind)
    assert doc.get(10).geometry.position == doc.get(8).geometry.position
    doc.get(5).geometry.rotate(angle)
    check_caption(doc)
    reopened = CDXMLDocument.from_string(doc.to_string())
    check_caption(reopened)
    assert doc.to_svg(strict=True) == reopened.to_svg(strict=True)


def area_document(kind):
    if kind == "S27":
        doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026/FigS27.cdxml")
        first, second = doc.find(ColoredMolecularArea)
        first.basis_objects = second.basis_objects
        return CDXMLDocument.from_string(doc.to_string()), first.id
    nodes = '<n id="1" p="10 20"/><n id="2" p="30 20"/><n id="3" p="20 40"/>'
    ids = "1 2 3"
    if kind.endswith("bond"):
        nodes += '<b id="11" B="1" E="2"/><b id="12" B="2" E="3"/><b id="13" B="3" E="1"/>'
        ids = "11 12 13"
    area = f'<ColoredMolecularArea id="9" BasisObjects="{ids}" bgcolor="0"/>'
    if kind.startswith("cross"):
        body = f'<fragment id="21">{nodes}</fragment><fragment id="8">{area}</fragment>'
    else:
        body = f'<fragment id="8">{nodes}{area}</fragment>'
    doc = CDXMLDocument.from_string("<CDXML><page>" + body + "</page></CDXML>")
    doc.get(8).bounding_box = doc.get(8).geometry.bounds
    return CDXMLDocument.from_string(doc.to_string()), 9


@pytest.mark.parametrize("kind", ["local-node", "local-bond", "cross-node", "cross-bond", "S27"])
def test_successful_position_assignment_reaches_target_or_reports_conflict(kind):
    doc, ident = area_document(kind)
    area = doc.get(ident)
    host = area.parent
    x, y = astuple(host.geometry.position)
    u, v = astuple(area.geometry.position)
    target = Point2D(x + 80, y + 60)
    host.geometry.position = target
    assert dist(astuple(host.geometry.position), astuple(target)) < 0.01
    assert dist(astuple(area.geometry.position), (u + 80, v + 60)) < 0.01
    assert not doc.validate().errors
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


@pytest.mark.parametrize("boxed", [True, False])
@pytest.mark.parametrize("change", ["type", "pen"])
def test_tight_automatic_frame_includes_region_after_changing_pen_or_type(boxed, change):
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1" BoldWidth="10"><page><plasmidmap id="1" NumberBasePairs="100" '
        'RingRadius="3276800" p="80 55"><plasmidregion id="3" RegionStart="0" RegionEnd="100" '
        'LineType="Dashed" HeadSize="0"/></plasmidmap></page></CDXML>'
    )
    if change == "pen":
        doc.root.bold_width = 1
        doc.get(3).line_type = LineType.BOLD
    ring = doc.get(1)
    if boxed:
        ring.bounding_box = ring.geometry.bounds
    doc.root.bounding_box = ring.geometry.bounds
    doc = CDXMLDocument.from_string(doc.to_string())
    if change == "type":
        doc.get(3).line_type = LineType.BOLD
    else:
        doc.root.bold_width = 10
    ring = doc.get(1)
    current = resolve_page(doc.pages[0])[ring].frame
    assert not doc.validate().errors
    doc.to_svg(strict=True)
    assert doc.root.bounding_box == current
    assert not boxed or ring.bounding_box == current


TWO_PAGES = (
    '<CDXML LineWidth="1"><page id="10"><group id="4" BoundingBox="10 20 50 60">'
    '<fragment id="7" BoundingBox="10 20 50 60"><n id="1" p="10 20"/><n id="2" p="50 20"/>'
    '<n id="3" p="10 60"/><b id="8" B="1" E="2"/><b id="9" B="1" E="3"/></fragment></group>'
    '<graphic id="14" GraphicType="Line" BoundingBox="90 90 120 120"/></page>'
    '<page id="11"><fragment id="12"><n id="13" p="30 40"/></fragment></page></CDXML>'
)


def trace_geometry(monkeypatch):
    events = Counter()
    for owner, method in (
        (Composition, "transform"),
        (Network, "__init__"),
        (Reflow, "__call__"),
        (PagePlan, "_compute"),
    ):
        original = getattr(owner, method)

        def record(*args, original=original, owner=owner, **kwargs):
            events[owner] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(owner, method, record)
    return events


def test_deferred_motion_is_not_measured_during_enqueue(monkeypatch):
    doc = CDXMLDocument.from_string(TWO_PAGES)
    group = doc.get(4)
    events = trace_geometry(monkeypatch)
    group.geometry.rotate(30)
    group.geometry.scale(1.5)
    assert doc.layout_pending and not events
    doc.to_svg(strict=True)
    before = events.copy()
    doc.to_svg(strict=True)
    doc.to_string()
    assert not doc.layout_pending and events[Reflow] == before[Reflow] == 2
    assert events[Network] == before[Network]
