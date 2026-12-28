"""One prepared context may be claimed only once, even across competing threads."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event, current_thread

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("delay_until_exit", [False, True])
def test_losing_claim_cannot_close_or_reopen_the_winners_transaction(
    monkeypatch, native, delay_until_exit
):
    if native:
        board = CDXMLDocument.from_string('<CDXML><page><t p="3 4"><s>a</s></t></page></CDXML>')
        moving = board.pages[0].texts[0].geometry
    else:
        board = Canvas(unit="pt")
        moving = board.add_page(width=90, height=70).text("a", at=(3, 4))
        board.layout()

    access = board._transactions.access
    claim = access.claim
    owner = current_thread()
    waiting, resume = Event(), Event()

    class OrderedClaim:
        """Let the second caller win once both have reached the actual claim."""

        def __enter__(self):
            if current_thread() is not owner:
                waiting.set()
                assert resume.wait(timeout=5)
            return claim.__enter__()

        def __exit__(self, *args):
            return claim.__exit__(*args)

    monkeypatch.setattr(access, "claim", OrderedClaim())
    scope = board.transaction()

    def contender():
        with pytest.raises(RuntimeError, match="thread or task|closed"), scope:
            pytest.fail("a stale contender entered a single-use context")

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(contender)
        try:
            assert waiting.wait(timeout=5)
            with scope as tx:
                moving.translate(5, 2)
                tx.flush()
                if not delay_until_exit:
                    resume.set()
                    future.result(timeout=5)
                assert tx.active and board.in_transaction
                moving.translate(1, 3)
        finally:
            resume.set()
        future.result(timeout=5)

    assert not board.in_transaction and not tx.active
    with board.transaction():
        moving.translate(2, 1)
    doc = board if native else board.to_document()
    assert doc.texts[0].position.x == 11
    assert doc.texts[0].position.y == 10
