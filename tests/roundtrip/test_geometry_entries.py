"""Replay the geometry counterparts of the typed field sweep on independent documents."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple
from functools import cache, lru_cache
from itertools import groupby

import pytest
from tools.svg_coverage.sweep import Edit, Operation, edits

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
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.coordinates import COORDINATES
from cdxml_om.geometry.coordinates.bindings import DIMENSIONS, MODES

OPERATIONS = {
    Operation.NODE_TRANSLATE,
    Operation.TEXT_TRANSLATE,
    Operation.GRAPHIC_TRANSLATE,
    Operation.ARROW_HEAD,
    Operation.ARROW_TAIL,
    Operation.CURVE_TRANSLATE,
}
CASES = tuple(case for case in edits() if case.operation in OPERATIONS)


@lru_cache(maxsize=1)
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


def test_equivalent_operations_and_controlled_captions_in_the_sweep():
    assert len(CASES) == len({case.name for case in CASES}) == 1770
    assert Counter(_controlled().values()) == {Node: 13, TLCSpot: 2, PlasmidMap: 1}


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
    if actual.to_string() == expected.to_string():
        return
    for left, right in zip(actual.find(CDXMLElement), expected.find(CDXMLElement), strict=True):
        assert type(left) is type(right)
        for slot in _bindings(type(left)):
            a, b = slot.read(left), slot.read(right)
            if a == b:
                continue
            assert type(a) is type(b) and isinstance(a, (Point2D, Point3D, BoundingBox)), slot.name
            assert astuple(a) == pytest.approx(astuple(b), rel=0, abs=1e-9), slot.name


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_geometry_and_field_edits_agree_on_controls_and_svg(case: Edit):
    actual = CDXMLDocument.from_file(case.source)
    item = case.target(actual)
    if case.name in _controlled():
        assert isinstance(item, Text)
        assert type(item.geometry.controlled_by) is _controlled()[case.name]
        saved = actual.to_string()
        with pytest.raises(MutationError, match="controlled by"):
            _apply_geometry(item, case)
        assert actual.to_string() == saved
        return

    _apply_geometry(item, case)
    expected = case.edit()
    _same_geometry(actual, expected)
    svg = expected.to_svg(strict=True)
    assert actual.to_svg(strict=True) == svg
    projected = actual.to_string()
    actual.clear_geometry_cache()
    assert actual.to_svg(strict=True) == svg
    assert actual.to_string() == projected
