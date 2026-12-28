"""Molecular cleanup owns label placements, never every mark on a reaction sheet."""

from collections import Counter

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.followers import labels
from cdxml_om.svg import SVGRenderError


def oxygen(atom_id, flag=' NeedsClean="yes"', copies=1):
    contents = "".join(
        f'<t id="{atom_id + i + 1}" p="44 13.9" BoundingBox="44 6 52 15">'
        '<s size="10" face="96">O</s></t>'
        for i in range(copies)
    )
    return f'<n id="{atom_id}" p="50 10" Element="8"{flag}>{contents}</n>'


def reaction(*, external_bond=False):
    bond = '<b id="103" B="101" E="102"/>'
    external = f'<group id="120">{bond}</group>' if external_bond else ""
    internal = "" if external_bond else bond
    return CDXMLDocument.from_string(
        '<CDXML><page><scheme><step id="11" ReactionStepReactants="100" '
        f'ReactionStepProducts="200"/></scheme>{external}'
        '<group id="110"><fragment id="100"><n id="101" p="10 10" xyz="10 10 1"/>'
        f'<n id="102" p="50 10"/>{internal}</fragment></group></page>'
        '<page><scheme><step ReactionStepReactants="200" ReactionStepProducts="300"/></scheme>'
        f'<group id="210"><fragment id="200">{oxygen(201)}</fragment></group>'
        '<group id="230"><arrow Visible="no" Head3D="30 10 0" Tail3D="4 2 0"/></group></page>'
        f'<page><fragment id="300">{oxygen(301)}</fragment></page></CDXML>'
    )


def check_saved(doc):
    saved = doc.to_string()
    reopened = CDXMLDocument.from_string(saved)
    assert not reopened.validate().issues
    for page in range(1, len(doc.pages) + 1):
        assert reopened.to_svg(page=page, strict=True) == doc.to_svg(page=page, strict=True)


@pytest.mark.parametrize("count", [1, 128])
@pytest.mark.parametrize("copies", [1, 2])
def test_moving_an_atom_visits_only_indexed_cleanup_candidates(monkeypatch, count, copies):
    flags = ("", ' NeedsClean="no"', ' NeedsClean="false"', ' NeedsClean="0"')
    inactive = "".join(oxygen(100 + i * 3, flags[i % len(flags)], copies) for i in range(count))
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 10"/>'
        f"{oxygen(10, copies=copies)}{inactive}</fragment></page></CDXML>"
    )
    doc.to_svg(strict=True)
    skipped = {doc.get(100 + i * 3) for i in range(count)}
    visited = Counter()
    read = GeometrySession.read_input
    center = labels._center_symbol

    def capture(session, owner, key, reader):
        assert owner not in skipped and owner.parent not in skipped
        return read(session, owner, key, reader)

    def clean(text, *args):
        visited[text] += 1
        return center(text, *args)

    def scan(*args):
        pytest.fail("scanned the page's unfiltered label index")

    with monkeypatch.context() as hooks:
        hooks.setattr(GeometrySession, "read_input", capture)
        hooks.setattr(Network, "labeled", scan)
        hooks.setattr(labels, "_center_symbol", clean)
        doc.get(1).geometry.translate(3, 2)
        doc.to_string()
    assert visited == Counter(doc.get(10).texts)
    assert all(t.position == Point2D(46, 13.9) for t in doc.get(10).texts)
    check_saved(doc)


@pytest.mark.parametrize("driver", ["atom", "endpoint", "fragment", "group", "alias", "page"])
@pytest.mark.parametrize("warm", [False, True])
def test_a_motion_cleans_one_reaction_step_and_leaves_unrelated_edits_pending(driver, warm):
    doc = reaction(external_bond=driver == "alias")
    if warm:
        for page in (1, 2, 3):
            doc.to_svg(page=page, strict=True)
    doc.get(230).geometry.rotate(30)
    if driver == "endpoint":
        doc.get(103).geometry.head = (31, 2)
    elif driver == "page":
        doc.pages[0].geometry.translate(5, 0)
    else:
        item = {"atom": 101, "fragment": 100, "group": 110, "alias": 120}[driver]
        doc.get(item).geometry.translate(5, 0)
    assert doc.get(202).position == Point2D(46, 13.9)
    assert doc.get(202).bounding_box.left == 46
    assert doc.get(302).position == Point2D(44, 13.9)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.get(202).position == Point2D(46, 13.9)
    check_saved(doc)


@pytest.mark.parametrize("read", ["source", "recipient", "bounds", "anchor"])
def test_a_prior_manual_placement_is_visible_to_the_later_cleanup(read):
    doc = reaction()
    label, source = doc.get(202), doc.get(101)
    label.position = (42, 13.9)
    source.geometry.translate(5, 0)
    if read == "anchor":
        assert source.position == Point2D(15, 10)
        assert doc.layout_pending
    elif read == "bounds":
        assert label.geometry.bounds is not None
    else:
        doc.to_svg(page=1 if read == "source" else 2, strict=True)
    assert label.position == Point2D(46, 13.9)
    assert not doc.layout_pending
    check_saved(doc)


def test_inactive_spatial_control_and_receiver_anchor_are_independent(monkeypatch):
    doc = reaction()
    source, label = doc.get(101), doc.get(202)
    source.xyz = (19, 12, 5)
    assert label.position == Point2D(44, 13.9)
    assert doc.layout_pending
    doc.to_string()
    assert label.position == Point2D(44, 13.9)
    source.position = None
    source.xyz = (14, 13, 7)

    def unexpected(*args, **kwargs):
        pytest.fail("the cleanup target's own atom point is an independent input")

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "_publish", unexpected)
        assert doc.get(201).position == Point2D(50, 10)
    assert label.position == Point2D(46, 13.9)
    assert source.geometry.position == Point2D(14, 13)
    check_saved(doc)


def test_failed_motion_restores_the_actual_cleanup_and_allows_retry():
    doc = reaction()
    baseline = doc.to_string()
    doc.get(101).geometry.translate(5, 0)
    doc.get(210).geometry.rotate(180, origin=(1e308, 0))
    with pytest.raises(MutationError, match="finite"):
        _ = doc.get(202).position
    assert not doc.layout_pending
    assert doc.to_string() == baseline
    doc.get(101).geometry.translate(5, 0)
    assert doc.get(202).position == Point2D(46, 13.9)
    check_saved(doc)


def test_switches_label_membership_and_retargeting_refresh_the_candidates():
    doc = reaction()
    source, receiver, step = doc.get(101), doc.get(201), doc.get(11)
    receiver.needs_clean = False
    source.geometry.translate(5, 0)
    assert doc.get(202).position == Point2D(44, 13.9)
    assert doc.layout_pending
    receiver.needs_clean = True
    doc.delete(doc.get(202))
    source.geometry.translate(5, 0)
    doc.to_string()
    label = receiver.texts.create(position=(44, 13.9), bounding_box=(44, 6, 52, 15))
    label.runs.create(content="O", size=10, face=96)
    source.geometry.translate(5, 0)
    assert label.position == Point2D(46, 13.9)
    step.products = (doc.get(300),)
    label.position = (43, 13.9)
    source.geometry.translate(5, 0)
    assert doc.get(302).position == Point2D(46, 13.9)
    assert label.position == Point2D(43, 13.9)
    check_saved(doc)


def test_live_xml_switches_are_observed_until_reindex():
    doc = reaction()
    switch = doc.get(201).raw_element
    switch.set("NeedsClean", "no")
    doc.get(101).geometry.translate(5, 0)
    assert doc.get(202).position == Point2D(44, 13.9)
    switch.set("NeedsClean", "1")
    doc.get(101).geometry.translate(5, 0)
    assert doc.get(202).position == Point2D(46, 13.9)
    doc.reindex()
    check_saved(doc)


@pytest.mark.parametrize("count", [1, 64])
def test_remote_marks_reuse_their_own_page_and_refresh_label_contacts(monkeypatch, count):
    arrows = "".join(
        f'<arrow id="{i + 500}" Head3D="30 {i} 0" Tail3D="2 {i} 1"/>' for i in range(count)
    )
    xml = reaction().to_string().replace('<group id="210">', arrows + '<group id="210">')
    doc = CDXMLDocument.from_string(xml)
    doc.get(11).products = (doc.get(200), doc.get(300))
    fragment = doc.get(200)
    other = fragment.nodes.create(position=(80, 10))
    edge = fragment.bonds.create(begin=doc.get(201), end=other)
    for page in (1, 2, 3):
        doc.to_svg(page=page, strict=True)

    measured = Counter()
    compute = PagePlan._compute

    def capture(plan, item):
        measured[item] += 1
        return compute(plan, item)

    with monkeypatch.context() as hooks:
        hooks.setattr(PagePlan, "_compute", capture)
        doc.get(101).geometry.translate(2, 0)
        assert doc.get(202).position == doc.get(302).position == Point2D(46, 13.9)
        for page in (2, 3):
            doc.to_svg(page=page, strict=True)
    assert measured == Counter((doc.get(201), edge, doc.get(301)))
    check_saved(doc)


def test_a_remote_graph_issue_stays_on_its_own_sheet_when_two_labels_follow():
    doc = reaction()
    doc.get(11).products = (doc.get(200), doc.get(300))
    missing = doc.pages[1].fragments.create().nodes.create()
    for moved in (False, True):
        if moved:
            doc.get(101).geometry.translate(2, 0)
            assert doc.get(202).position == doc.get(302).position == Point2D(46, 13.9)
        with pytest.raises(SVGRenderError) as exc:
            doc.to_svg(page=2, strict=True)
        assert [issue.object_id for issue in exc.value.issues] == [str(missing.id)]
        for page in (1, 3):
            doc.to_svg(page=page, strict=True)
    missing.position = (10, 40)
    check_saved(doc)


def test_deleting_a_following_label_releases_its_dependencies_within_the_batch():
    doc = reaction()
    doc.get(101).geometry.translate(2, 0)
    node, label = doc.get(201), doc.get(202)
    assert label.position == Point2D(46, 13.9)
    saved = doc.to_string()

    def retire():
        doc.delete(label)
        doc.clear_geometry_cache()
        node.label_size = 13
        assert node.label_size == 13
        assert label.parent is None

    with pytest.raises(RuntimeError, match="abort"), doc.__cdxml_batch__():
        retire()
        assert label.position == Point2D(46, 13.9)
        raise RuntimeError("abort")
    doc.clear_geometry_cache()
    assert doc.to_string() == saved
    assert label.parent is node
    node.geometry.translate(1, 3)
    assert label.position == Point2D(47, 16.9)
    with doc.__cdxml_batch__():
        retire()
        node.geometry.translate(5, 0)
        assert label.position == Point2D(47, 16.9)
    assert not node.texts
    assert label.position == Point2D(47, 16.9)
    check_saved(doc)


@pytest.mark.parametrize("target", ["page", "table", "cell"])
@pytest.mark.parametrize("motion", ["translate", "position", "rotate", "scale"])
def test_only_changes_to_cell_local_points_require_remote_cleanup(target, motion):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><scheme><step ReactionStepReactants="100" ReactionStepProducts="200"/>'
        '</scheme><table id="400"><page id="401" BoundsInParent="10 10 110 110">'
        '<fragment id="100"><n id="101" p="10 10"/><n id="102" p="50 10"/>'
        '<b id="103" B="101" E="102"/></fragment></page></table></page>'
        f'<page><fragment id="200">{oxygen(201)}</fragment></page></CDXML>'
    )
    for page in (1, 2):
        doc.to_svg(page=page, strict=True)
    owner = {"page": doc.pages[0], "table": doc.get(400), "cell": doc.get(401)}[target]
    if motion == "translate":
        owner.geometry.translate(5, 0)
    elif motion == "position":
        owner.geometry.position = (20, 30)
    elif motion == "rotate":
        owner.geometry.rotate(90, origin=(0, 0))
    else:
        owner.geometry.scale(1.5, origin=(0, 0))
    if target != "cell" and motion in ("translate", "position"):
        assert doc.get(202).position == Point2D(44, 13.9)
        assert doc.layout_pending
        assert doc.get(101).position == Point2D(10, 10)
    else:
        assert doc.get(202).position == Point2D(46, 13.9)
        assert not doc.layout_pending
        assert doc.get(101).position != Point2D(10, 10)
    check_saved(doc)


@pytest.mark.parametrize("target", ["group", "bond"])
@pytest.mark.parametrize("include", [False, True])
def test_the_external_vertex_policy_also_controls_label_dependencies(target, include):
    doc = reaction(external_bond=True)
    group = doc.get(120)
    text = group.texts.create(position=(20, 40))
    text.runs.create(content="anchor", size=10)
    doc.to_svg(page=2, strict=True)
    owner = group if target == "group" else doc.get(103)
    doc.geometry(owner, include_external_vertices=include).translate(5, 0)
    if target == "group" and not include:
        assert doc.get(202).position == Point2D(44, 13.9)
        assert doc.layout_pending
        assert doc.get(101).position == Point2D(10, 10)
    else:
        assert doc.get(202).position == Point2D(46, 13.9)
        assert not doc.layout_pending
        assert doc.get(101).position == Point2D(15, 10)
    assert text.position == Point2D(25 if target == "group" else 20, 40)
    check_saved(doc)
