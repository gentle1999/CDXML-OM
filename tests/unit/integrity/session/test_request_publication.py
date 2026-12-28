"""A failed implicit export cannot acknowledge the caller's pending inputs."""

from __future__ import annotations

import pytest

from cdxml_om.canvas import Canvas, Drawing, Stroke


def scene(kind):
    board = Canvas(unit="pt")
    for y in (45, 73):
        p = board.add_page(width=200, height=120)
        p.line((25, y), (65, y))
    if kind == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    old = None if kind == "new" else board.layout()
    a, b = board.find(Stroke)
    a.end = (121, 45)
    b.translate(3, 2)
    extra = board.pages[0].text("added", at=(24, 13), color="#c36505")
    return board, old, extra


def inspect(board, extra):
    return (
        board.last_layout,
        board.object_id(extra),
        tuple(p.units.changes.pending(p) for p in board.pages),
    )


@pytest.mark.parametrize("kind", ["ready", "import", "new"])
@pytest.mark.parametrize("failure", ["frame", "size", "page", "suffix", "svg", "cdxml"])
def test_bad_output_preserves_inputs_and_bindings_and_can_retry(kind, failure, tmp_path):
    board, old, extra = scene(kind)
    original = old.to_cdxml() if old else None
    before = inspect(board, extra)
    with pytest.raises((ValueError, FileNotFoundError)):
        if failure == "frame":
            board.to_svg(frame="wrong")
        elif failure == "size":
            board.to_svg(raster_size=(-2, 30))
        elif failure == "page":
            board.to_svg(page=3)
        elif failure == "suffix":
            board.save(tmp_path / "unknown.bin")
        else:
            board.save(tmp_path / "missing" / f"page.{failure}")
    assert inspect(board, extra) == before
    if old:
        assert old.to_cdxml() == original
    expected, _, _ = scene(kind)
    assert board.to_svg(page=1) == expected.to_svg(page=1)
    assert board.last_layout.pages == (1,)
    assert board.get(board.object_id(extra)) is extra
    assert board.to_svg(page=2) == expected.to_svg(page=2)
    assert board.last_layout.pages == (2,)
    assert not board.to_document().validate().errors


@pytest.mark.parametrize("kind", ["ready", "import", "new"])
@pytest.mark.parametrize("method", ["to_document", "to_cdxml", "to_svg", "save"])
def test_cancellation_after_cold_output_does_not_publish(monkeypatch, kind, method, tmp_path):
    board, old, extra = scene(kind)
    original = old.to_cdxml() if old else None
    before = inspect(board, extra)
    emit = getattr(Drawing, method)

    def interrupted(result, *args, **kwargs):
        emit(result, *args, **kwargs)
        raise KeyboardInterrupt("after encoding")

    with monkeypatch.context() as hooks:
        hooks.setattr(Drawing, method, interrupted)
        with pytest.raises(KeyboardInterrupt, match="after encoding"):
            args = [tmp_path / "saved.svg"] if method == "save" else []
            getattr(board, method)(*args)

    assert inspect(board, extra) == before
    if old:
        assert old.to_cdxml() == original
    first, second = board.find(Stroke)
    first.end = (77, 41)
    second.translate(5, -3)
    expected, _, _ = scene(kind)
    a, b = expected.find(Stroke)
    a.end = (77, 41)
    b.translate(5, -3)
    assert board.to_cdxml() == expected.to_cdxml()
    for page in (1, 2):
        assert board.to_svg(page=page) == expected.to_svg(page=page)
    assert not board.to_document().validate().errors


def test_caught_encoding_failure_does_not_end_an_explicit_transaction(tmp_path):
    board, old, extra = scene("import")
    original = old.to_cdxml()
    revision = board.last_layout.revision
    with board.transaction() as tx:
        with pytest.raises(FileNotFoundError):
            board.save(tmp_path / "absent" / "picture.svg")
        assert tx.active and board.last_layout.revision == revision
        assert board.get(board.object_id(extra)) is extra
        extra.value = "recovered"
    assert board.last_layout.revision == revision + 1
    assert old.to_cdxml() == original
    assert "recovered" in board.to_cdxml()


@pytest.mark.parametrize("kind", ["ready", "import"])
@pytest.mark.parametrize("fail", [False, True])
def test_reader_sees_the_previous_publication_until_the_output_is_complete(kind, fail, monkeypatch):
    board, old, _ = scene(kind)
    first, second = board.pages
    view = first.units.changes
    before = view.pending(first), view.pending(second)
    assert all(before)
    emit = Drawing.to_svg

    def observed(drawing, *args, **kwargs):
        output = emit(drawing, *args, **kwargs)
        assert board.last_layout.revision == old.revision
        assert (view.pending(first), view.pending(second)) == before
        if fail:
            raise ValueError("no output")
        return output

    monkeypatch.setattr(Drawing, "to_svg", observed)
    if fail:
        with pytest.raises(ValueError, match="no output"):
            board.to_svg()
        assert (view.pending(first), view.pending(second)) == before
    else:
        board.to_svg()
        assert not view.pending(first)
        assert view.pending(second) == before[1]
