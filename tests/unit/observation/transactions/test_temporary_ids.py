"""Behavioral boundary when reusing a temporary id without a user-requested rollback."""

import pytest

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("source", ["new", "ready", "imported"])
@pytest.mark.parametrize("preview", ["all", "first", "second", "both"])
def test_an_exposed_temporary_id_does_not_refer_to_a_different_live_object(source, preview):
    board = Canvas(unit="pt")
    first = board.add_page(width=100, height=100)
    second = board.add_page(width=120, height=120)
    if source == "ready":
        board.layout()
    if source == "imported":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        first, second = board.pages
    with board.transaction() as tx:
        a = second.text("A", at=(20, 20))
        draft = tx.flush()
        key = board.object_id(a)
        assert key is not None
        assert board.get(key) is a
        b = first.text("B", at=(40, 40))
        a.value = "A revised"
        if preview in ("first", "both"):
            board.to_svg(page=1)
            assert board.get(key) is a and board.object_id(a) == key
        if preview in ("second", "both"):
            board.to_svg(page=2)
            assert board.get(key) is a and board.object_id(a) == key
        tx.flush()
        assert draft.to_document().get(key).plain_text == "A"
        assert board.get(key) is a
        assert board.object_id(a) == key
        assert board.get(board.object_id(b)) is b
        board.get(key).value = "same object"
    assert board.get(key) is a
    assert board.to_document().get(key).plain_text == "same object"
    assert b.value == "B"


@pytest.mark.parametrize("kind", ["first", "second", "both", "neither"])
@pytest.mark.parametrize("cancel", [True, False])
def test_provisional_bond_ids_and_references_survive_reordering(kind, cancel):
    board = Canvas(unit="pt")
    first, second = [board.add_page(width=200, height=170) for _ in range(2)]
    base = board.layout()
    original = base.to_cdxml()
    with board.transaction() as tx:
        mol = second.molecule()
        a = mol.atom("C", at=(30, 60))
        b = mol.atom("O", at=(55, 60))
        edge = mol.bond(a, b)
        original_draft = tx.flush()
        saved = original_draft.to_cdxml()
        keys = [board.object_id(item) for item in (mol, a, b, edge)]
        assert None not in keys
        extra = first.molecule()
        extra.bond(extra.atom("N", at=(20, 25)), extra.atom("C", at=(20, 45)))
        a.translate(5, 1)
        if kind in ("first", "both"):
            board.to_svg(page=1)
        if kind in ("second", "both"):
            board.to_svg(page=2)
        result = tx.flush()
        assert [board.get(key) for key in keys] == [mol, a, b, edge]
        doc = result.to_document()
        assert not doc.validate().errors
        assert doc.get(keys[3]).begin is doc.get(keys[1])
        assert doc.get(keys[3]).end is doc.get(keys[2])
        assert doc.get(keys[1]).position.x == 35
        if cancel:
            tx.rollback()
    assert board.to_cdxml() == (original if cancel else result.to_cdxml())
    assert original_draft.to_cdxml() == saved
    assert result.to_document().get(keys[3]).begin.id == keys[1]
    assert all(board.get(key) is None for key in keys) == cancel
