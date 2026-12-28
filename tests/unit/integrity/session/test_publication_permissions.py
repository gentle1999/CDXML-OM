"""Only the active projection can acknowledge authored changes."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, nullcontext

import pytest

from cdxml_om.canvas import Canvas, Stroke, Text

SHEET = """<CDXML LineWidth="1.2">
<page id="1" BoundingBox="0 0 200 120" Width="200" Height="120">
<graphic id="11" GraphicType="Line" BoundingBox="60 20 10 20" Z="2"/>
<t id="4" p="20 60" Z="5"><s>old</s></t></page></CDXML>"""


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("action", ["accept", "consume", "guard", "watch", "guards"])
def test_retained_journal_cannot_absorb_or_redirect_pending_edits(explicit, action):
    board = Canvas.from_string(SHEET, unit="pt")
    view = board.layout()
    page = board.pages[0]
    journal = page.units.__cdxml_changes__
    (caption,) = board.find(Text)
    methods = {
        "accept": journal.accept,
        "consume": journal.consume,
        "guard": journal.guard_accept,
        "watch": journal.watch,
        "guards": journal.guard_watches,
    }
    with board.transaction() if explicit else nullcontext():
        caption.value = "new"
        extra = page.line((25, 15), (55, 20))
        original = journal.pending(page)
        with ExitStack() as borrowed:
            params = {
                "accept": (page,),
                "consume": (borrowed, page, original),
                "guard": (borrowed, page),
                "watch": (extra,),
                "guards": (borrowed, [extra]),
            }
            kwargs = {"complete": True} if action == "consume" else {}
            with pytest.raises(RuntimeError, match="publish"):
                methods[action](*params[action], **kwargs)
        assert journal.pending(page) == original
        assert board.object_id(extra) is None
    assert ">new<" in board.to_cdxml()
    assert ">old<" in view.to_cdxml()
    assert board.get(board.object_id(extra)) is extra
    assert not journal.pending(page)


@pytest.mark.parametrize(
    "field", ["stroke_cm", "presentation", "defaults", "layers", "frames", "linked_pages"]
)
def test_shared_defaults_and_readonly_maps_cannot_be_changed_through_handles(field):
    board = Canvas.from_string(SHEET, unit="pt")
    original = board.rebuild().to_cdxml()
    units = board.pages[0].units
    saved = units.presentation
    with board.transaction():
        board.unit = "mm"
        with pytest.raises((AttributeError, TypeError)):
            if field in {"stroke_cm", "presentation"}:
                setattr(units, field, None)
            elif field == "defaults":
                saved.defaults = ()
            else:
                getattr(saved, field)[board.pages[0]] = 123
    assert saved is units.presentation
    assert original == board.rebuild().to_cdxml()
    assert board.find(Stroke)[0].stroke_width == pytest.approx(1.2 * 25.4 / 72)


@pytest.mark.parametrize("attr", ["presentation", "stroke_cm"])
def test_retained_units_reject_foreign_reads_while_writer_has_the_canvas(attr):
    board = Canvas.from_string(SHEET, unit="pt")
    units = board.pages[0].units
    with board.transaction() as tx, ThreadPoolExecutor(1) as pool:
        board.unit = "mm"
        with pytest.raises(RuntimeError, match="thread or task"):
            pool.submit(getattr, units, attr).result(timeout=10)
        tx.rollback()
    assert units.unit == "pt"


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize(
    "method",
    [
        "record",
        "editing",
        "solving",
        "withdraw",
        "append",
        "draw",
        "watch",
        "consume",
        "guard_watches",
        "guard_accept",
        "accept",
        "mixed",
        "connect",
    ],
)
def test_pending_view_does_not_expose_editor_or_publication_methods(method, explicit):
    board = Canvas.from_string(SHEET, unit="pt")
    page = board.pages[0]
    (caption,) = board.find(Text)
    changes = page.units.changes
    with board.transaction() if explicit else nullcontext():
        caption.value = "next"
        assert changes.change(caption) is changes.pending(page)[caption]
        assert changes.edited_pages == changes.outstanding_pages == (page,)
        with pytest.raises(AttributeError):
            getattr(changes, method)
        before = changes.pending(page)
        with pytest.raises(TypeError):
            before[caption] = None
        with pytest.raises(TypeError):
            before[caption].before["extra"] = False
        board.flush()
        assert not changes.outstanding(page)
        assert bool(changes.pending(page)) is explicit
    assert not changes.pending(page)
    assert changes.edited_pages == changes.outstanding_pages == ()
    assert caption in before
    assert "next" in board.to_cdxml()
