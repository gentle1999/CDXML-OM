"""The ten operations from the geometry audit, each starting with an independent OM."""

from collections import Counter
from dataclasses import astuple
from functools import cache, lru_cache
from hashlib import sha256
from itertools import groupby
from pathlib import Path

import pytest
from tools.chemdraw_corpus.records import read_json
from tools.svg_coverage.sweep import (
    SWEEP_BASELINE,
    SWEEP_PADDING,
    Edit,
    Operation,
    Original,
    edits,
    originals,
)
from tools.svg_coverage.viewports import Viewports, checked_digests

from cdxml_om import (
    BoundingBox,
    CDXMLDocument,
    CDXMLElement,
    MutationError,
    Node,
    PlasmidMap,
    Point2D,
    Point3D,
    Text,
    TLCSpot,
)
from cdxml_om.geometry import coordinates_of, resolve_page
from cdxml_om.geometry.coordinates import COORDINATES
from cdxml_om.geometry.coordinates.bindings import DIMENSIONS, MODES

GEOMETRY_OPERATIONS = {
    Operation.NODE_TRANSLATE,
    Operation.TEXT_TRANSLATE,
    Operation.GRAPHIC_TRANSLATE,
    Operation.ARROW_HEAD,
    Operation.ARROW_TAIL,
    Operation.CURVE_TRANSLATE,
}
CASES = tuple(edits())
ORIGINALS = tuple(originals())


@cache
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


@cache
def _controlled():
    """Determine the controlling object from a whole-page measurement, before any edits."""
    result = {}
    captions = (case for case in CASES if case.operation is Operation.TEXT_TRANSLATE)
    for source, group in groupby(captions, lambda c: c.source):
        doc = CDXMLDocument.from_file(source)
        page = resolve_page(doc.pages[0])
        for case in group:
            text = case.target(doc)
            if text in page.items and (controller := page[text].controlled_by) is not text:
                result[case.name] = type(controller)
    return result


@cache
def _representatives():
    """Keep both ends of each repeated operation in document order."""
    first, last = {}, {}
    keep = set(_controlled())
    for case in CASES:
        if case.operation in (
            Operation.GRAPHIC_AXIS,
            Operation.GRAPHIC_TRANSLATE,
            Operation.CURVE_TRANSLATE,
        ):
            keep.add(case.name)
        key = case.sample, case.operation
        first.setdefault(key, case.name)
        last[key] = case.name
    keep.update(first.values(), last.values())
    return tuple(case for case in CASES if case.name in keep)


def test_equivalent_operations_and_controlled_captions_in_the_sweep():
    assert sum(case.operation in GEOMETRY_OPERATIONS for case in CASES) == 1770
    assert Counter(_controlled().values()) == {Node: 13, TLCSpot: 2, PlasmidMap: 1}
    selected = _representatives()
    assert {(c.sample, c.operation) for c in selected} == {(c.sample, c.operation) for c in CASES}
    assert _controlled().keys() <= {c.name for c in selected}


def _apply_geometry(item: CDXMLElement, case: Edit):
    handle = item.geometry
    point = case.destination
    if case.operation is Operation.ARROW_HEAD:
        handle.head = (point.x, point.y)
    elif case.operation is Operation.ARROW_TAIL:
        handle.tail = (point.x, point.y)
    elif case.operation is Operation.NODE_TRANSLATE:
        handle.position = point
    elif case.operation is Operation.CURVE_TRANSLATE:
        handle.points = point
    else:
        assert case.operation in (Operation.TEXT_TRANSLATE, Operation.GRAPHIC_TRANSLATE)
        handle.translate(0, -12)


@cache
def _bindings(kind):
    return tuple(
        slot for slot in (*COORDINATES, *DIMENSIONS, *MODES) if issubclass(kind, slot.owners)
    )


def _same_geometry(actual: CDXMLDocument, expected: CDXMLDocument):
    # Direct assignments encode the supplied float. A gesture can round a
    # transformed point or retain the lexical spelling of an unchanged axis.
    for left, right in zip(actual.find(CDXMLElement), expected.find(CDXMLElement), strict=True):
        assert type(left) is type(right)
        for slot in _bindings(type(left)):
            a, b = slot.read(left), slot.read(right)
            if a == b:
                continue
            assert type(a) is type(b) and isinstance(a, (Point2D, Point3D, BoundingBox)), slot.name
            assert astuple(a) == pytest.approx(astuple(b), rel=0, abs=1e-9), slot.name


def _check_gesture(case: Edit, expected: CDXMLDocument, saved: str, svg: str):
    """Use a fresh copy for the gesture and the field sweep's result as its reference."""
    actual = CDXMLDocument.from_file(case.source)
    item = case.target(actual)
    if controller := _controlled().get(case.name):
        assert isinstance(item, Text)
        assert type(item.geometry.controlled_by) is controller
        original = actual.to_string()
        with pytest.raises(MutationError, match="controlled by"):
            _apply_geometry(item, case)
        assert actual.to_string() == original
        return

    _apply_geometry(item, case)
    projected = actual.to_string()
    if projected != saved:
        _same_geometry(actual, expected)
    assert actual.to_svg(strict=True) == svg
    actual.clear_geometry_cache()
    assert actual.to_svg(strict=True) == svg
    assert actual.to_string() == projected


def pytest_generate_tests(metafunc):
    if "case" in metafunc.fixturenames:
        cases = CASES if metafunc.config.getoption("--exhaustive") else _representatives()
        metafunc.parametrize("case", cases, ids=lambda c: c.name)


def test_edit_reopens_and_reverses_without_geometry_drift(case: Edit):
    before, svg = _reference(case.source)
    doc = CDXMLDocument.from_file(case.source)
    target, previous = case.apply(doc)
    assert getattr(target, case.field) == case.destination
    assert not doc.validate().errors
    saved = doc.to_string()
    forward = _measured_svg(case, doc)
    assert doc.to_string() == saved
    if case.operation in GEOMETRY_OPERATIONS:
        _check_gesture(case, doc, saved, forward)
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
