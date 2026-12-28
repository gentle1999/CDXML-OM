"""Component frames and owned fields survive a branch through the typed OM."""

import xml.etree.ElementTree as ET

import pytest
from tests.exports import marked_cdxml

from cdxml_om import CDXMLDocument, MutationError, ObjectDeletionError, Point2D
from cdxml_om.canvas import Bond, Canvas, Component, EnergyProfile, Group, Molecule
from cdxml_om.layout.scene import Scene

AXES = "cdxml-om.local-cm"


def _add(host, point):
    if isinstance(host, EnergyProfile):
        return host.level(at=point)
    if isinstance(host, Molecule):
        return host.atom("O", at=point)
    assert isinstance(host, Group)
    return host.text("new", at=point)


@pytest.mark.parametrize("kind", ["group", "molecule", "profile"])
@pytest.mark.parametrize("gesture", ["shift", "rotate", "scale", "combined"])
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("xml", [False, True])
def test_motion_keeps_local_insertions_and_native_ink(kind, gesture, nested, xml):
    board = Canvas(unit="pt")
    parent = board.add_page(width=730, height=570)
    if nested:
        parent = parent.group(at=(110, 84))
        parent.rotate(25)
        parent.scale(1.25)
    if kind == "group":
        host = parent.group(at=(60, 45))
        old = host.text("old", at=(15, 5))
        host.line((10, 30), (32, 48))
        host.rectangle(at=(0, 10), size=(42, 12), radius=1)
        host.arrow((10, 45), (20, 68))
    elif kind == "molecule":
        host = parent.molecule(at=(60, 45))
        old = host.atom("N", at=(15, 5))
        host.bond(old, host.atom("C", at=(50, 16)))
    else:
        host = parent.energy_profile(at=(60, 45), width=20)
        old = host.level(at=(15, 5))
        old.text("note", at=(0, -10))
        host.path(old, host.level(at=(53, 18)))
    host.rotate(11)
    host.scale(1.1)
    native = board.to_document()
    key, prior = board.object_id(host), board.object_id(old)
    handle = native.get(key).geometry
    pivot = (30, 50)
    if gesture in ("rotate", "combined"):
        host.rotate(39, origin=pivot)
        handle.rotate(39, origin=parent.to_page(pivot))
    if gesture in ("scale", "combined"):
        host.scale(1.5, origin=pivot)
        handle.scale(1.5, origin=parent.to_page(pivot))
    if gesture in ("shift", "combined"):
        host.translate(20, -13)
        a, b = parent.to_page((0, 0)), parent.to_page((20, -13))
        handle.translate(b[0] - a[0], b[1] - a[1])

    expected = Canvas.from_document(board.to_document(), unit="pt")
    actual = (
        Canvas.from_string(native.to_string(), unit="pt")
        if xml
        else Canvas.from_document(native, unit="pt")
    )
    restored = actual.get(key)
    assert type(restored) is type(host)
    assert actual.get(prior).page_position == pytest.approx(old.page_position)
    assert actual.get(prior).position == pytest.approx(old.position)
    assert restored.page_position == pytest.approx(host.page_position)
    assert actual.to_svg() == expected.to_svg()
    for canvas in (expected, actual):
        added = _add(canvas.get(key), (25, -5))
        doc = canvas.to_document()
        assert not doc.validate().errors
        point = doc.get(canvas.object_id(added)).position
        assert (point.x, point.y) == pytest.approx(host.to_page((25, -5)), abs=1e-8)
    assert actual.to_svg() == expected.to_svg()


@pytest.mark.parametrize("mode", ["logical", "manual", "live"])
def test_sheet_inset_and_marker_edits_use_the_current_revision(mode):
    doc = CDXMLDocument.from_string(
        '<CDXML><page BoundingBox="10 25 500 600"><group id="2">'
        '<t id="3" p="90 64"><s>A</s></t>'
        '<annotation id="4" Keyword="cdxml-om.local-cm" Content="2.54 1.27 0 1"/>'
        "</group></page></CDXML>"
    )
    if mode == "live":
        _ = doc.tree
    elif mode == "manual":
        doc.auto_layout = False
    note = doc.get(4)
    host = doc.get(2)
    host.geometry.rotate(90, origin=(82, 61))
    assert list(map(float, note.content.split())) == pytest.approx([2.54, 1.27, 90, 1])
    host.geometry.translate(72, 0)
    doc.clear_geometry_cache()
    assert list(map(float, note.content.split())) == pytest.approx([5.08, 1.27, 90, 1])
    canvas = Canvas.from_document(doc, unit="pt")
    added = canvas.get(2).text("after", at=(12, 5))
    assert canvas.to_document().get(canvas.object_id(added)).position == Point2D(149, 73)
    # A direct metadata edit overrides the projection, even if it restores
    # exactly the spelling in the original source.
    note.content = "2.54 1.27 0 1"
    host.geometry.translate(0, 72)
    note.keyword = "opaque"
    host.geometry.translate(0, 72)
    assert list(map(float, note.content.split())) == pytest.approx([2.54, 3.81, 0, 1])
    assert CDXMLDocument.from_string(doc.to_string()).get(4).content == note.content


def test_activating_a_marker_does_not_apply_an_earlier_queued_motion():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><t p="5 6"><s>A</s></t>'
        '<annotation id="2" Keyword="other" Content="1 1 0 1"/></group></page></CDXML>'
    )
    group, note = doc.get(1), doc.get(2)
    group.geometry.translate(10, 20)
    note.keyword = AXES
    assert note.content == "1 1 0 1"
    group.geometry.translate(72, 0)
    assert list(map(float, note.content.split())) == pytest.approx([3.54, 1, 0, 1])


def test_failed_pen_and_frame_publication_rolls_back_the_whole_gesture(monkeypatch):
    board = Canvas(unit="pt")
    group = board.add_page(width=300, height=180).group(at=(10, 20))
    group.line((1, 1), (90, 1))
    doc = board.to_document()
    host = doc.get(board.object_id(group))
    marker = host.annotations[0]
    before = doc.to_string()
    publish = Scene.publish

    def fail_on_scale(scene, owner, key, rule, undo):
        publish(scene, owner, key, rule, undo)
        if owner is marker and rule.control.value.endswith(" 2.0"):
            raise RuntimeError("fail after publishing the scaled axes")

    with monkeypatch.context() as patch:
        patch.setattr(Scene, "publish", fail_on_scale)
        host.geometry.translate(36, 0)
        host.geometry.scale(2, origin=(0, 0))
        with pytest.raises(MutationError):
            doc.to_string()
    assert doc.to_string() == before
    host.geometry.scale(2, origin=(0, 0))
    assert host.graphics[0].line_width == 1.2
    assert Canvas.from_document(doc, unit="pt").get(host.id).page_position == pytest.approx(
        (20, 40)
    )


def test_reparent_transports_the_surviving_child_axes_and_preserves_opaque_siblings():
    board = Canvas(unit="pt")
    outer = board.add_page(width=700, height=680).group(at=(20, 10))
    outer.rotate(15)
    outer.scale(2)
    inner = outer.group(at=(120, 35))
    inner.rotate(47)
    inner.scale(3)
    graph = inner.molecule(at=(9, 17))
    graph.rotate(-15)
    graph.scale(1.2)
    graph.atom("O", at=(10, 10))
    native = board.to_document()
    parent, retired, child = (native.get(board.object_id(i)) for i in (outer, inner, graph))
    marker = retired.annotations[0]
    extension = retired.annotations.create(keyword="cdxml-om.vendor", content="abc")
    child.geometry.translate(3, -2)
    expected = graph.to_page((20, 30))
    promoted = native.ungroup(retired)
    assert promoted == (child, extension)
    assert marker.parent is None and native.get(marker.id) is None
    assert extension.parent is parent and extension.content == "abc"
    assert [row.keyword for row in parent.annotations].count(AXES) == 1
    wrapper = native.group(child)
    assert wrapper.id != wrapper.annotations[0].id
    reopened = Canvas.from_document(native, unit="pt")
    point = reopened.get(child.id).to_page((20, 30))
    assert point == pytest.approx((expected[0] + 3, expected[1] - 2))
    wrapper.geometry.rotate(45, origin=(100, 150))
    wrapper.geometry.scale(1.5, origin=(100, 150))
    before = Canvas.from_document(native, unit="pt")
    assert native.ungroup(wrapper) == (child,)
    assert not native.validate().errors
    after = Canvas.from_string(native.to_string(), unit="pt")
    assert after.to_svg() == before.to_svg()
    assert after.get(child.id).to_page((20, 30)) == pytest.approx(
        before.get(child.id).to_page((20, 30))
    )


def test_ungroup_protects_referenced_frame_and_preserves_unknown_content_and_tails():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><group id="2"><!--before-->'
        '<annotation id="3" Keyword="cdxml-om.local-cm" Content="1 2 0 1"/>tail'
        '<vendor a="x"/><?probe vendor?></group>'
        '<t id="4" p="40 60" SupersededBy="3"><s>external</s></t></group></page></CDXML>'
    )
    inner, note = doc.get(2), doc.get(3)
    inner.geometry.translate(5, -3)
    before = doc.to_string()
    with pytest.raises(ObjectDeletionError):
        doc.ungroup(inner)
    with pytest.raises(MutationError):
        doc.group(note)
    assert doc.to_string() == before
    doc.get(4).superseded_by = None
    (vendor,) = doc.ungroup(inner)
    assert vendor.parent is doc.get(1)
    assert '<!--before-->tail<vendor a="x"/><?probe vendor?>' in doc.to_string()


@pytest.mark.parametrize("reference", ["center", "endpoint", "ambiguous"])
def test_owned_sibling_labels_follow_typed_motion_and_grouping(reference):
    board = Canvas(unit="pt")
    profile = board.add_page(width=640, height=450).energy_profile(at=(100, 45), width=20)
    level = profile.level(at=(10, 15))
    title = level.text("note", at=(0, -5))
    doc = board.to_document()
    host, text = (doc.get(board.object_id(i)) for i in (profile, title))
    if reference == "endpoint":
        text.annotations[0].content = str(host.nodes[0].id)
    elif reference == "ambiguous":
        text.annotations.create(keyword="cdxml-om.level", content=str(host.nodes[1].id))
    host.geometry.translate(40, 15)
    # Read the dependent first, before a page or any fragment control.
    assert text.position == (Point2D(150, 70) if reference == "center" else Point2D(110, 55))
    wrapper = doc.group(host)
    assert (text.parent is wrapper) == (reference == "center")
    if reference == "center":
        again = Canvas.from_document(doc, unit="pt")
        assert again.get(text.id).parent is again.get(board.object_id(level))


@pytest.mark.parametrize("stroke", [None, False, True])
def test_native_scaling_projects_only_requested_stroke_dimensions(stroke):
    board = Canvas(unit="pt")
    group = board.add_page(width=300, height=180).group(at=(10, 20))
    group.line((1, 1), (90, 1))
    molecule = group.molecule()
    molecule.bond(molecule.atom("N", at=(1, 25)), molecule.atom("C", at=(20, 45)))
    doc = board.to_document()
    host = doc.get(board.object_id(group))
    bond = host.fragments[0].bonds[0]
    bond.margin_width = 0
    doc.to_svg(strict=True)
    host.geometry.scale(2, origin=(0, 0), scale_strokes=stroke)
    assert host.graphics[0].line_width == (0.6 if stroke is False else 1.2)
    assert bond.margin_width == 0
    assert bond.line_width == (None if stroke is False else 1.2)
    doc.clear_geometry_cache()
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


@pytest.mark.parametrize(
    "values",
    [(), ("1 2 0 0",), ("1 2 0 nan",), ("0 0 30 2", "2 3 45 3")],
)
def test_absent_or_ambiguous_frames_do_not_opt_native_ink_into_stroke_scaling(values):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><graphic id="2" GraphicType="Line"'
        ' BoundingBox="10 20 30 40" LineWidth="1.2"/></group></page></CDXML>'
    )
    host, line = doc.get(1), doc.get(2)
    for value in values:
        host.annotations.create(keyword=AXES, content=value)
    wrapper = doc.group(host)
    assert not wrapper.annotations
    wrapper.geometry.scale(2, origin=(0, 0))
    assert line.bounding_box.left == 20
    assert line.line_width == 1.2
    assert doc.ungroup(wrapper) == (host,)
    host.geometry.scale(2, origin=(0, 0), scale_strokes=True)
    assert line.line_width == 2.4
    assert tuple(row.content for row in host.annotations) == values


@pytest.mark.parametrize("target", [2, 3, 5])
@pytest.mark.parametrize("xml", [False, True])
def test_unmarked_groups_and_retained_curves_keep_their_inferred_pivots(target, xml):
    source = (
        '<CDXML><page id="1" BoundingBox="16 31 496 411"><group id="2"><group id="3">'
        '<t id="4" p="80 80"><s>alpha</s></t>'
        '<curve id="5" CurvePoints="35 195 45 165 65 200 90 160 115 180 125 190"/>'
        '<!--preserve--><annotation Keyword="vendor.data" Content="x y"/><vendor k="opaque"/>'
        '</group><t id="6" p="95 250"><s>outer</s></t></group></page></CDXML>'
    )
    native = CDXMLDocument.from_string(source)
    live = Canvas.from_string(source, unit="pt") if xml else Canvas.from_document(native, unit="pt")
    assert isinstance(live.get(5), Component)
    assert live.get(4).page_position == pytest.approx((64, 49))
    assert live.to_cdxml() == marked_cdxml(native)
    assert AXES not in live.to_cdxml()
    part = live.get(target)
    part.rotate(37, origin=(30, 60))
    part.scale(1.25, origin=(30, 60))
    part.translate(13, -9)
    saved = live.to_cdxml()
    assert '<!--preserve--><annotation Keyword="vendor.data" Content="x y"/>' in saved
    assert '<vendor k="opaque"/>' in saved
    restored = Canvas.from_string(saved, unit="pt")
    for key in (2, 3, 4, 5, 6):
        a, b = live.get(key), restored.get(key)
        assert b.position == pytest.approx(a.position)
        assert b.page_position == pytest.approx(a.page_position)
        assert b.to_page((4, 9)) == pytest.approx(a.to_page((4, 9)))
    for branch in (live, restored):
        branch.get(5).rotate(11)
        branch.get(3).text("after", at=(1, 3))
    # The vendor extension intentionally has no renderer.
    assert live.to_svg(strict=False) == restored.to_svg(strict=False)
    assert native.to_string().endswith(source)


def test_retained_axes_follow_native_motion_and_reparenting():
    live = Canvas.from_string(
        '<CDXML><page BoundingBox="16 31 496 411"><group id="1">'
        '<curve id="2" CurvePoints="35 195 45 165 65 200 90 160 115 180 125 190"/>'
        "</group></page></CDXML>",
        unit="pt",
    )
    group, curve = live.get(1), live.get(2)
    group.rotate(40)
    curve.scale(2)
    doc = live.to_document()
    retained = doc.get(2)
    curve.rotate(25, origin=group.from_page((5, 7)))
    retained.geometry.rotate(25, origin=(21, 38))
    assert float(retained.annotations[0].content.split()[2]) == 25
    wrapper = doc.group(retained)
    assert doc.ungroup(wrapper) == (retained,)
    assert doc.ungroup(doc.get(1)) == (retained,)
    again = Canvas.from_document(doc, unit="pt")
    assert again.get(2).to_page((4, 9)) == pytest.approx(curve.to_page((4, 9)))
    for branch in (live, again):
        branch.get(2).rotate(30)
    assert live.to_svg() == again.to_svg()


@pytest.mark.parametrize(
    "mark",
    [
        '<arrow id="4" BoundingBox="10 10 65 40"/>',
        '<arrow id="4" BoundingBox="10 10 65 40" Head3D="45 35 4"/>',
        '<arrow id="4" BoundingBox="10 10 65 40" Tail3D="10 15 2"/>',
        '<curve id="4" BoundingBox="10 10 65 40"/>',
        '<table id="4" BoundingBox="10 10 65 40"/>',
    ],
)
def test_saved_envelope_alone_does_not_create_an_editable_handle(mark):
    source = f'<CDXML><page id="1">{mark}<t id="2" p="95 75"><s>ok</s></t></page></CDXML>'
    doc = CDXMLDocument.from_string(source)
    assert doc.get(4).geometry.position == Point2D(37.5, 25)
    canvas = Canvas.from_document(doc, unit="pt")
    assert canvas.get(4) is None
    assert canvas.to_cdxml() == marked_cdxml(doc)
    canvas.get(2).translate(3, 5)
    assert mark in canvas.to_cdxml()
    assert canvas.to_document().get(2).position == Point2D(98, 80)


def test_unrecognized_arrowhead_does_not_hide_a_complete_shaft_behind_its_saved_frame():
    canvas = Canvas.from_string(
        '<CDXML><page><arrow id="4" BoundingBox="10 10 65 40" Head3D="45 35 4"'
        ' Tail3D="10 15 2" ArrowheadHead="Unknown"/></page></CDXML>',
        unit="pt",
    )
    item = canvas.get(4)
    assert isinstance(item, Component)
    assert item.page_position == pytest.approx((27.5, 25))
    item.translate(30, 40)
    native = canvas.to_document().get(4)
    assert native.geometry.position == Point2D(57.5, 65)
    assert (native.head_3d.z, native.tail_3d.z) == (4, 2)


@pytest.mark.parametrize("early", [True, False])
@pytest.mark.parametrize("owner", ["page", "group", "sibling"])
def test_surface_bond_tracks_both_live_atoms_regardless_of_document_order(early, owner):
    edge = '<b id="10" B="5" E="7" Display="Dash" LineWidth="0.9"/>'
    if owner == "sibling":
        edge = f'<group id="11">{edge}</group>'
    fragments = (
        '<fragment id="3"><n id="5" p="94 75"/></fragment>'
        '<group id="6"><fragment id="8"><n id="7" p="145 75"/></fragment></group>'
    )
    contents = edge + fragments if early else fragments + edge
    if owner == "group":
        contents = f'<group id="11">{contents}</group>'
    source = f'<CDXML><page id="1" BoundingBox="60 15 300 200">{contents}</page></CDXML>'
    board = Canvas.from_string(source, unit="pt")
    assert board.to_cdxml() == marked_cdxml(source)
    link = board.get(10)
    assert isinstance(link, Bond)
    parent = board.get(1 if owner == "page" else 11)
    assert board.find(Bond) == parent.find(Bond) == parent.bonds == (link,)
    assert (link.start, link.end) == (board.get(5), board.get(7))
    for atom in (link.start, link.end):
        assert atom.molecule.incident(atom) == (link,)
        assert not atom.molecule.bonds
    link.start.translate(15, 7)
    board.get(6).translate(8, -6)
    if owner == "group":
        parent.scale(1.5, origin=(0, 0))
        board.to_cdxml()
        parent.scale(2, origin=(0, 0))
    doc = board.to_document()
    assert doc.get(10).line_width == pytest.approx(2.7 if owner == "group" else 0.9)
    restored = Canvas.from_document(doc, unit="pt")
    again = restored.get(10)
    assert again.start is restored.get(5) and again.end is restored.get(7)
    assert again.start.page_position == pytest.approx(link.start.page_position)
    assert again.end.page_position == pytest.approx(link.end.page_position)
    assert board.to_svg() == restored.to_svg()


@pytest.mark.parametrize(
    "other",
    [
        "",
        '<fragment><n id="7" p="45 20"/><n id="7" p="60 25"/></fragment>',
        '</page><page><fragment><n id="7" p="60 25"/></fragment>',
        '<fragment><n id="7" p="bad"/></fragment>',
    ],
)
def test_unresolved_surface_bonds_keep_their_native_source_without_a_guessed_anchor(other):
    source = (
        '<CDXML><page><b id="10" B="5" E="7"/>'
        f'<fragment><n id="5" p="30 25"/></fragment>{other}</page></CDXML>'
    )
    board = Canvas.from_string(source)
    assert board.to_cdxml() == marked_cdxml(source)
    assert board.get(10) is None
    assert not board.find(Bond)


def test_contained_motion_keeps_a_dangling_link_and_moves_its_valid_neighbors():
    source = (
        '<CDXML><page><group id="3"><fragment><n id="5" p="20 35"/></fragment>'
        '<b id="10" B="5" E="7"/><t id="4" p="30 20"><s>hello</s></t></group></page></CDXML>'
    )
    board = Canvas.from_string(source, unit="pt")
    assert board.get(10) is None
    board.get(3).translate(3, 6)
    out = board.to_document()
    assert out.get(5).position == Point2D(23, 41)
    assert out.get(4).position == Point2D(33, 26)
    assert '<b id="10" B="5" E="7"/>' in out.to_string()
    assert [error.code for error in out.validate().errors] == ["dangling-reference"]


@pytest.mark.parametrize("inside", [True, False])
@pytest.mark.parametrize("operation", ["shift", "rotate", "scale"])
def test_moving_a_canvas_group_leaves_external_bond_endpoints_in_their_own_frames(
    inside, operation
):
    start = '<fragment id="3"><n id="5" p="94 75"/></fragment>'
    source = (
        '<CDXML><page id="1" BoundingBox="60 15 300 200">'
        '<group id="11"><b id="10" B="5" E="7" LineWidth="0.9"/>'
        f"{start if inside else ''}</group>{'' if inside else start}"
        '<fragment id="8"><n id="7" p="145 75"/></fragment></page></CDXML>'
    )
    board = Canvas.from_string(source, unit="pt")
    group, link = board.get(11), board.get(10)
    if operation == "shift":
        group.translate(10, 20)
    elif operation == "rotate":
        group.rotate(37, origin=(10, 20))
    else:
        group.scale(1.2, origin=(10, 20))
    out = board.to_document()
    restored = Canvas.from_document(out, unit="pt")
    assert out.get(7).position == Point2D(145, 75)
    assert restored.get(5).page_position == pytest.approx(link.start.page_position)
    assert restored.get(7).page_position == pytest.approx(link.end.page_position)
    assert out.get(10).line_width == pytest.approx(1.08 if operation == "scale" else 0.9)
    assert board.to_svg() == restored.to_svg()


@pytest.mark.parametrize("manual", [True, False])
@pytest.mark.parametrize(
    "host,controller",
    [
        ("group", '<b id="9" B="1" E="2"/>'),
        ("fragment", '<ColoredMolecularArea id="9" BasisObjects="1 2 3" bgcolor="0"/>'),
    ],
)
def test_native_selection_keeps_vertex_policy_across_queued_translations(host, controller, manual):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="21">'
        '<n id="1" p="10 20"/><n id="2" p="30 20"/><n id="3" p="20 40"/>'
        f'</fragment><{host} id="8">{controller}</{host}></page></CDXML>'
    )
    doc.auto_layout = not manual
    local = doc.geometry(doc.get(8), include_external_vertices=False)
    local.translate(5, 3)
    local.translate(5, 3)
    doc.get(8).geometry.translate(3, 2)
    assert doc.get(1).position == Point2D(13, 22)
    doc.geometry(doc.get(9), include_external_vertices=False).translate(1, 5)
    assert doc.get(2).position == Point2D(34, 27)
    doc.clear_geometry_cache()
    assert CDXMLDocument.from_string(doc.to_string()).get(1).position == Point2D(14, 27)


@pytest.mark.parametrize(
    "setting,edge",
    [
        ('ShowTerminalCarbonLabels="yes"', ""),
        ("", 'Visible="no"'),
    ],
)
def test_implicit_carbon_size_uses_document_visibility_and_actual_bonds(setting, edge):
    doc = CDXMLDocument.from_string(
        f'<CDXML {setting} LabelSize="9"><page><fragment id="1">'
        f'<n id="2" p="20 10"/><n id="3" p="60 10"/><b B="2" E="3" {edge}/>'
        "</fragment></page></CDXML>"
    )
    doc.get(1).geometry.scale(2, origin=(0, 0))
    assert doc.get(2).label_size == 18
    assert doc.get(3).label_size == 18


@pytest.mark.parametrize("visible", [False, True])
def test_pending_visibility_change_controls_implicit_carbon_size(visible):
    initial = "no" if visible else "yes"
    doc = CDXMLDocument.from_string(
        '<CDXML LabelSize="9"><page><fragment id="1">'
        '<n id="2" p="20 10"/><n id="3" p="60 10"/>'
        f'<b id="4" B="2" E="3" Visible="{initial}"/></fragment></page></CDXML>'
    )
    doc.get(4).visible = visible
    doc.get(1).geometry.scale(2, origin=(0, 0))
    expected = None if visible else 18
    assert [doc.get(i).label_size for i in (2, 3)] == [expected, expected]


@pytest.mark.parametrize("canvas", [False, True])
@pytest.mark.parametrize("case", ["remote-bond", "remote-end", "hidden-end", "missing-point"])
def test_isolated_carbon_uses_the_visible_graph_when_a_bond_has_no_drawable_pair(canvas, case):
    bond = '<b id="11" B="1" E="2"/>'
    atom = {
        "hidden-end": '<n id="1" p="20 10" Visible="no"/>',
        "missing-point": '<n id="1"/>',
    }.get(case, '<n id="1" p="20 10"/>')
    remote = case in ("remote-bond", "remote-end")
    first = bond if remote else ""
    if case == "remote-end":
        first += f"<fragment>{atom}</fragment>"
        atom = ""
    source = (
        f'<CDXML LabelSize="9"><page><group id="10">{first}</group></page>'
        '<page><group id="30"><fragment id="40"><n id="2" p="60 10"/>'
        f"{atom}{'' if remote else bond}</fragment></group></page></CDXML>"
    )
    doc = CDXMLDocument.from_string(source)

    def size():
        svg = ET.fromstring(doc.to_svg(page=2, strict=remote))
        carbon = svg.find(".//*[@data-cdxml-id='2']//{*}tspan")
        assert carbon.text == "C"
        return float(carbon.get("font-size"))

    assert size() == 9
    if canvas:
        board = Canvas.from_document(doc, unit="pt")
        board.get(30).scale(2, origin=(0, 0))
        doc = board.to_document()
    else:
        doc.get(30).geometry.scale(2, origin=(0, 0))
    assert doc.get(2).position == Point2D(120, 20)
    assert doc.get(2).label_size == size() == 18
    if case == "remote-end":
        assert doc.get(1).position == Point2D(20, 10)
    saved = doc.to_string()
    doc.clear_geometry_cache()
    assert size() == 18
    doc = CDXMLDocument.from_string(saved)
    assert size() == 18


@pytest.mark.parametrize("visible", [False, True])
def test_toggling_a_neighbor_recomputes_carbon_scale_before_the_next_read(visible):
    initial = "no" if visible else "yes"
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="1">'
        f'<n id="2" p="20 10" Visible="{initial}"/><n id="3" p="60 10"/>'
        '<b id="4" B="2" E="3"/></fragment></page></CDXML>'
    )
    doc.to_svg()
    doc.get(2).visible = visible
    doc.get(1).geometry.scale(2, origin=(0, 0))
    assert doc.get(3).label_size == (None if visible else 20)
    assert doc.to_svg() == CDXMLDocument.from_string(doc.to_string()).to_svg()
