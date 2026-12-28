"""Changes to a link or a group must update just its source dependencies."""

from collections import defaultdict

import pytest
from tests.unit.geometry.test_control_dependencies import document
from tests.unit.geometry.test_selection_constraints import check_save

from cdxml_om import Fragment, Node
from cdxml_om.core.editing.sources import SourceIndex, _BranchIndex
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry.operations.controls.dependencies import MotionKind
from cdxml_om.layout.schedule import Topology


def signature(doc, index):
    topology = Topology(index)
    topology.ensure()
    partitions = defaultdict(set)
    for atom in doc.find(Node):
        fragment = atom.parent
        partitions[index.component(atom, fragment)].add(atom)
    scopes = [*doc.pages, *doc.groups, *doc.find(Fragment)]
    return (
        {frozenset(atoms) for atoms in partitions.values()},
        {(s, k) for s in scopes for k in MotionKind if index.uniform(s, k)},
        set(index.links()),
        topology.pages,
        topology.crossed,
    )


def check_against_rebuild(doc):
    incremental = doc._fields.layout._sources
    rebuilt = SourceIndex(doc.objects)
    assert signature(doc, incremental) == signature(doc, rebuilt)


@pytest.mark.parametrize("cross_page", [True, False])
def test_link_updates_and_regrouping_match_a_fresh_index(cross_page):
    doc = document(4, "grouped")
    host = doc.get(10)
    first, second = doc.get(1).parent, doc.get(41).parent
    target = doc.pages[1] if cross_page else host
    fragment = target.fragments.create()
    a = fragment.nodes.create(position=(10, 40))
    b = fragment.nodes.create(position=(60, 40))
    link = fragment.bonds.create(begin=a, end=b)
    check_against_rebuild(doc)
    link.end = doc.get(1)
    check_against_rebuild(doc)
    group = doc.group(first, second)
    check_against_rebuild(doc)
    doc.rename_id(doc.get(1), 9000)
    check_against_rebuild(doc)
    doc.ungroup(group)
    check_against_rebuild(doc)
    link.end = b
    check_against_rebuild(doc)
    nested = doc.group(first, second)
    doc.delete(nested)
    check_against_rebuild(doc)
    doc.delete(fragment)
    check_against_rebuild(doc)
    check_save(doc)


def test_removing_a_link_target_disables_deferred_motion_until_repaired():
    doc = document(3, "grouped")
    atom, link = doc.get(1), doc.get(43)
    link.end = atom
    check_against_rebuild(doc)
    doc.rename_id(atom, 9000, update_references=False)
    check_against_rebuild(doc)
    assert not doc._fields.layout._sources.uniform(doc.get(10))
    link.end = doc.get(42)
    check_against_rebuild(doc)
    # The original intra-fragment bond still points to the retired identifier.
    assert not doc._fields.layout._sources.uniform(doc.get(10))
    doc.get(3).begin = atom
    check_against_rebuild(doc)
    assert doc._fields.layout._sources.uniform(doc.get(10))
    check_save(doc)


@pytest.mark.parametrize("count", [3, 100])
def test_editing_a_group_member_does_not_rescan_the_other_fragments(monkeypatch, count):
    doc = document(count, "grouped")
    host = doc.get(10)
    first = doc.get(1).parent
    visited = []
    inspected_links = []
    inspect = _BranchIndex.inspect
    targets = ObjectRegistry.__cdxml_reference_targets__

    def record(self, element):
        visited.append(element)
        return inspect(self, element)

    def links(self, element):
        inspected_links.append(element)
        return targets(self, element)

    with monkeypatch.context() as hooks:
        hooks.setattr(_BranchIndex, "inspect", record)
        hooks.setattr(ObjectRegistry, "__cdxml_reference_targets__", links)
        text = host.texts.create(position=(9, 18))
        run = text.runs.create(content="Z")
        doc.delete(text)
        assert set(visited) <= {unwrap(host), unwrap(text), unwrap(run)}
        assert set(inspected_links) <= set(visited)
        visited.clear()
        inspected_links.clear()
        new = first.nodes.create(position=(21, 40))
        allowed = set(unwrap(first).iter())
        assert unwrap(new) in visited
        assert set(visited) <= allowed and set(inspected_links) <= allowed
        doc.delete(new)
        assert set(visited) <= allowed and set(inspected_links) <= allowed
    check_against_rebuild(doc)
    check_save(doc)
