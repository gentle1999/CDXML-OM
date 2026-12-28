"""A geometric reference can carry control, ink or no active dependency."""

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.layout.engine import Solver


@pytest.mark.parametrize("order", ["AB", "BA"])
@pytest.mark.parametrize("warm", [False, True])
def test_an_ignored_replacement_cannot_extend_rollback_to_another_sheet(order, warm):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic id="99" GraphicType="Line" BoundingBox="10 5 80 5" '
        'SupersededBy="98"/><arrow id="1" Head3D="10 7 0" Tail3D="2 5 0"/></page>'
        '<page><graphic id="98" GraphicType="Line" BoundingBox="10 5 80 5"/>'
        '<group id="5"><arrow id="2" Visible="no" Head3D="10 7 0" Tail3D="2 5 0"/></group>'
        "</page></CDXML>"
    )
    assert not doc.validate().issues
    if warm:
        for i in (1, 2):
            doc.to_svg(strict=True, page=i)
    arrow = doc.get(1)
    for key in order:
        if key == "A":
            arrow.geometry.head = (12, 9)
        else:
            doc.get(5).geometry.rotate(30)
    assert arrow.geometry.head == Point2D(12, 9)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert arrow.geometry.head == Point2D(12, 9)


def crossing(direction, shared):
    under = ' CrossingBonds="6"' if direction in ("forward", "both") else ""
    over = ' CrossingBonds="5"' if direction in ("reverse", "both") else ""
    split = "" if shared else "</fragment><fragment>"
    return CDXMLDocument.from_string(
        '<CDXML LineWidth="2" MarginWidth="1"><page><fragment>'
        '<n id="1" p="0 0"/><n id="2" p="10 0"/>'
        f'<b id="5" B="1" E="2" Z="1"{under}/>{split}'
        '<n id="3" p="5 -6"/><n id="4" p="5 6"/>'
        f'<b id="6" B="3" E="4" Z="2"{over}/></fragment></page></CDXML>'
    )


@pytest.mark.parametrize("direction", ["forward", "reverse", "both"])
@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("warm", [False, True])
def test_clipping_is_a_directed_ink_dependency_but_never_a_point_dependency(
    direction, shared, warm, monkeypatch
):
    doc = crossing(direction, shared)
    if warm:
        doc.to_svg(strict=True)
    for index in (3, 4):
        doc.get(index).geometry.translate(21, 0)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        assert doc.get(1).geometry.position == Point2D(0, 0)
        assert doc.get(5).geometry.head == Point2D(10, 0)
        assert not calls
        assert doc.get(5).geometry.bounds is not None
        assert calls[Solver] == (0 if direction == "reverse" else 2)
    svg = doc.to_svg(strict=True)
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == svg


@pytest.mark.parametrize("shared", [False, True])
def test_crossing_writes_observed_backwards_publish_in_the_original_order(shared, monkeypatch):
    def edit():
        doc = crossing("both", shared)
        doc.to_svg(strict=True)
        doc.get(3).geometry.translate(5, 1)
        doc.get(1).geometry.translate(2, 3)
        return doc

    doc = edit()
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        assert doc.get(1).geometry.position == Point2D(2, 3)
        assert doc.get(3).position == Point2D(10, -5)
        assert not calls
    baseline = edit()
    assert doc.to_string() == baseline.to_string()
    assert doc.to_svg(strict=True) == baseline.to_svg(strict=True)


@pytest.mark.parametrize("ready", [False, True])
def test_appending_one_sheet_does_not_need_a_global_index_rebuild(ready, monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page/><page><arrow id="1" Head3D="2 4 1" Tail3D="8 8 0"/></page></CDXML>'
    )
    index = SourceIndex(doc.objects)
    if not ready:
        index.invalidate()
    page = doc.pages[1]
    with monkeypatch.context() as hooks:
        calls = track(hooks, (ObjectRegistry, "__cdxml_candidates__"))
        touched = {unwrap(item) for item in (doc.root, page, doc.get(1))}
        assert index.refresh(touched, constructing=True) == {page}
        assert not calls
        assert index.refresh({unwrap(doc.root)}, constructing=True) is None
    assert set(index.links()) == set(SourceIndex(doc.objects).links())


def test_cold_append_keeps_a_known_cross_sheet_bond_conservative():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0"/></fragment></page>'
        '<page><fragment><n id="2" p="10 0"/><b B="1" E="2"/></fragment></page></CDXML>'
    )
    index = SourceIndex(doc.objects)
    index.invalidate()
    assert index.refresh({unwrap(doc.get(1))}, constructing=True) is None


@pytest.mark.parametrize("depth", [0, 1, 2])
@pytest.mark.parametrize("shared", [False, True])
def test_only_a_higher_crossing_can_require_the_other_stroke(depth, shared, monkeypatch):
    doc = crossing("forward", shared)
    doc.to_svg(strict=True)
    doc.get(6).z = depth
    doc.to_svg(strict=True)
    doc.get(3).geometry.translate(21, 0)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        assert doc.get(5).geometry.bounds is not None
        assert calls[Solver] == int(depth > 1)
    svg = doc.to_svg(strict=True)
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == svg


@pytest.mark.parametrize(("initial", "final"), [(0, 2), (2, 0), (2, None)])
def test_a_depth_change_can_create_or_remove_the_crossing_exclusion(initial, final, monkeypatch):
    doc = crossing("forward", shared=False)
    doc.get(6).z = initial
    original = doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        doc.get(6).z = final
        assert doc.get(5).geometry.head == Point2D(10, 0)
        assert not calls
        assert doc.get(5).geometry.bounds is not None
        assert calls[Solver] == 1
    svg = doc.to_svg(strict=True)
    assert svg != original
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == svg
