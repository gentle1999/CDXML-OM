"""A component's native binding and logical edits survive all observation paths."""

from __future__ import annotations

from dataclasses import replace
from typing import get_args

import pytest
from tests.exports import marked_cdxml

from cdxml_om.canvas import (
    Atom,
    Bond,
    Canvas,
    Component,
    EnergyProfile,
    Group,
    Level,
    Molecule,
    Span,
    Text,
)
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.protocol import (
    definitions,
    drivers,
    followers,
    place,
    recover,
    revise,
)
from cdxml_om.canvas.changes import Control
from cdxml_om.canvas.drawing import Attachment, EquilibriumArrow, Item, Page, Route
from cdxml_om.canvas.structure import Condensed


def test_every_binding_is_compiled_from_its_bidirectional_declaration():
    assert set(definitions) == {*get_args(Item), Page, Level, Atom, Condensed}
    assert definitions[Page].header is not None
    assert definitions[Level].owner is EnergyProfile
    assert definitions[Atom].owner is definitions[Condensed].owner is Molecule
    assert definitions[Molecule].values == ((Bond, Control.LINKS),)
    assert definitions[EnergyProfile].values == ((Route, Control.LINKS),)
    assert definitions[EquilibriumArrow].values == ((Attachment, Control.LABELS),)
    for cls, spec in definitions.items():
        assert spec.primary
        assert spec.kind is cls
        if spec.owner is None and not spec.header:
            assert spec.create and spec.sources
        assert revise.dispatch(cls) is spec.update
        if spec.create:
            assert place.dispatch(cls) is spec.create
        for source in spec.sources:
            assert recover.dispatch(source.native) is not recover.dispatch(object)
        if spec.drivers:
            assert drivers.dispatch(cls) is spec.drivers
        if spec.followers:
            assert followers.dispatch(cls) is spec.followers
        if spec.frame:
            assert any(
                r.handler is spec.frame and Control.POSE in r.inputs for r in spec.update.rules
            )
    with pytest.raises(TypeError):
        definitions[Page] = None


@pytest.mark.parametrize("start", ["new", "preview", "reopen", "existing"])
def test_a_new_page_and_an_existing_empty_sheet_run_the_same_rules(start, monkeypatch):
    c = Canvas(unit="pt")
    page = c.add_page(width=300, height=160)
    if start == "preview":
        c.to_svg()
    if start == "reopen":
        c = Canvas.from_string(c.to_cdxml(), unit="pt")
        page = c.pages[0]
    if start == "existing":
        c = Canvas.from_string('<CDXML><page id="3" Width="300" Height="160"/></CDXML>', unit="pt")
        page = c.pages[0]
    calls = []
    real = edits.revise

    def trace(item, ctx, delta):
        calls.append((type(item), dict(delta.change.before)))
        real(item, ctx, delta)

    monkeypatch.setattr(edits, "revise", trace)
    line = page.line((12, 35), (45, 35))
    page.text("ABC", at=(100, 80))
    c.layout()
    assert calls == [(Page, {Control.CHILDREN: 0})]
    calls.clear()
    for i in range(100):
        line.end = (i + 45, 50)
    c.to_svg()
    assert [cls for cls, _ in calls] == [type(line)]
    assert set(calls[0][1]) == {Control.END}
    assert c.last_layout.controls == 1
    c.to_document()
    assert len(calls) == 1


def _shapes(group):
    return [
        group.text("X", at=(40, 20)),
        group.line((30, 25), (40, 37)),
        group.arc((31, 59), (120, 51), sweep=90),
        group.arrow((3, 1), (18, 28), sweep=35),
        group.stage_divider(at=(88, 120), height=60),
        group.equilibrium_arrow(at=(82, 14), length=37),
        group.rectangle(at=(10, 10), size=(80, 20), radius=3),
    ]


@pytest.mark.parametrize("history", ["direct", "preview", "reopen"])
@pytest.mark.parametrize("motion", ["scale", "turn", "combined"])
def test_cancelled_parent_motion_preserves_each_local_frame(history, motion):
    c = Canvas(unit="pt")
    group = c.add_page(width=480, height=360).group(at=(75, 90))
    parts = _shapes(group)
    if history == "preview":
        c.to_svg()
    if history == "reopen":
        c = Canvas.from_string(c.to_cdxml(), unit="pt")
        (group,) = c.find(Group)
        parts = group.children
    if motion != "turn":
        group.scale(2)
        for item in parts:
            item.scale(0.5)
    if motion != "scale":
        group.rotate(-30)
        for item in parts:
            item.rotate(30)
    loaded = Canvas.from_string(c.to_cdxml(), unit="pt")
    for item in parts:
        new = loaded.get(c.object_id(item))
        assert type(item) is type(new)
        assert new.local.zoom == pytest.approx(item.local.zoom)
        # A point different from the origin checks both axes, even at 0/360 degrees.
        assert new.to_page((17, 9)) == pytest.approx(item.to_page((17, 9)), abs=1e-6)
        assert new.page_position == pytest.approx(item.page_position, abs=1e-6)
        new.scale(1.3, origin=(20, 35))
        item.scale(1.3, origin=(20, 35))
        assert new.page_position == pytest.approx(item.page_position, abs=1e-6)


@pytest.mark.parametrize("italic", [False, True])
@pytest.mark.parametrize(
    "parts",
    [
        (Span("A"), Span("B", italic=True)),
        (Span("A", italic=True),),
        (Span("AΔBγ", italic=True), Span("X", color="blue")),
        (Span("ΔΔ"), Span("β", color="red"), Span("C")),
    ],
)
def test_native_face_and_symbol_splitting_keep_the_logical_override(italic, parts):
    c = Canvas(unit="pt")
    title = c.add_page(width=300, height=160).text(*parts, italic=italic, color="blue", at=(20, 60))
    loaded = Canvas.from_document(c.to_document(), unit="pt")
    saved = loaded.get(c.object_id(title))
    assert saved.lettering.spans == parts
    assert saved.lettering.italic is italic
    for label in (title, saved):
        label.lettering = replace(label.lettering, italic=not italic)
        label.value += "Δ!"
    assert c.to_svg() == loaded.to_svg()
    new = Canvas.from_string(loaded.to_cdxml(), unit="pt").get(c.object_id(title))
    assert new.lettering.spans == title.lettering.spans
    assert new.lettering.italic is not italic


@pytest.mark.parametrize("marker", ["plain 0", "italic 1i", "plain 3", "plain 2", "bad 2c"])
def test_ambiguous_or_outdated_run_hints_are_ignored(marker):
    source = (
        '<CDXML><page><t id="1" p="10 22"><s>A</s><s face="2">B</s>'
        f'<annotation Keyword="cdxml-om.lettering" Content="{marker}"/></t></page></CDXML>'
    )
    c = Canvas.from_string(source)
    (text,) = c.find(Text)
    assert text.lettering.spans == (Span("A"), Span("B", italic=True))
    assert not text.lettering.italic
    assert c.to_cdxml() == marked_cdxml(source)


@pytest.mark.parametrize(
    ("marker", "expected_spans", "global_bold"),
    [
        ("plain 2", (Span("A"), Span("B")), True),
        ("bold 2", (Span("AB"),), True),
        ("plain 2b", (Span("AB", bold=True),), False),
    ],
)
def test_grouping_must_agree_with_the_native_bold_faces(marker, expected_spans, global_bold):
    source = (
        '<CDXML><page><t id="1" p="10 22"><s face="1">A</s><s face="1">B</s>'
        f'<annotation Keyword="cdxml-om.lettering" Content="{marker}"/></t></page></CDXML>'
    )
    canvas = Canvas.from_string(source)
    (text,) = canvas.find(Text)
    assert text.lettering.spans == expected_spans
    assert text.lettering.bold is global_bold
    assert canvas.to_cdxml() == marked_cdxml(source)


def test_reading_a_journal_cannot_lose_an_edit_or_change_the_snapshot_identity():
    c = Canvas(unit="pt")
    page = c.add_page(width=100, height=100)
    text = page.text("A", at=(10, 20))
    snapshot = c.layout()
    text.translate(7, 3)
    pending = page.units.changes.pending(page)
    with pytest.raises(AttributeError):
        pending.clear()
    with pytest.raises(TypeError):
        pending[text].before[Control.POSE] = None
    with pytest.raises(AttributeError):
        snapshot.revision = 999
    for key in ("definition", "sheet", "depth"):
        with pytest.raises(AttributeError):
            setattr(text, key, page)
    assert c.layout().revision == snapshot.revision + 1
    assert c.to_document().get(c.object_id(text)).position.x == 17
    assert snapshot.to_document().get(c.object_id(text)).position.x == 10


_GROUP_SOURCE = (
    '<CDXML LineWidth="1.25"><page id="1" Width="350" Height="240">'
    '<group id="2"><group id="3">'
    '<graphic GraphicType="Line" id="4" BoundingBox="80 30 20 30" LineWidth="2.75"/>'
    '</group></group><group id="5">'
    '<graphic GraphicType="Line" id="6" BoundingBox="100 30 110 40"/>'
    "</group></page></CDXML>"
)


@pytest.mark.parametrize("origin", ["center", "zero"])
@pytest.mark.parametrize("mutation", ["append", "move", "resize", "nested"])
def test_editing_an_imported_group_pins_only_its_inferred_ancestor_frames(origin, mutation):
    source = _GROUP_SOURCE
    if origin == "zero":
        source = source.replace("80 30 20 30", "30 0 -30 0")
    c = Canvas.from_string(source, unit="pt")
    assert c.to_cdxml() == marked_cdxml(source)
    child = c.get(3)
    if mutation == "append":
        child.text("label", at=(110, 100), size=12)
    elif mutation == "move":
        c.get(4).translate(1, 10)
    elif mutation == "resize":
        c.get(4).end = (96, 42)
    else:
        child.rotate(20)
        child.translate(23, 4)
    loaded = Canvas.from_string(c.to_cdxml(), unit="pt")
    for group_id in (2, 3):
        live = c.get(group_id)
        saved = loaded.get(group_id)
        assert saved.position == pytest.approx(live.position)
        a = live.line((5, 5), (35, 5))
        b = saved.line((5, 5), (35, 5))
        assert b.page_position == pytest.approx(a.page_position)
        assert loaded.to_document().get(loaded.object_id(b)).line_width == pytest.approx(1.25)
    doc = loaded.to_document()
    assert doc.get(4).line_width == 2.75
    assert not doc.get(5).annotations


def test_only_paint_does_not_require_an_origin_annotation():
    c = Canvas.from_string(_GROUP_SOURCE)
    c.get(4).color = "red"
    assert "local-cm" not in c.to_cdxml()


@pytest.mark.parametrize("symbol", ["Cl", "tBu"])
@pytest.mark.parametrize("quadrant", [0, 90, 180, 270])
@pytest.mark.parametrize("offset", [-0.001, 0, 0.001])
def test_attachment_direction_at_a_diagonal_is_stable_across_local_turns(symbol, quadrant, offset):
    angle = quadrant + 45 + offset

    def draw(mode):
        c = Canvas(unit="pt")
        g = c.add_page(width=400, height=400).group(at=(60, 70))
        m = g.molecule(at=(20, 30))
        a = m.atom(symbol, at=(30, 10))
        b = m.atom("C", at=(80, 10))
        bond = m.bond(a, b)
        g.rotate(8)
        if mode == "reopen":
            c = Canvas.from_string(c.to_cdxml(), unit="pt")
            (m,) = c.find(Molecule)
            (bond,) = m.bonds
        elif mode == "preview":
            c.to_svg()
        m.rotate(angle - 8)
        edge = c.to_document().get(c.object_id(bond))
        node = edge.begin
        return edge.begin_attach, node.texts[0].position.x - node.position.x

    attach, prefix = draw("direct")
    if symbol == "Cl":
        right = (quadrant == 0 and offset < 0) or (quadrant == 270 and offset > 0)
        assert attach == (1 if right else None)
    else:
        vertical = offset < 0 if quadrant in (90, 270) else offset > 0
        assert (prefix > -3) == vertical
    for history in ("preview", "reopen"):
        after, x = draw(history)
        assert after == attach
        assert x == pytest.approx(prefix, abs=0.011)


def test_retained_components_require_their_original_surface():
    original = (
        '<CDXML><page id="1"><graphic id="2" GraphicType="Rectangle" '
        'RectangleType="RoundEdge" CornerRadius="-3" BoundingBox="10 20 40 22"/>'
        '</page><page id="3"/></CDXML>'
    )
    canvas = Canvas.from_string(original)
    handle = canvas.get(2)
    assert isinstance(handle, Component)
    ctx = canvas._session._ctx
    before = canvas.to_cdxml()
    place(handle, ctx, ctx.doc.pages[0])
    with pytest.raises(ValueError, match="existing native component"):
        place(handle, ctx, ctx.doc.pages[1])
    synthetic = Component(canvas.pages[0], (1, 2), handle.kind)
    with pytest.raises(ValueError, match="existing native component"):
        place(synthetic, ctx, ctx.doc.pages[0])
    assert canvas.to_cdxml() == before
