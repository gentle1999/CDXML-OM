"""A failed layout must keep the last valid drawing and the user's pending inputs."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.roles import Relations


def setup_canvas(reopen):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=350, height=200)
    group = page.group(at=(0, 0))
    group.text("before", at=(42, 21))
    group.arrow((20, 90), (70, 90))
    molecule = group.molecule()
    molecule.bond(molecule.atom("C", at=(10, 50)), molecule.atom("O", at=(35, 50)))
    second = canvas.add_page(width=500, height=200)
    second.text("second", at=(12, 15))
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    return canvas


def edit(canvas):
    group = canvas.pages[0].children[0]
    text, arrow, mol = group.children
    group.translate(12, 7)
    text.value = "after"
    arrow.end = group.from_page((124, 82))
    mol.atoms[1].translate(18, -1)
    mol.bond(mol.atoms[0], mol.atom("S", at=mol.from_page((80, 60))))
    item = group.energy_profile(width=20)
    item.level(at=(110, 120), color="#467c80").text("I", at=(0, 10))
    canvas.pages[1].children[0].translate(5, 4)


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("hot", [False, True])
def test_late_failure_rolls_back_geometry_ids_children_resources_and_schedule(
    reopen,
    hot,
    interrupted,
    monkeypatch,
):
    def start():
        canvas = setup_canvas(reopen)
        snapshot = canvas.layout()
        if hot:
            for number in (1, 2):
                snapshot.to_svg(page=number)
        return canvas, snapshot

    control, _ = start()
    edit(control)
    expected = control.to_cdxml()
    canvas, original = start()
    key = canvas.object_id(canvas.pages[0].children[0])
    before = original.to_cdxml()
    revision = canvas.last_layout.revision
    edit(canvas)
    real = Relations.finish
    error = KeyboardInterrupt if interrupted else RuntimeError

    def fail(relations):
        real(relations)
        raise error("failed after writing all pages")

    with monkeypatch.context() as hooks:
        hooks.setattr(Relations, "finish", fail)
        with pytest.raises(error, match="after writing"):
            canvas.layout()
        assert original.to_cdxml() == before
        assert canvas.last_layout.revision == revision
        assert canvas.get(key) is canvas.pages[0].children[0]

    assert canvas.to_cdxml() == expected
    assert canvas.last_layout.revision == revision + 1
    assert canvas.to_svg() == control.to_svg()
    assert canvas.to_document().pages[1].texts[0].position == Point2D(17, 19)
    assert original.to_cdxml() == before


@pytest.mark.parametrize("reopen", [False, True])
def test_collapsing_a_bond_can_be_corrected_before_retry(reopen):
    canvas = setup_canvas(reopen)
    snapshot = canvas.layout()
    previous = snapshot.to_cdxml()
    group = canvas.pages[0].children[0]
    a, b = group.children[2].atoms
    group.translate(40, 15)
    b.position = a.position
    with pytest.raises((ValueError, MutationError), match="coincident"):
        canvas.to_cdxml()
    assert snapshot.to_cdxml() == previous
    b.page_position = (81, 72)
    doc = canvas.to_document()
    assert doc.get(canvas.object_id(a)).position == Point2D(50, 65)
    assert doc.get(canvas.object_id(b)).position == Point2D(81, 72)
    assert canvas.to_svg() == CDXMLDocument.from_string(canvas.to_cdxml()).to_svg(
        frame="page", padding=0
    )


def test_opaque_label_cannot_leave_a_half_applied_motion():
    source = (
        '<CDXML><page><group id="7"><t id="2" p="50 50"><s>A<special/>B</s></t>'
        '<arrow id="8" Tail3D="20 50 0" Head3D="80 50 0"/></group></page></CDXML>'
    )
    canvas = Canvas.from_string(source, unit="pt")
    canvas.get(7).translate(1, 2)
    text = canvas.get(2)
    old = text.lettering
    text.value = "renamed"
    with pytest.raises(MutationError):
        canvas.layout()
    text.lettering = old
    doc = canvas.to_document()
    assert doc.get(2).position == Point2D(51, 52)
    assert doc.get(8).head_3d.x == 81
    assert "A<special/>B" in doc.to_string()


def test_first_failed_layout_keeps_new_handles_out_of_the_delta_journal():
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=100, height=90)
    caption = page.text("before", at=(10, 20))
    partial = page.molecule().condensed("R", at=(50, 40))
    with pytest.raises(ValueError, match="inner graph"):
        canvas.layout()
    caption.value = "changed"
    assert canvas.object_id(caption) is None
    assert not page.units.changes.pending(page)
    assert canvas.last_layout.revision == 0
    partial.atom("C", at=(0, 0))
    assert canvas.to_document().pages[0].texts[0].plain_text == "changed"
    assert canvas.last_layout.revision == 1
    assert canvas.last_layout.controls == 0
    caption.translate(2, 3)
    assert canvas.to_document().pages[0].texts[0].position == Point2D(12, 23)
    assert canvas.last_layout.controls == 1
