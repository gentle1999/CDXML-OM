"""Repeated rotations of upright annotations use a fixed reference in one document."""

from __future__ import annotations

import pytest
from tests.unit.layout.faults import observe_placements

from cdxml_om import CDXMLDocument, MutationError, Node, Text

SOURCE = (
    '<CDXML><page><fragment><n id="1" p="-18 10"/><n id="2" p="0 0">'
    '<objecttag Name="stereo"><t p="-5 9" BoundingBox="-5 2.5 5 10.5">'
    '<s size="8">(S)</s></t></objecttag></n><n id="3" p="18 10"/>'
    '<n id="4" p="0 -20"/><b id="5" B="1" E="2"/><b id="6" B="2" E="3"/>'
    '<b id="7" B="2" E="4"/></fragment></page></CDXML>'
)


def _pose(doc):
    text = doc.find(Text)[0]
    return text.position, text.bounding_box, doc.to_svg(strict=True)


def test_dragging_in_steps_and_repeating_the_gesture_does_not_accumulate_drift():
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 1)
    point = atom.position
    before = _pose(doc)
    direct = CDXMLDocument.from_string(SOURCE)
    direct.get(Node, 1).position = (-18, 50)
    after = _pose(direct)
    assert before[0] != after[0]
    for _ in range(3):
        for y in (11, 15, 18, 33, 40, 50):
            atom.position = (-18, y)
        assert _pose(doc) == after
        atom.position = point
        assert _pose(doc) == before


@pytest.mark.parametrize("change", ["position", "box", "resize", "reindex", "disable"])
def test_new_geometry_becomes_the_reference_after_manual_edits_or_reset(change):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 1)
    text = doc.find(Text)[0]
    atom.position = (-18, 30)
    if change == "position":
        text.position = (-3, 13)
    elif change == "box":
        text.bounding_box = (-3, 5, 7, 13)
    elif change == "resize":
        text.runs[0].size = 11
    elif change == "reindex":
        doc.reindex()
    else:
        doc.auto_layout = False
        doc.auto_layout = True
    manual = _pose(doc)
    fresh = CDXMLDocument.from_string(doc.to_string())
    for drawing in (doc, fresh):
        drawing.get(Node, 1).position = (-18, 50)
    assert _pose(doc) == _pose(fresh)
    doc.get(Node, 1).position = (-18, 30)
    assert _pose(doc) == manual


def test_failed_tag_placement_does_not_create_or_replace_an_anchor(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 1)
    text = doc.find(Text)[0]

    def fail(owner, key):
        if owner is text and key == Text.bounding_box.property_id:
            raise RuntimeError("after tag placement")

    for resized in (False, True):
        if resized:
            atom.position = (-18, 20)
            text.runs[0].size = 11
        before = doc.to_string()
        saved = doc._fields.layout.model.origins.copy()
        with monkeypatch.context() as m:
            observe_placements(m, fail)
            with pytest.raises(MutationError, match="rolled back"):
                atom.position = (-18, 50)
                doc.to_string()
        assert doc.to_string() == before
        assert doc._fields.layout.model.origins == saved
    doc.delete(text)
    assert not doc._fields.layout.model.origins
