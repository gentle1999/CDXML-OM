"""Cancellation while an application shows several drafts keeps all previous snapshots."""

import asyncio

import pytest

from cdxml_om.canvas import Canvas, Span, Text


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("pending", [False, True])
@pytest.mark.parametrize("cancel_at", ["before-second", "after-second", "after-last"])
def test_interrupted_writer_releases_canvas_and_keeps_prior_readers(imported, pending, cancel_at):
    c = Canvas(unit="pt")
    for i in range(2):
        c.add_page(width=140, height=120).text("t" + str(i), at=(20, 45))
    if imported:
        c = Canvas.from_string(c.to_cdxml(), unit="pt")
    a, b = c.find(Text)
    baseline = c.layout()
    original = baseline.to_cdxml()
    if pending:
        a.value = "pending before transaction"
    expected = c.rebuild().to_svg(page=1)

    async def application():
        ready = asyncio.Event()
        lower = asyncio.Event()
        drafts = []

        async def writer():
            with c.transaction() as tx:
                a.value = "temporary"
                b.translate(10, 5)
                first = tx.flush()
                drafts.append((first, first.to_cdxml(), first.to_svg(page=1)))
                a.value = "second"
                p = c.add_page(width=160, height=270)
                p.text(Span("extra", font="Georgia", color="#bb2060"), at=(22, 60))
                if cancel_at != "before-second":
                    staged = tx.flush()
                    drafts.append((staged, staged.to_cdxml(), staged.to_svg(page=1)))
                if cancel_at == "after-last":
                    a.value = "third"
                    c.to_svg(page=3)
                ready.set()
                await lower.wait()

        task = asyncio.create_task(writer())
        await asyncio.wait_for(ready.wait(), timeout=10)
        for d, xml, picture in drafts:
            assert (d.to_cdxml(), d.to_svg(page=1)) == (xml, picture)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not c.in_transaction and len(c.pages) == 2
        assert c.rebuild().to_svg(page=1) == expected
        assert baseline.to_cdxml() == original
        for d, xml, picture in drafts:
            assert (d.to_cdxml(), d.to_svg(page=1)) == (xml, picture)
        assert a.value == ("pending before transaction" if pending else "t0")
        assert b.page_position == pytest.approx((20, 45))
        with c.transaction():
            b.translate(4, 8)
        assert b.page_position == pytest.approx((24, 53))
        assert not c.to_document().validate().errors

    asyncio.run(application())
