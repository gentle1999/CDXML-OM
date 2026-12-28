"""Reads, trial layouts and failed edits must not change the published geometry."""

from dataclasses import astuple

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.layout import Layout

CROP = ' BoundingBox="0 0 130 130"'
FRAME = ' BoundingBox="0 0 100 100"'
LINE = '<graphic id="1" GraphicType="Line" BoundingBox="20 20 80 20"/>'
ARROW = '<arrow id="1" Head3D="80 20 0" Tail3D="20 20 0"/>'
MOLECULE = '<n id="1" p="20 20"/><n id="3" p="80 20"/><b id="4" B="1" E="3"/>'


def document(child, *, crop="", outer=False):
    tag = "fragment" if child == MOLECULE else "group"
    body = f'<{tag} id="5"{FRAME}>{child}</{tag}>'
    if outer:
        body = f'<group id="6"{CROP}>{body}</group>'
    return CDXMLDocument.from_string(f"<CDXML{crop}><page>{body}</page></CDXML>")


def published(doc, group):
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    current = astuple(group.geometry.position)
    doc.clear_geometry_cache()
    assert doc.to_string() == xml
    assert doc.to_svg(strict=True) == svg
    reopened = CDXMLDocument.from_string(xml)
    assert reopened.to_svg(strict=True) == svg
    assert astuple(reopened.get(group.id).geometry.position) == pytest.approx(current)
    return current, xml, svg


@pytest.mark.parametrize("name, member", [("FigS27", 81930), ("FigS31", 63929)])
@pytest.mark.parametrize("retarget", [False, True])
def test_real_group_drag_and_its_inverse_do_not_depend_on_intervening_reads(name, member, retarget):
    def edit(peek):
        doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026" / f"{name}.cdxml")
        item = doc.get(member)
        group = doc.group(item)
        target = astuple(group.geometry.position)
        _ = group.bounding_box, item.geometry.position
        group.geometry.translate(10, 1)
        if peek:
            _ = group.bounding_box
        group.geometry.translate(-10, -1)
        if retarget:
            target = (300, 250)
            group.geometry.position = target
        center, xml, svg = published(doc, group)
        assert center == pytest.approx(target, abs=0.005, rel=0)
        return xml, svg

    assert edit(False) == edit(True)


@pytest.mark.parametrize(
    "child",
    [LINE, ARROW, "<group>" + LINE + "</group>", MOLECULE],
    ids=["line", "arrow", "nested", "bond"],
)
@pytest.mark.parametrize("outer", [False, True])
@pytest.mark.parametrize("second", [(20, 0), (-20, 0), (-10, -1)])
def test_late_measurement_of_the_previous_frame_is_private(child, outer, second):
    def edit(peek):
        doc = document(child, crop="" if outer else CROP, outer=outer)
        group = doc.get(5)
        doc.get(1).geometry.translate(120, 0)
        group.geometry.translate(10, 1)
        if peek:
            _ = doc.to_string()
        group.geometry.translate(*second)
        return published(doc, group)

    assert edit(False) == edit(True)


@pytest.mark.parametrize("attribute", ["position", "absolute_position", "relative_position"])
@pytest.mark.parametrize("container", ["group", "nested", "crop", "fragment"])
@pytest.mark.parametrize("shift", [1.004, 120, 120.004, 120.006])
@pytest.mark.parametrize("delta", [1, 1.002, 1.004, 1.006, -1.003])
def test_final_position_includes_rounded_ink_and_authored_margins(
    attribute, container, shift, delta
):
    doc = document(
        MOLECULE if container == "fragment" else LINE, crop=CROP if container == "crop" else ""
    )
    group = doc.get(5)
    if container == "nested":
        doc.group(group)
    doc.get(1).geometry.translate(shift, 0)
    where = getattr(group.geometry, attribute)
    _ = group.bounding_box
    goal = (round(where.x + delta, 9), where.y)
    setattr(group.geometry, attribute, goal)
    assert astuple(getattr(group.geometry, attribute)) == pytest.approx(goal, abs=0.005, rel=0)
    published(doc, group)
    assert astuple(getattr(group.geometry, attribute)) == pytest.approx(goal, abs=0.005, rel=0)


def conflict(separate):
    outside = "</page><page>" if separate else ""
    return CDXMLDocument.from_string(
        '<CDXML><page><group id="5"><objecttag id="10" Name="T" Tracking="yes" '
        'PositioningType="absolute"><t id="8" p="100 100" BoundingBox="100 90 110 104">'
        f"<s>A</s></t></objecttag></group>{outside}"
        '<graphic id="2" GraphicType="Line" BoundingBox="5 5 20 5"/>'
        "</page></CDXML>"
    )


@pytest.mark.parametrize("separate", [False, True])
@pytest.mark.parametrize("operation", ["serialize", "svg", "read", "validate"])
@pytest.mark.parametrize("distance", [1, 10, 123])
def test_rejected_partial_batch_never_aliases_a_layout_revision(separate, operation, distance):
    doc = conflict(separate)
    line, fixed = doc.get(2), doc.get(5)
    layout = Layout()
    fixed.geometry.position = (220, 350)
    base = doc.geometry_version
    assert line.geometry.position.x == 12.5
    box = layout.page(line).frame(line)
    line.geometry.translate(distance, 0)
    assert line.geometry.position.x == 12.5 + distance
    attempted = doc.geometry_version
    assert doc.layout_pending
    with pytest.raises(MutationError, match="fixed"):
        match operation:
            case "serialize":
                doc.to_string()
            case "svg":
                doc.to_svg(page=1, strict=True)
            case "read":
                _ = fixed.geometry.position
            case "validate":
                doc.validate()
    assert doc.geometry_version > attempted > base
    assert line.geometry.position.x == 12.5 + distance
    fresh = Layout().page(line).frame(line)
    assert fresh.left == pytest.approx(box.left + distance)
    assert layout.page(line).frame(line) == fresh
    assert not doc.layout_pending
    published(doc, line)


def test_a_new_edit_cannot_reuse_an_aborted_revision():
    doc = conflict(False)
    before = doc.geometry_version
    doc.get(5).geometry.position = (220, 350)
    attempted = doc.geometry_version
    layout = Layout()
    line = doc.get(2)
    _ = layout.page(line).frame(line)
    with pytest.raises(MutationError):
        doc.to_string()
    assert doc.geometry_version == before
    line.geometry.translate(10, 0)
    assert doc.geometry_version > attempted
    assert layout.page(line).frame(line).left == pytest.approx(14.7)
