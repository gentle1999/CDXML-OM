"""A replay can renumber implementation details without changing drawing semantics."""

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas


def _draw(symbol, source, rollback, preview):
    canvas = Canvas(unit="pt")
    first, second = [canvas.add_page(width=350, height=265) for _ in range(2)]
    if source == "imported":
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
        first, second = canvas.pages
    original = None if source == "new" else canvas.layout().to_cdxml()

    with canvas.transaction() as tx:
        profile = second.energy_profile(width=30)
        left = profile.level(at=(50, 65))
        right = profile.level(at=(195, 100))
        profile.path(left, right)
        label = left.text("A", at=(0, -12))
        arrow = second.equilibrium_arrow(at=(40, 180), length=80)
        arrow.label("below", side="below")
        atom = second.molecule().atom(symbol, at=(220, 185))
        owners = (profile, left, right, label, arrow, atom)
        if preview:
            draft = tx.flush()
            frozen = draft.to_cdxml()
            keys = [canvas.object_id(item) for item in owners]

        for index in range(5):
            first.text(str(index), at=(20 + 23 * index, 30))
        left.translate(7, 4)
        if preview:
            canvas.to_svg(page=1)

        result = tx.flush()
        if preview:
            assert tuple(canvas.get(key) for key in keys) == owners
            assert draft.to_cdxml() == frozen
        doc = result.to_document()
        assert not doc.validate().errors
        caption = doc.get(canvas.object_id(label))
        (marker,) = [row for row in caption.annotations if row.keyword == "cdxml-om.level"]
        assert marker.content == str(canvas.object_id(left))
        assert doc.get(marker.id) is marker
        for fragment in doc.get(canvas.object_id(atom)).fragments:
            # A nickname's internal graph can have a fresh set of IDs.
            for link in fragment.bonds:
                assert doc.get(link.id) is link
                assert link.begin.parent is link.end.parent is fragment
        ink = result.to_svg(page=2)
        if rollback:
            tx.rollback()

    if rollback:
        assert not first.children and not second.children
        if original is not None:
            assert canvas.to_cdxml() == original
    else:
        assert ink == canvas.to_svg(page=2)
        reopened = Canvas.from_document(canvas.to_document(), unit="pt")
        assert ink == reopened.to_svg(page=2)
        assert reopened.get(canvas.object_id(label)).parent is reopened.get(canvas.object_id(left))
    assert ink == result.to_svg(page=2)
    return svg_without_cdxml_ids(ink)


@pytest.mark.parametrize("symbol", ["N", "Ph", "iPr", "tBu"])
@pytest.mark.parametrize("source", ["new", "ready", "imported"])
@pytest.mark.parametrize("rollback", [False, True])
def test_partial_replay_retains_rendering_references_and_public_handles(symbol, source, rollback):
    assert _draw(symbol, source, rollback, True) == _draw(symbol, source, rollback, False)
