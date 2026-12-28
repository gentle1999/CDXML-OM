"""A callable captured before a transaction should enforce the same ownership as direct access."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize("method", ["incident", "additions", "local_ends", "added_atoms"])
def test_recorded_reader_cannot_observe_another_writers_private_edit(visitor, method):
    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=180)
    molecule = page.molecule()
    a = molecule.atom("O", at=(20, 20))
    b = molecule.atom("C", at=(50, 20))
    level = page.energy_profile(width=15).level(at=(50, 100))
    saved = board.layout()
    baseline = saved.to_cdxml()
    instance, args = {
        "incident": (molecule, (a,)),
        "additions": (page, (0,)),
        "local_ends": (level, ()),
        "added_atoms": (molecule, (0,)),
    }[method]
    reader = getattr(instance, method)
    previous = reader(*args)

    async def writer():
        with board.transaction() as tx:
            molecule.bond(a, b)
            molecule.atom("Cl", at=(50, 60))
            page.text("new", at=(100, 100))
            level.width = 40
            preview = tx.flush()
            assert reader(*args) != previous

            def visit():
                assert saved.to_cdxml() == baseline
                assert preview.to_cdxml() != baseline
                with pytest.raises(RuntimeError, match="thread or task"):
                    getattr(instance, method)(*args)
                with pytest.raises(RuntimeError, match="thread or task"):
                    reader(*args)

            if visitor == "task":

                async def child():
                    visit()

                await asyncio.create_task(child())
            else:
                with ThreadPoolExecutor(1) as pool:
                    pool.submit(visit).result(timeout=3)
            tx.rollback()

    asyncio.run(writer())
    assert reader(*args) == previous
    assert board.to_cdxml() == baseline


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize("method", ["unit", "change-unit", "length", "pending", "edited-pages"])
def test_retained_coordinate_context_respects_transaction_owner(visitor, method):
    board = Canvas(unit="pt")
    page = board.add_page(width=240, height=120)
    caption = page.text("start", at=(15, 25))
    board.layout()
    units = page.units
    journal = units.changes
    read = {
        "unit": lambda: units.unit,
        "change-unit": lambda: setattr(units, "unit", "in"),
        "length": lambda: units.length(2),
        "pending": lambda: journal.pending(page),
        "edited-pages": lambda: journal.edited_pages,
    }[method]

    def foreign():
        with pytest.raises(RuntimeError, match="thread or task"):
            read()

    async def run():
        with board.transaction() as tx:
            board.unit = "mm"
            caption.value = "draft"
            if visitor == "thread":
                with ThreadPoolExecutor(1) as pool:
                    pool.submit(foreign).result(timeout=3)
            else:

                async def child():
                    foreign()

                await asyncio.create_task(child())
            tx.rollback()

    asyncio.run(run())
    assert units.unit == "pt"
    assert caption.value == "start"


def test_pending_controls_already_returned_cannot_reveal_later_drafts():
    board = Canvas(unit="pt")
    page = board.add_page(width=150, height=90)
    caption = page.text("start", at=(20, 40))
    board.layout()
    caption.value = "pending"
    journal = page.units.changes
    saved = journal.pending(page)
    before = dict(saved)
    with board.transaction() as tx:
        caption.translate(5, 0)
        assert dict(journal.pending(page)) != before
        assert dict(saved) == before
        tx.rollback()
    assert dict(journal.pending(page)) == before
