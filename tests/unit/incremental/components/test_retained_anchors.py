"""Snapshot and savepoint boundaries preserve the owner's original precision."""

from itertools import cycle

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Rectangle
from cdxml_om.canvas.adapters import history

_CORNERS = (
    'GraphicType="Line" BoundingBox="100.12345678901237 51.00000000000049 24.000000000000217 51" '
    'Head3D="12 25 5" AngularSize="-20" LineType="Dashed"'
)
_SHAFT = (
    'GraphicType="Line" BoundingBox="21 30 104 81" '
    'Head3D="100.12345678901237 51.00000000000049 7" '
    'Tail3D="24.000000000000217 51.00000000000049 -2" '
    'LineType="Dashed" MajorAxisEnd3D="58.98765432198756 61 9" Center3D="45 31 2"'
)
_BOX = (
    'GraphicType="Rectangle" '
    'BoundingBox="24.000000000000217 51.00000000000049 100.12345678901237 65"'
)
_PARTIAL = _BOX + ' Center3D="62.00789123456785 58.98765432198756 11"'
_ORIENTED = (
    _PARTIAL + ' MajorAxisEnd3D="100.12345678901237 58.98765432198756 2" '
    'MinorAxisEnd3D="62.00789123456785 65 1" RectangleType="RoundEdge" CornerRadius="128"'
)


def _drawing(owner, copies=1):
    items = "".join(f'<graphic id="{n + 3}" {owner}/>' for n in range(copies))
    return Canvas.from_string(
        '<CDXML LineWidth="0.8"><page id="1" Width="500" Height="300">'
        f'<group id="2" BoundingBox="20 42 105 69">{items}</group></page>'
        '<page id="80" Width="350" Height="200"><graphic id="81" GraphicType="Line" '
        'BoundingBox="127 25 52 25"/></page></CDXML>',
        unit="pt",
    )


def _output(board):
    raw = board.to_cdxml()
    # Numbering may differ. Keep every coordinate digit, including independent Z values.
    fields = [
        (node.tag, {k: v for k, v in node.attrib.items() if k != "id"})
        for node in etree.fromstring(raw.encode()).iter()
    ]
    svg = svg_without_cdxml_ids(board.to_svg())
    assert svg_without_cdxml_ids(Canvas.from_string(raw).to_svg()) == svg
    return fields, svg


def _compare(owner, actions):
    def run(reads):
        board = _drawing(owner)
        saved = []
        with board.begin() as tx:
            for _, read in zip(actions(board.get(2), board.get(3)), cycle(reads), strict=False):
                if read == "f":
                    snapshot = tx.flush()
                    saved.append((snapshot, snapshot.to_cdxml()))
                elif read == "s":
                    board.to_svg(page=1)
                elif read == "p":
                    board.to_svg(page=2)
        assert all(view.to_cdxml() == raw for view, raw in saved)
        return _output(board)

    direct = run("-")
    assert run("f") == direct
    assert run("s-ppf") == direct
    return next(attrs for tag, attrs in direct[0] if tag == "graphic")


@pytest.mark.parametrize("owner", [_SHAFT, _CORNERS], ids=["guides", "directed-box"])
def test_prior_parent_shift_and_new_endpoint_share_the_same_rotation_basis(owner):
    def change(group, item):
        end = item.end
        group.translate(5, 6)
        yield
        item.rotate(25)
        yield
        item.end = end
        yield

    _compare(owner, change)


@pytest.mark.parametrize("operation", ["turn", "scale", "scale-about-point"])
def test_withdrawing_a_resize_reprojects_the_imported_axes(operation):
    def change(group, item):
        position, size = item.position, item.size
        if operation == "turn":
            group.rotate(15)
        elif operation == "scale":
            group.scale(2)
        else:
            group.scale(1.25, origin=(27, 1))
        yield
        item.size = (79, 18)
        yield
        item.translate(4, 3)
        yield
        item.move_to((33, 77))
        yield
        item.move_to(position)
        yield
        item.size = size
        yield

    fields = _compare(_ORIENTED, change)
    assert [
        fields[key].split()[-1] for key in ("Center3D", "MajorAxisEnd3D", "MinorAxisEnd3D")
    ] == ["11", "2", "1"]


@pytest.mark.parametrize(
    "owner",
    [_CORNERS, _SHAFT, _BOX, _PARTIAL, _ORIENTED],
    ids=["directed-box", "shaft", "corners", "partial", "oriented"],
)
def test_withdrawing_turns_keeps_only_the_inherited_shift_and_pen(owner):
    def change(group, item):
        group.translate(5, 6)
        yield
        if isinstance(item, Rectangle):
            original = item.size
            item.size = (79, 18)
        else:
            original = item.end
            item.end = (98, 48)
        yield
        item.stroke_width = 1.25
        yield
        group.rotate(-15)
        yield
        group.rotate(15)
        yield
        if isinstance(item, Rectangle):
            item.size = original
        else:
            item.end = original
        yield

    fields = _compare(owner, change)
    assert float(fields["LineWidth"]) == 1.25
    if owner == _CORNERS:
        assert float(fields["BoundingBox"].split()[2]) == 24.000000000000217 + 5


def test_parent_translation_after_withdrawing_directed_pair_uses_the_first_origin():
    def change(group, item):
        original = item.position
        group.translate(5, 6)
        yield
        item.move_to((33, 77))
        yield
        group.translate(5, 6)
        yield
        item.rotate(25)
        yield
        item.rotate(-25)
        yield
        item.move_to(original)
        yield
        group.translate(-5, -6)
        yield

    fields = _compare(_CORNERS, change)
    assert float(fields["BoundingBox"].split()[2]) == 24.000000000000217 + 5


def test_reverted_siblings_share_one_parent_transform_after_a_savepoint(monkeypatch):
    board = _drawing(_ORIENTED, 8)
    group = board.get(2)
    sizes = [item.size for item in group.children]
    calls = []
    motion = history.point_motion

    def observe(move, *args, **kwargs):
        calls.append(move.turn)
        return motion(move, *args, **kwargs)

    with board.begin() as outer:
        group.translate(5, 6)
        first = outer.flush()
        published = first.to_cdxml()
        with board.begin_nested() as savepoint:
            group.rotate(-32)
            group.children[1].size = (15, 20)
            child = savepoint.flush()
            snapshot = child.to_cdxml()
            savepoint.rollback()
        assert outer.flush().to_cdxml() == published
        group.rotate(15)
        for item in group.children:
            item.size = (79, 18)
        outer.flush()
        with monkeypatch.context() as checked:
            checked.setattr(history, "point_motion", observe)
            for item, size in zip(group.children, sizes, strict=True):
                item.size = size
            restored = outer.flush()
            assert outer.flush() is restored
        assert calls == [15]
    assert first.to_cdxml() == published
    assert child.to_cdxml() == snapshot != published
    direct = _drawing(_ORIENTED, 8)
    direct.get(2).translate(5, 6)
    direct.get(2).rotate(15)
    assert _output(board) == _output(direct)
