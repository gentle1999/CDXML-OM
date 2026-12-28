"""Exercise the unit of work through the public API, with and without an import."""

from __future__ import annotations

from contextlib import nullcontext

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import (
    Canvas,
    EnergyProfile,
    EquilibriumArrow,
    Molecule,
    Stroke,
    Text,
)
from cdxml_om.canvas.adapters.context import Projection


def _sample(reload: bool = False) -> Canvas:
    board = Canvas(unit="pt")
    page = board.add_page(width=310, height=240)
    page.text("A", at=(10, 20))
    page.line((30, 40), (90, 40))
    profile = page.energy_profile(width=18)
    profile.level(at=(32, 60))
    arrow = page.equilibrium_arrow(at=(130, 60), length=35)
    arrow.label("original")
    molecule = page.molecule()
    molecule.atom("C", at=(50, 120))
    molecule.atom("O", at=(70, 120))
    if reload:
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    return board


def _same_image(board):
    assert svg_without_cdxml_ids(board.layout().to_svg()) == svg_without_cdxml_ids(
        board.rebuild().to_svg()
    )


@pytest.mark.parametrize("reload", [False, True])
def test_flush_many_times_publish_one_revision(reload):
    board = _sample(reload)
    original = board.layout()
    base = board.last_layout
    raw = original.to_cdxml()
    text = board.find(Text)[0]
    pending = board.transaction()
    assert not board.in_transaction
    with pending as transaction:
        assert board.in_transaction and transaction.active
        text.value = "step 1"
        first = transaction.flush()
        assert first.revision == base.revision + 1
        assert board.last_layout == base
        assert board.layout() is first
        preview = first.to_cdxml()
        assert "step 1" in preview
        text.translate(10, 5)
        added = board.add_page(width=200, height=200).text("step 2", at=(20, 20))
        second = board.flush()
        assert second is board.layout()
        assert second.revision == first.revision
        assert "step 2" in second.to_cdxml()
        assert board.get(board.object_id(added)) is added
        assert original.to_cdxml() == raw and first.to_cdxml() == preview
        assert board.last_layout == base
        text.value = "final"
    assert not board.in_transaction and not transaction.active
    assert board.last_layout.revision == base.revision + 1
    assert board.last_layout.pages == (1, 2)
    assert board.last_layout.controls == 3
    assert board.last_layout.additions == 2
    assert original.to_cdxml() == raw and first.to_cdxml() == preview
    assert "final" in board.to_cdxml() and "final" not in second.to_cdxml()
    _same_image(board)


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize("flushes", [0, 1, 3])
def test_rollback_restores_existing_handles_collections_and_previews(reload, flushes):
    board = _sample(reload)
    original = board.layout()
    raw, image = original.to_cdxml(), original.to_svg()
    base = board.last_layout
    pages = board.pages
    page = pages[0]
    children = page.children
    text = board.find(Text)[0]
    text_id = board.object_id(text)
    line = board.find(Stroke)[0]
    profile = board.find(EnergyProfile)[0]
    level = profile.levels[0]
    arrow = board.find(EquilibriumArrow)[0]
    molecule = board.find(Molecule)[0]
    carbon, oxygen = molecule.atoms
    width = level.width
    original_end = line.end
    previews = []
    layer = page.units.changes.last_layer
    tx = board.begin()
    assert board.in_transaction and tx.active
    added = page.text("B", at=(15, 30))
    level.attach(text)
    level.width *= 1.5
    line.end = (111, 68)
    arrow.length += 7
    arrow.label("lower", side="below")
    molecule.bond(carbon, oxygen, style="bold")
    hydrogen = molecule.atom("H", at=(90, 120))
    molecule.bond(oxygen, hydrogen)
    high = profile.level(at=(90, 30))
    profile.path(level, high)
    extra = board.add_page(width=155, height=120)
    extra.line((1, 1), (80, 45))
    for i in range(flushes):
        if i == 1:
            high.attach(added)
        text.value = f"preview {i}"
        level.translate(5, 2)
        drawing = tx.flush()
        previews.append((drawing, drawing.to_cdxml(), drawing.to_svg()))
        assert board.last_layout == base
        assert board.get(board.object_id(added)) is added
    board.unit = "mm"
    board.rollback()
    tx.rollback()
    assert not board.in_transaction and not tx.active
    assert board.unit == "pt" and board.pages == pages and page.children == children
    assert page.units.changes.last_layer == layer
    assert board.last_layout == base
    assert text.parent is page and text.value == "A" and text.position == pytest.approx((10, 20))
    assert board.get(text_id) is text
    assert line.end == pytest.approx(original_end)
    assert level.width == width and level.children == ()
    assert profile.levels == (level,) and profile.segment_count == 0 and not profile.paths
    assert arrow.label_count == 1 and arrow.length == pytest.approx(35)
    assert molecule.atoms == (carbon, oxygen)
    assert not molecule.bonds and not molecule.has_bold_bonds
    assert not molecule.incident(carbon) and not molecule.incident(oxygen)
    assert board.object_id(added) is None and board.object_id(hydrogen) is None
    assert board.to_cdxml() == original.to_cdxml() == raw
    assert board.to_svg() == original.to_svg() == image
    with pytest.raises(RuntimeError, match="rolled-back"):
        profile.path(level, high)
    with pytest.raises(RuntimeError, match="rolled-back"):
        extra.text("bad", at=(1, 2))
    with board.transaction():
        level.attach(text)
        molecule.bond(carbon, oxygen)
        arrow.label("A", side="below")
        text.value = "committed"
    for preview, xml, svg in previews:
        assert preview.to_cdxml() == xml and preview.to_svg() == svg
    assert "committed" in board.to_cdxml()
    _same_image(board)


@pytest.mark.parametrize("initial", [False, True])
def test_restore_work_pending_before_begin_even_after_acceptance(initial):
    board = _sample()
    if initial:
        board.layout()
    text = board.find(Text)[0]
    text.translate(7, 0)
    before = board.pages[0].text("prior", at=(65, 20))
    base = board.last_layout
    with pytest.raises(KeyboardInterrupt):
        with board.begin() as tx:
            tx.flush()
            text.translate(5, 0)
            board.find(EnergyProfile)[0].levels[0].attach(before)
            tx.flush()
            text.value = "after"
            raise KeyboardInterrupt
    assert board.last_layout == base
    assert before.parent is board.pages[0]
    assert text.value == "A" and text.position == pytest.approx((17, 20))
    assert board.object_id(before) is None
    _same_image(board)
    assert board.object_id(before) is not None
    assert "prior" in board.to_cdxml()


def test_manual_commit_and_rollback_are_owner_local_and_single_use():
    board, other = _sample(), _sample()
    text = board.find(Text)[0]
    active = board.begin()
    with pytest.raises(RuntimeError, match="already active"):
        board.begin()
    with other.transaction():
        text.value = "accepted"
        other.find(Text)[0].value = "independent"
        board.commit()
    assert not active.active
    with pytest.raises(RuntimeError, match="not active"):
        active.flush()
    with board.transaction() as later:
        text.value = "discarded"
        active.rollback()
        active.commit()
        assert later.active
        later.rollback()
    assert text.value == "accepted"
    assert "independent" in other.to_cdxml()
    assert "accepted" in board.to_cdxml()
    board.commit()
    board.rollback()


@pytest.mark.parametrize("mode", ["flush", "layout", "commit", "exit"])
def test_failed_flush_aborts_entire_scope_and_next_transaction_works(mode):
    board = _sample()
    text = board.find(Text)[0]
    before = board.to_cdxml()
    base = board.last_layout
    with pytest.raises(ValueError, match="inner graph"):
        with board.transaction() as tx:
            text.value = "valid"
            preview = board.flush()
            board.add_page(width=210, height=200).molecule().condensed("R", at=(35, 40))
            board.to_svg(page=1)
            if mode != "exit":
                getattr(board, mode)()
    assert not tx.active and not board.in_transaction and board.last_layout == base
    assert len(board.pages) == 1 and text.value == "A" and board.to_cdxml() == before
    assert "valid" in preview.to_cdxml()
    with board.transaction():
        text.value = "new"
    assert "new" in board.to_cdxml()


def test_page_preview_only_flushes_requested_bodies_but_commit_flushes_all():
    board = Canvas(unit="pt")
    with board.transaction():
        first = board.add_page(width=160, height=150).text("first", at=(12, 14))
        second = board.add_page(width=160, height=150).text("second", at=(12, 14))
        board.to_svg(page=2)
        assert board.last_layout.revision == 0
        assert board.object_id(first) is None and board.object_id(second) is not None
    assert board.last_layout.pages == (1, 2) and board.last_layout.revision == 1
    assert board.object_id(first) is not None
    assert "first" in board.to_cdxml() and "second" in board.to_cdxml()


@pytest.mark.parametrize("explicit", [False, True])
def test_reentrant_writes_and_transaction_end_are_rejected(monkeypatch, explicit):
    board = _sample()
    board.layout()
    text = board.find(Text)[0]
    publish = Projection.publish

    def observer(self, *, watch):
        with pytest.raises(RuntimeError, match="during layout"):
            text.translate(5, 5)
        if explicit:
            with pytest.raises(RuntimeError, match="during flush"):
                board.rollback()
            with pytest.raises(RuntimeError, match="re-enter"):
                board.flush()
        return publish(self, watch=watch)

    with monkeypatch.context() as patch:
        patch.setattr(Projection, "publish", observer)
        with board.transaction() if explicit else nullcontext():
            text.translate(1, 1)
            board.flush()
    assert text.position == pytest.approx((11, 21))
    _same_image(board)


def test_empty_scope_and_first_rollback_release_new_bindings():
    board = Canvas(unit="pt")
    with board.transaction():
        pass
    assert board.last_layout.revision == 0
    with board.begin() as tx:
        page = board.add_page(width=80, height=50)
        line = page.line((0, 0), (40, 10))
        preview = tx.flush()
        key = board.object_id(line)
        assert key is not None
        tx.rollback()
    assert not board.pages and board.get(key) is None and board.object_id(line) is None
    assert len(preview.to_document().pages) == 1
    with board.transaction():
        board.add_page(width=130, height=50).line((20, 15), (45, 10))
    assert board.last_layout.revision == 1
    assert preview.to_cdxml() != board.to_cdxml()


@pytest.mark.parametrize("direct", [False, True])
def test_level_rejects_a_discarded_caption_before_using_its_parent(direct):
    canvas = _sample()
    level = canvas.find(EnergyProfile)[0].levels[0]
    original = canvas.to_cdxml()
    with canvas.transaction() as tx:
        parent = level if direct else canvas.pages[0]
        label = parent.text("discarded", at=(1, 2))
        tx.flush()
        tx.rollback()
    with pytest.raises(RuntimeError, match="rolled-back"):
        level.attach(label)
    assert not level.children and label not in canvas.find(Text)
    assert canvas.to_cdxml() == original
    with canvas.transaction():
        other = level.text("accepted", at=(2, 1))
        assert level.attach(other) is other
    assert level.children == (other,)


def test_transaction_can_change_units_alone_without_a_geometry_revision():
    canvas = _sample()
    original = canvas.to_cdxml()
    revision = canvas.last_layout.revision
    with canvas.transaction():
        canvas.unit = "mm"
    assert canvas.unit == "mm"
    with canvas.transaction() as tx:
        canvas.unit = "cm"
        tx.rollback()
    assert canvas.unit == "mm"
    assert canvas.last_layout.revision == revision and canvas.to_cdxml() == original
