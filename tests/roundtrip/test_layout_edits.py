"""The C file is an independent oracle, never an input to layout or SVG generation."""

from __future__ import annotations

from dataclasses import astuple
from pathlib import Path

import pytest
from lxml import etree
from tools.svg_coverage.replay import Trial, trials

from cdxml_om import (
    Arrow,
    Bond,
    CDXMLDocument,
    Curve,
    EmbeddedObject,
    Fragment,
    Graphic,
    Group,
    Node,
    Text,
)
from cdxml_om.svg import render_page


def _close(actual, expected) -> bool:
    if actual is None or expected is None:
        return actual is expected
    # Coordinates and bounds are rounded independently at save time.
    return astuple(actual) == pytest.approx(astuple(expected), rel=0, abs=0.02 + 1e-9)


def _check_placements(document: CDXMLDocument, reference: CDXMLDocument) -> None:
    assert _close(document.root.bounding_box, reference.root.bounding_box)
    for kind in (Fragment, Group):
        for obj, expected in zip(document.find(kind), reference.find(kind), strict=True):
            assert _close(obj.bounding_box, expected.bounding_box)
    # A save may append an alternate hydrogen label, or renumber its parent.
    # Require a distinct native match for every label already present in the edit.
    labels = list(reference.find(Text))
    for text in document.find(Text):
        match = next(
            (
                other
                for other in labels
                if other.plain_text == text.plain_text
                and type(other.parent) is type(text.parent)
                and _close(text.position, other.position)
                and _close(text.bounding_box, other.bounding_box)
            ),
            None,
        )
        assert match is not None, (text.plain_text, text.position, text.bounding_box)
        labels.remove(match)


@pytest.mark.parametrize("case", trials(), ids=lambda trial: trial.name)
def test_live_edit_reopens_with_native_placements(case: Trial, tmp_path: Path) -> None:
    original = CDXMLDocument.from_file(case.source)
    edited = case.edit()
    assert edited.auto_layout and not edited.validate().errors
    before = edited.to_string()
    assert before != original.to_string()
    assert edited.pages[0].bounding_box == original.pages[0].bounding_box
    size = case.target.raster_size
    svg = render_page(edited.pages[0], strict=True, raster_size=size).svg
    assert edited.to_svg(strict=True, raster_size=size) == svg
    assert edited.to_string() == before
    path = tmp_path / "edited.cdxml"
    edited.to_file(path)
    again = CDXMLDocument.from_file(path)
    assert again.to_svg(strict=True, raster_size=size) == svg
    assert again.to_string() == before

    # Only finished output is checked against ChemDraw's saved XML.
    reference = CDXMLDocument.from_file(case.target.source)
    _check_placements(again, reference)
    if case.mode == "node-x":
        node = again.find(Node)[0]
        first = original.find(Node)[0]
        assert node.position.x == pytest.approx(first.position.x + 1)
        assert node.position.y == first.position.y
        assert _close(node.position, reference.find(Node)[0].position)
    elif case.mode == "text":
        text, old = again.texts[0], original.texts[0]
        assert text.plain_text == old.plain_text + "!" == reference.texts[0].plain_text
        assert text.rotation_angle == old.rotation_angle
        assert [(r.font_id, r.size, r.face) for r in text.runs] == [
            (r.font_id, r.size, r.face) for r in old.runs
        ]
    elif case.mode == "font":
        new = again.texts[0].runs[0].font_resource
        assert new.name == reference.texts[0].runs[0].font_resource.name
        assert new.name != original.texts[0].runs[0].font_resource.name
    elif case.mode == "image-x":
        image = again.find(EmbeddedObject)[0]
        old_image = original.find(EmbeddedObject)[0]
        assert image.png and image.png == old_image.png
        assert image.bounding_box == reference.find(EmbeddedObject)[0].bounding_box
        assert image.bounding_box.left == old_image.bounding_box.left + 1
    elif case.mode == "color":
        model = next(cls for cls in (Bond, Arrow, Curve, Graphic) if original.find(cls))
        mark = again.find(model)[0]
        assert mark.color == reference.find(model)[0].color != original.find(model)[0].color
        (group,) = etree.fromstring(svg.encode()).xpath(f"//*[@data-cdxml-id='{mark.id}']")
        assert group.xpath(".//*[@stroke='#ff0000']")
        assert again.root.bounding_box == original.root.bounding_box
    else:
        pytest.fail(f"missing edit assertions for {case.mode}")
