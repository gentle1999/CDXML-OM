"""Logical and native cleanup agree on which component supplies each caption."""

from __future__ import annotations

from collections import Counter

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.graph import captions
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.followers import labels


def _board(count, *, remote=False):
    body = []
    for i in range(count):
        x = 50 + i * 14
        body.append(
            f'<n id="{201 + i}" p="{x} 10" Element="8" NeedsClean="yes">'
            f'<t id="{301 + i}" p="{x - 6} 13.9" BoundingBox="{x - 6} 6 {x + 2} 15">'
            '<s size="10" face="96">O</s></t></n>'
        )
    header = '<page BoundingBox="0 0 680 200">'
    start = ""
    if remote:
        start = (
            '<scheme><step id="11" ReactionStepReactants="100" '
            'ReactionStepProducts="200"/></scheme>'
            '<fragment id="100"><n id="101" p="10 10"/><n id="102" p="50 10"/>'
            '<b id="103" B="101" E="102"/></fragment></page>' + header
        )
    board = Canvas.from_string(
        f'<CDXML>{header}{start}<fragment id="200">{"".join(body)}</fragment></page></CDXML>',
        unit="pt",
    )
    board.to_svg(page=len(board.pages))
    return board


def _watch(hooks):
    events = Counter()
    for module, name in (
        (captions, "center_symbol"),
        (labels, "_center_symbol"),
        (Solver, "_publish"),
        (captions, "_place"),
    ):
        method = getattr(module, name)

        def watch(*args, key=name, original=method, **kwargs):
            events[key] += 1
            return original(*args, **kwargs)

        hooks.setattr(module, name, watch)
    return events


def _check(board):
    final = board.layout()
    assert not final.to_document().validate().errors
    fresh = board.rebuild()
    restored = Canvas.from_string(final.to_cdxml(), unit="pt")
    for index in range(1, len(board.pages) + 1):
        actual = svg_without_cdxml_ids(final.to_svg(page=index))
        assert actual == svg_without_cdxml_ids(fresh.to_svg(page=index))
        assert actual == svg_without_cdxml_ids(restored.to_svg(page=index))


@pytest.mark.parametrize("count", [3, 32])
@pytest.mark.parametrize("remote", [False, True])
def test_active_cleanup_only_revisits_a_moving_caption(monkeypatch, count, remote):
    board = _board(count, remote=remote)
    driver = board.get(101 if remote else 201)
    with monkeypatch.context() as hooks:
        events = _watch(hooks)
        driver.translate(4, 0)
        active = board.layout()
        assert events["_place"] == events["center_symbol"] == count
        assert not events["_center_symbol"]
        assert events["_publish"] <= 2

        events.clear()
        driver.translate(4, 0)
        board.layout()
        assert events["_place"] == events["center_symbol"] == (0 if remote else 1)
        assert not events["_center_symbol"]
        assert events["_publish"] <= 2

        events.clear()
        driver.translate(-8, 0)
        board.layout()
        assert events["_place"] == count
        assert events["_publish"] <= 2
    assert active.to_document().get(302).position == Point2D(60, 13.9)
    assert board.to_document().get(302).position == Point2D(58, 13.9)
    _check(board)


@pytest.mark.parametrize("remote", [False, True])
def test_a_rolled_back_first_activation_can_be_applied_again(remote):
    board = _board(8, remote=remote)
    driver = board.get(101 if remote else 201)
    before = board.to_cdxml()
    with board.transaction() as outer:
        with board.begin_nested() as nested:
            driver.translate(4, 0)
            preview = nested.flush()
            changed = preview.to_cdxml()
            assert preview.to_document().get(302).position == Point2D(60, 13.9)
            nested.rollback()
        assert outer.flush().to_cdxml() == before
        driver.translate(4, 0)
        outer.flush()
    assert preview.to_cdxml() == changed
    assert board.to_document().get(302).position == Point2D(60, 13.9)
    _check(board)


def test_a_failed_reaction_projection_restores_the_switch_and_every_baseline(monkeypatch):
    board = _board(8, remote=True)
    original = board.to_cdxml()
    publish = GeometrySession.project_labels

    def fail_after_publication(self, batch):
        publish(self, batch)
        raise RuntimeError("caption projection interrupted")

    with (
        monkeypatch.context() as hooks,
        pytest.raises(RuntimeError, match="caption projection interrupted"),
        board.transaction() as tx,
    ):
        hooks.setattr(GeometrySession, "project_labels", fail_after_publication)
        board.get(101).translate(7, 0)
        tx.flush()
    assert board.to_cdxml() == original
    board.get(101).translate(7, 0)
    assert board.to_document().get(302).position == Point2D(60, 13.9)
    _check(board)


def test_activating_a_second_reaction_participant_keeps_unaffected_labels_stable(monkeypatch):
    board = _board(24, remote=True)
    board.get(101).translate(4, 0)
    board.layout()
    with monkeypatch.context() as hooks:
        events = _watch(hooks)
        board.get(201).translate(8, 3)
        board.layout()
        assert events["_place"] == 1
        events.clear()
        board.get(101).translate(-4, 0)
        board.layout()
        assert not events["_place"]
    assert board.to_document().get(301).position == Point2D(54, 16.9)
    assert board.to_document().get(302).position == Point2D(60, 13.9)
    _check(board)


def test_a_detached_om_recovers_its_native_cleanup_without_a_canvas():
    board = _board(3, remote=True)
    document = board.to_document()
    document.get(101).geometry.translate(4, 0)
    assert document.get(302).position == Point2D(60, 13.9)
    assert board.to_document().get(302).position == Point2D(58, 13.9)
