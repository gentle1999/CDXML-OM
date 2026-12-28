"""A direct point read runs only its control history, even with shared frames."""

from collections import Counter
from dataclasses import astuple

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.geometry.operations import Composition
from cdxml_om.layout import Reflow
from cdxml_om.layout.logical import LogicalGeometry

BOX = ' BoundingBox="-10 -10 2010 200"'


def chain(kind, size=100):
    body = []
    for i in range(1, size + 1):
        label = (
            '<t p="19 24" BoundingBox="19 17 26 27"><s>O</s></t>'
            if i == 1 and kind == "label"
            else ""
        )
        body.append(f'<n id="{i}" p="{i * 20} 20">{label}</n>')
        if i > 1:
            body.append(f'<b B="{i - 1}" E="{i}"/>')
    return CDXMLDocument.from_string(
        f"<CDXML{BOX if kind == 'crop' else ''}><page><group>"
        f"<fragment{BOX if kind == 'frame' else ''}>"
        + "".join(body)
        + "</fragment></group></page></CDXML>"
    )


def track(hooks):
    calls = Counter()
    for cls, method in ((LogicalGeometry, "apply"), (Reflow, "__call__"), (Composition, "visit")):
        original = getattr(cls, method)

        def trace(*args, before=original, key=cls, **kwargs):
            calls[key] += 1
            return before(*args, **kwargs)

        hooks.setattr(cls, method, trace)
    return calls


def save(doc):
    xml = doc.to_string()
    svg = doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True)) == (xml, svg)
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg
    return xml, svg


@pytest.mark.parametrize("kind", ["chain", "frame", "crop", "label"])
@pytest.mark.parametrize("warm", [True, False])
def test_reading_an_interior_or_last_point_does_not_publish_unrelated_controls(
    kind, warm, monkeypatch
):
    def edit():
        doc = chain(kind)
        if warm:
            doc.to_svg(strict=True)
        for i in range(1, 101):
            doc.get(i).geometry.translate(0, i)
        return doc

    doc = edit()
    with monkeypatch.context() as hooks:
        calls = track(hooks)
        for index, i in enumerate((100, 50, 12, 92), 1):
            atom = doc.get(i)
            assert atom.position == atom.geometry.position == Point2D(i * 20, i + 20)
            assert calls[LogicalGeometry] == calls[Composition] == index
            assert calls[Reflow] <= index
            assert doc.layout_pending
        observed = save(doc)
        assert calls[LogicalGeometry] == calls[Composition] == 100
    assert observed == save(edit())


@pytest.mark.parametrize("shape", ["arrow", "graphic"])
@pytest.mark.parametrize("host", ["group", "crop", "box", "none"])
def test_two_handles_and_their_shared_ink_have_different_read_dependencies(
    shape, host, monkeypatch
):
    attrs = 'GraphicType="Line"' if shape == "graphic" else ""
    obj = f'<{shape} id="1" {attrs} Head3D="50 5 1" Tail3D="10 5 7"{BOX if host == "box" else ""}/>'
    if host == "group":
        obj = f"<group>{obj}</group>"

    def edit():
        doc = CDXMLDocument.from_string(
            f"<CDXML{BOX if host == 'crop' else ''}><page>{obj}</page></CDXML>"
        )
        arrow = doc.get(1)
        for i in range(99):
            arrow.geometry.head = (50 + i, 7)
        arrow.geometry.tail = (10, 10)
        return doc, arrow

    doc, arrow = edit()
    with monkeypatch.context() as hooks:
        calls = track(hooks)
        assert arrow.geometry.tail == Point2D(10, 10)
        assert astuple(arrow.tail_3d) == (10, 10, 7)
        assert calls[LogicalGeometry] == 1 and doc.layout_pending
        assert arrow.geometry.head == Point2D(148, 7)
    assert save(doc) == save(edit()[0])


@pytest.mark.parametrize("name", ["FigS27", "FigS31"])
def test_literature_fragment_point_lookup_is_independent_of_labels_and_crop(name, monkeypatch):
    def edit():
        doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026" / f"{name}.cdxml")
        doc.to_svg(strict=True)
        fragment = max(doc.pages[0].fragments, key=lambda f: len(f.nodes))
        node = fragment.nodes[-1]
        start = node.position
        for atom in fragment.nodes:
            atom.geometry.translate(1.25, 0.75)
        return doc, node, start

    doc, node, start = edit()
    with monkeypatch.context() as hooks:
        calls = track(hooks)
        assert astuple(node.position) == pytest.approx((start.x + 1.25, start.y + 0.75))
        assert doc.layout_pending
        assert calls[LogicalGeometry] == calls[Composition] == 1
    assert save(doc) == save(edit()[0])


def test_ordered_ink_survives_observations_in_reverse_control_order(monkeypatch):
    def edit():
        doc = chain("frame", size=4)
        a, b = doc.get(1), doc.get(4)
        b.geometry.translate(5, 1)
        a.position = (5, 8)
        a.xyz = (8, 10, 17)
        a.geometry.translate(1, 1)
        a.position = (15, 21)
        return doc, a, b

    doc, a, b = edit()
    with monkeypatch.context() as hooks:
        calls = track(hooks)
        assert astuple(a.position) == (15, 21)
        assert calls[LogicalGeometry] == 1
        assert astuple(a.xyz) == (9, 11, 17)
        assert calls[LogicalGeometry] == 4
        assert b.position == Point2D(85, 21)
        assert not doc.layout_pending
    assert save(doc) == save(edit()[0])


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("read", ["position", "anchor", "xyz"])
@pytest.mark.parametrize("count", [2, 3, 32])
def test_overwritten_spatial_input_cannot_reappear_after_a_planar_read(warm, read, count):
    """A selected point writer can straddle an older, unselected spatial write."""

    def edit():
        doc = chain("chain", size=4)
        if warm:
            doc.to_svg(strict=True)
        atom = doc.get(3)
        atom.geometry.translate(1, 2)
        for i in range(count - 1):
            atom.xyz = (11 + i, 12 + i, 13 + i)
        atom.xyz = (51, 52, 53)
        atom.geometry.position = (66, 27)
        doc.get(1).geometry.translate(9, 0)
        return doc, atom

    doc, atom = edit()
    if read == "position":
        assert atom.position == Point2D(66, 27)
    elif read == "anchor":
        assert atom.geometry.position == Point2D(66, 27)
    else:
        assert astuple(atom.xyz) == (56, 57, 53)
    expected, _ = edit()
    assert save(doc) == save(expected)
    assert astuple(atom.xyz) == (56, 57, 53)
