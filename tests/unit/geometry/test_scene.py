"""The editable drawing consists of local controls and relations with disposable results."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from lxml import etree
from tests.unit.editing.test_composition import MEMBERS
from tests.unit.geometry.test_edit_invariants import caption_document
from tests.unit.layout.test_geometry import LINE
from tests.unit.svg.support import COLLECTED

from cdxml_om import BioShape, BoundingBox, CDXMLDocument, Node, Point2D, TLCSpot
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.layout import Reflow
from cdxml_om.layout.scene.constraints import FrameBounds, Relative

CAPTION = (
    '<CDXML><page><fragment><n id="1" p="10 9" Element="8">'
    '<t id="2" p="6 12"><s>O</s></t></n></fragment></page></CDXML>'
)
SEGMENT = (
    '<CDXML><page><group id="1"><group id="2"><graphic id="3" '
    'GraphicType="Line" BoundingBox="0 0 40 0"/></group></group></page></CDXML>'
)


def compare_after_eviction(doc):
    xml = doc.to_string()
    svg = doc.to_svg(strict=True)
    page = resolve_page(doc.pages[0])
    source = etree.tostring(doc._tree)
    version = doc.geometry_version
    doc.clear_geometry_cache()
    model = doc._fields.layout.model
    assert not model.state
    assert not model.drawing._plans
    assert doc._fields.layout.projection._cached is None
    assert doc.to_svg(strict=True) == svg
    assert doc.to_string() == xml
    restored = resolve_page(doc.pages[0])
    assert restored == page and restored is not page
    assert doc.geometry_version == version
    assert etree.tostring(doc._tree) == source
    doc.clear_geometry_cache()
    assert doc.to_string() == xml


def test_decode_untouched_control_once_and_keep_its_lexical_source(monkeypatch):
    decode = FieldReader.decode_value
    calls = []

    def observe(key, raw, element):
        if key == Node.position.property_id and element.get("id") == "3":
            calls.append(raw)
        return decode(key, raw, element)

    monkeypatch.setattr(FieldReader, "decode_value", staticmethod(observe))
    doc = CDXMLDocument.from_string(LINE.replace('p="20 0"', 'p="020.000, 0"'))
    atom = doc.get(Node, 3)
    original = doc.to_string()
    assert calls == ["020.000, 0"]  # Imported with the indices, before any point read.
    for _ in range(100):
        assert atom.geometry.position == Point2D(20, 0)
        assert atom.position == Point2D(20, 0)
    doc.clear_geometry_cache()
    assert atom.geometry.position == Point2D(20, 0)
    assert doc.to_string() == original
    assert calls == ["020.000, 0"]
    atom.raw_element.set("p", "40 0")
    assert atom.geometry.position == Point2D(40, 0)
    doc.reindex()
    assert atom.position == Point2D(40, 0)


def test_pending_operations_survive_eviction_without_solving_or_advancing_version(monkeypatch):
    doc = CDXMLDocument.from_string(CAPTION)
    atom = doc.get(1)
    atom.geometry.translate(30, 0)
    version = doc.geometry_version

    def unexpected(*args, **kwargs):
        pytest.fail("eviction evaluated a gesture")

    with monkeypatch.context() as m:
        m.setattr(Reflow, "__call__", unexpected)
        doc.clear_geometry_cache()
    assert doc.layout_pending and doc.geometry_version == version
    assert doc.get(2).position == Point2D(36, 12)
    assert not doc.layout_pending


def test_caption_rebuilds_from_atom_and_does_not_replay_prior_gestures(monkeypatch):
    doc = CDXMLDocument.from_string(CAPTION)
    atom, text = doc.get(1), doc.get(2)
    atom.geometry.translate(30, 0)
    assert text.position == Point2D(36, 12)
    model = doc._fields.layout.model
    assert isinstance(model.scene.get(text, POSITION).control, Relative)
    assert not model.schedule
    with monkeypatch.context() as m:

        def no_replay(*args, **kwargs):
            pytest.fail("rebuilding a placement replayed a gesture")

        m.setattr(Composition, "transform", no_replay)
        m.setattr(Reflow, "__call__", no_replay)
        compare_after_eviction(doc)
    doc.clear_geometry_cache()
    atom.geometry.translate(5, 0)
    assert text.position == Point2D(41, 12)
    compare_after_eviction(doc)


def test_crop_recovers_from_ink_and_preserves_manual_margins_across_edits():
    doc = CDXMLDocument.from_string(LINE.replace("0 -1 20 1", "0 -1 24 1", 1))
    atom = doc.get(3)
    atom.geometry.translate(30, 0)
    assert doc.root.bounding_box.right == 50
    scene = doc._fields.layout.model.scene
    # The spare right edge belongs to the document. While ink extends
    # beyond it, recover the envelope from that edge and the current ink.
    crop = scene.get(doc.root, BOX)
    assert crop.control == FrameBounds(fit_ink=True)
    assert crop.drivers == (doc.root,)
    compare_after_eviction(doc)
    doc.clear_geometry_cache()
    atom.geometry.translate(5, 0)
    assert doc.root.bounding_box.right == 55
    atom.position = (20, 0)
    assert doc.root.bounding_box == BoundingBox(0, -1, 24, 1)
    doc.get(4).line_width = 5
    doc.groups[0].geometry.scale(0.75, origin=(0, 0))
    compare_after_eviction(doc)


def test_parent_axes_inherit_rotation_and_scale_and_support_inverse_writes():
    doc = CDXMLDocument.from_string(SEGMENT)
    outer, inner, line = (doc.get(i) for i in (1, 2, 3))
    frozen = inner.geometry.local_space
    outer.geometry.rotate(90)
    outer.geometry.scale(1.5)
    space = inner.geometry.local_space
    assert space == outer.geometry.local_space == line.geometry.parent_space
    assert space.origin == Point2D(20, 0)
    assert (space.degrees, space.factor) == (90, 1.5)
    assert line.geometry.head == Point2D(20, -30)
    assert line.geometry.in_space(frozen).head == Point2D(0, -30)
    handle = line.geometry.in_space(space)
    assert handle.head == Point2D(-20, 0)
    assert handle.tail == Point2D(20, 0)
    handle.translate(2, 3)
    assert handle.head == Point2D(-18, 3)
    assert line.geometry.head == Point2D(15.5, -27)
    line.geometry.head = (14, -15)
    assert handle.head == Point2D(-10, 4)
    local = doc._fields.layout.model.scene.get(line, BOX).control
    assert isinstance(local, LocalControl)
    assert local.value == BoundingBox(10, 4, 42, 3)
    compare_after_eviction(doc)
    inner.geometry.rotate(90, origin=space.origin)
    assert line.geometry.head == Point2D(35, -6)
    assert inner.geometry.local_space.degrees == 180
    assert outer.geometry.local_space.degrees == 90
    assert line.geometry.in_space(inner.geometry.local_space).head == Point2D(-10, 4)
    compare_after_eviction(doc)


def test_unobserved_origin_is_independent_of_implicit_gesture_pivots():
    doc = CDXMLDocument.from_string(SEGMENT)
    outer, line = doc.get(1), doc.get(3)
    outer.geometry.rotate(31, origin=(2, 5))
    outer.geometry.scale(1.3, origin=(20, -3))
    local = line.geometry.in_space(outer.geometry.local_space)
    assert astuple(local.head) == pytest.approx((-20, 0))
    assert astuple(local.tail) == pytest.approx((20, 0))
    compare_after_eviction(doc)


def test_regrouping_rebases_direct_members_and_nested_scopes():
    doc = CDXMLDocument.from_string(MEMBERS)
    fragment, title, other = doc.get(2), doc.get(6), doc.get(7)
    inner = doc.group(fragment, title)
    outer = doc.group(inner, other)
    outer.geometry.rotate(90, origin=(0, 0))
    inner.geometry.scale(1.25, origin=(0, 0))
    expected = [doc.get(i).geometry.position for i in (3, 4, 6, 7)]
    relative = doc.get(3).geometry.relative_position
    doc.clear_geometry_cache()
    doc.ungroup(outer)
    compare_after_eviction(doc)
    doc.ungroup(inner)
    compare_after_eviction(doc)
    assert [doc.get(i).geometry.position for i in (3, 4, 6, 7)] == expected
    assert doc.get(3).geometry.relative_position == relative
    group = doc.group(title, fragment)
    group.geometry.translate(10, 20)
    compare_after_eviction(doc)
    assert title.position == Point2D(expected[2].x + 10, expected[2].y + 20)


@pytest.mark.parametrize("angle", [0, 30, 90])
def test_ungroup_preserves_a_manual_margin_temporarily_consumed_by_ink(angle):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-bio-shape-pathway.cdxml")
    shape = doc.find(BioShape)[0]
    group = doc.group(shape)
    group.geometry.translate(40, 60)
    group.geometry.rotate(angle)
    box = shape.bounding_box
    initial = shape.major_axis_end_3d
    manual = BoundingBox(box.left, box.top, box.right + 10, box.bottom)
    shape.bounding_box = manual
    shape.major_axis_end_3d = (400, 192, 0)
    assert shape.bounding_box.right > manual.right
    doc.clear_geometry_cache()
    doc.ungroup(group)
    doc.clear_geometry_cache()
    shape.major_axis_end_3d = initial
    assert shape.bounding_box == manual
    compare_after_eviction(doc)


@pytest.mark.parametrize("kind", ["node", "fragment", "group", "line", "arrow"])
def test_retiring_a_tracking_constraint_pins_the_caption_even_after_eviction(kind):
    doc = caption_document(kind)
    host, tag, text = doc.get(5), doc.get(10), doc.get(8)
    host.geometry.translate(10, 12)
    previous = text.position
    tag.tracking = False
    doc.pages[0].geometry.scale(2, origin=(0, 0))
    assert text.position == previous
    compare_after_eviction(doc)
    assert text.position == previous


def test_hidden_caption_with_no_remaining_host_ink_can_still_be_serialized():
    doc = caption_document("group")
    doc.get(5).geometry.translate(-25, 0)
    assert doc.get(8).position == Point2D(2, 29)
    for index in (8, 2, 1):
        doc.get(index).visible = False
        _ = doc.to_string()
        doc.clear_geometry_cache()
    assert doc.get(8).position == Point2D(2, 4)
    assert doc.to_string()


def test_rebuilding_a_baseline_during_a_pen_change_uses_the_committed_join():
    def update(cold):
        doc = caption_document("fragment")
        doc.get(2).geometry.translate(-25, 1)
        _ = doc.to_string()
        if cold:
            doc.clear_geometry_cache()
        doc.get(7).line_width = 5
        origin = doc.get(5).geometry.position
        assert doc.get(8).position == Point2D(origin.x + 2, origin.y + 4)
        compare_after_eviction(doc)
        return doc.to_string(), doc.to_svg(strict=True)

    assert update(True) == update(False)


def test_automatic_spot_label_survives_cold_updates_and_can_be_pinned():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    spot = doc.get(TLCSpot, 41)
    tag = spot.object_tags[0]
    label = tag.texts[0]
    doc.pages[0].geometry.translate(1, 2)
    start = label.position
    assert isinstance(doc._fields.layout.model.scene.get(label, POSITION).control, Relative)
    compare_after_eviction(doc)
    doc.clear_geometry_cache()
    spot.rf = 0.37
    moved = label.position
    assert moved.y > start.y and moved.x == start.x
    assert resolve_page(doc.pages[0])[label].anchor == tag.geometry.position
    compare_after_eviction(doc)
    for show in (False, True):
        doc.clear_geometry_cache()
        spot.show_rf = show
        assert label.position == moved
        compare_after_eviction(doc)
    doc.clear_geometry_cache()
    tag.tracking = False
    spot.rf = 0.67
    assert label.position == moved
    compare_after_eviction(doc)


@pytest.mark.parametrize("explicit", [False, True])
def test_precision_is_local_and_a_full_turn_restores_the_original_control(explicit):
    doc = CDXMLDocument.from_string(
        SEGMENT.replace("0 0 40 0", "1.456772612341 0.973531592 34.124588143 0.5442329202651")
    )
    group, line = doc.get(1), doc.get(3)
    xml, basis = doc.to_string(), line.bounding_box
    if explicit:
        line.bounding_box = basis
    for _ in range(12):
        group.geometry.rotate(30, origin=(8.232, 16.412))
        assert line.bounding_box is not None
        scene = doc._fields.layout.model.scene
        record = scene.get(line, BOX)
        if explicit:
            assert isinstance(record.control, LocalControl)
            assert record.control.value == basis
        else:
            # Reading a passive line must leave the exact imported control in place.
            assert record is None
            assert scene.inputs.get(line, BOX).value == basis
        doc.clear_geometry_cache()
    assert line.bounding_box == basis
    assert doc.to_string() == xml


def test_stationary_control_keeps_its_parents_rotated_axes():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group><fragment><n id="1" p="0 0"/></fragment></group></page></CDXML>'
    )
    group = doc.groups[0]
    xml = doc.to_string()
    group.geometry.rotate(90, origin=(0, 0))
    assert group.geometry.local_space.degrees == 90
    doc.clear_geometry_cache()
    assert xml == doc.to_string()
    node = doc.get(1)
    node.geometry.in_space(group.geometry.local_space).translate(3, 4)
    assert node.position == Point2D(-4, 3)
