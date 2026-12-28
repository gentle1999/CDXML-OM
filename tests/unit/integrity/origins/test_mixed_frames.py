"""A recorded child can belong to a group whose origin is inferred from its ink."""

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.scene import Scene

AXES = '<annotation id="8" Keyword="cdxml-om.local-cm" Content="0 0 0 1"/>'
FRAGMENT = (
    f'<fragment id="2"><n id="3" p="10 0"/><n id="4" p="30 0"/><b B="3" E="4"/>{AXES}</fragment>'
)
SIBLING = '<fragment id="5"><n id="6" p="50 0"/><n id="7" p="70 0"/><b B="6" E="7"/></fragment>'
SINGLE = f'<CDXML><page><group id="1">{FRAGMENT}</group></page></CDXML>'
PAIR = SINGLE.replace("</group>", f"{SIBLING}</group>")


@pytest.mark.parametrize("observe", [False, True])
def test_repeating_a_relative_assignment_cannot_walk_the_recorded_origin(observe):
    doc = CDXMLDocument.from_string(SINGLE)
    group, fragment, atom = (doc.get(i) for i in (1, 2, 3))
    for _ in range(3):
        atom.geometry.relative_position = (0, 0)
        if observe:
            assert atom.geometry.position == Point2D(20, 0)
            assert atom.geometry.relative_position == Point2D(0, 0)
            doc.clear_geometry_cache()
    assert atom.position == Point2D(20, 0)
    assert group.geometry.position == Point2D(25, 0)
    assert fragment.geometry.local_space.origin == Point2D(20, 0)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(3).geometry.relative_position == Point2D(0, 0)
    assert not restored.get(1).annotations


@pytest.mark.parametrize("manual", [False, True])
def test_parent_gesture_transports_the_child_axes_once_and_keeps_custom_origins_local(manual):
    doc = CDXMLDocument.from_string(PAIR)
    doc.auto_layout = not manual
    group, fragment, atom = (doc.get(i) for i in (1, 2, 3))
    if not manual:
        group.geometry.set_local_origin((8, 5))
        fragment.geometry.set_local_origin((20, 5))
    before = atom.geometry.relative_position
    group.geometry.rotate(90, origin=(0, 0))
    group.geometry.scale(2, origin=(0, 0))
    space = fragment.geometry.local_space
    assert (space.degrees, space.factor) == (90, 2)
    assert space.origin == (Point2D(0, 80) if manual else Point2D(-10, 40))
    assert atom.geometry.relative_position == before
    assert atom.geometry.absolute_position == Point2D(0, 20)
    assert atom.geometry.position_in(space) == before
    atom.geometry.relative_position = before
    assert atom.geometry.absolute_position == Point2D(0, 20)
    saved = doc.to_string()
    restored = CDXMLDocument.from_string(saved)
    assert restored.get(2).geometry.local_space.origin == Point2D(0, 80)
    assert restored.get(3).geometry.relative_position == Point2D(-30, 0)
    assert Canvas.from_string(saved, unit="pt").get(2).to_page((2, 3)) == pytest.approx((-6, 84))


@pytest.mark.parametrize("target,delta", [(3, 3), (7, 20)])
@pytest.mark.parametrize("field", [False, True])
def test_cold_point_edit_preserves_the_child_axes_and_publishes_the_marker_on_read(
    target, delta, field
):
    doc = CDXMLDocument.from_string(PAIR)
    node, marker = doc.get(target), doc.get(8)
    if field:
        node.position = Point2D(13 if target == 3 else 90, 0)
    else:
        node.geometry.translate(delta, 0)
    first = marker.content
    assert float(first.split()[0]) == pytest.approx(-delta / 2 * 2.54 / 72)
    assert doc.get(2).geometry.local_space.origin == Point2D(40, 0)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(8).content == first
    assert restored.get(2).geometry.local_space.origin == Point2D(40, 0)
    assert restored.get(3).geometry.relative_position == Point2D(-27 if target == 3 else -30, 0)


def test_nested_mixed_axes_are_reexpressed_from_the_outside_in():
    inner = PAIR.replace("<page>", '<page><group id="10"><group id="11">').replace(
        "</page>",
        '<annotation Keyword="cdxml-om.local-cm" Content="0 0 90 2"/></group></group></page>',
    )
    doc = CDXMLDocument.from_string(inner)
    outer, group, atom = (doc.get(i) for i in (10, 1, 3))
    assert atom.geometry.relative_position == Point2D(0, 15)
    outer.geometry.transform(origin=(0, 0), degrees=90, factor=2)
    assert atom.geometry.relative_position == Point2D(0, 15)
    assert doc.get(8).content == "0 0 0 1"
    group.geometry.rotate(-90, origin=(0, 0))
    doc.clear_geometry_cache()
    space = atom.geometry.parent_space
    assert (space.degrees, space.factor) == (90, 4)
    assert atom.geometry.relative_position == Point2D(0, 15)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(3).geometry.relative_position == Point2D(0, 15)


def test_rollback_restores_the_frame_index_and_the_original_annotation_spelling():
    doc = CDXMLDocument.from_string(PAIR)
    group, atom, marker = (doc.get(i) for i in (1, 3, 8))
    before = doc.to_string()
    with doc.transaction() as transaction:
        group.geometry.rotate(90, origin=(0, 0))
        assert atom.geometry.relative_position == Point2D(-30, 0)
        marker.content = "unknown"
        transaction.rollback()
    assert doc.to_string() == before
    group.geometry.scale(2, origin=(0, 0))
    assert atom.geometry.relative_position == Point2D(-30, 0)
    assert marker.content.endswith(" 2.0")


def test_rejected_frame_write_rolls_back_the_entire_gesture(monkeypatch):
    doc = CDXMLDocument.from_string(SINGLE)
    group, atom, marker = (doc.get(i) for i in (1, 3, 8))
    before = doc.to_string(), doc.geometry_version
    publish = Scene.publish

    def reject(scene, owner, key, rule, undo):
        publish(scene, owner, key, rule, undo)
        if owner is marker:
            raise RuntimeError("reject the adjusted child axes")

    with monkeypatch.context() as hooks:
        hooks.setattr(Scene, "publish", reject)
        group.geometry.rotate(90, origin=(0, 0))
        with pytest.raises(MutationError):
            doc.flush()
    assert (doc.to_string(), doc.geometry_version) == before
    assert atom.geometry.relative_position == Point2D(-10, 0)


@pytest.mark.parametrize("boundary", ["regroup", "rollback", "replace"])
def test_frame_paths_follow_structural_edits_and_rollback(boundary):
    doc = CDXMLDocument.from_string(PAIR)
    group, fragment, atom, marker = (doc.get(i) for i in (1, 2, 3, 8))
    if boundary == "regroup":
        wrapper = doc.group(fragment)
        assert doc.ungroup(wrapper) == (fragment,)
    elif boundary == "rollback":
        with doc.transaction() as transaction:
            doc.group(fragment)
            transaction.rollback()
    else:
        fragment.annotations.remove(marker)
        fragment.annotations.create(keyword="cdxml-om.local-cm", content="0 0 0 1")
    group.geometry.rotate(90, origin=(0, 0))
    assert atom.geometry.relative_position == Point2D(-30, 0)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(3).geometry.relative_position == Point2D(-30, 0)


def test_invalid_parent_axes_remain_opaque_when_a_recorded_child_moves():
    doc = CDXMLDocument.from_string(SINGLE)
    group = doc.get(1)
    row = group.annotations.create(keyword="cdxml-om.local-cm", content="vendor data")
    group.geometry.rotate(90, origin=(0, 0))
    assert doc.get(3).geometry.relative_position == Point2D(-10, 0)
    assert row.content == "vendor data"
    assert list(group.annotations) == [row]


@pytest.mark.parametrize("add", [False, True])
@pytest.mark.parametrize("rollback", [False, True])
def test_sibling_membership_changes_preserve_the_recorded_child(add, rollback):
    doc = CDXMLDocument.from_string(PAIR)
    group, fragment, atom = (doc.get(i) for i in (1, 2, 3))
    before = doc.to_string()
    with doc.transaction() as transaction:
        if add:
            group.fragments.create().nodes.create(position=(120, 0))
        else:
            group.fragments.remove(doc.get(5))
        assert group.geometry.position != Point2D(40, 0)
        assert fragment.geometry.local_space.origin == Point2D(40, 0)
        assert atom.geometry.relative_position == Point2D(-30, 0)
        if rollback:
            transaction.rollback()
    if rollback:
        assert doc.to_string() == before
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(2).geometry.local_space.origin == Point2D(40, 0)
    assert restored.get(3).geometry.relative_position == Point2D(-30, 0)


@pytest.fixture
def measured_nodes(monkeypatch):
    measured = set()
    add_node = Network.add_node

    def record(graph, node, *args, **kwargs):
        measured.add(node.id)
        return add_node(graph, node, *args, **kwargs)

    monkeypatch.setattr(Network, "add_node", record)
    return measured


@pytest.mark.parametrize("count", [1, 128])
def test_changing_one_group_looks_up_only_its_own_frame_paths(measured_nodes, count):
    class Paths(dict):
        reads = 0

        def __getitem__(self, key):
            self.reads += 1
            return super().__getitem__(key)

        def __iter__(self):
            raise AssertionError("walking unrelated frame paths")

        values = items = __iter__

    body = "".join(
        f'<group id="{i + 1}"><fragment id="{i + 2}">'
        f'<n id="{i + 3}" p="10 0"/><n id="{i + 4}" p="30 0"/><b B="{i + 3}" E="{i + 4}"/>'
        '<annotation Keyword="cdxml-om.local-cm" Content="0 0 0 1"/></fragment></group>'
        for i in range(0, count * 4, 4)
    )
    doc = CDXMLDocument.from_string(f"<CDXML><page>{body}</page></CDXML>")
    frames = doc._fields.layout._controls.frames
    paths = frames._paths = Paths(frames._paths)
    doc.get(1).geometry.rotate(90, origin=(0, 0))
    doc.flush()
    assert paths.reads == 1
    assert doc.get(3).geometry.relative_position == Point2D(-10, 0)
    assert measured_nodes == {3, 4}


def test_a_bond_crossing_the_group_boundary_keeps_the_full_graph(measured_nodes):
    source = SINGLE.replace("</page>", f'{SIBLING}<b id="11" B="4" E="6"/></page>')
    doc = CDXMLDocument.from_string(source)
    assert doc.get(2).geometry.local_space.origin == Point2D(20, 0)
    assert measured_nodes == {3, 4, 6, 7}
    doc.get(3).geometry.translate(3, 0)
    assert doc.get(3).geometry.relative_position == Point2D(-7, 0)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.get(3).geometry.relative_position == Point2D(-7, 0)
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)


@pytest.mark.parametrize("adjacent", [True, False])
def test_observing_intermediate_ink_preserves_the_exact_marker_spelling(adjacent):
    def run(observe):
        doc = CDXMLDocument.from_string(PAIR.replace("0 0 0 1", "1.23 0.03 25 1.3"))
        fragment, atom, peer = (doc.get(i) for i in (2, 3, 5))
        if adjacent:
            for _ in range(2):
                atom.geometry.translate(3, 2)
                if observe:
                    _ = fragment.geometry.local_space
        else:
            fragment.geometry.transform(origin=(4, 7), degrees=13, factor=1.12)
            peer.geometry.translate(-3, 8)
            if observe:
                _ = peer.geometry.position
            atom.geometry.relative_position = (12, -7)
        return doc.to_string(), atom.position, fragment.geometry.local_space.origin

    assert run(True) == run(False)


def test_reading_a_point_does_not_solve_sibling_ink_or_an_independent_group(monkeypatch):
    other = (
        '<group id="10"><fragment id="11"><n id="13" p="150 0"/><n id="14" p="170 0"/>'
        '<b B="13" E="14"/><annotation Keyword="cdxml-om.local-cm" Content="1 0 0 1"/>'
        "</fragment></group>"
    )
    doc = CDXMLDocument.from_string(PAIR.replace("</page>", f"{other}</page>"))
    atom, peer, marker, independent = (doc.get(i) for i in (3, 7, 8, 13))
    work = track(monkeypatch, (Solver, "_publish"))
    peer.geometry.translate(17, 5)
    independent.geometry.translate(10, 0)
    atom.geometry.translate(3, 2)
    assert atom.position == Point2D(13, 2)
    assert work[Solver] == 0
    assert float(marker.content.split()[0]) == pytest.approx(-10 * 2.54 / 72)
    assert work[Solver] == 2
    assert independent.position == Point2D(160, 0)
    assert work[Solver] == 3


@pytest.mark.parametrize("change", ["new child", "new parent", "activate", "retire"])
def test_a_new_or_retired_marker_cannot_change_an_earlier_gesture(change):
    def run(observe):
        source = PAIR.replace(AXES, "") if change == "new child" else PAIR
        doc = CDXMLDocument.from_string(source)
        group, fragment, peer = (doc.get(i) for i in (1, 2, 7))
        key = "cdxml-om.local-cm"
        if change == "activate":
            group.annotations.create(keyword="vendor", content="0 0 0 1")
        elif change == "retire":
            group.annotations.create(keyword=key, content="0 0 0 1")
        peer.geometry.translate(20, 0)
        if observe:
            assert peer.position == Point2D(90, 0)
        if change == "activate":
            group.annotations[0].keyword = key
        elif change == "retire":
            group.annotations[0].content = "unknown"
        else:
            host = fragment if change == "new child" else group
            host.annotations.create(keyword=key, content="0 0 0 1")
        saved = doc.to_string()
        origin = fragment.geometry.local_space.origin
        assert origin == Point2D(50 if change in ("new child", "retire") else -10, 0)
        assert CDXMLDocument.from_string(saved).get(2).geometry.local_space.origin == origin
        return saved

    assert run(False) == run(True)
