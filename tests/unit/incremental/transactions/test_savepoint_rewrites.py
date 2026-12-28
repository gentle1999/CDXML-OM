"""Releasing a child cannot overwrite the baseline for a later outer rollback."""

from itertools import product

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml


def _rewrite(editor, moving, kind, value, delta):
    moving.translate(delta, 0)
    if kind == "native":
        editor.get(1).runs[0].content = value
    else:
        moving.value = value


def _value(editor, moving, kind):
    if kind == "native":
        return editor.get(1).runs[0].content
    return moving.value


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("observe", ["never", "before", "inside", "after", "always"])
@pytest.mark.parametrize("discard_middle,accept_outer", list(product([False, True], repeat=2)))
def test_rewrite_after_release_keeps_the_first_inverse_for_every_level(
    kind, observe, discard_middle, accept_outer
):
    expected, check = scene(kind)
    editor, moving = scene(kind)
    # An unflushed edit predates even the outermost transaction.
    xml(editor)
    xml(expected)
    _rewrite(editor, moving, kind, "prior", 1)
    _rewrite(expected, check, kind, "prior", 1)
    base = editor.geometry_version if kind == "native" else editor.last_layout
    previews = []

    def write(name, delta, when):
        _rewrite(editor, moving, kind, name, delta)
        if observe in (when, "always"):
            preview = editor.flush()
            if kind == "native":
                preview = editor.copy()
            previews.append((preview, xml(preview)))
            assert name in xml(preview)

    with editor.transaction() as root:
        write("outer", 2, "before")
        with editor.begin_nested() as middle:
            write("middle", 4, "before")
            with editor.begin_nested():
                write("leaf", 8, "inside")
            write("middle-after-leaf", 16, "after")
            if discard_middle:
                middle.rollback()
        with editor.begin_nested():
            write("sibling", 32, "inside")
        write("outer-after-sibling", 64, "after")
        if not accept_outer:
            root.rollback()

    if accept_outer:
        _rewrite(expected, check, kind, "outer", 2)
        if not discard_middle:
            _rewrite(expected, check, kind, "middle", 4)
            _rewrite(expected, check, kind, "leaf", 8)
            _rewrite(expected, check, kind, "middle-after-leaf", 16)
        _rewrite(expected, check, kind, "sibling", 32)
        _rewrite(expected, check, kind, "outer-after-sibling", 64)
    else:
        assert (editor.geometry_version if kind == "native" else editor.last_layout) == base
    assert x(moving) == pytest.approx(x(check))
    assert _value(editor, moving, kind) == _value(expected, check, kind)
    assert xml(editor) == xml(expected)
    assert all(xml(preview) == previous for preview, previous in previews)
