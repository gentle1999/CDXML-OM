"""A carried fragment can change shape through a shaft stored outside its group."""

from collections import Counter

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BoundingBox
from cdxml_om.canvas import Canvas
from cdxml_om.layout.engine.frames import Frame

_SOURCE = (
    '<CDXML LineWidth="0.80" BoundingBox="5 10 300 155">'
    '<page id="1" Width="340" Height="200">'
    '<group id="2" BoundingBox="11 15 294 150"><group id="3" BoundingBox="23 30 286 117">'
    '<group id="10" BoundingBox="32 46 94 105"><fragment id="11" BoundingBox="34 52 80 70">'
    '<n id="12" p="40 60" Element="8"><t id="15" p="36 64"><s>O</s></t></n>'
    '<n id="13" p="72 66"/><b id="14" B="12" E="13"/></fragment></group>'
    '<group id="20" BoundingBox="102 46 164 105"><fragment id="21" BoundingBox="104 52 150 70">'
    '<n id="22" p="110 60"/><n id="23" p="142 66"/><b id="24" B="22" E="23"/>'
    '</fragment></group><b id="300" B="13" E="22"/></group></group></page></CDXML>'
)


def _view(view):
    return view.to_cdxml(), svg_without_cdxml_ids(view.to_svg())


def _frames(view):
    page = view.to_document().pages[0]
    outer = page.groups[0]
    inner = outer.groups[0]
    right = inner.groups[1]
    return tuple(item.bounding_box for item in (outer, inner, right, right.fragments[0]))


@pytest.mark.parametrize("preview", ["flush", "xml", "svg", "rollback"])
@pytest.mark.parametrize(
    "target,shift,box,common",
    [
        ((20, 23), (7, 4), BoundingBox(116, 58, 165.66, 105.21), 117),
        ((0, 18), (-30, 15), BoundingBox(79, 69, 125, 111.32), 122),
        ((-12, 38), (7, 4), BoundingBox(116, 58, 162, 120.16), 120.16),
    ],
)
def test_cross_group_join_refits_an_expanded_frame_once(
    monkeypatch, preview, target, shift, box, common
):
    def run(mode):
        board = Canvas.from_string(_SOURCE, unit="pt")
        initial = _view(board)
        group, atom = board.get(20), board.get(22)
        with board.transaction() as tx:
            group.translate(5, 2)
            atom.move_to(target)
            if mode == "flush":
                tx.flush()
            elif mode == "xml":
                board.to_cdxml()
            elif mode == "svg":
                board.to_svg()
            elif mode == "rollback":
                saved = _view(tx.flush())
                with board.begin_nested() as child:
                    group.scale(1.4)
                    board.get(10).rotate(40)
                    candidate = child.flush()
                    changed = _view(candidate)
                    assert changed != saved
                    child.rollback()
                assert _view(tx.flush()) == saved
                assert _view(candidate) == changed

            group.translate(*shift)
            updates = Counter()
            update = Frame.update

            def observe(self, *args):
                updates[self.owner] += 1
                return update(self, *args)

            with monkeypatch.context() as hooks:
                hooks.setattr(Frame, "update", observe)
                result = tx.flush()
                assert tx.flush() is result
            assert updates and set(updates.values()) == {1}
            rebuilt = board.rebuild()
            frames = _frames(result)
            assert frames == _frames(rebuilt)
            assert frames[-1] == box
            assert frames[1].bottom == common
            outcome = _view(result)
            assert outcome[1] == _view(rebuilt)[1]
            if mode == "rollback":
                tx.rollback()
        assert _view(board) == (initial if mode == "rollback" else outcome)
        assert _view(result) == outcome
        return outcome

    assert run(preview) == run(None)
