"""Import authored local dimensions and solve them with the same logical API."""

from __future__ import annotations

import pytest

from cdxml_om.canvas import Atom, Canvas, EquilibriumArrow, Span, Text
from cdxml_om.canvas.adapters.equilibrium import CaptionStack


def reopen(board):
    return Canvas.from_string(board.to_cdxml(), unit="pt")


@pytest.mark.parametrize("keep", ["direct", "preview", "reopen", "branch"])
def test_a_pinned_baseline_and_a_stack_share_their_local_frame(keep):
    board = Canvas(unit="pt")
    page = board.add_page(width=400, height=240)
    arrow = page.equilibrium_arrow(at=(140, 110), length=90, angle=15)
    arrow.label("H", Span("2", size_ratio=0.7), "O", at=(15, -24))
    if keep == "preview":
        board.to_svg()
    elif keep == "reopen":
        board = reopen(board)
    elif keep == "branch":
        board = Canvas.from_document(board.to_document(), unit="pt")
    (arrow,) = board.find(EquilibriumArrow)
    arrow.rotate(24)
    arrow.scale(1.75)
    arrow.label("next", gap=2.5)
    doc = board.to_document()
    top, other = doc.pages[0].groups[0].texts
    anchor = arrow.labels[0].placement
    assert anchor is not None
    expected = arrow.units.read(arrow.world.apply(anchor.origin))
    assert (top.position.x, top.position.y) == pytest.approx(expected, abs=1e-7)
    assert [run.size for run in top.runs] == pytest.approx([17.5, 12.25, 17.5])
    assert top.geometry.bounds.top - other.geometry.bounds.bottom == pytest.approx(2.5 * 1.75)
    twin = reopen(board)
    (copy,) = twin.find(EquilibriumArrow)
    assert copy.units.read(copy.labels[0].placement.origin) == pytest.approx((15, -24), abs=1e-6)
    assert copy.labels[1].placement is None
    assert twin.to_svg() == board.to_svg()


def test_appending_one_caption_only_measures_the_new_member_of_the_stack(monkeypatch):
    board = Canvas(unit="pt")
    page = board.add_page(width=600, height=600)
    arrow = page.equilibrium_arrow(at=(300, 300), length=50)
    for i in range(32):
        arrow.label(str(i), side="above" if i % 2 else "below", size=6, gap=2)
    saved = reopen(board)
    (pair,) = saved.find(EquilibriumArrow)
    wanted = "fresh"
    measured = []
    original = CaptionStack.target

    def record(stack, text, attachment):
        measured.append(text.plain_text)
        return original(stack, text, attachment)

    with monkeypatch.context() as hooks:
        hooks.setattr(CaptionStack, "target", record)
        pair.label(wanted, side="above", gap=2)
        actual = saved.to_svg()
    assert measured == [wanted]
    arrow.label(wanted, side="above", gap=2)
    assert actual == board.to_svg()


def test_a_mixed_label_roundtrips_per_span_size_and_split_symbol_runs():
    board = Canvas(unit="pt")
    label = board.add_page(width=320, height=220).text(
        "E", Span("ΔG", size_ratio=0.7), Span("‡", size_ratio=1.2), at=(70, 90), size=15
    )
    assert label.sizes == pytest.approx((15, 10.5, 18))
    label.scale(1.5)
    (twin,) = reopen(board).find(Text)
    assert twin.sizes == pytest.approx(label.sizes)
    assert [s.text for s in twin.lettering.spans] == ["E", "ΔG", "‡"]
    label.value = "RΔG‡"
    (twin,) = reopen(board).find(Text)
    assert twin.sizes == pytest.approx(label.sizes)
    label.value = "ΔG‡"
    assert label.size == pytest.approx(10.5)
    assert label.sizes == pytest.approx((10.5, 18))
    sizes = [r.size for r in board.to_document().pages[0].texts[0].runs if r.content]
    assert sizes == pytest.approx((15.75, 15.75, 27))
    assert reopen(board).to_svg() == board.to_svg()
    label.size = label.size
    assert label.sizes == pytest.approx((10.5, 10.5))
    assert reopen(board).find(Text)[0].sizes == pytest.approx(label.sizes)


@pytest.mark.parametrize("unit", ["cm", "mm", "pt", "in"])
def test_custom_upright_atom_label_is_local_even_inside_a_rotated_molecule(unit):
    board = Canvas(unit="pt")
    group = board.add_page(width=540, height=450).group(at=(100, 80))
    molecule = group.molecule(at=(60, 55))
    atom = molecule.atom("O", at=(18, 50))
    atom.scale(1.25)
    group.scale(1.2)
    molecule.rotate(30)
    source = board.to_document()
    key = board.object_id(atom)
    node = source.get(key)
    caption = node.texts[0]
    caption.runs[0].size = 19.75
    caption.position = (node.position.x + 18, node.position.y + 6)
    original = source.to_string()
    saved = Canvas.from_document(source, unit=unit)
    child = saved.get(key)
    assert isinstance(child, Atom)
    saved.unit = "pt"
    assert child.label_offset == pytest.approx((12, 4))
    assert child.label_sizes == pytest.approx((19.75 / 1.5,))
    assert saved.to_cdxml() == original
    child.molecule.rotate(-37)
    child.molecule.scale(2)
    child.symbol = "N"
    updated = saved.to_document().get(key)
    text = updated.texts[0]
    assert text.plain_text == "N"
    assert (text.position.x - updated.position.x, text.position.y - updated.position.y) == (
        pytest.approx((36, 12), abs=1e-7)
    )
    assert text.runs[0].size == pytest.approx(39.5)
    assert reopen(saved).get(key).label_offset == pytest.approx(child.label_offset)
    assert saved.to_svg() == reopen(saved).to_svg()
    assert source.to_string() == original


@pytest.mark.parametrize("symbol", ["O", "C", "N", "D", "iPr", "tBu"])
def test_new_and_imported_atom_labels_share_an_upright_local_baseline(symbol):
    def draw(history):
        board = Canvas(unit="pt")
        graph = board.add_page(width=300, height=260).molecule(at=(70, 80))
        atom = graph.atom(symbol, at=(15, 30), label_offset=(12, 4), label_size=15)
        if history == "preview":
            board.to_svg()
        elif history == "file":
            board = reopen(board)
        elif history == "document":
            board = Canvas.from_document(board.to_document(), unit="pt")
        (atom,) = board.find(Atom)
        atom.molecule.rotate(28)
        atom.molecule.scale(1.75)
        if symbol in ("O", "N"):
            atom.symbol = "C"
        assert atom.label_offset == pytest.approx((12, 4))
        assert atom.label_sizes == pytest.approx((15,) * (2 if symbol in ("iPr", "tBu") else 1))
        doc = board.to_document()
        node = doc.get(board.object_id(atom))
        text = node.texts[0]
        assert not text.rotation_angle
        assert text.plain_text == atom.symbol
        assert all(r.size == pytest.approx(26.25) for r in text.runs)
        assert (text.position.x - node.position.x, text.position.y - node.position.y) == (
            pytest.approx((21, 7), abs=1e-7)
        )
        assert not doc.validate().errors
        saved = reopen(board)
        assert saved.find(Atom)[0].label_offset == pytest.approx((12, 4))
        assert board.to_svg() == saved.to_svg()
        return board.to_svg()

    expected = draw("new")
    for history in "preview", "file", "document":
        assert draw(history) == expected


def test_manual_label_can_coincide_with_the_automatic_baseline():
    board = Canvas(unit="pt")
    graph = board.add_page(width=150, height=100).molecule()
    graph.atom("O", at=(30, 50), align="center", label_offset=(0, 3.9))
    with pytest.raises(ValueError):
        graph.atom("O", at=(30, 70), label_size=0)
    with pytest.raises(ValueError):
        graph.add_atom(graph.atoms[0])
    (atom,) = reopen(board).find(Atom)
    assert atom.label_offset == pytest.approx((0, 3.9))
    assert atom.label_sizes == pytest.approx((10,))


@pytest.mark.parametrize("shape", ["line", "arc", "rectangle", "pair", "divider"])
def test_width_uses_the_final_pose_and_the_document_default_in_all_units(shape):
    board = Canvas.from_string(
        '<CDXML LineWidth="0.8"><page BoundingBox="0 0 400 300"/></CDXML>', unit="pt"
    )
    parent = board.pages[0].group(at=(50, 40))
    item = {
        "line": lambda: parent.line((10, 20), (50, 20)),
        "arc": lambda: parent.arc((10, 50), (50, 50), sweep=37),
        "rectangle": lambda: parent.rectangle(at=(10, 30), size=(45, 30), radius=4),
        "pair": lambda: parent.equilibrium_arrow(at=(50, 30), length=20),
        "divider": lambda: parent.stage_divider(at=(40, 30), height=20),
    }[shape]()
    assert item.stroke_width == pytest.approx(0.8)
    item.stroke_width = 1.25
    parent.scale(1.2)
    twin = reopen(board)
    key = board.object_id(item)
    peer = twin.get(key)
    for obj in (item, peer):
        assert obj.stroke_width == pytest.approx(1.25)
        with pytest.raises(ValueError):
            obj.stroke_width = -1
        obj.scale(1.5)
        obj.stroke_width = 1.6
    assert twin.to_svg() == board.to_svg()
    for drawing in (board, twin):
        native = drawing.to_document().get(key)
        if shape == "divider":
            native = native.bonds[0]
        assert native.line_width == pytest.approx(2.88)
        drawing.unit = "mm"
        assert drawing.get(key).stroke_width == pytest.approx(1.6 * 25.4 / 72)
        assert reopen(drawing).get(key).stroke_width == pytest.approx(1.6)
