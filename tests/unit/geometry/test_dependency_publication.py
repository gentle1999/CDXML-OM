"""Count real publications as well as control reads and final serialization."""

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, MutationError, Point2D, Point3D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Solver


def shaft(tag, box="0 0 50 20"):
    return CDXMLDocument.from_string(
        f'<CDXML><page><{tag} id="1" Head3D="50 5 7" Tail3D="10 5 8" '
        f'BoundingBox="{box}"/></page></CDXML>'
    )


@pytest.mark.parametrize("raw", [False, True])
@pytest.mark.parametrize("tag", ["arrow", 'graphic GraphicType="Line"'])
@pytest.mark.parametrize("warm", [False, True])
def test_only_the_latest_independent_endpoint_is_measured_and_published(
    raw, tag, warm, monkeypatch
):
    doc = shaft(tag)
    item = doc.get(1)
    if warm:
        doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks, (Solver, "_publish"), (PagePlan, "_compute"), (GeometrySession, "read_input")
        )
        for i in range(64):
            if raw:
                item.head_3d = (51 + i, 8, 7 + i)
            else:
                item.geometry.head = (51 + i, 8)
        item.geometry.tail = (12, 10)
        assert not calls[Solver] and not calls[PagePlan]
        # Each graphic gesture still validates the current selector. The
        # initial endpoint and frame inputs must be checked only once.
        selectors = 65 if tag != "arrow" and not raw else 0
        assert calls[GeometrySession] < 24 + selectors
        assert item.geometry.tail == Point2D(12, 10)
        assert not calls[Solver] and not calls[PagePlan]
        assert item.geometry.head == Point2D(114, 8)
        assert item.head_3d == Point3D(114, 8, 70 if raw else 7)
        assert calls[Solver] == 2
        assert calls[PagePlan] <= (4 if warm else 5)  # A cold plan needs the initial mark.
    expected = shaft(tag)
    for i in range(64):
        if raw:
            expected.get(1).head_3d = (51 + i, 8, 7 + i)
        else:
            expected.get(1).geometry.head = (51 + i, 8)
        expected.to_string()
    expected.get(1).geometry.tail = (12, 10)
    assert doc.to_string() == expected.to_string()
    doc.clear_geometry_cache()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)


@pytest.mark.parametrize("first", [(11, 5), (10, 5), (1e12 + 0.125, 5)])
def test_a_collapsed_or_imprecise_frame_retains_intermediate_measurements(first):
    def run(publish):
        doc = shaft("arrow", "8.013 -8.9961 22 16")
        item = doc.get(1)
        item.geometry.head = first
        if publish:
            doc.to_string()
        item.geometry.head = (61, 12)
        return doc.to_string()

    assert run(False) == run(True)


def test_a_depth_change_and_an_intermediate_rotation_are_ordered_barriers():
    def run(publish):
        doc = shaft("arrow")
        item = doc.get(1)
        for i in range(12):
            item.head_3d = (50 + i, 6, 10 + i)
            if publish:
                doc.to_string()
        item.geometry.head = (66, 9)
        item.geometry.rotate(45)
        item.geometry.head = (80, 9)
        assert item.head_3d == Point3D(80, 9, 21)
        return doc.to_string()

    assert run(False) == run(True)


def test_adjacent_point_replacements_have_one_rollback_boundary():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><arrow id="1" Head3D="50 5 7" Tail3D="10 5 8" BoundingBox="0 0 50 20"/>'
        '<group id="2"><arrow Visible="no" Head3D="10 7 0" Tail3D="2 5 0"/></group>'
        "</page></CDXML>"
    )
    before = doc.geometry_version
    with pytest.raises(MutationError, match="transform origin"), doc.transaction():
        for x in range(51, 101):
            doc.get(1).geometry.head = (x, 8)
        assert doc.geometry_version > before
        doc.get(2).geometry.rotate(30)
        doc.to_string()
    assert doc.geometry_version == before
    assert doc.get(1).head_3d == Point3D(50, 5, 7)

    # An implicit export groups reads only, so the independent replacements survive.
    for x in range(51, 101):
        doc.get(1).geometry.head = (x, 8)
    doc.get(2).geometry.rotate(30)
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.geometry_version > before
    assert doc.get(1).head_3d == Point3D(100, 8, 7)


def test_repeated_point_writes_are_independent_across_two_molecules(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="3 4"/></fragment>'
        '<fragment><n id="2" p="8 2"/></fragment></page></CDXML>'
    )
    for index in (1, 2):
        for x in range(64):
            doc.get(index).position = (x, 7)
    calls = track(monkeypatch, (Solver, "_publish"))
    assert doc.get(2).position == Point2D(63, 7)
    assert calls[Solver] == 1 and doc.layout_pending
    assert doc.get(1).position == Point2D(63, 7)
    assert calls[Solver] == 2 and not doc.layout_pending


def test_a_duplicate_pen_field_shares_one_measurement_without_reordering(monkeypatch):
    def edit(publish):
        doc = CDXMLDocument.from_string(
            '<CDXML><page><fragment><n id="1" p="0 0"/><n id="2" p="10 0"/>'
            '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
        )
        doc.to_svg(strict=True)
        for field, value in (
            ("line_width", 1),
            ("bold_width", 3),
            ("line_width", 2),
            ("hash_spacing", 2),
        ):
            setattr(doc.get(3), field, value)
            if publish:
                doc.to_string()
        return doc

    expected = edit(True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        doc = edit(False)
        assert doc.to_string() == expected.to_string()
        assert calls[Solver] == 1
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)


@pytest.mark.parametrize("evict", [False, True])
def test_a_second_drag_reads_existing_margins_without_recomputing_a_cold_frame(monkeypatch, evict):
    def initial():
        doc = shaft("arrow")
        doc.get(1).geometry.head = (55, 7)
        doc.to_string()
        if evict:
            doc.clear_geometry_cache()
        return doc

    doc = initial()
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"), (PagePlan, "_compute"))
        for x in range(56, 120):
            doc.get(1).geometry.head = (x, 8)
        assert not calls
        assert doc.get(1).geometry.head == Point2D(119, 8)
        assert calls[Solver] == 1
    ordered = initial()
    for x in range(56, 120):
        ordered.get(1).geometry.head = (x, 8)
        ordered.to_string()
    assert doc.to_string() == ordered.to_string()
