"""Import decisions come from decoded controls, regardless of their XML spelling."""

import pytest
from tests.unit.observation.native.test_native_pending_work import chain, check_output

from cdxml_om import Bond, CDXMLDocument, CodecError, MutationError, Node, ObjectTag, Point2D
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry.membership import MemberIndex
from cdxml_om.geometry.coordinates.inputs import Initial, InitialParameter, Unreadable
from cdxml_om.geometry.operations.controls.dependencies import MotionKind


def _drawing(point="1e1 3", flags=""):
    return CDXMLDocument.from_string(
        '<CDXML><page><group id="40"><fragment id="41">'
        f'<n id="1" p="{point}"{flags}/><n id="2" p="25 4"/>'
        '<b id="3" B="1" E="2"/></fragment></group></page></CDXML>'
    )


@pytest.mark.parametrize("spelling", ["10 3", "1e1 3", "010.000, 3E+0"])
def test_equivalent_spelling_keeps_one_logical_input_and_one_parent_pose(spelling):
    doc = _drawing(spelling)
    group, first = doc.get(40), doc.get(1)
    raw = unwrap(first)
    model = doc._fields.layout.model
    before = doc.to_string()
    assert doc._fields.layout._sources.uniform(group, MotionKind.SCALE)
    group.geometry.translate(4, 8)
    assert first.position == Point2D(14, 11)
    assert not tuple(model.scene.entries())
    assert set(model.poses.inherited) == {group}
    doc.clear_geometry_cache()
    assert first.position == Point2D(14, 11)
    assert raw.get("p") == spelling
    group.geometry.translate(-4, -8)
    assert doc.to_string() == before


@pytest.mark.parametrize("visible", ["yes", "no"])
def test_imported_switches_and_subsequent_overrides_keep_their_own_lifetimes(visible):
    doc = _drawing(flags=f' Visible="{visible}" NeedsClean="yes"')
    first, group = doc.get(1), doc.get(40)
    key = Node.visible.property_id
    inputs = doc.objects.__cdxml_imported__(unwrap(first))
    assert inputs == {
        Node.position.property_id: Initial(Point2D(10, 3), True),
        Node.needs_clean.property_id: InitialParameter(True, True),
        key: InitialParameter(visible == "yes", True),
    }
    assert SourceIndex(doc.objects).uniform(group, MotionKind.SCALE) is (visible == "yes")
    # When the endpoint is deliberately hidden its visible bond reports a diagnostic.
    before = doc.to_string(), doc.to_svg()
    with doc.transaction() as tx:
        first.visible = False
        first.position = (17, 5)
        tx.flush()
        assert first.visible is False
        model = doc._fields.layout.model
        assert not (
            model.scene.can_inherit(group, MotionKind.SCALE)
            and model.schedule.topology.uniform(group, MotionKind.SCALE)
        )
        group.geometry.scale(1.5, origin=(0, 0))
        assert first.position == Point2D(25.5, 7.5)
        assert doc.get(2).label_size == 15
        assert doc.objects.__cdxml_imported__(unwrap(first)) == inputs
        tx.rollback()
    assert (doc.to_string(), doc.to_svg()) == before


def test_unknown_coordinates_and_alias_conflicts_are_lossless_until_repaired():
    doc = _drawing("not-a-point 3")
    first = doc.get(1)
    assert isinstance(
        doc.objects.__cdxml_imported__(unwrap(first))[Node.position.property_id], Unreadable
    )
    before = doc.to_string()
    assert 'p="not-a-point 3"' in before
    doc.get(40).geometry.translate(4, 2)
    with pytest.raises(MutationError):
        doc.flush()
    assert doc.to_string() == before
    first.position = (12, 15)
    assert first.position == Point2D(12, 15)
    assert check_output(doc)

    doc = CDXMLDocument.from_string(
        '<CDXML><page><curve id="5" ArrowheadHead="Full" ArrowHeadHead="HalfLeft" '
        'CurvePoints="0 0 10 0 20 0 30 0"/></page></CDXML>'
    )
    saved = doc.to_string()
    curve = doc.get(5)
    with pytest.raises(CodecError, match="conflicting"):
        _ = curve.arrowhead_head
    assert doc.to_string() == saved


def test_membership_rows_already_follow_the_source_walk_and_structural_undo(monkeypatch):
    doc = chain(45, contact=35)
    host = doc.get(1).parent
    element = unwrap(host)
    members = MemberIndex.members
    tracked = {ObjectTag.__spec_id__, Bond.__spec_id__}

    def cached(index, parent, spec):
        if parent is element and spec in tracked:
            assert spec in index._members[element], "unexpected rescan of the fragment"
        return members(index, parent, spec)

    with monkeypatch.context() as hooks:
        hooks.setattr(MemberIndex, "members", cached)
        doc.get(3).geometry.translate(1, 3)
        assert doc.get(3).position == Point2D(76, 43)
        assert len(host.bonds) == 46 and not host.object_tags
    with doc.transaction() as tx:
        host.bonds.create(begin=doc.get(1), end=doc.get(3))
        assert len(host.bonds) == 47
        tx.rollback()
    assert len(host.bonds) == 46 and not host.object_tags
    check_output(doc)
