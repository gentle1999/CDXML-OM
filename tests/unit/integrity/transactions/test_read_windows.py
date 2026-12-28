"""Pause a read after its owner check. A later rollback must not disclose the draft."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event, current_thread

import pytest
from tests.unit.integrity.transactions.interruption import foreign

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.core.transactions import Access


@pytest.mark.parametrize("key", ["parent", "children", "value", "unit"])
def test_logical_read_cannot_cross_a_transaction_entry(monkeypatch, key):
    board = Canvas(unit="pt")
    page = board.add_page(width=90, height=70)
    label = page.text("a", at=(3, 4))
    level = page.energy_profile(width=25).level(at=(20, 46))
    before = board.layout().to_cdxml()
    reader = {
        "parent": lambda: label.parent,
        "children": lambda: page.children,
        "value": lambda: label.value,
        "unit": lambda: board.unit,
    }[key]
    checked, resume = Event(), Event()
    writer = current_thread()
    check = Access.check

    def pause(self):
        check(self)
        if current_thread() is not writer and not checked.is_set():
            checked.set()
            assert resume.wait(timeout=4)

    monkeypatch.setattr(Access, "check", pause)
    with ThreadPoolExecutor(1) as pool:
        reading = pool.submit(reader)
        try:
            assert checked.wait(timeout=3)
            with board.transaction() as tx:
                level.attach(label)
                label.value = "private"
                board.unit = "cm"
                resume.set()
                with pytest.raises(RuntimeError, match="thread or task|changed during a read"):
                    reading.result(timeout=3)
                tx.rollback()
        finally:
            resume.set()
    assert board.unit == "pt" and label.parent is page and label.value == "a"
    assert board.to_cdxml() == before


@pytest.mark.parametrize("key", ["id", "content"])
@pytest.mark.parametrize("rolled_back", [False, True])
def test_native_read_validates_the_entire_field_access(monkeypatch, key, rolled_back):
    doc = CDXMLDocument.from_string('<CDXML><page><t id="1" p="3 4"><s>a</s></t></page></CDXML>')
    text = doc.get(1)
    run = text.runs[0]
    checked, changed, decoded, resume = Event(), Event(), Event(), Event()
    writer = current_thread()
    read = FieldReader.read_field

    def pause(*args, **kwargs):
        if current_thread() is writer:
            return read(*args, **kwargs)
        checked.set()
        assert changed.wait(timeout=4)
        value = read(*args, **kwargs)
        decoded.set()
        assert resume.wait(timeout=4)
        if rolled_back:
            # A nested query by the reader cannot erase an intervening foreign claim.
            assert doc.get(1) is text
        return value

    monkeypatch.setattr(FieldReader, "read_field", pause)
    with ThreadPoolExecutor(1) as pool:
        reading = pool.submit(getattr, text if key == "id" else run, key)
        try:
            assert checked.wait(timeout=3)
            tx = doc.begin()
            try:
                doc.rename_id(text, 7)
                run.content = "private"
                changed.set()
                assert decoded.wait(timeout=3)
                if rolled_back:
                    tx.rollback()
                resume.set()
                with pytest.raises(RuntimeError, match="changed during a read"):
                    reading.result(timeout=3)
            finally:
                if tx.active:
                    tx.rollback()
        finally:
            changed.set()
            resume.set()
    assert doc.get(1) is text and run.content == "a"


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize("action", ["to_page", "from_page", "find"])
def test_compound_component_queries_cannot_mix_revisions(visitor, action):
    board = Canvas(unit="pt")
    page = board.add_page(width=90, height=70)
    label = page.text("a", at=(18, 20))
    board.layout()
    visited = False

    def attempt():
        nonlocal visited
        visited = True
        with pytest.raises(RuntimeError, match="thread or task"), board.transaction():
            label.translate(8, 8)
            board.unit = "mm"

    class Point(tuple):
        def __iter__(self):
            foreign(visitor, attempt)
            return super().__iter__()

    class Lookup(type):
        def __instancecheck__(cls, instance):
            foreign(visitor, attempt)
            return instance is label

    if action == "find":
        assert page.find(Lookup("Match", (), {})) == (label,)
    else:
        query = getattr(label, action)
        expected = query((2, 4))
        assert query(Point((2, 4))) == expected
    assert visited and board.unit == "pt"


@pytest.mark.parametrize("visitor", ["thread", "task"])
def test_path_length_iterator_retains_its_original_routes(visitor):
    board = Canvas(unit="pt")
    profile = board.add_page(width=220, height=100).energy_profile(width=25)
    a, b, c = (profile.level(at=(x, 60)) for x in (25, 100, 175))
    profile.path(a, b)
    board.layout()
    initial = profile.path_lengths()
    with board.transaction() as tx:
        profile.path(a, b, c)
        draft = profile.path_lengths()

        def read():
            assert tuple(initial) == (1,)

        foreign(visitor, read)
        tx.rollback()
    assert tuple(draft) == (1, 2)
    assert tuple(profile.path_lengths()) == (1,)
