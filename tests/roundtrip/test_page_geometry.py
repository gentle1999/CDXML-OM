"""Check the actual logical marks passed to each consumer on every reference page."""

from collections.abc import Iterator

import pytest
from tools.svg_coverage.samples import Sample, references, samples

from cdxml_om import CDXMLDocument
from cdxml_om.geometry import ResolvedPage, resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.page.measure import extent
from cdxml_om.layout import Layout
from cdxml_om.svg import render_page


def _plans(plan: PagePlan) -> Iterator[PagePlan]:
    plan.layers()
    yield plan
    for cell in plan.cells.values():
        yield from _plans(cell)


def _check_view(view: ResolvedPage, layout: Layout) -> None:
    assert not view.issues
    assert view.bounds == extent(view.page, layout)
    plan = layout.page(view.page)
    assert view.connections.keys() == plan.graph.edges.keys()
    for bond, (start, end) in view.connections.items():
        assert start is bond.begin and end is bond.end
        assert start in view.items and end in view.items and bond in view.items
    assert view.cells.keys() == plan.cells.keys()
    for child in view.cells.values():
        _check_view(child, layout)


@pytest.mark.parametrize("sample", references(samples()).values(), ids=lambda s: s.name)
def test_layout_inspection_and_export_resolve_the_same_logical_marks(sample: Sample, monkeypatch):
    doc = CDXMLDocument.from_file(sample.source)
    before = doc.to_string()
    page = doc.pages[0]
    layout = Layout()
    plans = {p.contents.owner: p for p in _plans(layout.page(page))}
    assert not layout.issues
    original = PagePlan.layers
    seen = set()

    def trace(plan: PagePlan):
        owner = plan.contents.owner
        seen.add(owner)
        marks = original(plan)
        expected = plans[owner]
        assert plan.style.foreground == expected.style.foreground
        assert plan.graph.points == expected.graph.points
        assert plan.graph.edges == expected.graph.edges
        assert plan.graph.labels == expected.graph.labels
        assert marks == original(expected)
        return marks

    monkeypatch.setattr(PagePlan, "layers", trace)
    view = resolve_page(page)
    assert seen == plans.keys()
    _check_view(view, layout)
    for size in (None, sample.raster_size, (4096, 3150)):
        seen.clear()
        render_page(page, strict=True, raster_size=size)
        assert seen == plans.keys()
    assert doc.to_string() == before
