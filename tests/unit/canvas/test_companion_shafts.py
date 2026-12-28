"""Equivalent fallback arrows have one driver, including after a scale or refit."""

from dataclasses import astuple

import pytest
from tests.exports import marked_cdxml
from tests.paths import FIXTURES

from cdxml_om import Arrow, CDXMLDocument, Graphic, MutationError, Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.core.errors import ObjectDeletionError

R02 = FIXTURES / "chemdraw/experiments/03/controls/saved/R02.cdxml"


def _line(location, tip=90.02):
    backup = f'<graphic id="2" GraphicType="Line" BoundingBox="{tip} 10 10 10" SupersededBy="3"/>'
    active = '<arrow id="3" Tail3D="10 10 0" Head3D="90 10 0" ArrowheadHead="Full"/>'
    if location == "common":
        body = f'<group id="4">{backup}{active}</group>'
    elif location == "separate":
        body = f'<group id="5">{backup}</group><group id="4">{active}</group>'
    elif location == "cross":
        body = f'{backup}</page><page id="6">{active}'
    else:
        body = backup + active
    return f'<CDXML><page id="1" BoundingBox="0 0 300 200">{body}</page></CDXML>'


def _observe(board, mode):
    if mode == "preview":
        board.to_svg()
    elif mode == "open":
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    return board


def _drawings(board):
    for doc in (
        board.rebuild().to_document(),
        board.to_document(),
        CDXMLDocument.from_string(board.to_cdxml()),
    ):
        assert not doc.validate().errors
        yield doc


def _check_line(board, expected):
    for doc in _drawings(board):
        (backup,) = doc.find(Graphic)
        (active,) = doc.find(Arrow)
        assert backup.superseded_by is active
        assert astuple(backup.bounding_box) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("history", ["batch", "preview", "open"])
@pytest.mark.parametrize("action", ["zoom", "end"])
@pytest.mark.parametrize("location", ["flat", "common", "separate"])
def test_rounding_offset_follows_the_shaft_without_growing(location, action, history):
    xml = _line(location)
    board = Canvas.from_string(xml, unit="pt")
    assert board.to_cdxml() == marked_cdxml(xml)
    assert board.get(2) is board.get(3)
    if action == "zoom":
        board.get(3).scale(2)
    else:
        board.get(3).end = board.get(3).parent.from_page((170, 10))
    board = _observe(board, history)
    board.get(3).translate(3, 4)
    board.get(3).rotate(90)
    board = _observe(board, history)
    board.get(3).sweep = 40
    board = _observe(board, history)
    board.get(3).sweep = 0
    _check_line(board, (13, 174.02, 13, 14))


@pytest.mark.parametrize("location", ["common", "separate"])
@pytest.mark.parametrize("matched", [True, False])
def test_storage_group_carries_only_independent_historical_shafts(location, matched):
    tip = 90.02 if matched else 90.03
    board = Canvas.from_string(_line(location, tip), unit="pt")
    if location == "separate":
        board.get(5).translate(11, 9)
        board.layout()
    board.get(4).scale(2)
    board.layout()
    board.get(3).translate(3, 4)
    if matched:
        # The group scales about x=50. A local (3, 4) then adds (6, 8) pt.
        _check_line(board, (136.02, 18, -24, 18))
    elif location == "common":
        _check_line(board, (130.06, 10, -30, 10))
    else:
        _check_line(board, (101.03, 19, 21, 19))


@pytest.mark.parametrize("selection", [(2, 3), (3, 2), (2, 4), (4, 2), (5, 4)])
def test_a_multi_selection_carries_the_legacy_axis_once(selection):
    doc = CDXMLDocument.from_string(_line("separate", tip=90.025))
    doc.geometry(*(doc.get(i) for i in selection)).scale(2, origin=(10, 10))
    doc = CDXMLDocument.from_string(doc.to_string())
    doc.get(3).geometry.translate(3, 4)
    assert doc.get(3).geometry.head == Point2D(173, 14)
    assert doc.get(2).geometry.head == Point2D(173.025, 14)
    assert doc.get(2).geometry.tail == Point2D(13, 14)


def test_explicitly_moving_the_native_backup_can_detach_it():
    doc = CDXMLDocument.from_string(_line("common"))
    doc.get(2).geometry.translate(11, 9)
    doc.get(3).geometry.translate(3, 4)
    assert doc.get(3).geometry.head == Point2D(93, 14)
    assert doc.get(2).geometry.head == Point2D(101.02, 19)


@pytest.mark.parametrize("history", ["batch", "preview", "open"])
def test_centered_arc_keeps_its_own_sweep_when_replacement_is_refitted(history):
    # R02 stores a 90-degree old arc and a 62.5-degree active shaft.
    board = Canvas.from_file(R02, unit="pt")
    assert board.get(5) is board.get(10)
    assert board.get(10).sweep == -62.5
    board.get(10).sweep = 0
    board = _observe(board, history)
    board.get(10).translate(3, 4)
    for doc in _drawings(board):
        backup = next(g for g in doc.find(Graphic) if g.superseded_by is not None)
        active = backup.superseded_by
        assert backup.angular_size == 90
        assert active.center_3d is None
        assert backup.geometry.tail == active.geometry.tail
        assert backup.geometry.head == active.geometry.head
    board = _observe(board, history)
    board.get(10).sweep = -72
    board = _observe(board, history)
    board.get(10).scale(1.5)
    for doc in _drawings(board):
        backup = next(g for g in doc.find(Graphic) if g.superseded_by is not None)
        active = backup.superseded_by
        assert backup.angular_size == 90
        assert active.angular_size == 72
        expected = astuple(active.head_3d)[:2] + astuple(active.center_3d)[:2]
        assert astuple(backup.bounding_box) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("cross", [False, True])
def test_alias_read_rename_and_removal_do_not_execute_an_unrelated_page(warm, cross):
    distant = (
        '<page><group id="8"><arrow Visible="no" Head3D="5 5 0" Tail3D="12 5 0"/></group></page>'
    )
    source = _line("cross" if cross else "flat").replace("</CDXML>", distant + "</CDXML>")
    doc = CDXMLDocument.from_string(source)
    if warm:
        for i in range(len(doc.pages)):
            doc.to_svg(page=i + 1, strict=True)
    backup, active = doc.get(2), doc.get(3)
    doc.get(8).geometry.rotate(25)
    active.geometry.head = (170, 10)
    assert backup.geometry.head == Point2D(90.02 if cross else 170.02, 10)
    doc.rename_id(active, 30)
    assert backup.superseded_by is active
    with pytest.raises(ObjectDeletionError):
        doc.delete(active)
    doc.delete(backup)
    assert active.geometry.head == Point2D(170, 10) and doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert CDXMLDocument.from_string(doc.to_string()).get(30).geometry.head == Point2D(170, 10)
