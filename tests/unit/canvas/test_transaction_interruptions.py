"""One publication point, even after multiple successful transaction previews."""

import pytest
from tests.unit.unification.publication import interrupt
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize("stop", ["begin-close", "before-final-revision", "after-final-revision"])
def test_interrupt_on_transaction_exit_preserves_one_complete_revision(previous, stop):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=160, height=110)
    text = page.text("original", at=(10, 20))
    original = canvas.layout() if previous else None
    baseline = canvas.last_layout
    with pytest.raises(KeyboardInterrupt, match=stop), interrupt(stop):
        with canvas.transaction() as tx:
            text.translate(5, 1)
            segment = page.line((50, 10), (90, 22))
            preview = tx.flush()
            key = canvas.object_id(segment)
            assert key is not None
            text.translate(7, 3)
            text.value = "final"

    assert not canvas.in_transaction and not tx.active
    if original is not None:
        assert original.to_document().texts[0].position.x == 10
    saved = preview.to_document()
    assert saved.texts[0].plain_text == "original"
    assert saved.texts[0].position.x == 15 and len(saved.graphics) == 1
    if stop == "after-final-revision":
        assert canvas.last_layout.revision == baseline.revision + 1
        assert canvas.get(key) is segment
        assert text.value == "final" and text.position == pytest.approx((22, 24))
    else:
        assert canvas.last_layout == baseline and canvas.get(key) is None
        assert page.children == (text,)
        assert text.value == "original" and text.position == pytest.approx((10, 20))
        with canvas.transaction():
            text.translate(12, 4)
            text.value = "final"
            page.line((50, 10), (90, 22))
    assert canvas.last_layout.revision == baseline.revision + 1
    assert svg_without_cdxml_ids(canvas.to_svg()) == svg_without_cdxml_ids(
        canvas.rebuild().to_svg()
    )
    with canvas.transaction():
        text.translate(1, 0)
    final = canvas.to_document()
    assert final.texts[0].position.x == 23 and len(final.graphics) == 1
    assert preview.to_cdxml() == saved.to_string()
