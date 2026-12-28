"""Public read order must preserve typed values, serialized fields and strict SVG."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.canvas import Canvas

REACTION = (
    '<CDXML><page BoundingBox="0 0 300 200">'
    '<scheme><step id="11" ReactionStepReactants="100" ReactionStepProducts="200"/></scheme>'
    '<fragment id="100"><n id="101" p="10 10"/><n id="102" p="50 10"/>'
    '<b id="103" B="101" E="102"/></fragment></page>'
    '<page BoundingBox="0 0 300 200"><fragment id="200">'
    '<n id="201" p="50 10" Element="8" NeedsClean="yes">'
    '<t id="202" p="44 13.9" BoundingBox="44 6 52 15"><s size="10" face="96">O</s></t>'
    "</n></fragment></page></CDXML>"
)


def reaction(stage, *, undo=True, warm=False, transaction=False):
    board = Canvas.from_string(REACTION, unit="pt")
    if warm:
        for page in [1, 2]:
            board.to_svg(page=page)
    if transaction:
        board.begin()
    board.get(101).translate(4, 0)
    board.get(201).translate(35, 6)
    if stage == "first":
        board.to_svg(page=1)
    elif stage == "second":
        board.to_svg(page=2)
    elif stage == "full":
        board.layout()
    if undo:
        board.get(201).translate(-35, -6)
    if transaction:
        board.commit()
    return board


@pytest.mark.parametrize("stage", ["first", "second", "none", "full"])
@pytest.mark.parametrize("transaction", [False, True])
def test_page_only_export_and_a_cancelled_recipient_edit_match_fresh_layout(stage, transaction):
    board = reaction(stage, transaction=transaction)
    current = board.layout()
    fresh = board.rebuild()
    doc = CDXMLDocument.from_string(current.to_cdxml())
    assert not doc.validate().errors
    expected = fresh.to_document().pages[1].fragments[0].nodes[0].texts[0].position
    assert expected == Point2D(46, 13.9)
    assert doc.get(201).position == Point2D(50, 10)
    assert (doc.get(202).position, svg_without_cdxml_ids(current.to_svg(page=2))) == (
        expected,
        svg_without_cdxml_ids(fresh.to_svg(page=2)),
    )


@pytest.mark.parametrize("undo", [True, False])
def test_published_reaction_label_agrees_with_a_warm_rebuild(undo):
    board = reaction("first", undo=undo, warm=True)
    assert svg_without_cdxml_ids(board.layout().to_svg(page=2)) == svg_without_cdxml_ids(
        board.rebuild().to_svg(page=2)
    )


@pytest.mark.parametrize("request_page", [1, 2])
@pytest.mark.parametrize("transaction", ["commit", "rollback", "implicit"])
def test_cross_sheet_query_leaves_independent_controls_unsubmitted(request_page, transaction):
    board = Canvas.from_string(REACTION, unit="pt")
    initial = board.layout()
    original = initial.to_cdxml()
    owner = board.get(101 if request_page == 1 else 201)
    other = board.get(201 if request_page == 1 else 101)
    remote = board.pages[2 - request_page]
    tx = None if transaction == "implicit" else board.begin()
    owner.translate(4, 1)
    other.color = "#FB2030"
    board.to_svg(page=request_page)
    journal = remote.units.changes
    assert other in journal.outstanding(remote)
    if tx is None:
        assert board.last_layout.pages == (request_page,)
        assert board.last_layout.controls == 1
    else:
        assert board.last_layout.revision == initial.revision
    other.translate(-4, 7)
    if request_page == 1:
        owner.translate(1, 0)
    board.to_svg(page=request_page)
    from cdxml_om.canvas.changes import Control

    assert set(journal.outstanding(remote)[other].before) == {Control.COLOR}
    if tx is None:
        assert board.last_layout.controls == (2 if request_page == 1 else 1)
    if transaction == "rollback":
        assert tx is not None
        tx.rollback()
        assert board.to_cdxml() == original
        assert board.last_layout.revision == initial.revision
        return
    if tx is not None:
        tx.commit()
    drawing = board.layout()
    assert not drawing.to_document().validate().errors
    for page in (1, 2):
        assert svg_without_cdxml_ids(drawing.to_svg(page=page)) == svg_without_cdxml_ids(
            board.rebuild().to_svg(page=page)
        )


@pytest.mark.parametrize("transaction", ["commit", "rollback", "implicit"])
def test_cross_sheet_projection_does_not_visit_unrelated_dirty_controls(transaction, monkeypatch):
    board = Canvas.from_string(REACTION, unit="pt")
    second = board.pages[1]
    lines = [second.line((10, 22 + i), (40, 22 + i)) for i in range(128)]
    original = board.to_cdxml()
    journal = second.units.__cdxml_changes__
    tx = None if transaction == "implicit" else board.begin()
    for line in lines:
        line.translate(5, 0)
    board.get(201).translate(5, 1)
    board.get(101).translate(4, 0)

    class NoPageWalk(dict):
        def __iter__(self):
            pytest.fail("unrelated remote controls were enumerated")

        keys = items = values = copy = __iter__

    guard = NoPageWalk(journal._pages[second])
    with monkeypatch.context() as hooks:
        hooks.setitem(journal._pages, second, guard)
        board.to_svg(page=1)
    if tx is None:
        # An implicit publication consumed the selected entry from the guarded mapping.
        journal._pages[second] = dict(dict.items(guard))
        assert board.last_layout.controls == 2
        assert board.last_layout.pages == (1, 2)
    assert set(journal.outstanding(second)) == set(lines)
    if transaction == "rollback":
        tx.rollback()
        assert board.to_cdxml() == original
        return
    if tx is not None:
        tx.commit()
    assert svg_without_cdxml_ids(board.to_svg(page=2)) == svg_without_cdxml_ids(
        board.rebuild().to_svg(page=2)
    )
