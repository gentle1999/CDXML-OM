"""Whole-page transforms on every drawing in the public regression corpus."""

from __future__ import annotations

from dataclasses import astuple
from itertools import groupby
from math import cos, radians, sin

import pytest
from tools.svg_coverage.sweep import Original, originals

from cdxml_om import (
    BracketedGroup,
    CDXMLDocument,
    CDXMLElement,
    EmbeddedObject,
    MutationError,
    Node,
    Page,
    PlasmidMap,
    Spectrum,
    Table,
    TLCPlate,
)
from cdxml_om.geometry import coordinates_of, resolve_page
from cdxml_om.geometry.visibility import sheet

ORIGINALS = tuple(originals())


def _stored(doc):
    return {
        (i, type(item).__name__, c.name): c.value
        for i, item in enumerate(doc.find(CDXMLElement))
        for c in coordinates_of(item)
        if c.value is not None
    }


def _apply(page, operation, inverse=False):
    if operation == "translate":
        dx, dy = 17, -21
        page.geometry.translate(-dx if inverse else dx, -dy if inverse else dy)
    elif operation == "scale":
        page.geometry.scale(2.0 if inverse else 0.5, origin=(0, 0))
    else:
        page.geometry.rotate(-operation if inverse else operation, origin=(0, 0))


def _expected(x, y, operation):
    if operation == "translate":
        return x + 17, y - 21
    if operation == "scale":
        return x / 2, y / 2
    angle = radians(operation)
    return cos(angle) * x - sin(angle) * y, sin(angle) * x + cos(angle) * y


def _unsupported(doc, operation):
    return isinstance(operation, int) and (
        doc.find(PlasmidMap) or doc.find(Spectrum) or (operation % 90 and doc.find(Table))
    )


@pytest.mark.parametrize("case", ORIGINALS, ids=lambda c: c.sample)
@pytest.mark.parametrize("operation", ["translate", "scale", 30, 90, 135, 180])
def test_transform_reloads_and_inverts_from_committed_coordinates(case: Original, operation):
    doc = case.edit()
    page = doc.pages[0]
    saved = doc.to_string()
    if _unsupported(doc, operation):
        with pytest.raises(
            MutationError, match="quarter turns|fixed base-pair origin|no orientation"
        ):
            _apply(page, operation)
        assert doc.to_string() == saved
        return
    original_svg = doc.to_svg(strict=True)
    original = _stored(doc)
    paper = page.bounding_box
    points = {
        n: n.geometry.absolute_position
        for n in doc.find(Node)
        if n.position and isinstance(sheet(n), Page)
    }
    before = resolve_page(page)
    _apply(page, operation)
    assert page.bounding_box == paper
    assert not doc.validate().errors
    after = resolve_page(page)
    assert not after.issues
    assert after.items.keys() == before.items.keys()
    assert after.connections == before.connections
    for node, point in points.items():
        expected = _expected(point.x, point.y, operation)
        assert astuple(node.geometry.absolute_position) == pytest.approx(expected, abs=1e-7)
    if operation == "translate":
        for item, entry in before.items.items():
            if entry.frame:
                x, y, r, b = astuple(entry.frame)
                assert astuple(after[item].frame) == pytest.approx(
                    (x + 17, y - 21, r + 17, b - 21), abs=0.02
                )
    xml = doc.to_string()
    assert xml != saved
    restored = CDXMLDocument.from_string(xml)
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    assert _stored(restored) == _stored(doc)
    doc.clear_geometry_cache()
    assert resolve_page(page) == after
    assert doc.to_string() == xml
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    _apply(restored.pages[0], operation, inverse=True)
    # A box-only shape can gain explicit axes to persist its rotation.
    # Every original coordinate must return to its original typed value.
    undone = _stored(restored)
    assert {k: undone.get(k) for k in original} == original
    assert restored.to_svg(strict=True) == original_svg


@pytest.mark.parametrize("case", ORIGINALS, ids=lambda c: c.sample)
def test_grouping_reloads_without_changing_visuals_identity_or_connectivity(case: Original):
    doc = case.edit()
    page = doc.pages[0]
    original = doc.to_string()
    svg = doc.to_svg(strict=True)
    children = page.children
    links = resolve_page(page).connections

    # Take the longest contiguous sequence to avoid reordering unrelated siblings.
    def eligible(item):
        return not isinstance(item, (BracketedGroup, EmbeddedObject, Table, TLCPlate))

    runs = (tuple(items) for allowed, items in groupby(children, eligible) if allowed)
    selected = max(runs, key=len, default=())
    if not selected:
        assert case.sample in {"B40", "C40", "N37", "N46"}
        with pytest.raises(MutationError, match="not allowed"):
            doc.group(*children)
        assert doc.to_string() == original
        doc.geometry(*children).translate(13, -9)
        assert doc.to_svg(strict=True) != svg
        return

    group = doc.group(*reversed(selected))
    assert group.children == selected
    assert not doc.validate().errors
    assert doc.to_svg(strict=True) == svg
    assert resolve_page(page).connections == links
    grouped = doc.to_string()
    assert doc.ungroup(group) == selected
    assert doc.to_string() == original and page.children == children
    assert all(a is b for a, b in zip(page.children, children, strict=True))
    assert doc.to_svg(strict=True) == svg

    restored = CDXMLDocument.from_string(grouped)
    saved_group = restored.pages[0].groups[0]
    saved_group.geometry.translate(13, -9)
    assert not restored.validate().errors
    moved = restored.to_svg(strict=True)
    assert CDXMLDocument.from_string(restored.to_string()).to_svg(strict=True) == moved
    saved_group.geometry.translate(-13, 9)
    assert restored.to_svg(strict=True) == svg
    restored.ungroup(saved_group)
    assert restored.to_svg(strict=True) == svg
