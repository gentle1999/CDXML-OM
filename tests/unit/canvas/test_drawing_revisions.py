"""Holding a Drawing must not force earlier controls or consume the next revision."""

from __future__ import annotations

import gc
from weakref import ref

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, EnergyProfile, Group, Molecule, Text
from cdxml_om.core.editing.importer import Importer
from cdxml_om.core.editing.projection import CDXMLProjection
from cdxml_om.core.editing.sources import _BranchIndex
from cdxml_om.core.registry import versions
from cdxml_om.core.revisions import RevisionMap
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.scene import Scene


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("rigid", [False, True])
def test_an_old_reader_does_not_enumerate_old_edits_or_expand_passive_branches(
    monkeypatch, reopen, rigid
):
    board = Canvas(unit="pt")
    page = board.add_page(width=360, height=380)
    group = page.group()
    for i in range(160):
        group.line((20, 20 + 2 * i), (100, 20 + 2 * i))
    page.text("local", at=(200, 60))
    board.layout()
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    (group,) = board.find(Group)
    if rigid:
        group.translate(4, 1)
    else:
        for stroke in group.children:
            stroke.translate(4, 1)
    old = board.layout()
    before = old.to_svg()
    model = board._session._ctx.doc._fields.layout.model
    if rigid:
        assert model.poses.inherited
    else:
        assert len(tuple(model.scene.entries())) >= len(group.children)

    def forbidden(*args, **kwargs):
        pytest.fail("retaining an older drawing enumerated its contents")

    def local_only(method):
        def read(self, item=None, *args, **kwargs):
            if item is None:
                forbidden()
            return method(self, item, *args, **kwargs)

        return read

    (text,) = board.find(Text)
    with monkeypatch.context() as hooks:
        for owner, method in (
            (CDXMLDocument, "copy"),
            (CDXMLDocument, "__init__"),
            (Importer, "add"),
            (_BranchIndex, "inspect"),
            (versions, "clone_tree"),
            (RevisionMap, "__iter__"),
        ):
            hooks.setattr(owner, method, forbidden)
        for owner, method in (
            (Scene, "entries"),
            (Scene, "inherited"),
            (LogicalGeometry, "fields"),
            (CDXMLProjection, "edits"),
        ):
            hooks.setattr(owner, method, local_only(getattr(owner, method)))
        for _ in range(8):
            text.translate(1, 0)
            current = board.layout()
            assert board.last_layout.controls == 1
        assert current.revision == old.revision + 8
    assert current.to_svg() != before
    assert old.to_svg() == before
    assert CDXMLDocument.from_string(old.to_cdxml()).to_svg() == old.to_document().to_svg()


def _book():
    board = Canvas(unit="pt")
    page = board.add_page(width=360, height=300)
    group = page.group(at=(13, 15))
    group.text("start", at=(10, 80))
    group.arrow((25, 25), (80, 25))
    molecule = group.molecule()
    molecule.bond(molecule.atom("N", at=(60, 95)), molecule.atom("O", at=(90, 95)))
    profile = group.energy_profile(width=25)
    low = profile.level(at=(100, 160))
    high = profile.level(at=(170, 110))
    profile.path(low, high)
    return board


@pytest.mark.parametrize("finish", ["implicit", "commit", "rollback"])
@pytest.mark.parametrize("reopen", [False, True])
def test_read_multiple_versions_in_arbitrary_order_after_physical_and_logical_edits(finish, reopen):
    board = _book()
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    (group,) = board.find(Group)
    (text,) = board.find(Text)
    (molecule,) = board.find(Molecule)
    profile = board.find(EnergyProfile)[0]
    retained = []

    def keep():
        preview = board.layout()
        retained.append((preview, preview.to_cdxml(), preview.to_svg()))

    keep()
    if finish != "implicit":
        board.begin()
    group.translate(5, 3)
    keep()
    text.value = "new text"
    molecule.atoms[0].symbol = "F"
    group.rotate(25)
    keep()
    group.translate(7, 0)
    profile.levels[0].attach(text)
    profile.levels[0].translate(3, 2)
    keep()
    group.scale(1.4)
    text.set_text("next", "words")
    keep()
    group.line((8, 9), (40, 90), color="#6312a5")
    profile.levels[1].width = 35
    keep()
    board.add_page(width=100, height=100).text("second", at=(10, 10))
    keep()
    if finish == "rollback":
        board.rollback()
        assert board.to_cdxml() == retained[0][1]
    elif finish == "commit":
        board.commit()
    molecule.atoms[1].translate(1, 2)
    board.layout()
    for i in (3, 1, 5, 2, 6, 0, 4):
        result, xml, svg = retained[i]
        assert result.to_svg() == svg, i
        assert result.to_cdxml() == xml, i
        branch = result.to_document()
        assert branch.to_string() == xml
        branch.pages.create()
        assert result.to_cdxml() == xml


def test_a_clean_preview_cannot_follow_mutations_after_rollback():
    board = _book()
    board.layout()
    with board.transaction() as tx:
        clean = tx.flush()
        before = clean.to_cdxml()
        tx.rollback()
    board.find(Text)[0].value = "later"
    assert board.to_cdxml() != before
    assert clean.to_cdxml() == before


def test_unchanged_lexical_content_and_text_gaps_survive_repeated_insertions():
    raw = """<?xml version="1.0"?><?before root?>
    <!DOCTYPE CDXML SYSTEM "http://www.cambridgesoft.com/xml/cdxml.dtd">
    <CDXML><page BoundingBox="0 0 200 150">
    <t id="8" p="10 20" x-vendor="ok"><s>a<![CDATA[b]]>c</s></t>
    <!-- keep --><?x a?></page></CDXML><?after one?><?after two?>"""
    board = Canvas.from_string(raw, unit="pt")
    first = board.layout()
    xml = first.to_cdxml()
    board.get(8).value = "changed"
    second = board.layout()
    next_xml = second.to_cdxml()
    board.pages[0].arrow((0, 0), (30, 10))
    board.get(8).value = "final"
    board.layout()
    assert first.to_cdxml() == xml
    assert second.to_cdxml() == next_xml
    assert "a<![CDATA[b]]>c" in xml and "changed" in next_xml


@pytest.mark.parametrize("number", [27, 31])
def test_literature_versions_survive_binding_changes_and_rollback(number):
    board = Canvas.from_file(FIXTURES / f"literature/feng-2026/FigS{number}.cdxml", unit="pt")
    level = board.get(48252 if number == 27 else 49930)
    text = board.get(49566 if number == 27 else 51010)
    original = board.layout()
    raw = original.to_cdxml()
    with board.transaction() as tx:
        level.translate(8, 3)
        a = tx.flush()
        first = a.to_cdxml(), a.to_svg()
        level.attach(text)
        level.translate(-5, 2)
        text.value = "21.6"
        b = tx.flush()
        second = b.to_cdxml(), b.to_svg()
        level.width *= 1.5
        tx.flush()
        tx.rollback()
    assert text.parent is not level
    assert board.to_cdxml() == raw
    level.translate(1, 7)
    board.layout()
    assert (a.to_cdxml(), a.to_svg()) == first
    assert (b.to_cdxml(), b.to_svg()) == second
    assert original.to_cdxml() == raw


def test_releasing_the_last_reader_releases_its_physical_and_logical_history():
    board = _book()
    text = board.find(Text)[0]
    board.layout()
    text.translate(1, 0)
    retained = board.layout()
    text.value = "updated"
    board.layout()
    native = board._session._ctx.doc
    raw = ref(native.objects.__cdxml_versions__.current)
    logical = native._fields.layout.model.scene._rules._latest
    assert raw() is not None and logical() is not None
    del retained
    gc.collect()
    assert raw() is None and logical() is None


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("operation", ["move", "text", "addition"])
def test_rollback_of_previews_only_visits_changed_data(monkeypatch, reopen, operation):
    board = _book()
    for _ in range(32):
        board.add_page(width=100, height=100).text("unrelated", at=(5, 15))
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    retained = board.layout()
    raw = retained.to_cdxml()
    group = board.find(Group)[0]
    text = board.find(Text)[0]
    trial = []

    def unexpected(*args, **kwargs):
        pytest.fail("rolling back a transaction copied or reindexed the whole document")

    with board.transaction() as tx:
        for i in range(3):
            if operation == "move":
                group.translate(4, 1)
            elif operation == "text":
                text.value = f"changed {i}"
            else:
                layer = group.group(at=(3 * i, 10))
                layer.text(f"new {i}", at=(10, 15), color="#5834ea")
            drawing = tx.flush()
            trial.append((drawing, drawing.to_cdxml(), drawing.to_svg()))
        with monkeypatch.context() as hooks:
            hooks.setattr(versions, "clone_tree", unexpected)
            hooks.setattr(CDXMLDocument, "__init__", unexpected)
            hooks.setattr(RevisionMap, "__iter__", unexpected)
            tx.rollback()
    assert board.to_cdxml() == raw
    with board.transaction():
        group.text("replacement", at=(10, 12), color="#ace223")
    assert retained.to_cdxml() == raw
    for drawing, xml, image in reversed(trial):
        assert drawing.to_cdxml() == xml and drawing.to_svg() == image
