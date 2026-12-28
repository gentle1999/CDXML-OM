"""The stereochemical tag lies between two chosen bonds, even across a crossing."""

from __future__ import annotations

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import ObjectTag
from cdxml_om.canvas import Canvas


def _source(kind):
    (path,) = FIXTURES.rglob(f"stereo-enhanced-{kind}.cdxml")
    return Canvas.from_file(path, unit="pt")


def _move(atom):
    atom.rotate(24, origin=(20, 70))
    atom.scale(1.2)
    atom.translate(2, 3)


def _labels(drawing):
    document = drawing.to_document()
    assert not document.validate().errors
    return [(tag.texts[0].position, tag.texts[0].bounding_box) for tag in document.find(ObjectTag)]


def _svg(drawing):
    return svg_without_cdxml_ids(drawing.to_svg())


@pytest.mark.parametrize("kind", ["and", "or"])
@pytest.mark.parametrize("checkpoint", ["joint", "read", "reopen", "transaction"])
def test_moving_a_third_bond_does_not_change_the_chosen_stereo_sector(kind, checkpoint):
    # In both ChemDraw drawings the upper tag is bounded by the two backbone
    # bonds. The third ray runs down to fluorine, outside that authored sector.
    reference = _source(kind)
    _move(reference.get(14633))
    expected = _labels(reference.layout())
    board = _source(kind)
    if checkpoint == "transaction":
        board.begin()
    _move(board.get(14633))
    if checkpoint == "reopen":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    if checkpoint in ("read", "transaction"):
        assert _labels(board.flush()) == expected
    _move(board.get(14641))
    if checkpoint == "transaction":
        board.commit()
    current = board.layout()
    assert _labels(current) == expected
    assert _svg(current) == _svg(board.rebuild())
    assert _svg(current) == _svg(Canvas.from_string(current.to_cdxml()).rebuild())


@pytest.mark.parametrize("kind", ["and", "or"])
def test_sectors_are_independent_of_the_submission_order(kind):
    def edit(keys):
        board = _source(kind)
        for key in keys:
            _move(board.get(key))
        return board.layout()

    forward = edit((14633, 14641))
    reverse = edit((14641, 14633))
    assert _svg(forward) == _svg(reverse)


def test_sector_recalculation_uses_the_incident_neighbourhood_and_can_roll_back(monkeypatch):
    from cdxml_om.canvas.adapters.illustrations import sectors

    board = _source("and")
    original = board.to_cdxml()
    visits = []
    align = sectors.align

    def observe(context, tag, row):
        visits.append(tag.parent.id)
        align(context, tag, row)

    monkeypatch.setattr(sectors, "align", observe)
    board.begin()
    board.get(14637).translate(2, 3)
    board.get(14633).color = "red"
    board.flush()
    assert not visits
    _move(board.get(14641))
    board.flush()
    assert visits == [14633]
    board.rollback()
    assert board.to_cdxml() == original
    assert "cdxml-om.sector" not in original
    board.get(14632).translate(1, -3)
    assert "cdxml-om.sector" not in board.to_cdxml()


@pytest.mark.parametrize("mode", ["together", "separate", "reopen"])
def test_extending_a_sector_keeps_the_same_boundary_bonds(mode):
    board = _source("and")
    _move(board.get(14633))
    board.layout()
    for i in range(2):
        atom = board.get(14633)
        graph = atom.molecule
        graph.bond(atom, graph.atom("C", at=(i * 5, i * 20)))
        if mode == "separate":
            board.layout()
        elif mode == "reopen":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
    expected = _labels(board.layout())
    branch = Canvas.from_string(board.to_cdxml(), unit="pt")
    for scene in (board, branch):
        _move(scene.get(14641))
        current = scene.layout()
        assert _labels(current) == expected
        assert _svg(current) == _svg(scene.rebuild())
    assert _svg(board.layout()) == _svg(branch.layout())
