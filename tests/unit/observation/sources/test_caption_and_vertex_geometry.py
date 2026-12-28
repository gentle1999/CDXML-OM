"""Imported caption hosts and spatial controls remain live on a fresh projection."""

from __future__ import annotations

import re
from contextlib import nullcontext
from dataclasses import astuple
from math import cos, radians, sin
from xml.etree import ElementTree as ET

import pytest
from tests.exports import marked_cdxml
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Fragment, Node, ObjectTag
from cdxml_om.canvas import Canvas, EnergyProfile, EquilibriumArrow, Level, Stroke


def _svg(source):
    return svg_without_cdxml_ids(source.to_svg(frame="page", padding=0, strict=True))


def _words(source):
    return tuple(node.text for node in ET.fromstring(_svg(source)).findall(".//{*}tspan"))


def _open(body):
    xml = f'<CDXML><page id="1" BoundingBox="0 0 280 170">{body}</page></CDXML>'
    source = CDXMLDocument.from_string(xml)
    assert not source.validate().errors
    canvas = Canvas.from_string(xml, unit="pt")
    assert canvas.layout().to_cdxml() == marked_cdxml(source)
    assert _svg(canvas.layout()) == _svg(source)
    return canvas


def _pair(canvas):
    fresh = canvas.rebuild()
    current = canvas.layout()
    assert _svg(fresh) == _svg(canvas.rebuild())
    for drawing in (current, fresh):
        native = drawing.to_document()
        assert not native.validate().errors
        assert _svg(native) == _svg(drawing)
        native.clear_geometry_cache()
        assert _svg(native) == _svg(drawing)
        assert _svg(Canvas.from_string(drawing.to_cdxml(), unit="pt").layout()) == _svg(drawing)
    return current, fresh


def _tracked(host, *, tracking=True):
    x = 53 if host == "node" else 78
    extra = "" if tracking else 'Tracking="no"'

    def tag(place):
        if place != host:
            return ""
        return (
            f'<objecttag Name="Tag" {extra} PositioningType="offset" PositioningOffset="3 5">'
            f'<t id="7" p="{x} 45"><s size="10">X</s></t></objecttag>'
        )

    return _open(
        f'<group id="8"><fragment id="2"><n id="3" p="50 40">{tag("node")}</n>'
        f'<n id="4" p="100 40"/><b id="5" B="3" E="4">{tag("bond")}</b>'
        f"{tag('fragment')}</fragment>{tag('group')}</group>"
    )


def _tag_values(drawing):
    (tag,) = drawing.to_document().find(ObjectTag)
    text = tag.texts[0]
    return (*astuple(tag.positioning_offset), *astuple(text.position), text.runs[0].size)


@pytest.mark.parametrize("host", ["node", "bond"])
@pytest.mark.parametrize("action", ["rotate", "scale", "translate", "stationary"])
def test_molecular_offset_vector_and_upright_text(host, action):
    canvas = _tracked(host, tracking=action != "stationary")
    assert _svg(canvas.layout()) == _svg(canvas.rebuild())
    x = 53 if host == "node" else 78
    if action == "rotate":
        canvas.get(2).rotate(90, origin=canvas.get(8).from_page((50, 40)))
        expected = (-5, 3, 45, 43 + x - 53, 10)
    elif action == "scale":
        canvas.get(2).scale(2, origin=canvas.get(8).from_page((50, 40)))
        expected = (6, 10, 50 + 2 * (x - 50), 50, 10)
    elif action == "stationary":
        canvas.get(8).rotate(90, origin=(50, 40))
        expected = (3, 5, x, 45, 10)
    else:
        canvas.get(8).translate(9, 4)
        expected = (3, 5, x + 9, 49, 10)
    current, fresh = _pair(canvas)
    assert _tag_values(current) == pytest.approx(expected)
    assert _tag_values(fresh) == pytest.approx(expected)
    assert _svg(fresh) == _svg(current)


@pytest.mark.parametrize("host", ["group", "fragment"])
def test_container_offset_follows_body_when_only_one_child_moves(host):
    canvas = _tracked(host)
    assert _svg(canvas.layout()) == _svg(canvas.rebuild())
    canvas.get(3).translate(12, 8)
    current, fresh = _pair(canvas)
    expected = (3, 5, 84, 49, 10)
    for drawing in (current, fresh):
        (tag,) = drawing.to_document().find(ObjectTag)
        assert astuple(tag.parent.geometry.position) == pytest.approx((81, 44))
        assert _tag_values(drawing) == pytest.approx(expected)
    assert _svg(fresh) == _svg(current)


def test_dragging_one_endpoint_moves_the_midpoint_but_does_not_turn_the_bond_offset():
    canvas = _tracked("bond")
    canvas.get(3).translate(12, 8)
    current, fresh = _pair(canvas)
    assert _svg(fresh) == _svg(current)
    for drawing in (current, fresh):
        assert _tag_values(drawing) == pytest.approx((3, 5, 84, 49, 10))


def _asymmetric(host):
    tag = (
        '<objecttag Name="Tag" PositioningType="offset" PositioningOffset="3 5">'
        '<t id="7" p="78 45"><s size="10">X</s></t></objecttag>'
    )
    return _open(
        '<group id="8"><fragment id="2"><n id="3" p="50 40"/><n id="4" p="100 40"/>'
        '<n id="9" p="45 23"/><b id="5" B="3" E="4"/><b id="6" B="3" E="9"/>'
        f"{tag if host == 'fragment' else ''}</fragment>{tag if host == 'group' else ''}</group>"
    )


def _body(drawing):
    (tag,) = drawing.to_document().find(ObjectTag)
    return astuple(tag.parent.geometry.position)


@pytest.mark.parametrize("host", ["fragment", "group"])
@pytest.mark.parametrize("mode", ["single", "implicit", "explicit"])
def test_offset_pivot_is_independent_of_a_preview_between_child_and_host_edits(host, mode):
    def turn(canvas):
        canvas.get(8).rotate(37, origin=(50, 40))
        canvas.get(8).scale(2, origin=(50, 40))

    def projected(x, y):
        a, b = cos(radians(37)), sin(radians(37))
        return 50 + 2 * (a * (x - 50) - b * (y - 40)), 40 + 2 * (b * (x - 50) + a * (y - 40))

    # The offset is relative to the axis-aligned body. Its midpoint need
    # not turn rigidly with this triangular arrangement of the atoms.
    reference = _asymmetric(host)
    x, y = _body(reference.layout())
    tx, ty = projected(x + 3, y + 5)
    turn(reference)
    rx, ry = _body(reference.layout())
    px, py = projected(78, 45)

    canvas = _asymmetric(host)
    with canvas.transaction() if mode == "explicit" else nullcontext():
        canvas.get(4).translate(16, -5)
        if mode != "single":
            canvas.layout()
        turn(canvas)
    current, fresh = _pair(canvas)
    assert _svg(fresh) == _svg(current)
    fx, fy = _body(current)
    for drawing in (current, fresh):
        assert _tag_values(drawing) == pytest.approx(
            (tx - rx, ty - ry, px + fx - rx, py + fy - ry, 20)
        )


def test_rollback_keeps_the_same_body_anchor_for_a_later_turn():
    canvas = _asymmetric("group")
    canvas.get(4).translate(16, -5)
    baseline = canvas.layout().to_cdxml()
    with pytest.raises(RuntimeError, match="abort"):
        with canvas.transaction():
            canvas.get(8).rotate(37, origin=(50, 40))
            assert _svg(canvas.layout()) == _svg(canvas.rebuild())
            raise RuntimeError("abort")
    assert canvas.layout().to_cdxml() == baseline
    canvas.get(8).rotate(37, origin=(50, 40))
    current, fresh = _pair(canvas)
    assert _svg(current) == _svg(fresh)
    assert _tag_values(current) == pytest.approx(_tag_values(fresh))


def _molecule_like(kind):
    source = Canvas(unit="pt")
    page = source.add_page(width=260, height=180)
    if kind == "divider":
        page.stage_divider(at=(65, 10), height=100)
    elif kind == "equilibrium":
        arrow = page.equilibrium_arrow(at=(110, 100), length=55)
        arrow.label("Top", gap=7)
    else:
        profile = page.energy_profile(width=40)
        a = profile.level(at=(75, 66))
        b = profile.level(at=(165, 110))
        profile.path(a, b)
    if kind == "inferred":
        # Remove only the optional drawing hints. Keep the same native topology.
        return CDXMLDocument.from_string(re.sub(r"<annotation [^>]+/>", "", source.to_cdxml()))
    return source.to_document()


def _add_label(owner, index=0):
    label = owner.object_tags.create(name="test").texts.create(position=(15 + 18 * index, 27))
    label.runs.create(size=10, content=f"Probe{index}")


@pytest.mark.parametrize(
    "kind,member",
    [
        ("marked", "start"),
        ("marked", "center"),
        ("marked", "end"),
        ("marked", "arm"),
        ("marked", "route"),
        ("inferred", "start"),
        ("inferred", "route"),
        ("divider", "start"),
        ("divider", "arm"),
        ("equilibrium", "caption"),
        ("equilibrium", "arrow"),
    ],
)
def test_labels_on_nonprimary_native_members_are_visible_before_any_edit(kind, member):
    doc = _molecule_like(kind)
    if kind == "equilibrium":
        group = doc.pages[0].groups[0]
        owner = group.texts[0] if member == "caption" else group.arrows[0]
    else:
        fragment = doc.pages[0].fragments[0]
        if member in ("start", "center", "end"):
            owner = fragment.nodes[("start", "center", "end").index(member)]
        else:
            owner = fragment.bonds[0 if member == "arm" else -1]
    _add_label(owner)
    assert not doc.validate().errors
    canvas = Canvas.from_document(doc, unit="pt")
    assert isinstance(canvas.get(owner.id), (Level, EnergyProfile, Stroke, EquilibriumArrow))
    current, fresh = _pair(canvas)
    assert "Probe0" in _words(current)
    assert "Probe0" in _words(fresh)
    assert _svg(fresh) == _svg(current)


@pytest.mark.parametrize("kind", ["inferred", "divider", "equilibrium"])
def test_member_caption_keeps_its_specific_host_across_two_translations(kind):
    source = _molecule_like(kind)
    if kind == "equilibrium":
        host = source.pages[0].groups[0].texts[0]
    else:
        host = source.find(Node)[0]
    _add_label(host)
    canvas = Canvas.from_document(source, unit="pt")
    for i in (1, 2):
        canvas.get(host.id).translate(6, 3)
        current, fresh = _pair(canvas)
        assert _svg(fresh) == _svg(current)
        for drawing in (current, fresh):
            doc = drawing.to_document()
            (tag,) = doc.find(ObjectTag)
            if kind == "equilibrium":
                assert tag.parent is doc.pages[0].groups[0].texts[0]
            else:
                assert tag.parent is doc.find(Node)[0]
            assert astuple(tag.texts[0].position) == pytest.approx((15 + 6 * i, 27 + 3 * i))


@pytest.mark.parametrize("kind", ["marked", "inferred", "divider"])
def test_all_member_depth_coordinates_survive_reconstruction(kind):
    source = _molecule_like(kind)
    for index, node in enumerate(source.find(Node)):
        node.xyz = (node.position.x + 5, node.position.y + 9, 7 + index)
    assert not source.validate().errors
    canvas = Canvas.from_string(source.to_string(), unit="pt")
    current, fresh = _pair(canvas)
    assert _svg(current) == _svg(fresh)
    expected = [n.xyz for n in source.find(Node)]
    assert [n.xyz for n in current.to_document().find(Node)] == expected
    assert [n.xyz for n in fresh.to_document().find(Node)] == expected


@pytest.mark.parametrize("kind", ["marked", "inferred", "divider"])
def test_each_member_has_its_own_spatial_origin_after_resizing_and_turning(kind):
    source = _molecule_like(kind)
    count = 2 if kind == "divider" else 3
    nodes = source.find(Node)[:count]
    for index, node in enumerate(nodes):
        node.xyz = (node.position.x + index + 5, node.position.y + 9, index + 7)
    canvas = Canvas.from_document(source, unit="pt")
    owner = canvas.get(nodes[0].id)
    if kind == "divider":
        owner.end = (72, 126)
    else:
        owner.width = 60
    owner.rotate(90)
    owner.scale(2)
    current, fresh = _pair(canvas)
    assert _svg(current) == _svg(fresh)
    for drawing in (current, fresh):
        for index, node in enumerate(drawing.to_document().find(Node)[:count]):
            x, y = astuple(node.position)
            assert astuple(node.xyz) == pytest.approx((x - 18, y + 2 * (index + 5), index + 7))


def test_s31_with_one_extra_native_label_on_an_energy_endpoint():
    doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026/FigS31.cdxml")
    fragment = doc.get(Fragment, 61849)
    tip = fragment.nodes[0]
    _add_label(tip)
    assert not doc.validate().errors
    canvas = Canvas.from_document(doc, unit="pt")
    assert isinstance(canvas.get(tip.id), Level)
    assert canvas.object_id(canvas.get(tip.id)) != tip.id
    current, fresh = _pair(canvas)
    assert "Probe0" in _words(current)
    assert "Probe0" in _words(fresh)


@pytest.mark.parametrize("owner", [None, 3, 2, 8], ids=["no-edit", "atom", "fragment", "group"])
def test_first_2d_motion_controls_the_next_3d_assignment_after_reopen(owner):
    canvas = _open(
        '<group id="8"><fragment id="2"><n id="3" xyz="50 40 9"/>'
        '<n id="4" p="100 40"/><b id="5" B="3" E="4"/></fragment></group>'
    )
    if owner is not None:
        canvas.get(owner).translate(8, 6)
    current, fresh = _pair(canvas)
    assert _svg(fresh) == _svg(current)

    def next_edit(drawing):
        doc = CDXMLDocument.from_string(drawing.to_cdxml())
        doc.clear_geometry_cache()
        node = doc.find(Node)[0]
        node.xyz = (70, 30, 20)
        visible = _svg(doc)
        doc.clear_geometry_cache()
        assert _svg(doc) == visible
        assert _svg(CDXMLDocument.from_string(doc.to_string())) == visible
        assert not doc.validate().errors
        return astuple(node.geometry.position), visible

    expected = (70, 30) if owner is None else (58, 46)
    saved, derived = next_edit(current), next_edit(fresh)
    assert saved[0] == pytest.approx(expected)
    assert derived[0] == pytest.approx(expected)
    assert saved[1] == derived[1]


@pytest.mark.parametrize("accepted", [True, False])
def test_only_an_applied_planar_gesture_materializes_an_isolated_atom(accepted):
    canvas = _open('<fragment id="2"><n id="3" xyz="50 40 9" Element="8"/></fragment>')
    canvas.get(2).translate(8, 6)
    if accepted:
        canvas.layout()
    canvas.get(2).translate(-8, -6)
    for drawing in _pair(canvas):
        (node,) = drawing.to_document().find(Node)
        assert astuple(node.xyz) == pytest.approx((50, 40, 9))
        if accepted:
            assert astuple(node.position) == pytest.approx((50, 40))
        else:
            assert node.position is None


@pytest.mark.parametrize("kind", ["marked", "inferred", "divider"])
def test_member_xyz_is_a_live_fallback_after_clearing_p(kind):
    doc = _molecule_like(kind)
    vertex = doc.find(Node)[0]
    expected = (vertex.position.x - 11, vertex.position.y + 7)
    vertex.xyz = (*expected, 9)
    assert not doc.validate().errors
    current, fresh = _pair(Canvas.from_document(doc, unit="pt"))
    assert _svg(fresh) == _svg(current)
    output = []
    for drawing in (current, fresh):
        native = CDXMLDocument.from_string(drawing.to_cdxml())
        node = native.find(Node)[0]
        node.position = None
        native.clear_geometry_cache()
        assert not native.validate().errors
        assert node.geometry.position is not None
        assert astuple(node.geometry.position) == pytest.approx(expected)
        output.append(_svg(native))
    assert output[0] == output[1]


@pytest.mark.parametrize("host", ["node", "fragment"])
def test_continuing_after_saving_either_projection_preserves_the_same_attached_text(host):
    canvas = _tracked(host)
    if host == "node":
        canvas.get(2).rotate(90, origin=canvas.get(8).from_page((50, 40)))
    else:
        canvas.get(3).translate(12, 8)
    current, fresh = _pair(canvas)

    def next_edit(drawing):
        saved = Canvas.from_string(drawing.to_cdxml(), unit="pt")
        saved.pages[0].children[0].translate(5, 10)
        result, rebuilt = _pair(saved)
        assert _svg(result) == _svg(rebuilt)
        return _tag_values(result)

    expected = (-5, 3, 50, 53, 10) if host == "node" else (3, 5, 89, 59, 10)
    assert next_edit(current) == pytest.approx(expected)
    assert next_edit(fresh) == pytest.approx(expected)


@pytest.mark.parametrize("index", [0, 1], ids=["endpoint", "center"])
def test_distinct_native_label_coordinates_must_remain_distinct(index):
    def views(x):
        source = _molecule_like("inferred")
        node = source.find(Node)[index]
        text = node.object_tags.create(name="Tag").texts.create(position=(x, 27))
        text.runs.create(size=10, content="Mark")
        assert not source.validate().errors
        current, fresh = _pair(Canvas.from_document(source, unit="pt"))
        return _svg(current), _svg(fresh)

    left, right = views(15), views(85)
    assert left[0] != right[0]
    assert left[1] != right[1]
    assert left[0] == left[1] and right[0] == right[1]
