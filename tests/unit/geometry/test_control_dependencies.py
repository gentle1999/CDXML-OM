"""Control reads have narrower dependencies than drawing and document exports."""

from collections import Counter

import pytest
from tests.unit.geometry.test_selection_constraints import check_save
from tests.unit.geometry.test_sparse_geometry import IndexedOnly, molecules

from cdxml_om import CDXMLDocument, MutationError, Node, Point2D, Point3D
from cdxml_om.core.editing.sources import _BranchIndex
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Reflow
from cdxml_om.layout.logical import LogicalGeometry

LABEL = '<t p="-2 4" BoundingBox="-2 -3 4 6"><s>O</s></t>'


def document(count, kind):
    body = molecules(count)
    if kind != "grouped":
        body = body.replace("</fragment><fragment>", "")
    if kind == "chain":
        for i in range(40, count * 40, 40):
            begin = f'<n id="{i + 1}"'
            body = body.replace(begin, f'<b B="{i - 38}" E="{i + 1}"/>' + begin)
    if kind == "label":
        body = body.replace('<n id="1" p="0 2"/>', f'<n id="1" p="0 2" Element="8">{LABEL}</n>')
    return CDXMLDocument.from_string(
        f'<CDXML><page><group id="10">{body}</group></page><page/></CDXML>'
    )


def track(monkeypatch, *methods):
    calls = Counter()
    for cls, name in methods:
        original = getattr(cls, name)

        def observed(*args, f=original, k=cls, **kwargs):
            calls[k] += 1
            return f(*args, **kwargs)

        monkeypatch.setattr(cls, name, observed)
    return calls


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("kind", ["grouped", "fragment", "label", "chain"])
@pytest.mark.parametrize("selection", ["atom", "dupe", "pair", "bond"])
def test_reading_molecular_controls_only_runs_their_predecessors(
    monkeypatch, warm, kind, selection
):
    doc = document(30, kind)
    if warm:
        doc.to_svg(page=1, strict=True)
    a, b = doc.get(1), doc.get(2)
    for i in range(0, 30 * 40, 40):
        doc.get(i + 1).geometry.translate(0, 2)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"))
        if selection == "atom":
            assert a.position == Point2D(0, 4)
        elif selection == "dupe":
            assert doc.geometry(a, a).position == Point2D(0, 4)
        elif selection == "pair":
            assert doc.geometry(a, b).position == Point2D(10, 3)
        else:
            assert doc.get(3).geometry.position == Point2D(10, 3)
        assert doc.layout_pending and calls[LogicalGeometry] == 1
        assert b.position == Point2D(20, 2)
        assert doc.layout_pending and calls[LogicalGeometry] == 1
    check_save(doc)
    assert not doc.layout_pending
    assert doc.get(1161).position == Point2D(1160, 4)


@pytest.mark.parametrize("direction", ["point-first", "spatial-first"])
def test_independent_fields_on_one_atom_have_separate_read_boundaries(monkeypatch, direction):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="2 4" xyz="3 5 7"/></fragment></page></CDXML>'
    )
    atom = doc.get(1)
    first, second = ("position", (20, 40)), ("xyz", (30, 50, 70))
    if direction == "spatial-first":
        first, second = second, first
    calls = track(monkeypatch, (LogicalGeometry, "apply"))
    setattr(atom, *first)
    assert getattr(atom, second[0]) in (Point3D(3, 5, 7), Point2D(2, 4))
    assert doc.layout_pending and not calls
    setattr(atom, *second)
    assert getattr(atom, first[0]) in (Point3D(30, 50, 70), Point2D(20, 40))
    assert calls[LogicalGeometry] == 1 and doc.layout_pending
    assert atom.xyz == Point3D(30, 50, 70)
    assert atom.position == Point2D(20, 40)
    assert calls[LogicalGeometry] == 2 and not doc.layout_pending
    check_save(doc)


def test_endpoint_edit_is_not_a_write_to_the_opposite_handle(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><arrow id="1" Head3D="10 0 1" Tail3D="0 0 7" '
        'BoundingBox="-.3 -.3 10.3 .3"/></page></CDXML>'
    )
    arrow = doc.get(1)
    calls = track(monkeypatch, (LogicalGeometry, "apply"))
    arrow.geometry.head = (33, 9)
    assert arrow.tail_3d == Point3D(0, 0, 7)
    assert doc.layout_pending and not calls
    assert arrow.head_3d == Point3D(33, 9, 1)
    assert calls[LogicalGeometry] == 1
    check_save(doc)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("size", [1, 100, 500])
@pytest.mark.parametrize("op", ["rotate", "scale", "label"])
def test_a_point_query_does_not_expand_rigid_siblings(monkeypatch, size, warm, op):
    doc = document(size, "label" if op == "label" else "grouped")
    group = doc.get(10)
    left = (size - 1) * 40
    last = doc.get(left + 1)
    if warm:
        doc.to_svg(page=1, strict=True)
    model = doc._fields.layout.model
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (Composition, "visit"),
            (PagePlan, "_compute"),
            (Network, "__init__"),
            (LocalControl, "project"),
            (Reflow, "__call__"),
        )

        def expand(*args):
            pytest.fail("expanded a rigid subtree")

        hooks.setattr(CDXMLElement, "children", property(expand))
        if op == "rotate":
            group.geometry.rotate(90, origin=(3, 4))
            position = Point2D(5, left + 1)
        elif op == "scale":
            group.geometry.scale(2, origin=(3, 4))
            position = Point2D(2 * left - 3, 0)
        else:
            group.geometry.translate(5, 2)
            position = Point2D(left + 5, 4)
        assert last.position == last.geometry.position == position
        assert calls == {LocalControl: 1}
        assert not list(model.scene.entries())
    check_save(doc)
    assert last.position == position


def test_inverse_motion_releases_passive_overrides_and_reuses_explicit_controls(monkeypatch):
    doc = document(100, "grouped")
    group, a, b = doc.get(10), doc.get(1), doc.get(41)
    a.position = (-5, 2)
    before = doc.to_string()
    group.geometry.rotate(90, origin=(0, 0))
    group.geometry.rotate(-90, origin=(0, 0))
    assert doc.to_string() == before
    model = doc._fields.layout.model
    assert len(list(model.scene.entries())) == 1
    with monkeypatch.context() as hooks:
        hooks.setattr(model.state, "_values", IndexedOnly(model.state._values))
        hooks.setattr(model.state, "projections", IndexedOnly(model.state.projections))
        calls = track(hooks, (LocalControl, "project"))
        group.geometry.translate(7, 3)
        assert a.position == Point2D(2, 5)
        assert calls[LocalControl] == 1
        assert b.position == Point2D(47, 5)
        assert calls[LocalControl] == 2
    check_save(doc)


def test_local_membership_changes_reuse_an_unrelated_drawing_and_source_index(monkeypatch):
    doc = document(100, "grouped")
    first, second = doc.pages
    region = unwrap(first)
    a = doc.get(1)
    a.position = (-5, 2)
    picture = resolve_page(first)
    inspect = _BranchIndex.inspect
    targets = ObjectRegistry.__cdxml_reference_targets__

    def local(method):
        def checked(receiver, element):
            assert element is not region and region not in element.iterancestors()
            return method(receiver, element)

        return checked

    with monkeypatch.context() as hooks:
        hooks.setattr(_BranchIndex, "inspect", local(inspect))
        hooks.setattr(ObjectRegistry, "__cdxml_reference_targets__", local(targets))
        calls = track(
            hooks, (ObjectRegistry, "__cdxml_reference_elements__"), (LocalControl, "project")
        )
        text = second.texts.create(position=(0, 20))
        text.runs.create(content="Z")
        assert resolve_page(first) is picture
        assert a.position == Point2D(-5, 2)
        doc.delete(text)
        assert resolve_page(first) is picture
        assert not calls
        doc.get(10).geometry.translate(1, 2)
        assert a.position == Point2D(-4, 4)
        assert calls == {LocalControl: 1}
    check_save(doc)


def test_a_cross_sheet_link_temporarily_disables_independent_updates():
    doc = document(2, "fragment")
    first, second = doc.pages
    picture = resolve_page(first)
    other = second.fragments.create()
    linked = other.nodes.create(position=(0, 2))
    other.bonds.create(begin=linked, end=doc.get(Node, 1))
    assert resolve_page(first) is not picture
    doc.get(1).geometry.translate(10, 5)
    assert linked.position == Point2D(0, 2)
    assert not doc.layout_pending
    doc.delete(other.bonds[0])
    assert doc.get(1).position == Point2D(10, 7)
    check_save(doc)


@pytest.mark.parametrize("reader", ["field", "anchor", "endpoint", "pair"])
@pytest.mark.parametrize("warm", [True, False])
def test_reading_the_last_point_in_a_chain_follows_only_its_writers(monkeypatch, reader, warm):
    doc = document(100, "chain")
    if warm:
        doc.to_svg(page=1, strict=True)
    a, b, link = (doc.get(i) for i in (3961, 3962, 3963))
    for i in range(0, 4000, 40):
        doc.get(i + 1).geometry.translate(5, 3)
    schedule = doc._fields.layout.model.schedule
    component = schedule.topology.branch(a, doc.pages[0])
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (Network, "__init__"))
        hooks.setitem(schedule._direct, component, IndexedOnly(schedule._direct[component]))
        if reader == "field":
            assert a.position == Point2D(3965, 5)
        elif reader == "anchor":
            assert a.geometry.position == Point2D(3965, 5)
        elif reader == "endpoint":
            assert link.geometry.tail == Point2D(3965, 5)
        else:
            assert doc.geometry(a, b).position == Point2D(3972.5, 3.5)
        assert calls[LogicalGeometry] == 1
        if not warm:
            assert not calls[Network]
        assert doc.layout_pending
    assert doc.get(1).position == Point2D(5, 5)
    check_save(doc)


@pytest.mark.parametrize(
    ("spatial_first", "use_handle"), [(True, False), (True, True), (False, False)]
)
def test_the_second_assignment_can_be_read_before_the_first_on_the_same_atom(
    monkeypatch, spatial_first, use_handle
):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="2 4" xyz="3 5 7"/></fragment></page></CDXML>'
    )
    a = doc.get(1)
    if spatial_first:
        a.xyz = (14, 16, 8)
        a.position = (22, 28)
    else:
        a.position = (22, 28)
        a.xyz = (14, 16, 8)
    calls = track(monkeypatch, (LogicalGeometry, "apply"))
    if spatial_first:
        assert (a.geometry.position if use_handle else a.position) == Point2D(22, 28)
    else:
        assert a.xyz == Point3D(14, 16, 8)
    assert doc.layout_pending and calls[LogicalGeometry] == 1
    assert a.position == Point2D(22, 28) and a.xyz == Point3D(14, 16, 8)
    assert not doc.layout_pending and calls[LogicalGeometry] == 2
    check_save(doc)


@pytest.mark.parametrize("move", ["translate", "endpoint", "position"])
def test_a_motion_joins_both_control_histories_without_taking_later_writes(monkeypatch, move):
    doc = document(2, "chain")
    a, link = doc.get(1), doc.get(3)
    a.xyz = (5, 7, 23)
    a.position = (10, 3)
    if move == "translate":
        a.geometry.translate(2, 7)
    elif move == "endpoint":
        link.geometry.tail = (12, 10)
    else:
        a.geometry.position = (12, 10)
    a.position = (50, 80)
    calls = track(monkeypatch, (LogicalGeometry, "apply"))
    assert a.xyz == Point3D(7, 14, 23)
    assert calls[LogicalGeometry] == 3 and doc.layout_pending
    assert a.position == Point2D(50, 80)
    assert calls[LogicalGeometry] == 4 and not doc.layout_pending
    check_save(doc)


@pytest.mark.parametrize("mode", ["absolute", "disabled", "overflow"])
@pytest.mark.parametrize("warm", [True, False])
def test_stationary_captions_and_previous_overflow_do_not_expand_passive_points(
    monkeypatch, mode, warm
):
    fixed = 'PositioningType="absolute"' if mode == "absolute" else 'Tracking="no"'
    tag = (
        f'<objecttag Name="T" {fixed}>'
        '<t id="14" p="6 25" BoundingBox="6 15 13 26"><s>Z</s></t></objecttag>'
    )
    frame = ""
    if mode == "overflow":
        tag = ""
        frame = ' BoundingBox="-10 -15 4000 60"'
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10"{frame}>{molecules(100)}{tag}</group></page></CDXML>'
    )
    group = doc.get(10)
    if warm:
        doc.to_svg(strict=True)
    if mode == "overflow":
        doc.get(1).geometry.translate(-25, 3)
        before = group.bounding_box
        assert before.left < -10
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (Composition, "visit"),
            (PagePlan, "_compute"),
            (Network, "__init__"),
            (LocalControl, "project"),
        )
        group.geometry.translate(5, 2)
        assert doc.get(3961).position == Point2D(3965, 4)
        assert calls == {LocalControl: 1}
    if mode == "overflow":
        assert group.bounding_box.left == pytest.approx(before.left + 5)
    else:
        assert doc.get(14).position == Point2D(6, 25)
    check_save(doc)


def test_changing_an_unrelated_sheet_does_not_rescan_active_rule_restrictions(monkeypatch):
    doc = document(10, "grouped")
    doc.get(1).position = (-3, 4)
    doc.get(41).label_size = 12
    doc.to_string()
    scene = doc._fields.layout.model.scene
    with monkeypatch.context() as hooks:
        hooks.setattr(scene, "_rules", IndexedOnly(scene._rules))
        other = doc.pages[1].texts.create(position=(8, 7))
        other.runs.create(content="A")
        doc.get(10).geometry.translate(2, 5)
        assert doc.get(1).position == Point2D(-1, 9)
    check_save(doc)


@pytest.mark.parametrize("kind", ["grouped", "label"])
@pytest.mark.parametrize(
    "case", ["pivot", "explicit", "repeated", "nested", "reciprocal", "local", "underflow"]
)
def test_overflow_rolls_back_before_any_deferred_projection_is_observed(kind, case):
    doc = document(2, kind)
    group, atom = doc.get(10), doc.get(1)
    child = atom.parent
    if case in ("explicit", "repeated", "nested"):
        atom.position = (1e308 if case == "explicit" else 1000, 2)
    elif case == "local":
        group.geometry.scale(1e-50, origin=(0, 0))
    saved, version = doc.to_string(), doc.geometry_version
    with pytest.raises(MutationError, match="finite"):
        if case == "pivot":
            group.geometry.rotate(180, origin=(1e308, 0))
        elif case == "explicit":
            group.geometry.scale(10, origin=(0, 0))
        elif case in ("repeated", "nested"):
            first = group if case == "repeated" else child
            first.geometry.scale(1e153, origin=(0, 0))
            group.geometry.scale(1e153, origin=(0, 0))
        elif case == "reciprocal":
            group.geometry.scale(1e-309, origin=(0, 0))
        elif case == "local":
            atom.position = (1e300, 2)
        else:
            child.geometry.scale(1e-210, origin=(0, 0))
            group.geometry.scale(1e-180, origin=(0, 0))
        # A different point triggers the whole group's transform, but not
        # an independent explicit write on a different atom.
        _ = atom.position if case == "local" else doc.get(41).position
    assert not doc.layout_pending and doc.geometry_version == version
    doc.clear_geometry_cache()
    assert doc.to_string() == saved


def test_large_but_representable_scales_retain_a_finite_inverse():
    doc = document(2, "grouped")
    g, atom = doc.get(10), doc.get(41)
    saved = doc.to_string()
    g.geometry.scale(1e150, origin=(0, 0))
    assert atom.position.x == pytest.approx(40e150)
    g.geometry.scale(1e-150, origin=(0, 0))
    assert atom.position == Point2D(40, 2)
    assert doc.to_string() == saved


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("entry", ["property", "handle"])
@pytest.mark.parametrize("frame", ["", ' BoundingBox="0 0 40 20"'])
@pytest.mark.parametrize("first", ["head", "tail"])
def test_arrow_handles_have_separate_writers_even_with_a_shared_frame(
    monkeypatch, warm, entry, frame, first
):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><arrow id="1" Head3D="10 0 1" Tail3D="0 0 7"{frame}/></page></CDXML>'
    )
    arrow = doc.get(1)
    if warm:
        doc.to_svg(strict=True)
    points = {"head": (22, 9, 1), "tail": (-4, 3, 7)}
    last = "tail" if first == "head" else "head"
    for name in (first, last):
        if entry == "property":
            setattr(arrow, name + "_3d", points[name])
        else:
            setattr(arrow.geometry, name, points[name][:2])
    calls = track(monkeypatch, (LogicalGeometry, "apply"))
    assert getattr(arrow.geometry, last) == Point2D(*points[last][:2])
    # The box is a consumer of both handles. Reading one endpoint need not
    # publish the other endpoint, even when the arrow has a stored frame.
    assert doc.layout_pending
    assert calls[LogicalGeometry] == 1
    assert getattr(arrow.geometry, first) == Point2D(*points[first][:2])
    assert calls[LogicalGeometry] == 2 and not doc.layout_pending
    check_save(doc)


@pytest.mark.parametrize("warm", [True, False])
def test_first_read_of_a_plasmid_leader_waits_for_the_caption_controller(warm):
    from tests.unit.svg.support import COLLECTED

    doc = CDXMLDocument.from_file(COLLECTED / "advanced-plasmid-map.cdxml")
    caption, leader = doc.get(2).texts[0], doc.get(48)
    if warm:
        doc.to_svg(strict=True)
    original = leader.geometry.tail
    caption.geometry.relative_position = (-2.4, -172.54)
    tail = leader.geometry.tail
    assert tail != original
    assert tail == CDXMLDocument.from_string(doc.to_string()).get(48).geometry.tail
    check_save(doc)


@pytest.mark.parametrize("direct", [True, False])
def test_removing_a_point_exposes_the_latest_spatial_fallback(direct):
    doc = document(2, "grouped")
    atom = doc.get(1)
    atom.position = None
    atom.xyz = (12, 13, 17)
    if direct:
        assert atom.geometry.position == Point2D(12, 13)
    else:
        assert doc.get(3).geometry.tail == Point2D(12, 13)
    assert atom.position is None and atom.xyz.z == 17
    check_save(doc)
