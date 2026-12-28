"""An SVG hit in a draft should keep its addressed logical owner after a re-solve."""

from xml.etree import ElementTree as ET

import pytest

from cdxml_om.canvas import Canvas


def observed(board, drawing, page):
    svg = drawing.to_svg(page=page)
    result = {}
    for part in ET.fromstring(svg).iter():
        if (key := part.get("data-cdxml-id")) and (owner := board.get(int(key))) is not None:
            result[int(key)] = owner
    return result


@pytest.mark.parametrize("materialized", [True, False])
@pytest.mark.parametrize("count", [1, 9])
@pytest.mark.parametrize("preview", ["all", "first", "second"])
@pytest.mark.parametrize("rollback", [True, False])
def test_addressed_svg_members_keep_their_owner_on_partial_replay(
    materialized, count, preview, rollback
):
    c = Canvas(unit="pt")
    a, b = [c.add_page(width=400, height=250) for _ in range(2)]
    if materialized:
        c.layout()
    with c.transaction() as tx:
        graph = b.energy_profile(width=36)
        left = graph.level(at=(25, 30))
        right = graph.level(at=(125, 100))
        graph.path(left, right)
        left.text("A", at=(0, -9))
        arrow = b.equilibrium_arrow(at=(70, 180), length=70)
        arrow.label("first")
        arrow.label("second", side="below")
        atom = b.molecule().atom("N", at=(220, 20))
        first = tx.flush()
        svg = first.to_svg(page=2)
        mapping = observed(c, first, 2)
        assert {left, right, graph, arrow, atom} <= set(mapping.values())
        assert any(key != c.object_id(owner) for key, owner in mapping.items() if owner is left)
        primary = {owner: c.object_id(owner) for owner in mapping.values()}
        for i in range(count):
            a.text(str(i), at=(20 + i * 10, 20))
        left.translate(10, 1)
        if preview == "first":
            c.to_svg(page=1)
        if preview == "second":
            c.to_svg(page=2)
        assert all(c.get(key) is owner for key, owner in mapping.items())
        next_draft = tx.flush()
        assert observed(c, next_draft, 2) == mapping
        assert all(c.object_id(owner) == key for owner, key in primary.items())
        if rollback:
            tx.rollback()
    assert first.to_svg(page=2) == svg
    assert not next_draft.to_document().validate().errors
    if rollback:
        assert all(c.get(key) is None for key in mapping)
    else:
        assert observed(c, c.layout(), 2) == mapping
        reopened = Canvas.from_string(c.to_cdxml())
        for key, owner in mapping.items():
            assert reopened.get(key) is reopened.get(primary[owner])
