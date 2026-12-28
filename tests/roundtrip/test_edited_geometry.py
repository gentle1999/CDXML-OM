"""Previously divergent numeric geometry, SVG and persisted CDXML."""

from __future__ import annotations

from pathlib import Path

import pytest
from tools.svg_coverage.samples import references, samples

from cdxml_om import Arrow, CDXMLDocument, Curve, Node, Point2D
from cdxml_om.layout import measure_fragment
from cdxml_om.svg import render_page

SOURCES = references(samples())


def _save(doc: CDXMLDocument, tmp_path: Path) -> CDXMLDocument:
    path = tmp_path / "edited.cdxml"
    xml = doc.to_string()
    result = render_page(doc.pages[0], strict=True)
    assert not doc.validate().errors and doc.to_string() == xml
    doc.to_file(path)
    restored = CDXMLDocument.from_file(path)
    assert restored.to_string() == xml
    assert restored.to_svg(strict=True) == result.svg
    assert restored.root.bounding_box == doc.root.bounding_box
    return restored


def test_moving_real_arrow_updates_both_frames(tmp_path: Path):
    doc = CDXMLDocument.from_file(SOURCES["FigS31"].source)
    arrow = doc.get(Arrow, 87241)
    tip = arrow.head_3d
    page = doc.pages[0].bounding_box
    arrow.head_3d = (tip.x, tip.y - 35, tip.z)
    d = _save(doc, tmp_path)
    mark = d.get(Arrow, 87241)
    assert mark.head_3d.y == pytest.approx(178.08)
    assert mark.bounding_box.top <= mark.head_3d.y
    assert d.root.bounding_box.top <= mark.bounding_box.top
    assert render_page(d.pages[0]).bounds.top <= mark.head_3d.y
    assert d.pages[0].bounding_box == page


def test_unboxed_bezier_moves_according_to_actual_extrema(tmp_path: Path):
    doc = CDXMLDocument.from_file(SOURCES["B36"].source)
    curve = doc.get(Curve, 14629)
    curve.curve_points = tuple(Point2D(p.x, p.y - 80) for p in curve.curve_points)
    d = _save(doc, tmp_path)
    ink = render_page(d.pages[0], frame="content", padding=0).bounds
    assert 8 < ink.top < 10
    assert d.root.bounding_box.top == pytest.approx(ink.top, abs=0.6)
    assert render_page(d.pages[0]).bounds.top <= ink.top


def test_implicit_oxygen_uses_the_same_measured_geometry_on_both_outputs(tmp_path: Path):
    doc = CDXMLDocument.new()
    fragment = doc.pages.create().fragments.create()
    a = fragment.nodes.create(position=(0, 0))
    b = fragment.nodes.create(position=(20, 0))
    fragment.bonds.create(begin=a, end=b)
    fragment.bounding_box = doc.root.bounding_box = measure_fragment(fragment)
    old = fragment.bounding_box
    a.element = 8
    d = _save(doc, tmp_path)
    assert ">O</tspan>" in d.to_svg()
    assert not a.texts
    assert d.root.bounding_box == fragment.bounding_box == measure_fragment(fragment)
    assert fragment.bounding_box.left < -3
    assert fragment.bounding_box.top < -3 and fragment.bounding_box.bottom > 3
    a.element = 6
    assert doc.root.bounding_box == fragment.bounding_box == old


@pytest.mark.parametrize("together", [True, False])
def test_element_and_hydrogen_edits_keep_automatic_chemical_label_in_sync(
    tmp_path: Path, together: bool
):
    doc = CDXMLDocument.from_file(SOURCES["B01"].source)
    atom = doc.get(Node, 14637)
    text = atom.texts[0]
    run = text.runs[0]
    assert run.content == "OH"
    if together:
        doc.update_atom(atom, element=7, num_hydrogens=2)
    else:
        atom.element = 7
        assert run.content == "NH"
        atom.num_hydrogens = 2
    assert text.runs[0] is run and run.content == "NH2"
    d = _save(doc, tmp_path)
    saved = d.get(Node, atom.id)
    assert saved.element == 7 and saved.num_hydrogens == 2
    assert saved.texts[0].plain_text == "NH2"
    assert ">NH</tspan>" in d.to_svg() and ">2</tspan>" in d.to_svg()
    assert saved.texts[0].bounding_box.right > 134
