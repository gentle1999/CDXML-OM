"""Work budgets for native geometry reads, separate from painting and serialization."""

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.links import LinkProjection
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.svg import _page


def chain(size, *, contact=None, warm=True):
    nodes = "".join(f'<n id="{i}" p="{i * 25} 40"/>' for i in range(1, size + 1))
    bonds = "".join(f'<b id="{1000 + i}" B="{i - 1}" E="{i}"/>' for i in range(2, size + 1))
    stationary = ""
    if contact is not None:
        stationary = (
            f'<n id="900" p="{contact} 20"/><n id="901" p="{contact} 35"/>'
            '<b id="902" B="900" E="901" Z="2"/>'
            '<n id="910" p="-40 20"/><n id="911" p="-40 35"/><b id="912" B="910" E="911"/>'
        )
    doc = CDXMLDocument.from_string(
        f"<CDXML><page><group><fragment>{nodes}{bonds}{stationary}</fragment></group>"
        "</page></CDXML>"
    )
    assert not doc.validate().errors
    if warm:
        doc.to_svg(strict=True)
    return doc


def check_output(doc):
    saved = doc.to_string()
    svg = doc.to_svg(strict=True)
    assert not doc.validate().errors
    doc.clear_geometry_cache()
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(saved).to_svg(strict=True) == svg
    return saved, svg


@pytest.mark.parametrize("enter", [False, True])
@pytest.mark.parametrize("size", [8, 64])
@pytest.mark.parametrize("warm", [False, True])
def test_contact_reads_share_a_preview_and_publish_only_possible_overlaps(
    monkeypatch, enter, size, warm
):
    def edit():
        doc = chain(size, contact=35 if enter else -20, warm=warm)
        doc.geometry(*(doc.get(i) for i in range(1, size + 1))).translate(0, -10)
        return doc

    doc = edit()
    with monkeypatch.context() as hooks:
        work = track(
            hooks,
            (LogicalGeometry, "_project"),
            (Composition, "visit"),
            (LinkProjection, "incident"),
            (Solver, "_publish"),
            (_page, "_paint"),
        )
        # Probe an unrelated stroke, then read the same and a different
        # stationary stroke. None may expose the speculative point values.
        assert doc.get(912).crossing_bonds == ()
        assert not work[Solver] and doc.layout_pending
        assert work[LogicalGeometry] <= 1 and work[Composition] <= size
        assert not any(req.projection for req in doc._fields.layout.model.schedule._requests)
        first = work.copy()
        assert doc.get(912).crossing_bonds == ()
        assert work == first
        expected = (doc.get(1002),) if enter else ()
        assert doc.get(902).crossing_bonds == expected
        assert work[LogicalGeometry] <= 1
        assert work[Composition] <= size * (1 + int(enter))
        assert work[Solver] == int(enter) and not work[_page]
        assert doc.layout_pending is not enter
    assert check_output(doc) == check_output(edit())
    assert doc.get(902).crossing_bonds == expected


@pytest.mark.parametrize("evict", [True, False])
def test_a_coalesced_anchor_write_invalidates_a_stationary_contact_miss(evict):
    doc = chain(4, contact=35)
    first, stationary = doc.get(1), doc.get(902)
    first.geometry.position = (25, 36)
    assert stationary.crossing_bonds == () and doc.layout_pending
    if evict:
        doc.clear_geometry_cache()
    first.geometry.position = (25, 20)
    assert stationary.crossing_bonds == (doc.get(1002),)
    assert doc.get(1002).crossing_bonds == (stationary,)
    expected = chain(4, contact=35)
    expected.get(1).geometry.position = (25, 20)
    assert check_output(doc) == check_output(expected)


def test_a_rolled_back_contact_read_restores_preexisting_pending_writers():
    doc = chain(4, contact=35)
    first, stationary = doc.get(1), doc.get(902)
    first.geometry.position = (25, 36)
    assert stationary.crossing_bonds == () and doc.layout_pending
    with doc.transaction() as tx:
        first.geometry.position = (25, 20)
        assert stationary.crossing_bonds == (doc.get(1002),)
        tx.rollback()
    assert stationary.crossing_bonds == () and doc.layout_pending
    assert first.position == Point2D(25, 36)
    expected = chain(4, contact=35)
    expected.get(1).geometry.position = (25, 36)
    assert check_output(doc) == check_output(expected)


def test_interior_motion_measures_local_ink_and_paints_the_whole_page(monkeypatch):
    size = 32
    doc = chain(size)
    atom = doc.get(size // 2)
    atom.geometry.translate(0, 2)
    with monkeypatch.context() as hooks:
        work = track(hooks, (Solver, "_publish"), (PagePlan, "_compute"), (_page, "_paint"))
        assert atom.position == Point2D(400, 42)
        assert work[Solver] == 1 and not work[_page]
        prior = work.copy()
        assert atom.geometry.position == Point2D(400, 42)
        assert work == prior
        svg = doc.to_svg(strict=True)
        assert work[PagePlan] <= 7
        assert work[_page] == 2 * size - 1
    assert check_output(doc)[1] == svg


@pytest.mark.parametrize("kind", ["bounds", "absolute_bounds"])
@pytest.mark.parametrize("neighbor_moves", [False, True])
@pytest.mark.parametrize("warm", [False, True])
def test_terminal_bounds_only_publish_the_atom_and_immediate_neighbor(
    monkeypatch, kind, neighbor_moves, warm
):
    def edit():
        doc = chain(24, warm=warm)
        for i in range(1, 21):
            doc.get(i).geometry.translate(0, 2)
        if neighbor_moves:
            doc.get(23).geometry.translate(0, 10)
        return doc

    doc, expected = edit(), edit()
    expected.flush()
    last = doc.get(24)
    wanted = getattr(expected.get(24).geometry, kind)
    with monkeypatch.context() as hooks:
        work = track(hooks, (Solver, "_publish"))
        assert last.position == Point2D(600, 40) and not work
        assert getattr(last.geometry, kind) == wanted
        assert work[Solver] <= int(neighbor_moves)
        assert doc.layout_pending
    assert check_output(doc) == check_output(expected)


@pytest.mark.parametrize("style", ["explicit", "implicit", "frame", "crop", "default"])
def test_terminal_bounds_still_observe_local_labels_and_settings(style):
    def edit():
        doc = chain(8)
        last = doc.get(8)
        if style == "explicit":
            last.element = 8
            last.texts.create(position=(196, 43)).runs.create(content="O")
        elif style == "implicit":
            last.element = 8
        elif style == "frame":
            last.parent.bounding_box = (5, 5, 280, 90)
        elif style == "crop":
            doc.root.bounding_box = (0, 0, 500, 400)
        doc.to_svg(strict=True)
        doc.get(1).geometry.translate(0, 4)
        doc.get(7).geometry.translate(60, 1)
        if style == "default":
            doc.root.show_terminal_carbon_labels = True
        return doc

    doc, expected = edit(), edit()
    expected.flush()
    assert doc.get(8).geometry.bounds == expected.get(8).geometry.bounds
    assert check_output(doc) == check_output(expected)


@pytest.mark.parametrize("warm", [True, False])
def test_publishing_one_contact_reuses_other_pending_stroke_predictions(monkeypatch, warm):
    doc = chain(24, contact=35, warm=warm)
    doc.geometry(*(doc.get(i) for i in range(1, 25))).translate(0, -10)
    doc.get(910).geometry.translate(0, 2)
    target = doc.get(902)
    assert target.crossing_bonds == (doc.get(1002),)
    assert doc.layout_pending
    with monkeypatch.context() as hooks:
        work = track(
            hooks,
            (LogicalGeometry, "_project"),
            (Composition, "visit"),
            (LinkProjection, "incident"),
            (Solver, "_publish"),
        )
        assert target.crossing_bonds == (doc.get(1002),)
        assert doc.get(1002).crossing_bonds == (target,)
        assert not work and doc.layout_pending
    assert doc.get(910).position == Point2D(-40, 22)
    check_output(doc)


@pytest.mark.parametrize("first", [1, 2])
def test_partially_published_endpoints_keep_the_remaining_contact_dependency(first):
    doc = chain(4, contact=35)
    doc.get(1).geometry.translate(0, -10)
    doc.get(2).geometry.translate(0, -10)
    assert doc.get(912).crossing_bonds == ()
    assert doc.get(first).position == Point2D(first * 25, 30)
    assert doc.layout_pending
    assert doc.get(902).crossing_bonds == (doc.get(1002),)
    assert doc.get(1002).crossing_bonds == (doc.get(902),)
    check_output(doc)


def damaged_point():
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="bad"/><n id="2" p="45 90"/>'
        '<b id="3" B="1" E="2"/><n id="4" p="60 40"/><n id="5" p="60 100"/>'
        '<b id="6" B="4" E="5"/></fragment></page></CDXML>'
    )


def test_a_crossing_preview_accepts_a_direct_repair_of_the_old_anchor():
    doc, expected = damaged_point(), damaged_point()
    for drawing in (doc, expected):
        drawing.get(1).position = (75, 70)
    expected.flush()
    assert doc.get(6).crossing_bonds == (doc.get(3),)
    assert check_output(doc) == check_output(expected)


def test_a_rejected_motion_runs_the_same_rollback_when_discovered_by_a_preview():
    # Moving the anchor must first read it. A direct assignment below can
    # repair it, provided the rejected gesture has left the active queue.
    doc = damaged_point()
    prior = doc.geometry_version
    doc.get(1).geometry.position = (75, 70)
    with pytest.raises(MutationError, match="rolled back"):
        _ = doc.get(6).crossing_bonds
    assert doc.geometry_version == prior and not doc.layout_pending
    doc.get(1).position = (75, 70)
    assert doc.get(6).crossing_bonds == (doc.get(3),)
    check_output(doc)
