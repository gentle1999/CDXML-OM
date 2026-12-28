"""A read must use the current component convention and the selected pivot."""

import pytest

from cdxml_om import CDXMLDocument, GraphicType, MutationError, Point2D
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Solver


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("handle", ["position", "absolute_position", "relative_position"])
@pytest.mark.parametrize(
    "other",
    [
        '<t id="2" p="30 40"><s size="10">DEF</s></t>',
        '<fragment><n id="2" p="30 40" Element="8"/></fragment>',
    ],
)
def test_reading_a_mixed_pivot_observes_ink_and_writing_it_back_keeps_positions(
    warm, handle, other
):
    xml = (
        '<CDXML><page><t id="1" p="10 20"><s size="10">ABC</s></t>'
        f'{other}<arrow id="3" Head3D="60 20 7" Tail3D="20 20 8"/></page></CDXML>'
    )

    def edit():
        doc = CDXMLDocument.from_string(xml)
        if warm:
            doc.to_svg(strict=True)
        a, b = doc.get(1), doc.get(2)
        a.runs[0].size = 35
        a.rotation_angle = 90 * 65536
        doc.get(3).geometry.head = (65, 30)
        return doc, doc.geometry(a, b, a)

    baseline, reference = edit()
    baseline.to_string()
    doc, selection = edit()
    current = getattr(selection, handle)
    assert current == getattr(reference, handle)
    assert doc.layout_pending  # The unrelated arrow has not been published.
    setattr(selection, handle, current)
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert reopened.get(1).position == Point2D(10, 20)
    assert reopened.get(2).position == Point2D(30, 40)
    assert reopened.to_svg(strict=True) == baseline.to_svg(strict=True)


@pytest.mark.parametrize("source", ["Line", "Arc"])
@pytest.mark.parametrize("destination", [GraphicType.RECTANGLE, GraphicType.OVAL])
@pytest.mark.parametrize("side", ["head", "tail"])
def test_the_selector_changes_which_handles_are_readable(source, destination, side):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="1" GraphicType="{source}" AngularSize="45" '
        'Head3D="30 40 7" Tail3D="10 25 8" BoundingBox="10 25 30 40"/>'
        '<arrow id="2" Head3D="50 5 7" Tail3D="10 5 8"/></page></CDXML>'
    )
    item = doc.get(1)
    handle = item.geometry
    doc.to_svg(strict=True)
    doc.get(2).geometry.tail = (10, 7)
    original = getattr(handle, side)
    item.graphic_type = destination
    assert getattr(handle, side) is None
    assert doc.layout_pending
    with pytest.raises(MutationError, match="only lines and arcs"):
        setattr(handle, side, (2, 4))
    item.graphic_type = GraphicType(source)
    assert getattr(handle, side) == original
    setattr(handle, side, (2, 4))
    assert getattr(handle, side) == Point2D(2, 4)
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert getattr(reopened.get(1).geometry, side) == Point2D(2, 4)


@pytest.mark.parametrize("tag", ["arrow", 'graphic GraphicType="Line"'])
def test_a_complete_shaft_midpoint_does_not_observe_the_pen(monkeypatch, tag):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><{tag} id="1" Head3D="30 40 7" Tail3D="10 24 8" '
        'BoundingBox="10 25 30 40"/></page></CDXML>'
    )
    item = doc.get(1)
    item.line_width = 2
    item.geometry.head = (40, 36)
    with monkeypatch.context() as hooks:
        for cls, name in ((PagePlan, "_compute"), (Solver, "_publish")):
            hooks.setattr(cls, name, lambda *a, **k: pytest.fail("premature ink measurement"))
        assert item.geometry.position == Point2D(25, 30)
        assert item.geometry.tail == Point2D(10, 24)
        assert doc.layout_pending
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


@pytest.mark.parametrize("side", ["head", "tail"])
def test_reading_a_selected_handle_does_not_decode_the_opposite_endpoint(side):
    attrs = 'Head3D="10 24 5" Tail3D="bad"' if side == "head" else 'Tail3D="10 24 5" Head3D="bad"'
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="1" GraphicType="Line" {attrs} '
        'BoundingBox="10 25 30 40"/></page></CDXML>'
    )
    item = doc.get(1)
    item.line_width = 2
    assert getattr(item.geometry, side) == Point2D(10, 24)
    assert doc.layout_pending
