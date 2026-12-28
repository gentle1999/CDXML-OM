"""Run against an in-memory editor only. Expectations describe transaction isolation."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas

NATIVE = '<CDXML><page><t id="1" p="40 30"><s>old</s></t></page></CDXML>'


def foreign(place, callback):
    if place == "thread":
        with ThreadPoolExecutor(1) as pool:
            return pool.submit(callback).result(timeout=4)

    async def visit():
        return callback()

    return asyncio.run(visit())


def attempt(place, operation):
    try:
        return ("allowed", foreign(place, operation))
    except RuntimeError as exc:
        assert "thread or task" in str(exc)
        return ("blocked", None)


@pytest.mark.parametrize("place", ["thread", "task"])
@pytest.mark.parametrize("manual", [False, True])
def test_retained_accept_must_not_erase_the_writers_unpublished_controls(place, manual):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=200, height=100)
    caption = page.text("old", at=(10, 20))
    before = canvas.to_cdxml()
    accept = page.units.__cdxml_changes__.accept

    def edit():
        caption.value = "draft"
        return attempt(place, lambda: accept(page))

    if manual:
        tx = canvas.begin()
        status = edit()
        tx.commit()
    else:
        with canvas.transaction():
            status = edit()
    assert caption.value == "draft"
    assert "draft" in canvas.rebuild().to_cdxml()
    assert (status[0], "draft" in canvas.to_cdxml(), canvas.to_cdxml() == before) == (
        "blocked",
        True,
        False,
    )


@pytest.mark.parametrize("place", ["thread", "task"])
def test_retained_id_allocator_cannot_advance_a_different_writers_cursor(place):
    doc = CDXMLDocument.from_string(NATIVE)
    ids = doc.objects.ids.document
    allocate = ids.allocate
    before = ids.next_available()
    with doc.transaction() as tx:
        outcome = attempt(place, allocate)
        tx.rollback()
    assert (outcome[0], ids.next_available()) == ("blocked", before)


@pytest.mark.parametrize("place", ["thread", "task"])
@pytest.mark.parametrize("selector", ["old", "new", "reserved", "absent"])
def test_id_lookup_does_not_reveal_renumbering_through_its_miss_path(place, selector):
    doc = CDXMLDocument.from_string(NATIVE)
    lookup = doc.objects.by_id
    reserved = doc.objects.ids.document.is_reserved
    read = {
        "old": lambda: lookup(1),
        "new": lambda: lookup(9),
        "reserved": lambda: reserved(9),
        "absent": lambda: lookup(999),
    }[selector]
    with doc.transaction() as tx:
        doc.rename_id(doc.get(1), 9)
        outcome = attempt(place, read)
        tx.rollback()
    assert outcome == ("blocked", None)


@pytest.mark.parametrize("place", ["thread", "task"])
def test_retained_units_repr_must_not_reveal_the_private_unit(place):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=200, height=100)
    units = page.units
    with canvas.transaction() as tx:
        canvas.unit = "in"
        state, value = attempt(place, lambda: repr(units))
        tx.rollback()
    assert state == "blocked" or "Unit.IN" not in value


@pytest.mark.parametrize("place", ["thread", "task"])
@pytest.mark.parametrize(
    "action",
    ["reserved", "available", "iterator", "allocate", "transaction", "resources", "scopes"],
)
def test_held_registry_and_resumed_cursors_share_the_same_owner(place, action):
    doc = CDXMLDocument.from_string(NATIVE)
    objects = doc.objects
    scopes = objects.ids
    resources = objects.resources
    ids = scopes.document
    candidates = ids.candidates(set())
    first = next(candidates)
    read = {
        "reserved": lambda: ids.reserve(23),
        "available": ids.next_available,
        "iterator": lambda: next(candidates),
        "allocate": ids.allocate,
        "transaction": lambda: objects.transaction,
        "resources": lambda: resources.values("color"),
        "scopes": lambda: scopes.document,
    }[action]
    with doc.transaction() as tx:
        doc.get(1).position = (21, 15)
        assert attempt(place, read) == ("blocked", None)
        tx.rollback()
    assert ids.next_available() == first
    assert not ids.is_reserved(23)


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("action", ["commit", "rollback", "error"])
def test_direct_reservations_join_the_document_transaction(manual, action):
    doc = CDXMLDocument.from_string(NATIVE)
    ids = doc.objects.ids.document
    old = ids.next_available()

    def edit():
        with doc.begin() if manual else doc.transaction() as tx:
            ids.reserve(21)
            assert ids.allocate() == old
            assert ids.allocate() == old + 1
            doc.rename_id(doc.get(1), 27)
            tx.flush()
            assert all(ids.is_reserved(key) for key in [old, old + 1, 21, 27])
            if action == "error":
                raise ValueError("reject")
            getattr(tx, action)()

    if action == "error":
        with pytest.raises(ValueError, match="reject"):
            edit()
    else:
        edit()
    assert ids.next_available() == old + (2 if action == "commit" else 0)
    assert all(ids.is_reserved(n) == (action == "commit") for n in [old, old + 1, 21, 27])
    assert doc.get(27 if action == "commit" else 1) is not None
