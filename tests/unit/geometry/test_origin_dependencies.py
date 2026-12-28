"""Premeasured and deferred reference frames must agree through subsequent edits."""

from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D

SCENE = (
    '<CDXML><page><group id="14"><group id="13"><fragment id="11">'
    '<n id="1" p="10 20"/><n id="2" p="50 20"/><n id="3" p="10 60"/>'
    '<b id="4" B="1" E="2"/><b id="5" B="1" E="3"/></fragment></group>'
    '<fragment id="15"><n id="6" p="120 75"/><n id="7" p="160 80"/>'
    '<b id="8" B="6" E="7"/></fragment></group></page></CDXML>'
)


def axes(scopes):
    for member in scopes:
        space = member.geometry.local_space
        yield space.degrees
        yield space.factor
        yield from astuple(space.origin)


def scene(start, steps, warm, pin):
    doc = CDXMLDocument.from_string(SCENE)
    scopes = [doc.get(i) for i in (11, 13, 14, 15)]
    fragment, part, host, peer = scopes
    atom = doc.get(1)
    if warm:
        doc.to_svg(strict=True)
    if pin:
        for scope in scopes:
            scope.geometry.set_local_origin()
    for step in (*start.split(), *steps.split()):
        match step:
            case "turn":
                host.geometry.rotate(33, origin=(17.125, 88.25))
            case "undo":
                host.geometry.rotate(-33, origin=(17.125, 88.25))
            case "scale":
                host.geometry.scale(1.77, origin=(44.25, 6))
            case "center":
                host.geometry.rotate(90)
            case "nested":
                part.geometry.rotate(14, origin=(99.75, 9.25))
            case "drag":
                fragment.geometry.translate(33, 0)
            case "point":
                atom.geometry.translate(21, 13)
            case "local":
                atom.geometry.relative_position = (18, 16)
            case "add":
                fragment.nodes.create(position=(210, 213))
            case "remove":
                doc.delete(peer.bonds[0])
                doc.delete(doc.get(7))
            case "charge":
                atom.charge = 1
            case "style":
                doc.root.line_width = 4
            case "link":
                doc.get(4).end = doc.get(3)
            case "peer":
                peer.geometry.scale(0.4, origin=(221, 123))
            case "export":
                doc.to_string()
                doc.to_svg(strict=True)
                doc.clear_geometry_cache()
            case "read":
                _ = atom.geometry.position
            case _:
                pytest.fail(step)
    result = tuple(axes(scopes))
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert doc.to_string() == xml and doc.to_svg(strict=True) == svg
    return result, xml, svg


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
@pytest.mark.parametrize(
    "start", ["turn", "scale", "turn scale", "turn undo", "turn nested", "center turn"]
)
@pytest.mark.parametrize(
    "steps",
    [
        "",
        "read",
        "drag",
        "nested",
        "peer",
        "point",
        "local",
        "add",
        "remove",
        "charge",
        "style",
        "link",
        "drag point",
        "peer drag",
        "add point",
        "local add",
        "add local",
        "turn export drag point",
        "undo local",
        "center export local",
        "nested local",
        "drag turn point",
    ],
)
def test_inherited_axes_survive_edits_regardless_of_acquisition(start, steps, warm):
    before, expected_xml, expected_svg = scene(start, steps, warm, pin=True)
    observed, xml, svg = scene(start, steps, warm, pin=False)
    assert observed == pytest.approx(before, abs=1e-9, rel=0)
    assert xml == expected_xml
    assert svg == expected_svg


@pytest.mark.parametrize("scope", [11, 13, 14])
def test_setting_a_session_origin_keeps_the_drawing_and_honors_input_axes(scope):
    doc = CDXMLDocument.from_string(SCENE)
    owner = doc.get(scope)
    host = doc.get(14)
    fixed = host.geometry.local_space
    host.geometry.rotate(90, origin=(0, 0))
    host.geometry.scale(2, origin=(0, 0))
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    version = doc.geometry_version
    space = owner.geometry.in_space(fixed).set_local_origin((7, -9))
    assert space.origin == fixed.to_absolute(Point2D(7, -9))
    assert (space.degrees, space.factor) == (90, 2)
    assert doc.geometry_version == version + 1
    assert owner.geometry.local_space == space
    assert doc.to_string() == xml and doc.to_svg(strict=True) == svg
    assert owner.geometry.set_local_origin().origin == owner.geometry.absolute_position
    assert doc.to_string() == xml and doc.to_svg(strict=True) == svg


@pytest.mark.parametrize("boundary", ["cache", "attributes", "tree", "raw", "off", "reindex"])
def test_replacing_the_logical_axes_has_an_observable_revision(boundary):
    doc = CDXMLDocument.from_string(SCENE)
    group = doc.get(14)
    group.geometry.rotate(90, origin=(0, 0))
    expected = doc.to_string(), doc.to_svg(strict=True)
    origin = group.geometry.local_space
    version = doc.geometry_version
    if boundary == "cache":
        doc.clear_geometry_cache()
    elif boundary == "attributes":
        _ = group.raw_attributes
    elif boundary == "tree":
        _ = doc.tree, doc.tree
    elif boundary == "raw":
        _ = group.raw_element, group.raw_element
    elif boundary == "off":
        doc.auto_layout = False
        doc.auto_layout = True
    else:
        doc.reindex()
    assert (doc.to_string(), doc.to_svg(strict=True)) == expected
    if boundary in ("cache", "attributes"):
        assert doc.geometry_version == version
        assert group.geometry.local_space == origin
    else:
        assert doc.geometry_version == version + 1
        assert group.geometry.local_space.degrees == 0


def test_only_live_logical_containers_can_own_a_session_origin():
    doc = CDXMLDocument.from_string(SCENE)
    with pytest.raises(MutationError):
        doc.get(1).geometry.set_local_origin((10, 12))
    doc.auto_layout = False
    with pytest.raises(MutationError):
        doc.get(13).geometry.set_local_origin((10, 12))


@pytest.mark.parametrize("structure", ["promote", "twice", "peer", "regroup", "expand"])
@pytest.mark.parametrize("pin", [True, False])
def test_an_unobserved_descendant_preserves_its_pre_turn_axes_through_regrouping(structure, pin):
    doc = CDXMLDocument.from_string(SCENE)
    host, inner, fragment, peer = (doc.get(i) for i in (14, 13, 11, 15))
    center = fragment.geometry.position
    if pin:
        assert fragment.geometry.set_local_origin().origin == center
    host.geometry.rotate(90, origin=(10, 40))
    if structure == "peer":
        peer.geometry.translate(-5, -3)
    if structure == "regroup":
        outer = doc.group(inner, peer)
        doc.ungroup(outer)
    elif structure == "expand":
        host.bounding_box = (-50, 0, 200, 210)
        host.geometry.rotate(90, origin=(10, 40))
    else:
        doc.ungroup(host)
        if structure == "twice":
            doc.ungroup(inner)
    doc.clear_geometry_cache()
    a = doc.get(1)
    a.geometry.relative_position = (8, 12)
    dx, dy = center.x + 8 - 10, center.y + 12 - 40
    expected = (10 - dx, 40 - dy) if structure == "expand" else (10 - dy, 40 + dx)
    assert astuple(a.position) == pytest.approx(expected, abs=1e-9)
    assert astuple(a.geometry.relative_position) == pytest.approx((8, 12), abs=1e-9)
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert doc.to_string() == xml and doc.to_svg(strict=True) == svg


def with_tag(positioning, *, frame=""):
    return SCENE.replace('id="14"', f'id="14"{frame}').replace(
        "</group></page>",
        f'<objecttag id="17" Name="T" PositioningType="{positioning}" PositioningOffset="25 32">'
        '<t id="18" p="210 70" BoundingBox="210 60 216 71"><s>Z</s></t></objecttag></group></page>',
    )


@pytest.mark.parametrize("frame", ["", ' BoundingBox="0 0 250 110"'])
@pytest.mark.parametrize("positioning", ["absolute", "offset"])
def test_measuring_a_peer_cannot_publish_an_unresolved_visibility_change(frame, positioning):
    def run(read):
        doc = CDXMLDocument.from_string(with_tag(positioning, frame=frame))
        host, atom = doc.get(14), doc.get(1)
        host.geometry.translate(23, 7)
        atom.visible = False
        host.geometry.translate(23, 7)
        _ = doc.get(3).geometry.position
        atom.visible = True
        if read:
            assert doc.get(15).geometry.position is not None
            assert doc.layout_pending
        xml, svg = doc.to_string(), doc.to_svg(strict=True)
        doc.clear_geometry_cache()
        assert doc.to_string() == xml and doc.to_svg(strict=True) == svg
        return xml, svg

    assert run(True) == run(False)


def test_ungrouping_rebinds_a_relative_caption_before_its_host_is_retired():
    doc = CDXMLDocument.from_string(with_tag("offset"))
    host, label = doc.get(14), doc.get(18)
    host.geometry.rotate(33, origin=(11.5, 31.75))
    doc.get(15).geometry.translate(-5, -3)
    previous = label.position
    doc.ungroup(host)
    doc.clear_geometry_cache()
    assert label.position == previous
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
    for _, _, rule in doc._fields.layout.model.scene.entries():
        assert host not in rule.drivers


@pytest.mark.parametrize("history", ["turn", "nested", "scale", "inverse"])
@pytest.mark.parametrize("ordering", ["read", "place", "turn-again", "regroup"])
def test_new_scope_does_not_inherit_a_turn_from_before_its_creation(history, ordering):
    doc = CDXMLDocument.from_string(SCENE)
    host = doc.get(14)
    host.geometry.rotate(33, origin=(10, 11))
    degrees, factor = 33, 1
    if history == "inverse":
        host.geometry.rotate(-33, origin=(10, 11))
        degrees = 0
    if history == "scale":
        host.geometry.scale(1.5, origin=(12, 11))
        factor = 1.5
    branch = host.groups.create() if history == "nested" else host
    f = branch.fragments.create()
    a = f.nodes.create(position=(30, 20))
    b = f.nodes.create(position=(100, 50))
    c = f.nodes.create(position=(30, 80))
    f.bonds.create(begin=a, end=b)
    f.bonds.create(begin=a, end=c)
    assert (a.position, b.position, c.position) == (
        Point2D(30, 20),
        Point2D(100, 50),
        Point2D(30, 80),
    )
    expected = f.geometry.position
    assert 55 < expected.x < 75 and 40 < expected.y < 60
    if ordering == "read":
        assert astuple(f.geometry.local_space.origin) == pytest.approx(astuple(expected))
    elif ordering == "regroup":
        doc.ungroup(doc.group(f))
    elif ordering == "turn-again":
        host.geometry.rotate(90, origin=(0, 0))
        expected = Point2D(-expected.y, expected.x)
        degrees += 90
    doc.clear_geometry_cache()
    a.geometry.relative_position = (0, 0)
    assert astuple(a.position) == pytest.approx(astuple(expected), abs=1e-9)
    assert f.geometry.local_space.degrees == degrees
    assert f.geometry.local_space.factor == factor
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert doc.to_string() == xml and doc.to_svg(strict=True) == svg


@pytest.mark.parametrize("method", ["parent", "local", "relative"])
def test_reading_local_references_leaves_the_revision_unchanged(method):
    doc = CDXMLDocument.from_string(SCENE)
    group, atom = doc.get(11), doc.get(1)
    original = doc.to_string(), doc.to_svg(strict=True)
    version = doc.geometry_version
    center = group.geometry.position
    _ = group.geometry.absolute_bounds, atom.geometry.position, atom.geometry.page_space
    assert doc.geometry_version == version
    if method == "parent":
        assert atom.geometry.parent_space.origin == center
    elif method == "relative":
        assert atom.geometry.relative_position is not None
    else:
        assert group.geometry.local_space.origin == center
    assert group.geometry.local_space == atom.geometry.parent_space
    assert doc.geometry_version == version
    assert not doc._fields.layout.model.poses.has_frames
    assert (doc.to_string(), doc.to_svg(strict=True)) == original
    group.geometry.rotate(30, origin=(0, 0))
    revision = doc.geometry_version
    assert group.geometry.local_space.degrees == 30
    assert doc.geometry_version == revision


@pytest.mark.parametrize("mode", ["manual", "live"])
def test_only_the_logical_session_can_pin_subsequent_axes(mode):
    doc = CDXMLDocument.from_string(SCENE)
    atom = doc.get(1)
    if mode == "manual":
        doc.auto_layout = False
    else:
        _ = doc.tree
    before = doc.geometry_version
    first = atom.geometry.parent_space
    assert doc.geometry_version == before
    atom.geometry.translate(-20, 0)
    assert atom.geometry.parent_space != first
    assert not doc._fields.layout.model.poses.has_frames


def test_a_deferred_origin_has_already_been_selected_at_the_enclosing_turn():
    doc = CDXMLDocument.from_string(SCENE)
    doc.get(14).geometry.rotate(30, origin=(0, 0))
    revision = doc.geometry_version
    assert doc.get(1).geometry.parent_space.degrees == 30
    assert doc.geometry_version == revision
