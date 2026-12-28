"""Graph ownership covers implicit labels, nested identities and painted rails."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BondDisplay, ObjectDeletionError
from cdxml_om.canvas import Canvas, EnergyProfile, Level, Molecule
from cdxml_om.canvas.adapters.roles import Relations


def test_protected_definition_rolls_back_an_earlier_replacement_and_all_its_aliases():
    canvas = Canvas(unit="pt")
    graph = canvas.add_page(width=240, height=120).molecule()
    first = graph.atom("tBu", at=(40, 50))
    second = graph.atom("Ph", at=(120, 50))
    graph.bond(first, second)
    doc = canvas.to_document()
    a, b = (doc.get(canvas.object_id(atom)) for atom in (first, second))
    fragment = b.fragments[0]
    targets = (fragment, fragment.bonds[2], fragment.nodes[-1])
    for target in targets:
        ref = doc.pages[0].texts.create(position=(15, 20), superseded_by=target)
        ref.runs.create(content="external")
    assert not doc.validate().errors
    source = doc.to_string()
    board = Canvas.from_document(doc, unit="pt")
    snapshot = board.layout()
    left, right = board.get(a.id), board.get(b.id)
    left.symbol = "O"
    right.symbol = "iPr"
    for _ in range(2):
        with pytest.raises(ObjectDeletionError) as err:
            board.layout()
        assert {ref.target_id for ref in err.value.references} == {t.id for t in targets}
        assert board.get(a.texts[0].id) is left
        assert board.get(b.texts[0].id) is right
        assert snapshot.to_cdxml() == source
    right.symbol = "Ph"
    result = board.to_document()
    assert not result.validate().errors
    assert board.get(a.texts[0].id) is None
    assert board.get(result.get(a.id).texts[0].id) is left
    assert board.get(b.texts[0].id) is right
    assert all(result.get(target.id) is not None for target in targets)
    assert doc.to_string() == snapshot.to_cdxml() == source


@pytest.mark.parametrize("initial", ["C", "O", "iPr"])
@pytest.mark.parametrize("terminal", [True, False])
def test_substitution_and_scale_share_the_effective_implicit_size(initial, terminal):
    def result(history):
        c = Canvas.from_string(
            '<CDXML LabelSize="14" ShowTerminalCarbonLabels="yes">'
            '<page id="1" Width="300" Height="240"/></CDXML>',
            unit="pt",
        )
        graph = c.pages[0].molecule(at=(100, 80))
        atom = graph.atom(initial, at=(0, 0))
        if terminal:
            graph.bond(atom, graph.atom("C", at=(45, 0)))
        if history != "direct":
            c = Canvas.from_document(c.to_document(), unit="pt")
            (graph,) = c.find(Molecule)
            atom = graph.atoms[0]
        graph.scale(1.5)
        if history == "after":
            c.to_svg()
        atom.symbol = "C"
        native = c.to_document().get(c.object_id(atom))
        assert native.label_size == pytest.approx(21)
        assert not native.texts
        assert Canvas.from_string(c.to_cdxml()).to_svg() == c.to_svg()
        # A published label or abbreviation reserves IDs before the bond.
        return svg_without_cdxml_ids(c.to_svg())

    assert result("direct") == result("before") == result("after")


@pytest.mark.parametrize(
    ("initial", "final", "connect"),
    [
        ("O", "C", False),
        ("iPr", "C", False),
        ("C", "O", False),
        ("C", "C", True),
        ("C", "Ph", True),
    ],
)
@pytest.mark.parametrize("nested", [False, True])
def test_scaled_label_retirement_after_a_preview_leaves_only_the_final_size(
    initial, final, connect, nested
):
    def render(history):
        canvas = Canvas(unit="pt")
        group = canvas.add_page(width=300, height=200).group(at=(5, 15))
        outer = group.molecule(at=(20, 50))
        graph = outer.condensed("R", at=(10, 20)) if nested else outer
        atom = graph.atom(initial, at=(30, 60))
        if history != "direct":
            canvas.to_svg()
        group.scale(1.2)
        graph.scale(1.25)
        graph.rotate(43)
        atom.scale(0.7)
        if history == "preview":
            canvas.to_svg()
        elif history == "reload":
            key = canvas.object_id(atom)
            canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
            atom = canvas.get(key)
            graph = atom.molecule
        if connect:
            graph.bond(atom, graph.atom("C", at=(100, 65)))
        atom.symbol = final
        atom.color = "blue"
        result = canvas.to_document()
        assert not result.validate().errors
        node = result.get(canvas.object_id(atom))
        size = 8.75 if nested else 10.5
        assert node.label_size == (size if final == "C" and not connect else None)
        assert Canvas.from_document(result).to_svg() == canvas.to_svg()
        return svg_without_cdxml_ids(canvas.to_svg())

    assert render("direct") == render("preview") == render("reload")


@pytest.mark.parametrize(("symbol", "size"), [("C", 16), ("O", 15)])
def test_connecting_a_carbon_retains_its_custom_native_label_size(symbol, size):
    canvas = Canvas(unit="pt")
    graph = canvas.add_page(width=180, height=140).molecule()
    atom = graph.atom(symbol, at=(30, 40))
    atom.scale(1.5)
    doc = canvas.to_document()
    key = canvas.object_id(atom)
    doc.get(key).label_size = size
    opened = Canvas.from_document(doc, unit="pt")
    atom = opened.get(key)
    atom.molecule.bond(atom, atom.molecule.atom("C", at=(80, 40)))
    atom.symbol = "C"
    assert opened.to_document().get(key).label_size == size


def _profile(*, second_color=2, midpoint=39.99, hints=""):
    return Canvas.from_string(
        '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="0" b="1"/>'
        '</colortable><page id="90" Width="600" Height="450"><group id="30">'
        '<fragment id="20"><n id="1" p="20 40"/>'
        f'<n id="2" p="{midpoint} 40" color="3">{hints}</n><n id="3" p="60 40"/>'
        '<n id="4" p="150 100"/><n id="5" p="170 100"/><n id="6" p="190 100"/>'
        f'<b id="12" B="3" E="2" Display="Bold" color="{second_color}"/>'
        '<b id="11" B="2" E="1" Display="Bold" color="2"/>'
        '<b id="15" B="4" E="3" color="3"/>'
        '<b id="14" B="6" E="5" Display="Bold"/><b id="13" B="5" E="4" Display="Bold"/>'
        '</fragment></group><fragment id="25"><n id="7" p="125 80"/><n id="8" p="145 80"/>'
        '<b id="16" B="7" E="8" color="3" SupersededBy="2"/></fragment>'
        "</page></CDXML>",
        unit="pt",
    )


@pytest.mark.parametrize("swap", [(), (11,), (13,), (11, 13)])
@pytest.mark.parametrize("existing_start", [None, 1, 4])
def test_fragment_role_alone_cannot_reverse_a_path_after_reordering_bonds(swap, existing_start):
    doc = _profile().to_document()
    doc.get(20).annotations.create(keyword="cdxml-om.role", content="energy-profile")
    if existing_start is not None:
        doc.get(existing_start).annotations.create(keyword="cdxml-om.role", content="level-start")
    fragment = doc.get(20).raw_element
    for key in swap:
        fragment.insert(fragment.index(doc.get(key + 1).raw_element), doc.get(key).raw_element)
    doc.reindex()
    source = doc.to_string()

    board = Canvas.from_string(source, unit="pt")
    first, last = board.get(2), board.get(5)
    assert board.get(20).paths[0].levels == (first, last)
    assert first.world.angle == last.world.angle == 0
    assert board.to_cdxml() == source

    board.begin()
    first.rotate(190)
    preview = board.flush()
    assert preview.to_cdxml().count("level-start") == 2
    board.rollback()
    assert board.to_cdxml() == source
    assert first.world.angle == 0

    first.rotate(190)
    after = board.to_cdxml()
    assert after.count("level-start") == 2
    reopened = Canvas.from_string(after, unit="pt")
    assert reopened.get(2).world.angle == pytest.approx(190)
    assert reopened.get(20).paths[0].levels == (reopened.get(2), reopened.get(5))
    assert board.to_svg() == reopened.to_svg()


@pytest.mark.parametrize("scope", [2, 20, 30])
def test_reversed_halves_keep_their_roles_on_nested_scale_and_the_next_path(scope):
    board = _profile()
    level = board.get(2)
    assert isinstance(level, Level)
    owner = board.get(scope)
    owner.scale(2)
    board.to_svg()
    owner.scale(4)
    level.rotate(190)
    reopened = Canvas.from_document(board.to_document(), unit="pt")
    assert reopened.to_svg() == board.to_svg()
    for canvas in (board, reopened):
        profile = canvas.get(20)
        assert isinstance(profile, EnergyProfile)
        first, last = profile.levels
        assert profile.paths[0].levels == (first, last)
        assert all(canvas.get(i) is first for i in (1, 2, 3, 11, 12))
        assert first.width == pytest.approx(40)
        profile.path(last, first)
        doc = canvas.to_document()
        edge = doc.get(20).bonds[-1]
        assert (edge.begin.id, edge.end.id) == (6, 1)
        assert doc.get(16).line_width is None
        assert not doc.validate().errors
    assert reopened.to_svg() == board.to_svg()


def test_a_scale_on_an_unmarked_carbon_chain_cannot_relax_profile_recognition():
    hints = '<annotation Keyword="cdxml-om.scale" Content="50"/>'
    board = _profile(midpoint=39.97, hints=hints)
    assert isinstance(board.get(20), Molecule)
    assert not board.find(Level)


@pytest.mark.parametrize("action", ["translate", "rotate", "scale"])
def test_attaching_a_caption_pins_the_profile_for_a_native_transform(action):
    board = _profile()
    caption = board.get(2).text("A", at=(0, -15))
    profile = board.get(20)
    native = board.to_document()
    geometry = native.get(20).geometry
    if action == "translate":
        geometry.translate(5, 3)
        profile.translate(5, 3)
    elif action == "rotate":
        geometry.rotate(35, origin=profile.page_position)
        profile.rotate(35)
    else:
        geometry.scale(4, origin=profile.page_position)
        profile.scale(4)
    branch = Canvas.from_document(native, unit="pt")
    retained = branch.get(board.object_id(caption))
    assert retained.parent is branch.get(2)
    assert retained.page_position == pytest.approx(caption.page_position)
    assert board.to_svg() == branch.to_svg()
    for canvas in (board, branch):
        item = canvas.get(20)
        item.path(item.levels[-1], item.level(at=(180, 75)), color="blue")
    assert board.to_svg() == branch.to_svg()


@pytest.mark.parametrize("history", ["direct", "preview", "reload"])
def test_resizing_a_rounded_span_keeps_the_independent_anchor_and_both_handles(history):
    board = _profile()
    level = board.get(2)
    width = level.width
    level.width = 55
    if history == "reload":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        level = board.get(2)
    elif history == "preview":
        board.to_svg()
    level.width = width
    level.translate(5, 0)
    doc = board.to_document()
    assert [doc.get(key).position.x for key in (1, 2, 3)] == pytest.approx([25, 44.99, 65])
    level.rotate(90)
    level.scale(2)
    level.width = 60
    doc = board.to_document()
    assert [doc.get(key).position.y for key in (1, 2, 3)] == pytest.approx([-19.98, 40, 100.02])
    assert Canvas.from_document(doc).to_svg() == board.to_svg()


def test_a_superseded_bond_cannot_move_a_terminal_prefix_or_suppress_an_implicit_label():
    def draw(preview):
        board = _profile()
        graph = board.get(25)
        board.get(8).symbol = "iPr"
        if preview:
            board.to_svg()
        graph.rotate(90)
        graph.scale(2)
        native = board.to_document()
        assert native.get(7).label_size == pytest.approx(20)
        assert native.get(16).superseded_by is native.get(2)
        return board.to_svg()

    assert draw(False) == draw(True)


@pytest.mark.parametrize("width", [0.01, 0.02])
def test_a_span_narrower_than_the_source_precision_stays_invertible(width):
    board = _profile()
    board.get(2).width = width
    native = board.to_document()
    left, middle, right = (native.get(key).position.x for key in (1, 2, 3))
    assert left < middle < right
    assert right - left == pytest.approx(width)
    opened = Canvas.from_document(native, unit="pt")
    assert isinstance(opened.get(2), Level)
    opened.get(2).width = 40
    graph = opened.to_document()
    assert [graph.get(key).position.x for key in (1, 2, 3)] == pytest.approx([20, 39.99, 60])


def _unequal_arms(midpoint=(32, 40)):
    board = _profile(midpoint=40)
    caption = board.get(2).text("A", at=(0, -15))
    doc = board.to_document()
    doc.get(2).position = midpoint
    return doc, board.object_id(caption)


@pytest.mark.parametrize("history", ["preview", "string", "document"])
@pytest.mark.parametrize("rise", [0, 1])
def test_marked_unequal_arms_keep_their_proportions_and_caption_at_every_width(history, rise):
    doc, caption = _unequal_arms((32, 40 + rise))
    source = doc.to_string()
    board = Canvas.from_document(doc, unit="pt")
    assert board.to_cdxml() == source
    origin = board.get(caption).position
    for width in (80, 0.01, 30, 0.005, 40):
        board.get(30).rotate(13.5)
        board.get(20).scale(1.02)
        level = board.get(2)
        level.width = width
        level.rotate(47)
        level.scale(1.125)
        level.translate(1, -2)
        saved = board.to_document()
        assert not saved.validate().errors
        if width == 80:
            assert "cdxml-om.proportional-arms" not in saved.to_string()
        if width < 0.02:
            assert saved.to_string().count("cdxml-om.proportional-arms") == 1
        if history == "document":
            board = Canvas.from_document(saved, unit="pt")
        elif history == "string":
            board = Canvas.from_string(saved.to_string(), unit="pt")
        else:
            board.to_svg()
        level = board.get(2)
        assert isinstance(level, Level)
        assert level.width == pytest.approx(width)
        assert board.get(caption).parent is level
        assert board.get(caption).position == pytest.approx(origin, abs=1e-6)
        assert board.get(20).paths[0].levels == (level, board.get(5))
        assert board.get(15) is board.get(20)
        assert {saved.get(15).begin.id, saved.get(15).end.id} == {3, 4}
        for key, fraction in ((1, -0.3), (3, 0.7)):
            p = saved.get(key).position
            expected = level.to_page((width * fraction, -width * rise / 40))
            assert (p.x, p.y) == pytest.approx(expected, abs=1e-6)
    assert doc.to_string() == source


@pytest.mark.parametrize(
    "defect",
    [
        "no-role",
        "no-start",
        "two-starts",
        "duplicate-start",
        "role-on-center",
        "bad-mode",
        "duplicate-mode",
    ],
)
def test_conflicting_or_untrusted_hints_cannot_authorize_unequal_arms(defect):
    doc, caption = _unequal_arms()
    if defect == "no-role":
        doc.delete(next(a for a in doc.get(20).annotations if a.keyword == "cdxml-om.role"))
    elif defect == "no-start":
        doc.delete(doc.get(1).annotations[0])
    elif defect in ("two-starts", "duplicate-start", "role-on-center"):
        key = {"two-starts": 3, "duplicate-start": 1, "role-on-center": 2}[defect]
        doc.get(key).annotations.create(keyword="cdxml-om.role", content="level-start")
    else:
        key = "cdxml-om.proportional-arms"
        doc.get(2).annotations.create(
            keyword=key, content="yes" if defect == "duplicate-mode" else "true?"
        )
        if defect == "duplicate-mode":
            doc.get(2).annotations.create(keyword=key, content="yes")
    source = doc.to_string()
    board = Canvas.from_string(source)
    assert isinstance(board.get(20), Molecule)
    assert board.get(caption).parent is board.get(30)
    assert board.to_cdxml() == source


@pytest.mark.parametrize("center", [(20, 40), (60, 40), (61, 40), (40, 70)])
def test_proportional_hint_cannot_restore_a_degenerate_or_folded_level(center):
    doc, _ = _unequal_arms(center)
    doc.get(2).annotations.create(keyword="cdxml-om.proportional-arms", content="yes")
    assert isinstance(Canvas.from_document(doc).get(20), Molecule)


def test_rejected_resize_rolls_back_the_new_arm_marker_and_retries_once(monkeypatch):
    doc, caption = _unequal_arms()
    board = Canvas.from_document(doc, unit="pt")
    first = board.layout()
    baseline = first.to_cdxml()
    level = board.get(2)
    level.width = 0.01
    finish = Relations.finish

    def reject(relations):
        finish(relations)
        raise RuntimeError("reject the narrowed span")

    with monkeypatch.context() as hooks:
        hooks.setattr(Relations, "finish", reject)
        with pytest.raises(RuntimeError, match="narrowed span"):
            board.layout()
        assert first.to_cdxml() == baseline
    saved = board.to_cdxml()
    assert saved.count("cdxml-om.proportional-arms") == 1
    opened = Canvas.from_string(saved, unit="pt")
    assert opened.get(caption).parent is opened.get(2)
    opened.get(2).width = 40
    complete = opened.to_document()
    assert [complete.get(i).position.x for i in (1, 2, 3)] == pytest.approx([20, 32, 60])


@pytest.mark.parametrize(("second_color", "expected"), [(2, (255, 0, 0)), (3, (0, 0, 255))])
def test_mixed_rail_changes_only_on_explicit_assignment_and_only_once(second_color, expected):
    board = _profile(second_color=second_color)
    first = board.get(2)
    assert first.color == expected
    first.translate(0, 5)
    colors = (1, 2, 3, 11, 12)
    before = board.to_document()
    assert tuple(before.get(key).color for key in colors) == (None, 3, None, 2, second_color)
    first.color = first.color
    saved = board.to_document()
    assert board.last_layout.controls == 1
    assert {saved.get(key).color for key in colors} == {second_color}
    assert saved.get(15).color == saved.get(16).color == 3
    first.color = first.color
    assert board.to_cdxml() == saved.to_string()
    assert board.last_layout.controls == 0


def test_rejected_mixed_color_edit_keeps_the_original_aliases_and_assignment_intent():
    board = _profile(second_color=3)
    snapshot = board.layout()
    original = snapshot.to_cdxml()
    first = board.get(2)
    first.color = first.color
    board.get(8).symbol = "invalid"
    with pytest.raises(ValueError, match="unrecognized"):
        board.layout()
    assert snapshot.to_cdxml() == original
    assert board.get(11) is board.get(12) is first
    board.get(8).symbol = "C"
    result = board.to_document()
    assert result.get(11).color == result.get(12).color == 3
    assert not result.get(20).annotations
    assert not result.get(30).annotations


def test_duplicate_paths_have_independent_segments_and_rollback_together(monkeypatch):
    board = _profile()
    profile = board.get(20)
    first, last = profile.levels
    snapshot = board.layout()
    source = snapshot.to_cdxml()
    ctx = board._session._ctx
    existing = dict(ctx.routes)
    aliases = dict(ctx.logical)
    profile.path(first, last, color="blue")
    profile.path(first, last, color="blue")
    assert len(set(profile.paths)) == 3
    finish = Relations.finish

    def reject(relations):
        finish(relations)
        assert len(ctx.routes) == 3
        raise RuntimeError("reject after path binding")

    with monkeypatch.context() as hooks:
        hooks.setattr(Relations, "finish", reject)
        with pytest.raises(RuntimeError, match="path binding"):
            board.to_cdxml()
    assert ctx.routes == existing
    assert ctx.logical == aliases
    assert snapshot.to_cdxml() == source

    saved = board.to_document()
    expected = tuple(b.id for b in saved.get(20).bonds if b.display is BondDisplay.SOLID)
    assert len(expected) == 3
    for canvas in (board, Canvas.from_document(saved)):
        item = canvas.get(20)
        routes = canvas._session._ctx.routes
        assert tuple(routes[path][0].id for path in item.paths) == expected
        assert all(path.levels == item.levels and path.color == (0, 0, 255) for path in item.paths)
        assert all(canvas.get(key) is item for key in expected)


@pytest.mark.parametrize(("order", "prefix"), [("1 0", ((5, 2), (2, 5))), ("0 0", ((2, 5, 2),))])
def test_first_and_later_path_appends_use_the_recovered_segments(order, prefix):
    board = _profile()
    profile = board.get(20)
    profile.path(*reversed(profile.levels), color="blue")
    doc = board.to_document()
    doc.get(20).annotations.create(keyword="cdxml-om.path-order", content=order)
    loaded = Canvas.from_document(doc)
    profile = loaded.get(20)

    def paths(canvas):
        return tuple(
            tuple(canvas.object_id(level) for level in route.levels)
            for route in canvas.get(20).paths
        )

    assert paths(loaded) == prefix
    profile.path(*profile.levels, color="blue")
    loaded.to_svg()
    profile.path(*reversed(profile.levels), color="blue")
    saved = loaded.to_document()
    expected = (*prefix, (2, 5), (5, 2))
    assert paths(loaded) == paths(Canvas.from_document(saved)) == expected
    assert [b.id for b in saved.get(20).bonds[:-2]] == [b.id for b in doc.get(20).bonds]


def test_appending_graph_members_does_not_copy_any_complete_collection(monkeypatch):
    board = Canvas(unit="pt")
    page = board.add_page(width=500, height=300)
    molecule = page.molecule()
    atom = molecule.atom("N", at=(25, 20))
    molecule.bond(molecule.atom("C", at=(5, 20)), atom)
    profile = page.energy_profile(width=20)
    level = profile.level(at=(90, 80))
    profile.path(profile.level(at=(40, 100)), level)
    board.to_svg()

    def complete(_):
        raise AssertionError("copying all existing members to append one")

    with monkeypatch.context() as hooks:
        for kind, fields in ((EnergyProfile, ("levels", "paths")), (Molecule, ("atoms", "bonds"))):
            for field in fields:
                hooks.setattr(kind, field, property(complete))
        molecule.bond(atom, molecule.atom("O", at=(70, 20)))
        profile.path(level, profile.level(at=(140, 110)))
        result = board.to_document()
    assert not result.validate().errors
    assert len(result.get(board.object_id(molecule)).bonds) == 2
    assert len(result.get(board.object_id(profile)).bonds) == 8
