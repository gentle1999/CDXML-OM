"""A branch owns its controls. Live handles and caller-held input lists cannot alias it."""

from copy import copy, deepcopy
from dataclasses import replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BoundingBox, CDXMLDocument
from cdxml_om.canvas import (
    Atom,
    Canvas,
    Component,
    Drawing,
    EnergyProfile,
    Level,
    Paragraph,
    Span,
    Text,
)
from cdxml_om.canvas.adapters import Session
from cdxml_om.canvas.pens import DEFAULT_PEN
from cdxml_om.canvas.structure import AtomLabel, Condensed


def _scene(reopen=False):
    board = Canvas(unit="pt")
    page = board.add_page(width=280, height=220)
    group = page.group(at=(10, 8))
    group.text("AlphaBeta", at=(15, 20))
    molecule = page.molecule(at=(110, 40))
    molecule.bond(molecule.atom("O", at=(0, 0)), molecule.atom("C", at=(35, 0)))
    profile = page.energy_profile(at=(15, 155), width=24)
    profile.path(profile.level(at=(5, 35)), profile.level(at=(80, 5)))
    page.equilibrium_arrow(at=(110, 100), length=75).label("heat")
    if reopen:
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    return board


def _reject_copy(item):
    for clone in copy, deepcopy:
        with pytest.raises(TypeError, match="cannot copy live"):
            clone(item)


def _agree(board):
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("owner", ["page", "group", "molecule", "profile", "level", "arrow"])
def test_copies_cannot_append_to_the_original_via_an_unregistered_owner(owner, reopen):
    board = _scene(reopen)
    before = board.to_cdxml()
    page = board.pages[0]
    group, molecule, profile, arrow = page.children
    handle = {
        "page": page,
        "group": group,
        "molecule": molecule,
        "profile": profile,
        "level": profile.levels[0],
        "arrow": arrow,
    }[owner]
    _reject_copy(handle)
    assert board.to_cdxml() == before
    assert not page.units.changes.pending(page)
    _agree(board)


def test_live_views_keep_their_owning_canvas_and_distinct_native_branches():
    board = _scene()
    saved = board.layout()
    before = saved.to_cdxml()
    page = board.pages[0]
    group, molecule, profile, arrow = page.children
    label = group.children[0]
    ctx = board._session._ctx
    for handle in (
        board,
        board._session,
        page.units,
        page.units.changes,
        page.crossings,
        label,
        molecule.bonds[0],
        profile.paths[0],
        ctx.objects,
        ctx.read_captions(arrow),
    ):
        _reject_copy(handle)
    assert deepcopy(label.lettering) == label.lettering
    branch = Canvas.from_document(saved.to_document(), unit="pt")
    branch.pages[0].children[0].children[0].value = "new"
    assert branch.to_cdxml() != before
    assert saved.to_cdxml() == board.to_cdxml() == before


@pytest.mark.parametrize("reopen", [False, True])
def test_one_history_exclusively_owns_the_retained_projection(reopen):
    board = _scene(reopen)
    saved = board.layout()
    before = saved.to_cdxml()
    with pytest.raises(RuntimeError, match="already belongs to a session"):
        Session(board._session._ctx)
    board.find(Text)[0].value = "second"
    assert board.flush().to_cdxml() != before
    assert saved.to_cdxml() == before


@pytest.mark.parametrize("source", ["string", "file", "document"])
def test_only_an_existing_document_needs_a_branch_when_opening(source, tmp_path, monkeypatch):
    doc = _scene().to_document()
    original = doc.to_string()
    path = tmp_path / "source.cdxml"
    path.write_text(original, encoding="utf-8")
    copies = []
    original_copy = CDXMLDocument.copy

    def capture(document):
        copies.append(document)
        return original_copy(document)

    with monkeypatch.context() as patch:
        patch.setattr(CDXMLDocument, "copy", capture)
        if source == "document":
            board = Canvas.from_document(doc)
        elif source == "file":
            board = Canvas.from_file(path)
        else:
            board = Canvas.from_string(original)
        first = board.layout()
        board.find(Text)[0].value = "second"
        assert board.flush().to_cdxml() != original
        assert first.to_cdxml() == original
    assert copies == ([doc] if source == "document" else [])
    assert doc.to_string() == original


@pytest.mark.parametrize("action", ["geometry", "rollback", "frames"])
def test_standalone_drawing_owns_its_source_and_page_frames(action):
    board = Canvas(unit="pt")
    board.add_page(width=160, height=100).text("first", at=(45, 32))
    source = board.to_document()
    frames = [BoundingBox(0, 0, 160, 100)]
    if action == "rollback":
        source.begin()
        source.texts[0].geometry.translate(10, 20)
    view = Drawing(source, frames, revision=12)
    xml, svg = view.to_cdxml(), view.to_svg()
    assert xml == source.to_string()
    if action == "rollback":
        source.rollback()
    elif action == "geometry":
        source.texts[0].geometry.translate(30, 20)
    else:
        frames.clear()
    assert view.to_cdxml() == xml
    assert view.to_svg() == svg


@pytest.mark.parametrize("preview", [False, True])
def test_snapshot_copies_cannot_lose_their_source_after_detach_or_advance(preview):
    board = _scene()
    item = board.pages[0].children[0].children[0]
    before = board.layout()
    first = before.to_cdxml()
    if preview:
        board.begin()
    item.value = "private"
    next_view = board.flush()
    second = next_view.to_cdxml()
    assert first != second
    _reject_copy(next_view)
    if preview:
        board.rollback()
    else:
        item.value = "third"
        board.flush()
    next_view.detach()
    assert before.to_cdxml() == first
    assert next_view.to_cdxml() == second


def test_following_a_cloned_component_cannot_register_a_second_identity():
    board = Canvas.from_string(
        '<CDXML><page id="1"><graphic id="2" GraphicType="Oval" BoundingBox="2 3 8 9"/>'
        "</page></CDXML>"
    )
    (item,) = board.find(Component)
    _reject_copy(item)
    assert board.get(2) is item


@pytest.mark.parametrize("rollback", [False, True])
@pytest.mark.parametrize("field", ["spans", "wraps", "levels", "pens"])
def test_controls_capture_mutable_sequence_inputs_before_publication(field, rollback):
    board = _scene()
    page = board.pages[0]
    group, _, profile, _ = page.children
    text = group.children[0]
    if field == "spans":
        values = [Span("Alpha"), Span("Beta")]
        text.lettering = replace(text.lettering, spans=values)
        replacement = Span("other")
    elif field == "wraps":
        values = [5]
        text.lettering = replace(text.lettering, paragraph=Paragraph(wraps=values))
        replacement = 3
    else:
        first, second = profile.levels
        third = profile.level(at=(160, 55))
        if field == "levels":
            values = [second, third]
            profile.path_from_segments(values, "red", (DEFAULT_PEN,))
            replacement = first
        else:
            values = [DEFAULT_PEN]
            profile.path_from_segments((second, third), "red", values)
            replacement = replace(DEFAULT_PEN, line_cm=0.08)

    expected = tuple(values)
    before = board.to_cdxml()
    if rollback:
        board.begin()
    values[0] = replacement
    if rollback:
        board.rollback()
    actual = {
        "spans": text.lettering.spans,
        "wraps": text.lettering.paragraph.wraps,
        "levels": profile.paths[-1].levels,
        "pens": profile.paths[-1].pens,
    }[field]
    assert actual == expected
    assert not page.units.changes.pending(page)
    assert board.to_cdxml() == before
    _agree(board)


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("field", ["arms", "baseline", "offset", "sizes", "abbreviation"])
def test_nested_geometry_and_styles_own_their_values_after_rollback(field, warm):
    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=150)
    profile = page.energy_profile(width=24)
    profile.level(at=(50, 30))
    arrow = page.equilibrium_arrow(at=(120, 40), length=20)
    arrow.label("step", at=(4, -17))
    molecule = page.molecule()
    if warm:
        board.flush()

    if field == "arms":
        values = [DEFAULT_PEN, DEFAULT_PEN]
        level = Level.from_span(
            profile,
            at=(110, 110),
            start=(100, 110),
            end=(120, 110),
            zoom=1,
            color="black",
            precision=0.05,
            pens=values,
        )
        replacement = replace(DEFAULT_PEN, line_cm=0.07)
        stored = level.pens
    elif field == "baseline":
        values = [0.2, 0.5]
        label = arrow.labels[0]
        arrow.add_label(replace(label, placement=replace(label.placement, origin=values)))
        replacement = -0.6
        stored = arrow.labels[-1].placement.origin
    elif field == "abbreviation":
        values = [Span("One")]
        atom = Condensed(molecule, (27, 63), values)
        molecule.add_atom(atom)
        atom.contents.atom("N", at=(10, 50))
        replacement = Span("New")
        stored = atom.spans
    else:
        values = [0.1, 0.2] if field == "offset" else [0.3]
        label = AtomLabel(values, (0.3,)) if field == "offset" else AtomLabel((0.2, 0.3), values)
        atom = Atom(molecule, (45, 60), "O", "blue", "left", label=label)
        molecule.add_atom(atom)
        replacement = 0.5
        stored = (
            atom.label_geometry.offset_cm if field == "offset" else atom.label_geometry.sizes_cm
        )

    before = board.to_cdxml()
    expected = tuple(values)
    board.begin()
    values[0] = replacement
    board.rollback()
    assert stored == expected
    assert not page.units.changes.pending(page)
    assert board.to_cdxml() == before
    _agree(board)


@pytest.mark.parametrize("missing", ["profile", "level"])
@pytest.mark.parametrize("warm", [False, True])
def test_unregistered_level_cannot_remove_an_existing_caption(missing, warm):
    board = Canvas(unit="pt")
    page = board.add_page(width=220, height=160)
    caption = page.text("retain", at=(60, 70))
    profile = page.energy_profile(width=30)
    profile.level(at=(30, 90))
    if missing == "profile":
        unattached = EnergyProfile(page, (35, 80), 24).level(at=(15, 20))
    else:
        unattached = Level(profile, (50, 90), page.units.length(24), "green")
        # A subsequently created real level may occupy the same structural slot.
        profile.level(at=(90, 90))
    if warm:
        board.flush()
    with pytest.raises(ValueError, match="profile"):
        unattached.attach(caption)
    assert caption.parent is page and caption in page.children and not unattached.children
    assert caption in board.find(Text) and "retain" in board.to_cdxml()
    _agree(board)


@pytest.mark.parametrize("link", ["path", "follow"])
def test_a_parent_pointer_cannot_serve_as_a_registered_level(link):
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 200"><graphic id="2" GraphicType="Oval" '
        'BoundingBox="15 15 25 25"/></page></CDXML>',
        unit="pt",
    )
    profile = board.pages[0].energy_profile(width=26)
    a = profile.level(at=(30, 80))
    other = Level(profile, (90, 80), profile.units.length(26), "blue")
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="profile"):
        if link == "path":
            profile.path(a, other)
        else:
            board.get(2).follow(other)
    assert not profile.paths and board.to_cdxml() == before


@pytest.mark.parametrize("preview", ["late", "missing", "transaction", "cross-page"])
def test_follow_driver_can_be_inserted_later_but_must_exist_on_the_same_page(preview):
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 200"><graphic id="2" GraphicType="Oval" '
        'BoundingBox="15 15 25 25"/></page></CDXML>',
        unit="pt",
    )
    page = board.pages[0]
    marker = board.get(2)
    template = page.text("style", at=(40, 90))
    other = board.add_page(width=100, height=100).text("other", at=(12, 12))
    before = board.to_cdxml()
    driver = Text(page, (50, 25), template.lettering)
    if preview == "cross-page":
        with pytest.raises(ValueError, match="same page"):
            marker.follow(other)
        assert board.to_cdxml() == before
    if preview == "transaction":
        board.begin()
    marker.follow(driver)
    if preview in ("missing", "transaction"):
        with pytest.raises(ValueError, match="drawing surface"):
            board.flush()
        if preview == "transaction":
            assert not board.in_transaction and board.to_cdxml() == before
            marker.follow(driver)
    page.add(driver)
    driver.translate(3, 4)
    assert marker.page_position == pytest.approx((23, 24))
    _agree(board)
