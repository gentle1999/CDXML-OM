"""Saved frames must be reproducible from local margins and current logical geometry."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, Fragment, Group
from cdxml_om.canvas import Atom, Canvas, EnergyProfile, Molecule
from cdxml_om.canvas import Group as LogicalGroup

CHEMDRAW = FIXTURES / "chemdraw"
AUTOMATED = CHEMDRAW / "automated" / "25.5.0.5789-windows-x64"
EXPERIMENTS = CHEMDRAW / "experiments" / "01" / "inputs"


def frames(document, kind):
    """A rebuild may reallocate every object ID and change sibling order."""
    return sorted(
        tuple(round(edge, 8) for edge in astuple(item.bounding_box))
        for item in document.find(kind)
        if item.bounding_box
    )


def verify(board):
    independent = board.rebuild().to_document()
    retained = board.to_document()
    for kind in (Fragment, Group):
        assert frames(independent, kind) == frames(retained, kind)
    return retained


@pytest.mark.parametrize(
    ("source", "object_id"),
    [
        (AUTOMATED / "bonds/bond-crossed.cdxml", 14632),
        (AUTOMATED / "documents/document-nested-groups.cdxml", 14630),
        (AUTOMATED / "stereo/stereo-crossed-double-bond.cdxml", 14632),
        (EXPERIMENTS / "B12.cdxml", 15),
        (EXPERIMENTS / "C03.cdxml", 14632),
        (EXPERIMENTS / "C10.cdxml", 14630),
    ],
)
@pytest.mark.parametrize("edit", ["owner", "child"])
def test_fractional_parent_drag_preserves_the_original_edge_offsets(source, object_id, edit):
    board = Canvas.from_file(source, unit="pt")
    item = board.get(object_id)
    assert isinstance(item, (Molecule, LogicalGroup))
    initial = verify(board).get(object_id).bounding_box
    assert initial
    item.translate(2.613, 3.214)
    moved = verify(board).get(object_id).bounding_box
    assert moved != initial
    if edit == "child":
        board.find(Atom)[0].translate(3.13, -2.33)
    else:
        item.rotate(33)
        verify(board)
        item.scale(1.2)
    verify(board)
    item.translate(-1.371, 2.618)
    verify(board)


@pytest.mark.parametrize("figure", ["FigS27", "FigS31"])
def test_every_saved_fragment_and_profile_frame_survives_reconstruction(figure):
    source = FIXTURES / "literature" / "feng-2026" / f"{figure}.cdxml"
    board = Canvas.from_file(source, unit="pt")
    original = CDXMLDocument.from_file(source)
    assert frames(board.rebuild().to_document(), Fragment) == frames(original, Fragment)
    profile = board.find(EnergyProfile)[0]
    # The original 2.01 pt rails put the ink exactly on a half-centipoint.
    profile.translate(2.613, 3.214)
    verify(board)
    profile.levels[0].translate(12, -5)
    verify(board)


@pytest.mark.parametrize("element", ["fragment", "group"])
def test_an_empty_frame_is_a_local_rectangle_without_invented_ink(element):
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 100">'
        f'<{element} id="2" BoundingBox="3 7 20 18"/></page></CDXML>',
        unit="pt",
    )
    owner = board.get(2)
    assert isinstance(owner, (Molecule, LogicalGroup))
    initial = verify(board).get(2).bounding_box
    owner.translate(2.613, 3.214)
    moved = verify(board).get(2).bounding_box
    assert astuple(moved) == pytest.approx((5.613, 10.214, 22.613, 21.214))
    owner.rotate(33)
    verify(board)
    owner.rotate(-33)
    owner.translate(-2.613, -3.214)
    assert astuple(verify(board).get(2).bounding_box) == pytest.approx(astuple(initial))


def test_reopening_or_resetting_the_layout_preserves_the_local_ink_grid():
    source = AUTOMATED / "bonds/bond-crossed.cdxml"

    def exercise(mode):
        doc = CDXMLDocument.from_file(source)
        fragment = doc.get(14632)
        initial = fragment.bounding_box
        fragment.geometry.translate(2.613, 3.214)
        saved = doc.to_string()
        if mode == "reopen":
            doc = CDXMLDocument.from_string(saved)
            fragment = doc.get(14632)
        elif mode == "toggle":
            doc.auto_layout = False
            doc.auto_layout = True
        elif mode == "cache":
            doc.clear_geometry_cache()
        fragment.geometry.rotate(33, origin=(0, 0))
        fragment.geometry.scale(1.2, origin=(0, 0))
        scaled = fragment.bounding_box
        fragment.geometry.scale(1 / 1.2, origin=(0, 0))
        fragment.geometry.rotate(-33, origin=(0, 0))
        fragment.geometry.translate(-2.613, -3.214)
        assert fragment.bounding_box == initial
        return scaled

    expected = exercise("continuous")
    for mode in ("reopen", "toggle", "cache"):
        assert exercise(mode) == expected


@pytest.mark.parametrize("padding", [0, 1])
def test_last_member_removal_distinguishes_a_tight_dragged_frame_from_authored_space(padding):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="3" BoundingBox="{10 - padding} 20 30 40">'
        '<embeddedobject id="4" BoundingBox="10 20 30 40"/></group></page></CDXML>'
    )
    group = doc.get(3)
    group.geometry.translate(1.234, 2.345)
    frame = group.bounding_box
    doc.delete(doc.get(4))
    expected = frame if padding else None
    assert group.bounding_box == expected
    doc.clear_geometry_cache()
    assert group.bounding_box == expected
