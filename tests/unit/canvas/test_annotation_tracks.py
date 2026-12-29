"""Track-normal labels keep their clearance to a bond's moving outer stroke."""

from __future__ import annotations

from dataclasses import astuple
from math import hypot

import pytest
from tests.paths import FIXTURES
from tests.unit.layout.faults import observe_placements

from cdxml_om import CDXMLDocument, MutationError, Point2D, Text
from cdxml_om.canvas import Atom, Canvas

SOURCE = (
    '<CDXML LineWidth="1.3"><page id="1" BoundingBox="0 0 200 200"><fragment id="2">'
    '<n id="3" p="50 100"/><n id="4" p="70 100"/><b id="5" B="3" E="4" Order="2">'
    '<objecttag Name="stereo"><t p="57 93" BoundingBox="57 87 67 95">'
    '<s size="7.5">(E)</s></t></objecttag></b></fragment></page></CDXML>'
)


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize(
    "attrs", ['Order="2"', 'Order="3"', 'Order="1.5" Display2="Dash"', 'Order="2.5"']
)
def test_scaling_uses_each_ends_own_minimum_track_gap(attrs, reopen):
    board = Canvas.from_string(SOURCE.replace('Order="2"', attrs), unit="pt")
    for factor, y in ((1.2, 92.28), (1 / 1.2, 93)):
        # At 18% the gap increases from 3.60 to 4.32 pt. Using the scaled
        # pen for the old stroke would incorrectly raise its minimum to 3.90.
        board.get(2).scale(factor, origin=(60, 100))
        for doc in (board.rebuild().to_document(), board.to_document()):
            text = doc.find(Text)[0]
            assert text.position == Point2D(57, y)
            assert astuple(text.bounding_box) == pytest.approx((57, y - 6, 67, y + 2))
        if reopen:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")


@pytest.mark.parametrize("rotate", [False, True])
def test_scaling_and_reversing_a_real_stereo_label_restores_the_svg(rotate):
    path = (
        FIXTURES / "chemdraw/automated/25.5.0.5789-windows-x64/stereo/stereo-ez-double-bonds.cdxml"
    )
    board = Canvas.from_file(path, unit="pt")
    molecule = board.find(Atom)[0].molecule
    original = board.to_svg(strict=True)
    for direction in (1, -1):
        if rotate:
            molecule.rotate(direction * 43)
        molecule.scale(1.2**direction)
        retained = board.to_document().find(Text)[0]
        fresh = board.rebuild().to_document().find(Text)[0]
        assert astuple(retained.position) == pytest.approx(astuple(fresh.position), abs=1e-9)
    assert board.to_svg(strict=True) == original


@pytest.mark.parametrize("toggle", [False, True])
def test_changing_pen_alone_does_not_cause_a_jump_on_the_next_translation(toggle):
    doc = CDXMLDocument.from_string(SOURCE)
    fragment = doc.get(2)
    label = doc.find(Text)[0]
    fragment.geometry.rotate(33, origin=(60, 100))
    prior = label.position
    doc.get(5).line_width = 3
    assert label.position == prior
    if toggle:
        doc.auto_layout = False
        doc.auto_layout = True
    fragment.geometry.translate(3, 0)
    assert label.position == Point2D(round(prior.x + 3, 10), prior.y)
    fragment.geometry.translate(-3, 0)
    assert label.position == prior
    fragment.geometry.rotate(-33, origin=(60, 100))
    assert label.position == Point2D(57, 93)


def test_a_rejected_turn_does_not_replace_the_manual_tangent(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.find(Text)[0]
    host = doc.get(2)
    host.geometry.translate(2.613, 3.214)
    saved = doc.to_string()

    def fail(owner, key):
        if owner is text and key == Text.bounding_box.property_id:
            raise RuntimeError("reject the pending label")

    with monkeypatch.context() as patch:
        observe_placements(patch, fail)
        with pytest.raises(MutationError, match="rolled back"):
            host.geometry.rotate(33, origin=(60, 100))
            doc.to_string()
    assert doc.to_string() == saved

    host.geometry.rotate(33, origin=(60, 100))
    doc.to_string()
    expected = CDXMLDocument.from_string(saved)
    expected.get(2).geometry.rotate(33, origin=(60, 100))
    assert text.position == expected.find(Text)[0].position
    assert text.bounding_box == expected.find(Text)[0].bounding_box


@pytest.mark.parametrize("sample", ["C04", "C13"])
@pytest.mark.parametrize("lifecycle", ["continuous", "reopen", "toggle"])
def test_a_real_noncentred_tag_keeps_its_local_offset_and_an_upright_baseline(sample, lifecycle):
    path = FIXTURES / f"chemdraw/experiments/02/inputs/{sample}.cdxml"
    doc = CDXMLDocument.from_file(path)
    original = doc.to_svg(strict=True)
    label = doc.get(14633).object_tags[0].texts[0]
    frame = label.bounding_box
    angle = label.rotation_angle
    for degrees in (33, -33):
        if lifecycle == "reopen":
            doc = CDXMLDocument.from_string(doc.to_string())
        elif lifecycle == "toggle":
            doc.auto_layout = False
            doc.auto_layout = True
        bond = doc.get(14633)
        bond.parent.geometry.rotate(degrees, origin=(0, 0))
        label = bond.object_tags[0].texts[0]
        assert label.rotation_angle == angle
        box = label.bounding_box
        a, b = bond.begin.position, bond.end.position
        dx, dy = b.x - a.x, b.y - a.y
        x = (box.left + box.right - a.x - b.x) / 2
        y = (box.top + box.bottom - a.y - b.y) / 2
        assert (x * dx + y * dy) / hypot(dx, dy) == pytest.approx(-0.5, abs=1e-9)
    assert label.bounding_box == frame
    assert doc.to_svg(strict=True) == original
