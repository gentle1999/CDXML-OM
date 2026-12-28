"""A failed private edit on S27/S31 leaves the previously solved page intact."""

import asyncio

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Level, Molecule, Text
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.controls import Control


@pytest.mark.parametrize("figure,kind", [("FigS27", Level), ("FigS31", Molecule)])
def test_failed_child_reuses_the_parent_preview_and_submits_only_the_next_pose(
    figure, kind, monkeypatch
):
    path = FIXTURES / f"literature/feng-2026/{figure}.cdxml"
    board = Canvas.from_file(path, unit="pt")
    base = board.layout()
    original = base.to_cdxml()
    target = board.find(kind)[0]
    other = board.find(Text)[2]
    position = target.position
    key, text_id = board.object_id(target), board.object_id(other)
    calls = []
    solve = edits.solve

    def measure(changes, **kwargs):
        calls.append({item: set(delta.before) for item, delta in changes.items()})
        return solve(changes, **kwargs)

    with monkeypatch.context() as hook:
        hook.setattr(edits, "solve", measure)
        with board.transaction() as parent:
            target.translate(2, 1)
            preview = parent.flush()
            before = preview.to_cdxml(), preview.to_svg()
            assert calls == [{target: {Control.POSE}}]
            with board.begin_nested() as child:
                target.position = position
                other.translate(6, 2)
                extra = board.pages[0].text("discard", at=(45, 90))
                draft = child.flush()
                held = draft.to_cdxml(), draft.to_svg()
                number = board.object_id(extra)
                assert number is not None and board.get(number) is extra
                with board.begin_nested():
                    target.translate(-3, 4)
                    other.value = "provisional"
                if kind is Level:
                    board.add_page(width=90, height=160).molecule().condensed("R", at=(35, 42))
                    with pytest.raises(ValueError, match="inner graph"):
                        child.flush()
                else:
                    request = board._transactions.solve

                    def cancel_after_solve():
                        request()
                        raise asyncio.CancelledError

                    with monkeypatch.context() as cancel:
                        cancel.setattr(board._transactions, "solve", cancel_after_solve)
                        with pytest.raises(asyncio.CancelledError):
                            child.flush()
                assert not child.active and parent.active
            assert board.object_id(extra) is None and board.get(number) is None
            assert board.get(key) is target and board.get(text_id) is other
            calls.clear()
            assert (parent.flush().to_cdxml(), board.to_svg()) == before
            assert (board.to_cdxml(), parent.flush().to_svg()) == before
            assert not calls
            other.translate(-4, 3)
            result = parent.flush()
            accepted = result.to_svg()
        assert calls == [{other: {Control.POSE}}]
    assert base.to_cdxml() == original
    assert (preview.to_cdxml(), preview.to_svg()) == before
    assert (draft.to_cdxml(), draft.to_svg()) == held
    assert board.to_svg() == accepted and not board.to_document().validate().errors
    direct = Canvas.from_file(path, unit="pt")
    with direct.transaction():
        direct.get(key).translate(2, 1)
        direct.get(text_id).translate(-4, 3)
    assert svg_without_cdxml_ids(accepted) == svg_without_cdxml_ids(direct.to_svg())
