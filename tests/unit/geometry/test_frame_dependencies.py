"""An authored frame must not be regenerated from an intermediate envelope."""

from dataclasses import astuple
from math import cos, radians, sin

import pytest
from tests.unit.editing.test_geometry_projection import TAGGED_BOND
from tests.unit.geometry.test_geometry_contract import LINE, MOLECULE, framed
from tests.unit.geometry.test_selection_constraints import check_save

from cdxml_om import BoundingBox, CDXMLDocument, MutationError, Point2D
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.layout.scene.constraints import Absent, FrameBounds, Relative, Suspended
from cdxml_om.layout.scene.rules import DerivedRule


def move(host, operation, back):
    if operation == "drag":
        host.geometry.translate(*((-7, -2) if back else (7, 2)))
    elif operation == "scale":
        host.geometry.scale(0.5 if back else 2, origin=(13, 17))
    else:
        host.geometry.rotate(-operation if back else operation, origin=(13, 17))


@pytest.mark.parametrize("level", ["group", "fragment", "page"])
@pytest.mark.parametrize("operation", ["drag", "scale", 90, 33])
@pytest.mark.parametrize(
    "sequence,amount",
    [("host", None)]
    + [(seq, dx) for seq in ("nested", "interleaved") for dx in (1, 10, 100, -100)],
)
def test_member_and_frame_can_be_restored_in_either_order(level, amount, operation, sequence):
    molecule = MOLECULE.replace('p="0 0"', 'p="20 20"').replace('p="50 0"', 'p="80 20"')
    doc, host, frame = framed(level, molecule if level == "fragment" else LINE)
    child = doc.get(4 if level == "fragment" else 1)
    initial = doc.to_string(), doc.to_svg(strict=True)
    point, rect = child.geometry.position, frame.bounding_box

    def observe():
        doc.to_string()
        doc.clear_geometry_cache()

    if sequence != "host":
        child.geometry.translate(amount, 0)
        observe()
    move(host, operation, False)
    observe()
    if sequence == "interleaved":
        # Reverse the child's local displacement in the transformed parent axes.
        dx, dy = amount, 0
        if operation == "scale":
            dx *= 2
        elif operation != "drag":
            dx, dy = amount * cos(radians(operation)), amount * sin(radians(operation))
        child.geometry.translate(-dx, -dy)
        observe()
    move(host, operation, True)
    observe()
    if sequence == "nested":
        child.geometry.translate(-amount, 0)
        observe()
    assert child.geometry.position == point
    assert frame.bounding_box == rect
    assert (doc.to_string(), doc.to_svg(strict=True)) == initial


@pytest.mark.parametrize("level", ["group", "fragment", "page"])
@pytest.mark.parametrize("hidden", [True, False])
def test_empty_and_hidden_frame_rules_project_the_original_corners(level, hidden):
    body = LINE.replace("<graphic", '<graphic Visible="no"') if hidden else ""
    doc, actor, frame = framed(level, body)
    scene = doc._fields.layout.model.scene
    first = frame.bounding_box
    for sign in (1, -1):
        actor.geometry.rotate(sign * 33, origin=(7, -4))
        saved = frame.bounding_box
        rule = scene.get(frame, BOX)
        assert isinstance(rule, DerivedRule) and isinstance(rule.control, FrameBounds)
        assert rule.drivers == (actor,)
        assert scene.origins[frame].rectangle.value == first
        doc.clear_geometry_cache()
        assert frame.bounding_box == saved
    assert frame.bounding_box == first


@pytest.mark.parametrize("level", ["group", "fragment"])
@pytest.mark.parametrize("promote", [True, False])
def test_reparenting_a_rotated_frame_keeps_its_original_corners(level, promote):
    body = (
        f'<{level} id="1" BoundingBox="0 0 100 100"/>'
        '<graphic id="2" GraphicType="Line" BoundingBox="0 0 40 0"/>'
    )
    if promote:
        body = f'<group id="9">{body}</group>'
    doc = CDXMLDocument.from_string(f"<CDXML><page>{body}</page></CDXML>")
    host = doc.get(1)
    host.geometry.rotate(33, origin=(0, 0))
    bounds = host.bounding_box
    if promote:
        doc.ungroup(doc.get(9))
    else:
        doc.group(host, doc.get(2))
    doc.clear_geometry_cache()
    assert host.bounding_box == bounds
    host.geometry.rotate(-33, origin=(0, 0))
    assert host.bounding_box == BoundingBox(0, 0, 100, 100)
    check_save(doc)


def test_a_broken_constraint_keeps_only_its_local_offset_until_repair():
    doc = CDXMLDocument.from_string(TAGGED_BOND)
    scene = doc._fields.layout.model.scene
    node, label = doc.get(1), doc.get(5)
    node.geometry.translate(4, 0)
    assert label.position == Point2D(9, 3)
    assert isinstance(scene.get(label, POSITION).control, Relative)
    doc.rename_id(node, 12, update_references=False)
    rule = scene.get(label, POSITION)
    assert isinstance(rule, DerivedRule) and isinstance(rule.control, Suspended)
    assert rule.control.delta.delta == (2, 0)
    doc.clear_geometry_cache()
    assert label.position == Point2D(9, 3)
    doc.get(3).begin = node
    doc.get(3).geometry.translate(3, 2)
    assert label.position == Point2D(12, 5)
    assert isinstance(scene.get(label, POSITION).control, Relative)
    check_save(doc)


def test_removing_the_last_mark_clears_a_tight_frame_without_a_placeholder_control():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="5" BoundingBox="19.7 19.7 80.3 20.3">'
        + LINE
        + "</group></page></CDXML>"
    )
    frame = doc.get(5)
    doc.delete(doc.get(1))
    assert frame.bounding_box is None
    rule = doc._fields.layout.model.scene.get(frame, BOX)
    assert isinstance(rule, DerivedRule) and isinstance(rule.control, Absent)
    assert not rule.present
    doc.clear_geometry_cache()
    assert frame.bounding_box is None
    assert "BoundingBox" not in frame.raw_attributes


def test_unreachable_multiple_position_does_not_publish_trial_geometry():
    fixed = (
        '<group id="{}"><objecttag Name="F" PositioningType="absolute">'
        '<t p="10 18" BoundingBox="10 10 20 20"><s>X</s></t></objecttag></group>'
    )
    doc = CDXMLDocument.from_string(
        f"<CDXML><page>{fixed.format(1)}{fixed.format(2)}</page></CDXML>"
    )
    both = doc.geometry(doc.get(1), doc.get(2))
    prior = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    position = astuple(both.position)
    both.position = (300, 400)
    with pytest.raises(MutationError, match="position"):
        _ = both.position
    assert astuple(both.position) == position
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == prior
    assert not any(
        isinstance(rule.control, LocalControl)
        for _, _, rule in doc._fields.layout.model.scene.entries()
    )


@pytest.mark.parametrize("owner", ["group", "fragment"])
@pytest.mark.parametrize("strict_drag", [False, True])
def test_a_rigid_drag_never_reconstructs_motion_from_rounded_bond_ink(
    monkeypatch, owner, strict_drag
):
    from cdxml_om.layout.logical import LogicalGeometry

    box = ' BoundingBox="0 0 250 110"'
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10"{box if owner == "group" else ""}>'
        f'<fragment id="11"{box if owner == "fragment" else ""}>'
        '<n id="1" p="10 20"/><n id="2" p="50 20"/><n id="3" p="10 60"/>'
        '<b id="4" B="1" E="2"/><b id="5" B="1" E="3"/></fragment></group></page></CDXML>'
    )
    target = doc.get(10 if owner == "group" else 11)
    if strict_drag:
        monkeypatch.setattr(LogicalGeometry, "_inherit", lambda *args: False)
    dx, dy = 1.34567890123, -2.23456789016
    doc.get(10).geometry.translate(dx, dy)
    doc.get(1).geometry.translate(12, 6)
    doc.get(10).geometry.translate(dx, dy)
    assert target.bounding_box == BoundingBox(2 * dx, 2 * dy, 250 + 2 * dx, 110 + 2 * dy)
    check_save(doc)


@pytest.mark.parametrize("operation", ["fragment", "wrapper", "both", "selected", "reverse"])
@pytest.mark.parametrize("delta", [(5, 0), (0.25, 8)])
def test_frames_follow_both_endpoints_of_an_interfragment_bond(operation, delta):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="5"><fragment id="1"><n id="2" p="10 50"/>'
        '<b id="6" B="2" E="4"/></fragment></group><fragment id="3">'
        '<n id="4" p="100 50"/></fragment></page></CDXML>'
    )
    fragment, peer, other, group = (doc.get(i) for i in (1, 3, 4, 5))
    fragment.bounding_box = fragment.geometry.bounds
    group.bounding_box = group.geometry.bounds
    subject = {
        "fragment": fragment.geometry,
        "wrapper": group.geometry,
        "both": doc.geometry(group, peer),
        "selected": doc.geometry(group, other),
        "reverse": doc.geometry(other, group),
    }[operation]
    dx, dy = delta
    before = doc.to_string(), doc.to_svg(strict=True)
    subject.translate(dx, dy)
    expected = (
        Point2D(100, 50) if operation in ("fragment", "wrapper") else Point2D(100 + dx, 50 + dy)
    )
    assert other.position == expected and doc.get(2).position == Point2D(10 + dx, 50 + dy)
    assert fragment.bounding_box == fragment.geometry.bounds
    assert group.bounding_box == group.geometry.bounds
    check_save(doc)
    subject.translate(-dx, -dy)
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True)) == before
