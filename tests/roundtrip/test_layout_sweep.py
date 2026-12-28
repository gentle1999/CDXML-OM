"""The ten operations from the geometry audit, each starting with an independent OM."""

from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import pytest
from tools.chemdraw_corpus.records import read_json
from tools.svg_coverage.sweep import (
    SWEEP_BASELINE,
    SWEEP_PADDING,
    Edit,
    Original,
    edits,
    originals,
)
from tools.svg_coverage.viewports import Viewports, checked_digests

from cdxml_om import CDXMLDocument, CDXMLElement
from cdxml_om.geometry import coordinates_of

CASES = tuple(edits())
ORIGINALS = tuple(originals())


@lru_cache(maxsize=1)
def _digests():
    return checked_digests(read_json(SWEEP_BASELINE), (*ORIGINALS, *CASES))


def _measured_svg(case: Original | Edit, doc: CDXMLDocument) -> str:
    view = Viewports.render(doc, padding=SWEEP_PADDING)
    assert view.fingerprint(case, doc) == _digests()[case.name], case.name
    return view.automatic.svg


@pytest.mark.parametrize("source", ORIGINALS, ids=lambda c: c.name)
def test_unmodified_drawings_match_the_measured_viewports(source: Original):
    _measured_svg(source, source.edit())


def test_edit_population_has_the_original_objects_and_destinations():
    assert len(CASES) == len({case.name for case in CASES}) == 3381
    assert len({case.source for case in CASES}) == 107
    assert Counter(case.operation for case in CASES) == {
        "document.pen": 107,
        "arrow.head": 80,
        "arrow.tail": 80,
        "curve.translate": 4,
        "graphic.translate": 26,
        "graphic.axis": 11,
        "node.translate": 1070,
        "bond.pen": 983,
        "text.translate": 510,
        "text.size": 510,
    }
    # Freeze the probe population, never the incorrect results from the audit.
    operations = "\n".join(f"{c.name}/{c.field}/{c.destination!r}" for c in CASES)
    assert sha256(operations.encode()).hexdigest() == (
        "416a9e828a950e9cd73d9205e7ead14123784fd8940495651e8bc4f0137b3d3d"
    )


def _coordinates(doc: CDXMLDocument):
    return {
        (i, type(item).__name__, c.name): (c.role, c.value)
        for i, item in enumerate(doc.find(CDXMLElement))
        for c in coordinates_of(item)
    }


@lru_cache(maxsize=4)
def _reference(source: Path):
    doc = CDXMLDocument.from_file(source)
    return _coordinates(doc), doc.to_svg(strict=True)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_edit_reopens_and_reverses_without_geometry_drift(case: Edit):
    before, svg = _reference(case.source)
    doc = CDXMLDocument.from_file(case.source)
    target, previous = case.apply(doc)
    assert getattr(target, case.field) == case.destination
    assert not doc.validate().errors
    saved = doc.to_string()
    forward = _measured_svg(case, doc)
    assert doc.to_string() == saved
    other = CDXMLDocument.from_string(saved)
    assert getattr(case.target(other), case.field) == case.destination
    assert other.to_svg(strict=True) == forward
    # Rebuild the projection and repeat the inverse with no placed fields or page plans.
    doc.clear_geometry_cache()
    assert doc.to_string() == saved
    assert doc.to_svg(strict=True) == forward
    doc.clear_geometry_cache()
    # Repeating the inverse assignment after reopening is a separate check.
    # It may not rely on the original editor's cache of frame spellings.
    for drawing in (doc, other):
        item = case.target(drawing)
        setattr(item, case.field, previous)
        assert getattr(item, case.field) == previous
        assert not drawing.validate().errors
        assert _coordinates(drawing) == before
        assert drawing.to_svg(strict=True) == svg
