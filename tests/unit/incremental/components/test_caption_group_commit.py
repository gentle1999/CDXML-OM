"""The caption owner and its children stay inside one typed submission."""

from collections import Counter
from dataclasses import replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om._generated.models import TextRun
from cdxml_om.canvas import Canvas, Group, Text
from cdxml_om.canvas.adapters.dependencies import SELF, Relation, ports
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.operations.context import FollowerTarget, RetainedRuns
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def _pair():
    board = Canvas.from_string(
        '<CDXML CaptionFont="2"><fonttable><font id="2" name="Arial"/></fonttable>'
        '<page id="1" Width="490" Height="320">'
        '<group id="2" BoundingBox="16.5 12 134.2 126.3">'
        '<t id="3" p="24 51" BoundingBox="20 30 70 57"><s font="2" size="12">abc</s></t>'
        '<t id="4" p="96 66" BoundingBox="90 50 130 70"><s font="2" size="12">def</s></t>'
        "</group></page></CDXML>",
        unit="pt",
    )
    board.layout()
    return board, board.find(Text)


def _set(label, value):
    label.value = value
    label.lettering = replace(label.lettering, bold=True)


@pytest.mark.parametrize("moving", [0, 1])
@pytest.mark.parametrize("resize", [False, True])
def test_retained_siblings_refit_the_shared_group_once(moving, resize, monkeypatch):
    board, labels = _pair()
    publish, write, update = Solver._publish, Scene.publish, Frame.update
    counts = Counter()

    def track(frame, *args, **kwargs):
        counts[("frame", frame.owner.id)] += 1
        return update(frame, *args, **kwargs)

    def count(*args, **kwargs):
        counts["solve"] += 1
        return publish(*args, **kwargs)

    def observe(scene, owner, key, *args, **kwargs):
        if key is BOX:
            counts[owner.id] += 1
        return write(scene, owner, key, *args, **kwargs)

    with board.begin() as tx, monkeypatch.context() as hooks:
        for i, label in enumerate(labels):
            _set(label, f"replacement{i}")
            if i == moving:
                label.rotate(13)
            if resize:
                label.size = 14
        hooks.setattr(Frame, "update", track)
        hooks.setattr(Solver, "_publish", count)
        hooks.setattr(Scene, "publish", observe)
        preview = tx.flush()
        assert preview is tx.flush()
        assert counts == {"solve": 1, ("frame", 2): 1, 2: 1, 3: 1, 4: 1}
    assert ink(board.to_svg()) == ink(board.rebuild().to_svg())


@pytest.mark.parametrize("motion", [False, True])
def test_filtered_caption_characters_roll_back_after_interrupted_measurement(motion, monkeypatch):
    board, (first, second) = _pair()
    publish = Solver._publish
    with board.begin() as tx:
        first.translate(8, 3)
        saved = tx.flush()
        original = saved.to_cdxml()
        native = board._session._ctx.objects[second]

        def fail(*args, **kwargs):
            if native.runs[0].content == "pending":
                raise KeyboardInterrupt
            return publish(*args, **kwargs)

        with (
            pytest.raises(KeyboardInterrupt),
            monkeypatch.context() as hooks,
            board.begin_nested() as child,
        ):
            _set(second, "pending")
            if motion:
                (group,) = board.find(Group)
                group.rotate(15)
            hooks.setattr(Solver, "_publish", fail)
            child.flush()
        assert tx.flush().to_cdxml() == saved.to_cdxml() == original
        assert native.runs[0].content == "def"
        _set(second, "committed")
    assert native.runs[0].content == "committed"
    assert "pending" not in board.to_cdxml()
    assert ink(board.to_svg()) == ink(board.rebuild().to_svg())


@pytest.mark.parametrize("field", ["undeclared", "foreign"])
def test_retained_character_writes_require_the_current_caption_and_its_output(field):
    board, (label, sibling) = _pair()
    ctx = board._session._ctx
    text = ctx.objects[label]
    run = ctx.objects[sibling if field == "foreign" else label].runs[0]
    target = FollowerTarget(lambda _: None, (text,), RetainedRuns(text, ((run, "other"),)))
    writes = (
        ports(Relation.LABELS) if field == "undeclared" else ports(Relation.LABELS, TextRun.content)
    )
    before = ctx.doc.to_string()
    with (
        pytest.raises(TypeError, match="undeclared projection"),
        ctx.batch(),
        ctx.component_fields(),
        ctx.projecting(writes, item=label, reads=SELF),
    ):
        ctx.stage_follower(label, target)
    assert ctx.doc.to_string() == before
