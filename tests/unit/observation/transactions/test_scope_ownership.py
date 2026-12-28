"""One editor owns a live transaction. Detached results remain independent."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.canvas import Canvas, Text

XML = (
    '<CDXML><page BoundingBox="0 0 200 120" Width="200" Height="120">'
    '<group id="9"><arrow Visible="no" Head3D="0 0 0" Tail3D="0 40 0"/></group>'
    '<t id="1" p="20 40"><s>caption</s></t></page>'
    '<page BoundingBox="0 0 200 120" Width="200" Height="120">'
    '<t id="2" p="10 10"><s>OK</s></t></page></CDXML>'
)
KINDS = ("doc", "new", "import")


def scene(kind):
    if kind == "doc":
        return CDXMLDocument.from_string(XML)
    if kind == "import":
        return Canvas.from_string(XML, unit="pt")
    board = Canvas(unit="pt")
    for word, at in [("caption", (20, 40)), ("OK", (10, 10))]:
        board.add_page(width=200, height=120).text(word, at=at)
    board.layout()
    return board


def second(owner):
    if isinstance(owner, Canvas):
        return owner.find(Text)[1]
    return owner.get(2)


def xml(owner):
    if isinstance(owner, CDXMLDocument):
        return owner.to_string()
    return owner.to_cdxml()


def invalid(owner):
    if isinstance(owner, Canvas):
        owner.pages[0].molecule().condensed("R", at=(45, 60))
    else:
        owner.get(9).geometry.rotate(21)


def handle(item):
    return item if isinstance(item, Text) else item.geometry


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("action", ["rollback", "commit", "failed_flush"])
@pytest.mark.parametrize("factory", ["begin", "transaction"])
def test_no_implicit_edits_inside_an_already_closed_block(kind, action, factory):
    owner = scene(kind)
    before = xml(owner)
    obj = second(owner)
    held = handle(obj)
    with getattr(owner, factory)() as tx:
        held.translate(3, 4)
        tx.flush()
        if action == "failed_flush":
            invalid(owner)
            with pytest.raises((MutationError, ValueError)):
                tx.flush()
        else:
            getattr(tx, action)()
        assert not tx.active and not owner.in_transaction
        with pytest.raises(RuntimeError, match="closed"):
            held.translate(8, 1)
        with pytest.raises(RuntimeError, match="closed"):
            owner.flush()
        with pytest.raises(RuntimeError, match="closed"):
            owner.begin()
    assert (xml(owner) == before) is (action != "commit")
    with owner.transaction():
        held.translate(5, 0)
    assert xml(owner) != before


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "action",
    [
        "read",
        "lookup",
        "change",
        "append",
        "text",
        "flush",
        "commit",
        "rollback",
        "handle_commit",
        "handle_rollback",
        "serialize",
        "copy",
    ],
)
@pytest.mark.parametrize("visitor", ["task", "thread"])
def test_another_execution_context_cannot_join_or_end_the_writers_transaction(
    kind, action, visitor
):
    owner = scene(kind)
    before = xml(owner)
    original = owner.copy() if kind == "doc" else owner.layout()
    item = second(owner)
    held = handle(item)
    page = owner.pages[1]
    data = page.texts if kind == "doc" else page

    async def writer():
        with owner.transaction() as tx:
            held.translate(5, 1)
            tx.flush()

            def foreign():
                assert xml(original) == before
                with pytest.raises(RuntimeError, match="thread or task"):
                    if action == "read":
                        _ = item.position
                    elif action == "lookup":
                        second(owner)
                    elif action == "change":
                        held.translate(7, 9)
                    elif action == "append":
                        if kind == "doc":
                            data.create(position=(50, 50))
                        else:
                            page.text("no", at=(50, 50))
                    elif action == "text":
                        _ = item.plain_text if kind == "doc" else item.value
                    elif action == "flush":
                        owner.flush()
                    elif action == "commit":
                        owner.commit()
                    elif action == "rollback":
                        owner.rollback()
                    elif action == "handle_commit":
                        tx.commit()
                    elif action == "handle_rollback":
                        tx.rollback()
                    elif action == "serialize":
                        xml(owner)
                    else:
                        owner.copy() if kind == "doc" else owner.rebuild()

            async def sibling():
                foreign()

            if visitor == "task":
                await asyncio.create_task(sibling())
            else:
                with ThreadPoolExecutor(1) as pool:
                    pool.submit(foreign).result()
            assert tx.active
            tx.rollback()

    asyncio.run(writer())
    assert xml(owner) == before
    with owner.transaction():
        held.translate(2, 3)


@pytest.mark.parametrize("observation", ["none", "point", "page", "full"])
@pytest.mark.parametrize("failed", [False, True])
def test_a_native_public_commit_and_full_flush_cover_the_same_unit(observation, failed):
    doc = scene("doc")
    if failed:
        invalid(doc)
    else:
        doc.get(1).geometry.translate(4, 0)
    assert doc.layout_pending

    def edit():
        with doc.transaction() as tx:
            doc.get(2).geometry.translate(1, 1)
            if observation == "point":
                assert doc.get(2).position == Point2D(11, 11)
            elif observation == "page":
                doc.to_svg(page=2, strict=True)
            elif observation == "full":
                tx.flush()

    if failed:
        with pytest.raises(MutationError, match="origin"):
            edit()
        assert doc.layout_pending
        assert doc.get(2).position == Point2D(10, 10)
        with pytest.raises(MutationError, match="origin"):
            doc.flush()
    else:
        edit()
        assert not doc.layout_pending
        assert doc.get(1).position == Point2D(24, 40)
        assert doc.get(2).position == Point2D(11, 11)
    assert not doc.in_transaction
