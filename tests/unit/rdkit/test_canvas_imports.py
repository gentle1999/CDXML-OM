"""Real RDKit graphs through public canvas creation, publication and re-import."""

from __future__ import annotations

import sys
from math import dist
from statistics import median

import pytest
from examples.rdkit_drawing.draw import TEMPLATE, build, main
from lxml import etree
from tests.unit.canvas.cds_data import stationery
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import Bond as NativeBond
from cdxml_om import BondOrder, CDXMLDocument, Fragment, Node, ReactionStep
from cdxml_om import Text as NativeText
from cdxml_om.canvas import (
    Atom,
    BondKind,
    BondStyle,
    Canvas,
    Group,
    Molecule,
    Reaction,
    StyleSheet,
    Unit,
)

chem = pytest.importorskip("rdkit.Chem")
reactions = pytest.importorskip("rdkit.Chem.rdChemReactions")
depictor = pytest.importorskip("rdkit.Chem.rdDepictor")
MAPPED = "[CH3:4][C:8](=[O:11])[OH:3].[CH3:5][OH:6]>O>[CH3:4][C:8](=[O:11])[O:6][CH3:5].[OH2:3]"


def _check(board):
    drawing = board.flush()
    document = drawing.to_document()
    assert not document.validate().errors
    reference = ink(drawing.to_svg())
    assert ink(board.rebuild().to_svg()) == reference
    reopened = Canvas.from_string(drawing.to_cdxml(), unit=board.unit)
    assert ink(reopened.to_svg()) == reference
    assert ink(reopened.rebuild().to_svg()) == reference
    assert board.flush() is drawing
    return reopened


def _median(molecule):
    return median(
        dist(bond.start.to_page((0, 0)), bond.end.to_page((0, 0))) for bond in molecule.bonds
    )


@pytest.mark.parametrize(
    "smiles",
    [
        "CCO",
        "O=C(O)c1ccccn1",
        "c1cc[nH]c1",
        "C#N",
        "C[N+](C)(C)C",
        "[Na+].[Cl-]",
        "[2H]O[2H]",
        "[13CH3][C@H](O)C(=O)[O-]",
        "N[C@@H](C)C(=O)O",
        "F/C=C/F",
        "F/C=C\\F",
        "[CH3]",
        "[OH-]",
        "[NH4+]",
        "O",
    ],
)
def test_source_graph_is_not_changed_and_the_drawing_round_trips(smiles):
    source = chem.MolFromSmiles(smiles)
    frozen = source.ToBinary()
    board = Canvas(stylesheet=StyleSheet.from_file(TEMPLATE))
    page = board.add_page(width=16, height=8)
    result = page.molecule_from_rdkit(source, at=(8, 4))
    assert source.ToBinary() == frozen and not source.GetNumConformers()
    assert isinstance(result, Molecule) and result.parent is page
    assert tuple(atom.spec.element for atom in result.atoms) == tuple(
        atom.GetAtomicNum() for atom in source.GetAtoms()
    )
    assert len(result.bonds) == source.GetNumBonds()
    assert board.object_id(result) is None
    _check(board)
    native = board.to_document()
    assert all(node.color is None for node in native.find(Node))
    assert all(bond.color is None and bond.line_width is None for bond in native.find(NativeBond))
    (recovered,) = chem.MolsFromCDXML(board.to_cdxml())
    assert chem.MolToSmiles(recovered) == chem.MolToSmiles(source)
    assert board.get(board.object_id(result)) is result
    assert source.ToBinary() == frozen
    if "@" in smiles:
        assert any(b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE) for b in result.bonds)
    if smiles in ("O", "[CH3]"):
        assert "".join(etree.fromstring(board.to_svg().encode()).itertext()) == (
            "H2O" if smiles == "O" else "CH3•"
        )


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("unit", list(Unit))
def test_2d_conformer_at_local_coordinates_inherits_the_sheet(imported, unit):
    template = StyleSheet.from_file(TEMPLATE)
    if imported:
        board = Canvas.from_file(TEMPLATE, unit=unit)
        page = board.pages[0]
    else:
        board = Canvas(stylesheet=template, unit=unit)
        page = board.add_page(width=Unit.PT.convert(540, unit), height=Unit.PT.convert(270, unit))
    assert board.stylesheet == template
    step = template.bond_length_in(unit)
    group = page.group(at=(step * 4, step * 5))
    group.rotate(90)
    group.scale(1.25)
    source = chem.MolFromSmiles("CCO")
    coordinates = chem.Conformer(3)
    coordinates.Set3D(False)
    coordinates.SetId(11)
    for i, xyz in enumerate(((9, -2, 7), (12, -2, 7), (12, 1, 7))):
        coordinates.SetAtomPosition(i, xyz)
    source.AddConformer(coordinates, assignId=False)
    original = source.ToBinary()
    pos = (2 * step, -3 * step)
    drawn = group.molecule_from_rdkit(source, at=pos, conformer=11)
    assert drawn.position == pytest.approx(pos)
    for atom, expected in zip(drawn.atoms, ((-1, 1), (1, 1), (1, -1)), strict=True):
        assert atom.position == pytest.approx(tuple(direction * step / 2 for direction in expected))
    assert _median(drawn) == pytest.approx(step * 1.25)
    override = page.molecule_from_rdkit(source, at=(step * 16, step * 4), bond_length=step * 2)
    assert _median(override) == pytest.approx(step * 2)
    assert board.stylesheet == template
    assert source.ToBinary() == original
    _check(board)
    board.unit = "pt"
    assert _median(drawn) == pytest.approx(template.bond_length * 1.25)
    assert board.to_document().root.bond_length == template.bond_length


@pytest.mark.parametrize("kind", ["smiles", "molblock", "v3000", "inchi"])
def test_named_molecule_inputs_produce_the_same_graph(kind):
    board = Canvas(unit="pt", stylesheet=StyleSheet(bond_length=23, line_width=1.3))
    page = board.add_page(width=420, height=225)
    source = chem.MolFromSmiles("CO")
    if kind == "smiles":
        text = " CO\n"
    elif kind == "inchi":
        if not pytest.importorskip("rdkit.Chem.inchi").INCHI_AVAILABLE:
            pytest.skip("this RDKit build does not provide InChI")
        text = "InChI=1S/CH4O/c1-2/h2H,1H3"
    else:
        text = chem.MolToMolBlock(source, forceV3000=kind == "v3000").replace("\n", "\r\n")
    category = "molblock" if kind == "v3000" else kind
    molecule = getattr(page, "molecule_from_" + category)(text, at=(130, 60))
    assert isinstance(molecule, Molecule)
    assert molecule.position == pytest.approx((130, 60))
    assert _median(molecule) == pytest.approx(23)
    assert [atom.symbol for atom in molecule.atoms] == ["C", "O"]
    _check(board)


@pytest.mark.parametrize("kind", ["rdkit", "smiles", "rxnblock", "rxn3000"])
def test_draw_a_mapped_reaction_with_agents_and_multiple_products(kind):
    board = Canvas(unit="pt", stylesheet=StyleSheet.from_file(TEMPLATE))
    group = board.add_page(width=640, height=400).group(at=(40, 30))
    at = (260, 140)
    source = reactions.ReactionFromSmarts(MAPPED, useSmiles=True)
    source_snapshot = source.ToBinary()
    if kind == "rdkit":
        reaction = group.reaction_from_rdkit(source, at=at)
    elif kind == "smiles":
        reaction = group.reaction_from_smiles(MAPPED, at=at)
    else:
        block = reactions.ReactionToRxnBlock(
            source, separateAgents=True, forceV3000=kind == "rxn3000"
        )
        reaction = group.reaction_from_rxnblock(block, at=at)
    assert isinstance(reaction, Reaction)
    assert group.reactions == (reaction,) and reaction.group.reaction is reaction
    assert reaction.group.parent is group
    assert reaction.group.position == pytest.approx(at)
    assert len(reaction.pluses) == 2
    assert len(reaction.atom_map) == 6
    assert len(reaction.reactants) == len(reaction.products) == 2
    assert len(reaction.agents) == 1
    assert all(a.spec.element == b.spec.element for a, b in reaction.atom_map)
    for side in (reaction.reactants, reaction.products, reaction.agents):
        for m in side:
            if m.bonds:
                assert _median(m) == pytest.approx(18)
    start, end = reaction.arrow.position, reaction.arrow.end
    assert start[1] == pytest.approx(end[1], abs=1e-10)
    assert max(m.parent.position[0] for m in reaction.reactants) < start[0]
    assert min(m.parent.position[0] for m in reaction.products) > end[0]
    assert reaction.agents[0].parent.position[1] > start[1]
    (step,) = board.to_document().find(ReactionStep)
    assert len(step.reaction_step_atom_map) == 12
    assert len(step.reaction_step_objects_below_arrow) == 1
    restored = _check(board).pages[0].reactions[0]
    assert len(restored.atom_map) == 6
    assert len(restored.agents) == 1
    assert source.ToBinary() == source_snapshot


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("source", ["CCO", "OC=O", "[13CH3][C@H](O)C(=O)O", "[NH4+]", "CC.O>F>CCO"])
def test_edits_before_or_after_the_first_flush_rebuild_the_current_graph(state, source):
    board = Canvas(unit="pt", stylesheet=StyleSheet.from_file(TEMPLATE))
    group = board.add_page(width=540, height=320).group(at=(235, 135))
    if source == "CC.O>F>CCO":
        group.reaction_from_smiles(source, at=(30, 30))
    else:
        group.molecule_from_smiles(source, at=(30, 30))
    if state == "ready":
        board.to_svg()
    elif state == "open":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        group = board.find(Group)[0]
    first = board.find(Atom)[0]
    first.symbol = "F"
    with board.transaction() as tx:
        tx.flush()
        group.scale(1.4)
        first.translate(3, 4)
        group.rotate(32)
    current = board.to_document().find(Node)[0]
    assert current.element == 9
    assert _check(board).find(Atom)[0].symbol == "F"


@pytest.mark.parametrize("angle", list(range(0, 360, 30)))
def test_an_isotope_label_leaves_room_for_a_hashed_wedge_after_rotation(angle):
    board = Canvas(unit="pt", stylesheet=StyleSheet.from_file(TEMPLATE))
    m = board.add_page(width=360, height=300).molecule_from_smiles(
        "[13CH3][C@H](O)C(=O)O", at=(180, 150)
    )
    board.to_svg()
    m.rotate(angle)
    m.scale(1.4)
    assert "13" in board.to_svg()
    _check(board)


def test_sample_generates_two_documents_with_different_physical_defaults():
    compact, teal = build(StyleSheet()), build(StyleSheet.from_file(TEMPLATE))
    for board, length in ((compact, 14.4), (teal, 18)):
        assert len(board.find(Molecule)) == 7
        assert _median(board.find(Molecule)[0]) == pytest.approx(
            Unit.PT.convert(length, board.unit), abs=0.001
        )
        assert len(board.pages[0].reactions) == 1
        _check(board)
    assert compact.to_svg() != teal.to_svg()
    assert "#036e6e" in teal.to_svg()


def test_sample_cli_accepts_a_binary_sheet_without_installing_chemdraw(tmp_path, monkeypatch):
    style = tmp_path / "custom.cds"
    style.write_bytes(stationery())
    monkeypatch.setattr(sys, "argv", ["draw.py", str(tmp_path), "--stylesheet", str(style)])
    main()
    drawing = Canvas.from_file(tmp_path / "custom.cdxml")
    assert drawing.stylesheet == StyleSheet.from_file(style)
    assert len(drawing.pages[0].reactions) == 1
    assert ink((tmp_path / "custom.svg").read_text("utf-8")) == ink(drawing.to_svg())


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("mode", ["release", "rollback", "outer-rollback"])
def test_multiple_pages_and_mapped_reactions_follow_the_same_savepoint(imported, mode):
    board = Canvas(unit="pt", stylesheet=StyleSheet.from_file(TEMPLATE))
    board.add_page(width=640, height=360)
    board.add_page(width=640, height=360)
    if imported:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    first, second = board.pages
    initial = board.flush()
    data = initial.to_cdxml()
    with board.transaction() as outer:
        original = first.molecule_from_smiles("CCO", at=(50, 40))
        baseline = outer.flush()
        reference = baseline.to_cdxml()
        with board.begin_nested() as child:
            extra = first.molecule_from_rdkit(chem.MolFromSmiles("C=O"), at=(140, 40))
            reaction = second.reaction_from_smiles(MAPPED, at=(300, 90))
            atom = extra.atoms[0]
            draft = child.flush()
            assert draft is child.flush()
            xml = draft.to_cdxml()
            svg = draft.to_svg(page=2)
            assert not draft.to_document().validate().errors
            assert len(draft.to_document().find(ReactionStep)) == 1
            assert second.reactions == (reaction,)
            identifier = board.object_id(reaction.group)
            assert identifier and board.get(identifier) is reaction.group
            if mode == "rollback":
                child.rollback()
        assert baseline.to_cdxml() == reference
        if mode == "rollback":
            assert outer.flush().to_cdxml() == reference
            assert board.get(identifier) is None
            assert first.find(Molecule) == (original,)
            assert not second.reactions
            for stale in (extra, atom, reaction.group, reaction.arrow):
                with pytest.raises(RuntimeError, match="rolled-back"):
                    stale.translate(1, 2)
            reaction = second.reaction_from_smiles(MAPPED, at=(300, 90))
        else:
            assert outer.flush() is draft
        reaction.group.translate(1, 5)
        assert outer.flush().to_svg(page=2) != svg
        assert draft.to_cdxml() == xml
        assert draft.to_svg(page=2) == svg
        if mode == "outer-rollback":
            outer.rollback()
    assert initial.to_cdxml() == data
    if mode == "outer-rollback":
        assert board.to_cdxml() == data
        assert not board.find(Molecule)
        assert not second.reactions
        with pytest.raises(RuntimeError, match="rolled-back"):
            reaction.group.translate(1, 2)
    else:
        restored = _check(board)
        assert len(restored.pages[1].reactions[0].atom_map) == 6
        assert ink(restored.to_svg(page=2)) == ink(board.to_svg(page=2))
        assert ink(board.rebuild().to_svg(page=2)) == ink(board.to_svg(page=2))
        assert len(restored.pages[0].find(Molecule)) == (1 if mode == "rollback" else 2)


@pytest.mark.parametrize(
    ("method", "value", "options"),
    [
        ("molecule_from_smiles", "C1CC", {}),
        ("molecule_from_smiles", "C.C\nO", {}),
        ("molecule_from_molblock", "CCO", {}),
        ("molecule_from_inchi", "C2H6O", {}),
        ("reaction_from_smiles", "CCO", {}),
        ("reaction_from_smiles", "[CH3:1][OH:1]>>CO", {}),
        ("reaction_from_rxnblock", "$RXN\n", {}),
        ("molecule_from_smiles", "CC", {"at": (1, float("nan"))}),
        ("molecule_from_smiles", "CC", {"bond_length": float("inf")}),
        ("reaction_from_smiles", "CC>>C=C", {"bond_length": -1}),
        ("reaction_from_smiles", "CC>>C=C", {"at": (0, float("inf"))}),
    ],
)
def test_rejected_inputs_leave_no_members_ids_or_draft(method, value, options):
    board = Canvas(unit="pt")
    group = board.add_page(width=500, height=300).group(at=(40, 30))
    with board.transaction() as tx:
        good = group.molecule_from_smiles("CO", at=(60, 30))
        prior = tx.flush()
        xml, svg = prior.to_cdxml(), prior.to_svg()
        with pytest.raises(ValueError):
            getattr(group, method)(value, **options)
        assert group.find(Molecule) == (good,)
        assert not group.reactions
        assert tx.flush() is prior
        assert board.to_cdxml() == xml
        assert board.to_svg() == svg
        group.molecule_from_smiles("CN", at=(100, 50))
    assert len(_check(board).find(Molecule)) == 2


@pytest.mark.parametrize("relative", ("docs/chemistry.md", "docs/zh-CN/chemistry.md"))
@pytest.mark.parametrize("with_hand_drawing", (False, True))
def test_style_guide_combines_hand_drawing_and_graph_inputs(
    relative, with_hand_drawing, monkeypatch
):
    from tests.unit.tooling.test_documentation import ROOT, _fenced_blocks

    monkeypatch.chdir(ROOT)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    template, graphs = (s for lang, s in _fenced_blocks(markdown) if lang == "python")
    if with_hand_drawing:
        styles = (ROOT / relative).with_name("stylesheets.md").read_text(encoding="utf-8")
        template = next(s for lang, s in _fenced_blocks(styles) if lang == "python")
    scope = {}
    exec(compile(template + "\n" + graphs, relative, "exec"), scope)
    assert scope["cdxml"] == scope["board"].to_cdxml()
    assert scope["svg"] == scope["board"].to_svg()
    assert len(_check(scope["board"]).find(Molecule)) == (6 if with_hand_drawing else 5)
    assert len(scope["equation"].atom_map) == 2
    exchange = CDXMLDocument.from_string(scope["exchange"])
    (step,) = exchange.find(ReactionStep)
    assert all(isinstance(member, Fragment) for member in step.reactants + step.products)
    assert [n.isotope for n in step.reaction_step_atom_map] == [18, 18, 13, 13]


@pytest.mark.parametrize("relative", ("docs/stereochemistry.md", "docs/zh-CN/stereochemistry.md"))
def test_guide_recovers_coordination_permutation_from_a_saved_drawing(
    relative, tmp_path, monkeypatch
):
    from tests.unit.tooling.test_documentation import ROOT, _fenced_blocks

    monkeypatch.chdir(tmp_path)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    block = next(
        s for lang, s in _fenced_blocks(markdown) if lang == "python" and ".to_rdkit()" in s
    )
    scope = {}
    exec(compile(block, relative, "exec"), scope)
    pt = scope["mol"].GetAtomWithIdx(1)
    assert "@SP" in scope["smiles"]
    assert pt.GetChiralTag() == chem.ChiralType.CHI_SQUAREPLANAR
    assert pt.GetIntProp("_chiralPermutation") == 1


@pytest.mark.parametrize("relative", ("docs/stylesheets.md", "docs/zh-CN/stylesheets.md"))
def test_guide_creates_a_coordination_reaction_from_binary_stationery(
    relative, tmp_path, monkeypatch
):
    from tests.unit.tooling.test_documentation import ROOT, _fenced_blocks

    monkeypatch.chdir(tmp_path)
    source = tmp_path / "journal.cds"
    source.write_bytes((ROOT / "examples/rdkit_drawing/journal.cds").read_bytes())
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    block = next(s for lang, s in _fenced_blocks(markdown) if lang == "python" and ".cds" in s)
    exec(compile(block, relative, "exec"), {})
    reopened = Canvas.from_file("coordination.cdxml")
    assert reopened.stylesheet == StyleSheet.from_file(source)
    _assert_dative(reopened.pages[0].reactions[0].products[0])
    assert ink((tmp_path / "coordination.svg").read_text("utf-8")) == ink(reopened.to_svg())


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize(
    ("terminal", "internal", "hidden", "expected"),
    [
        (False, False, False, ["OH"]),
        (True, False, False, ["H3C", "OH"]),
        (False, True, False, ["C", "H2", "OH"]),
        (True, True, False, ["H3C", "C", "H2", "OH"]),
        (True, False, True, ["C", "O"]),
        (False, True, True, ["C", "O"]),
        (True, True, True, ["C", "C", "O"]),
        (False, False, True, ["O"]),
    ],
)
def test_label_visibility_is_presentation_only_for_molecules_and_reaction_participants(
    reopen, terminal, internal, hidden, expected
):
    sheet = StyleSheet(
        show_terminal_carbon_labels=terminal,
        show_non_terminal_carbon_labels=internal,
        hide_implicit_hydrogens=hidden,
        label_color="#12567a",
    )
    board = Canvas(stylesheet=sheet)
    page = board.add_page(width=14, height=6)
    if reopen:
        board = Canvas.from_string(board.to_cdxml())
        page = board.pages[0]
    page.molecule_from_smiles("CCO", at=(2, 2))
    reaction = page.reaction_from_smiles("CCO>>CCO", at=(8, 2))
    restored = _check(board)
    # RDKit 2024.03.1 ignores even a single atom inside a CDXML group.
    grouped = chem.MolsFromCDXML(
        '<CDXML BondLength="20"><page id="1"><group id="2"><fragment id="3">'
        '<n id="4" p="5 5" Element="8"/></fragment></group></page></CDXML>'
    )
    for source in (board, restored):
        svg = etree.fromstring(source.to_svg().encode())
        words = ["".join(t.itertext()) for t in svg.iter("{*}text")]
        assert words == expected * 3
        assert all(t.get("fill") == "#12567a" for t in svg.iter("{*}tspan"))
        nodes = source.to_document().find(Node)
        assert [n.num_hydrogens for n in nodes] == [3, 2, 1] * 3
        formulas = [
            [("C" if hidden else "CH3")] if terminal else [],
            [("C" if hidden else "CH2")] if internal else [],
            [],
        ]
        assert [[t.plain_text for t in n.texts] for n in nodes] == formulas * 3
        for node in nodes:
            for text in node.texts:
                assert node.needs_clean and text.interpret_chemically
                assert text.runs[0].font_resource.name == sheet.label_font
                assert text.runs[0].face == 96
        assert [m.to_smiles() for m in source.pages[0].find(Molecule)] == ["CCO"] * 3
        for flat in (True, False):
            xml = source.to_cdxml(flatten_reactions=flat)
            count = 3 if flat or grouped else 1
            assert [chem.MolToSmiles(m) for m in chem.MolsFromCDXML(xml)] == ["CCO"] * count
    assert reaction.reactants[0].atoms[-1].spec.hydrogens == 1


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("hidden", [False, True])
def test_carbon_formula_can_be_replaced_and_restored_in_a_draft(state, hidden):
    sheet = StyleSheet(
        show_terminal_carbon_labels=True,
        show_non_terminal_carbon_labels=True,
        hide_implicit_hydrogens=hidden,
    )
    board = Canvas(unit="pt", stylesheet=sheet)
    board.add_page(width=220, height=110).molecule_from_smiles("CCO", at=(110, 55))
    if state == "ready":
        board.to_svg()
    elif state == "open":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    first, middle, last = board.find(Atom)
    first.symbol = "N"
    _check(board)
    first.symbol = "C"
    snapshot = board.flush()
    xml = snapshot.to_cdxml()
    node = snapshot.to_document().find(Node)[0]
    assert node.num_hydrogens == 3 and node.texts[0].plain_text == ("C" if hidden else "CH3")
    assert board.get(node.texts[0].id) is first
    with board.transaction() as tx:
        last.translate(0, -14)
        first.translate(0, -14)
        draft = tx.flush()
        if not hidden:
            svg = etree.fromstring(draft.to_svg().encode())
            rows = svg.find(f'.//*[@data-cdxml-id="{board.object_id(middle)}"]').findall(
                ".//{*}text"
            )
            assert float(rows[1].get("y")) > float(rows[0].get("y"))
        first.molecule.rotate(30)
        first.molecule.scale(1.4)
        _check(board)
        tx.rollback()
    assert board.to_cdxml() == xml == snapshot.to_cdxml()
    _check(board)


def _assert_dative(molecule):
    (bond,) = molecule.bonds
    assert bond.order is BondKind.DATIVE
    assert (bond.start.symbol, bond.end.symbol) == ("N", "Cu")
    assert bond.end.spec.charge == 2


@pytest.mark.parametrize("reopen", [False, True])
def test_cds_applies_to_both_dative_molecules_and_reaction_participants(tmp_path, reopen):
    path = tmp_path / "standard.cds"
    path.write_bytes(stationery())
    board = Canvas.from_stylesheet(path, unit="mm")
    board.add_page(width=180, height=80)
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="mm")
    page = board.pages[0]
    with board.transaction():
        free = page.molecule_from_rdkit(chem.MolFromSmiles("[Cu+2]<-N"), at=(30, 42))
        rxn = page.reaction_from_smiles("N.[Cu+2]>>N->[Cu+2]", at=(105, 42))
    for mol in (free, rxn.products[0]):
        _assert_dative(mol)
        assert _median(mol) == pytest.approx(Unit.PT.convert(16.8, "mm"))
    other = _check(board)
    assert other.stylesheet == StyleSheet.from_file(path)
    for view in (board, other):
        document = view.to_document()
        ions = [n.charge for n in document.find(Node) if n.element == 29]
        assert ions == [2, 2, 2]
        # ChemDraw 25.5 otherwise interprets "+" as a formula and drops
        # charges and radical states even on atoms outside the reaction.
        (sign,) = [t for t in document.find(NativeText) if t.plain_text == "+"]
        assert sign.is_explicit(NativeText.interpret_chemically)
        assert sign.interpret_chemically is False
        edges = document.find(NativeBond)
        assert len(edges) == 2
        svg = etree.fromstring(view.to_svg().encode())
        for edge in edges:
            assert (edge.order, edge.begin.element, edge.end.element) == (BondOrder.DATIVE, 7, 29)
            shaft, head = svg.find(f'.//*[@data-cdxml-id="{edge.id}"]')
            assert shaft.get("stroke-width") == "0.8" and head.get("fill") == "#223344"
            tip = tuple(map(float, head.get("d").split(" L ")[1].split()))
            join = float(shaft.get("x2")), float(shaft.get("y2"))
            end = edge.end.position
            assert dist(tip, (end.x, end.y)) < dist(join, (end.x, end.y))


@pytest.mark.parametrize("kind", ["DATIVEONE", "ZERO"])
def test_unmapped_rdkit_bond_does_not_change_the_draft_or_source(kind):
    board = Canvas()
    page = board.add_page(width=12, height=5)
    source = chem.RWMol(chem.MolFromSmiles("N->[Cu+2]"))
    source.GetBondWithIdx(0).SetBondType(getattr(chem.BondType, kind))
    original = source.ToBinary()
    with board.transaction():
        kept = page.molecule_from_smiles("CO", at=(2, 2))
        snapshot = board.flush()
        with pytest.raises(ValueError, match=rf"bond type {kind} at index 0"):
            page.molecule_from_rdkit(source, at=(8, 3))
        assert board.flush() is snapshot
    assert board.find(Molecule) == (kept,)
    assert source.ToBinary() == original


@pytest.mark.parametrize("text", ["[NH3]->[Cu+2]", "[Cu+2]<-N"])
@pytest.mark.parametrize("kind", ["smiles", "molblock", "rdkit"])
def test_dative_bonds_keep_the_donor_as_the_begin_atom(text, kind):
    board = Canvas()
    page = board.add_page(width=12, height=8)
    source = chem.MolFromSmiles(text)
    before = source.ToBinary()
    if kind == "molblock":
        molecule = page.molecule_from_molblock(chem.MolToMolBlock(source), at=(6, 4))
    elif kind == "rdkit":
        molecule = page.molecule_from_rdkit(source, at=(6, 4))
    else:
        molecule = page.molecule_from_smiles(text, at=(6, 4))
    _assert_dative(molecule)
    (edge,) = board.to_document().find(NativeBond)
    assert (edge.order, edge.begin.element, edge.end.element) == (BondOrder.DATIVE, 7, 29)
    _assert_dative(_check(board).find(Molecule)[0])
    assert source.ToBinary() == before


@pytest.mark.parametrize("text", ["N.[Cu+2]>>N->[Cu+2]", "[Cu+2]<-N>>N.[Cu+2]"])
@pytest.mark.parametrize("kind", ["smiles", "rdkit", "concrete_query", "rxn", "rxn3000"])
def test_dative_arrows_do_not_split_reaction_smiles_or_reverse_on_reopen(kind, text):
    board = Canvas()
    parent = board.add_page(width=15, height=10).group(at=(7, 5))
    source = reactions.ReactionFromSmarts(text, useSmiles=kind != "concrete_query")
    before = source.ToBinary()
    if kind == "smiles":
        reaction = parent.reaction_from_smiles(text)
    elif kind in ("rdkit", "concrete_query"):
        reaction = parent.reaction_from_rdkit(source)
    else:
        # In a $RXN envelope RDKit may emit a single V3000 $MOL record
        # to express this bond, with V2000 for all other participants.
        block = reactions.ReactionToRxnBlock(source, forceV3000=kind == "rxn3000")
        reaction = parent.reaction_from_rxnblock(block)
        with pytest.raises(ValueError):
            parent.reaction_from_rxnblock(block.replace("M  END", "M  BAD\nM  END", 1))
    restored = _check(board).find(Group)[0].reactions[0]
    for view in reaction, restored:
        side = view.products if text.startswith("N.") else view.reactants
        assert len(side) == 1
        _assert_dative(side[0])
    assert source.ToBinary() == before


@pytest.mark.parametrize(
    "smiles",
    [
        "[O-][N+](=O)C1=C(Cl)SC=C1",
        "OC(=O)CCC(=O)NNC(=O)CCC(O)=O",
        "CNNC1=C2C=NN(C3=CC=CC=C3)C2=NC=N1",
        "N[Co](N)(N)([NH3+])([NH3+])[NH3+].Cl[Pt-2](Cl)(Cl)(Cl)(Cl)Cl",
        "CC1=[N+](C=CC=C1)[Zn++]([N+]2=C(C)C=CC=C2)([N+]3=C(C)C=CC=C3)[N+]4=C(C)C=CC=C4.SC#N",
        "C1CN[Ni]23(N1)(NCCN2)NCCN3",
        "SC#N.Cl[Co++]12(NCCN1)(NCCN2)[SH+]C#N",
        "CC12CCC(CC1)C(C)(C)N=C(NN=O)S2",
        "CN(C)C[C-]12C3=C4C5=C1[Fe++]23456789[C-]%10C6=C7C8=C9%10",
    ],
)
def test_crowded_structures_keep_every_bond_and_implicit_label(smiles):
    pytest.importorskip("rdkit.Chem.rdCoordGen")
    board = Canvas(unit="pt")
    source = chem.MolFromSmiles(smiles)
    assert source is not None
    before = source.ToBinary()
    molecule = board.add_page(width=600, height=300).molecule_from_rdkit(source, at=(300, 150))
    assert _median(molecule) == pytest.approx(board.stylesheet.bond_length)
    assert source.ToBinary() == before
    restored = _check(board)
    svg = etree.fromstring(restored.to_svg().encode())
    strokes = svg.findall(".//{*}g[@data-cdxml-tag='b']")
    assert len(strokes) == source.GetNumBonds()
    assert all(len(group) for group in strokes)
    assert len(restored.find(Molecule)[0].bonds) == source.GetNumBonds()
    assert [a.spec.hydrogens for a in molecule.atoms] == [
        a.GetTotalNumHs() for a in source.GetAtoms()
    ]


@pytest.mark.parametrize("reopen", [False, True])
def test_moving_both_bonds_around_nh_repositions_its_hydrogen_and_rolls_back(reopen):
    board = Canvas(unit="pt")
    mol = chem.MolFromSmiles("CNC")
    conf = chem.Conformer(3)
    conf.Set3D(False)
    for i, point in enumerate(((-1, -0.5, 0), (0, 0, 0), (1, -0.5, 0))):
        conf.SetAtomPosition(i, point)
    mol.AddConformer(conf)
    board.add_page(width=400, height=220).molecule_from_rdkit(mol, at=(200, 110))
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    left, _, right = board.find(Atom)
    before = board.flush()
    xml = before.to_cdxml()

    def side(text):
        svg = etree.fromstring(text.encode())
        rows = {t.text: float(t.getparent().get("y")) for t in svg.iter("{*}tspan")}
        return rows["H"] - rows["N"]

    assert side(before.to_svg()) < 0
    with board.transaction() as tx:
        left.translate(0, -12)
        right.translate(0, -12)
        assert side(tx.flush().to_svg()) > 0
        _check(board)
        tx.rollback()
    assert board.to_cdxml() == xml
    assert side(board.to_svg()) < 0
    _check(board)


@pytest.mark.parametrize("reopened", [False, True])
@pytest.mark.parametrize("nested", [False, True])
def test_all_seven_formats_share_one_editable_drawing_across_flushes(reopened, nested):
    if not pytest.importorskip("rdkit.Chem.inchi").INCHI_AVAILABLE:
        pytest.skip("this RDKit build does not provide InChI")
    style = StyleSheet.from_file(TEMPLATE)
    molecule = chem.MolFromSmiles("CCO")
    smiles = "[CH3:1][CH2:2][OH:3]>O>[CH3:1][CH:2]=[O:3]"
    reaction = reactions.ReactionFromSmarts(smiles, useSmiles=True)

    def draw(preview):
        board = Canvas(unit="pt", stylesheet=style)
        board.add_page(width=760, height=400)
        if reopened:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
        surface = board.pages[0]
        if nested:
            surface = surface.group(at=(25, 42))
            surface.rotate(-5)
        inputs = (
            (surface.molecule_from_rdkit, molecule),
            (surface.molecule_from_smiles, "CCO"),
            (surface.molecule_from_molblock, chem.MolToMolBlock(molecule, forceV3000=reopened)),
            (surface.molecule_from_inchi, chem.MolToInchi(molecule)),
            (surface.reaction_from_rdkit, reaction),
            (surface.reaction_from_smiles, smiles),
            (
                surface.reaction_from_rxnblock,
                reactions.ReactionToRxnBlock(reaction, separateAgents=True, forceV3000=reopened),
            ),
        )
        with board.begin() as tx:
            for i, (create, source) in enumerate(inputs):
                at = (90 + i * 166, 90) if i < 4 else (125 + (i - 4) * 210, 255)
                item = create(source, at=at)
                parts = (item,) if isinstance(item, Molecule) else (*item.reactants, *item.products)
                for part in parts:
                    assert _median(part) == pytest.approx(style.bond_length)
                if preview:
                    tx.flush()
        other = _check(board)
        assert other.stylesheet == style
        assert [len(eq.atom_map) for eq in other.pages[0].reactions] == [3, 3, 3]
        root = etree.fromstring(board.to_cdxml().encode())
        return [(node.tag, node.get("Keyword")) for node in root.iter()], ink(board.to_svg())

    assert draw(True) == draw(False)
