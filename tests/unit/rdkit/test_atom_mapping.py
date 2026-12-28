"""Source map numbers, native node identities and reaction pairs are independent."""

from __future__ import annotations

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import CDXMLDocument, Fragment, Node, ReactionStep, __version__
from cdxml_om.canvas import Atom, Canvas, Molecule

chem = pytest.importorskip("rdkit.Chem")
rx = pytest.importorskip("rdkit.Chem.rdChemReactions")
MAPPED = "[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]"


def _numbers(board):
    return [(a.symbol, a.isotope, a.atom_map) for a in board.find(Atom)]


@pytest.mark.parametrize("mode", ["mol", "smiles", "v2000", "v3000"])
def test_atom_map_survives_native_renumbering_without_becoming_a_document_link(mode):
    board = Canvas()
    page = board.add_page(width=15, height=6)
    smiles = "[13CH3:47]C[18OH:8]"
    source = chem.MolFromSmiles(smiles)
    before = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    if mode == "mol":
        page.molecule_from_rdkit(source, at=(7, 3))
        assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    elif mode == "smiles":
        page.molecule_from_smiles(smiles, at=(7, 3))
    else:
        block = chem.MolToMolBlock(source, forceV3000=mode == "v3000")
        page.molecule_from_molblock(block, at=(7, 3))
    expected = [("C", 13, 47), ("C", None, None), ("O", 18, 8)]
    assert _numbers(board) == expected
    doc = board.to_document()
    assert [n.atom_id for n in doc.find(Node)] == [47, None, 8]
    assert [n.isotope for n in doc.find(Node)] == [13, 0, 18]
    assert doc.to_string().count('Keyword="cdxml-om.atom-map"') == 2
    # ChemDraw can assign AtomID to every node and rewrite the original ones.
    for i, node in enumerate(doc.find(Node), 1):
        doc.rename_id(node, 900 + i)
        node.atom_id = i
    assert not doc.validate().errors
    restored = Canvas.from_document(doc)
    assert _numbers(restored) == expected
    assert [a.spec.atom_id for a in restored.find(Atom)] == [1, 2, 3]
    restored.find(Molecule)[0].rotate(36)
    for saved in (restored.flush(), restored.rebuild()):
        assert _numbers(Canvas.from_string(saved.to_cdxml())) == expected
        assert ink(saved.to_svg()) == ink(restored.to_svg())


@pytest.mark.parametrize("raw", [None, "0", "-1", "1.5", "+1", "X", "2147483648", "4" * 5000])
def test_arbitrary_atom_id_or_invalid_hint_never_implies_a_map_number(raw):
    doc = CDXMLDocument.from_string(
        '<CDXML><page BoundingBox="0 0 200 100"><fragment id="2">'
        '<n id="8" p="20 30" AtomID="77" AtomNumber="17"/></fragment></page></CDXML>'
    )
    node = doc.get(8)
    if raw is not None:
        node.annotations.create(keyword="cdxml-om.atom-map", content=raw)
    original = doc.to_string()
    opened = Canvas.from_document(doc)
    assert opened.get(8).atom_map is None
    assert (opened.get(8).spec.atom_id, opened.get(8).spec.number) == (77, "17")
    assert doc.to_string() == original
    if raw is not None:
        assert raw in opened.to_cdxml()


@pytest.mark.parametrize("mode", ["smiles", "reaction", "rxn2000", "rxn3000"])
def test_reversed_product_order_uses_mapped_nodes_and_preserves_their_original_numbers(mode):
    board = Canvas()
    page = board.add_page(width=18, height=8)
    reaction = rx.ReactionFromSmarts(MAPPED, useSmiles=True)
    if mode == "smiles":
        result = page.reaction_from_smiles(MAPPED, at=(9, 4))
    elif mode == "reaction":
        result = page.reaction_from_rdkit(reaction, at=(9, 4))
    else:
        block = rx.ReactionToRxnBlock(reaction, forceV3000=mode == "rxn3000")
        result = page.reaction_from_rxnblock(block, at=(9, 4))
    expected = [("C", 13, 47), ("O", 18, 8), ("O", 18, 8), ("C", 13, 47)]
    assert _numbers(board) == expected
    assert result.atom_map == (
        (result.reactants[0].atoms[1], result.products[0].atoms[0]),
        (result.reactants[0].atoms[0], result.products[0].atoms[1]),
    )
    doc = board.to_document()
    for i, atom in enumerate(doc.find(Node), 1):
        doc.rename_id(atom, 700 + i)
        atom.atom_id = i
    step = doc.find(ReactionStep)[0]
    assert [n.id for n in step.reaction_step_atom_map] == [702, 703, 701, 704]
    assert step.reaction_step_atom_map == step.reaction_step_atom_map_manual
    reopened = Canvas.from_document(doc)
    assert _numbers(reopened) == expected
    pairs = reopened.pages[0].reactions[0].atom_map
    assert [(a.atom_map, b.atom_map) for a, b in pairs] == [(8, 8), (47, 47)]
    assert [(a.isotope, b.isotope) for a, b in pairs] == [(18, 18), (13, 13)]


@pytest.mark.parametrize(
    ("smiles", "numbers", "pairs"),
    [
        ("[CH3:47][OH:8]>>[CH2:47]=[O:9]", [47, 8, 47, 9], [(47, 47)]),
        ("[CH3:8]O>[Na+:8]>[CH2:8]=O", [8, None, 8, None, 8], [(8, 8)]),
        ("[CH4:0]>>[CH4:7]", [None, 7], []),
        ("[13CH4:8]>>[12CH4:8]", [8, 8], [(8, 8)]),
        ("[CH3:90000]O>>[CH2:90000]=O", [90000, None, 90000, None], [(90000, 90000)]),
    ],
)
def test_only_the_intersection_of_reactant_and_product_maps_makes_pairs(smiles, numbers, pairs):
    canvas = Canvas()
    canvas.add_page(width=18, height=8).reaction_from_smiles(smiles, at=(9, 4))
    for board in (canvas, Canvas.from_string(canvas.to_cdxml())):
        reaction = board.pages[0].reactions[0]
        assert [a.atom_map for a in board.find(Atom)] == numbers
        assert [(a.atom_map, b.atom_map) for a, b in reaction.atom_map] == pairs
        assert len(board.to_document().find(ReactionStep)[0].reaction_step_atom_map) == 2 * len(
            pairs
        )
        if "13CH4" in smiles:
            assert [a.isotope for a in board.find(Atom)] == [13, 12]


@pytest.mark.parametrize("side", ["[CH4:8].[OH2:8]>>C", "C>>[CH3:8][OH:8]"])
def test_duplicate_mapping_on_one_side_fails_without_registering_a_group(side):
    board = Canvas()
    page = board.add_page(width=18, height=8)
    with board.transaction() as tx:
        before = tx.flush()
        with pytest.raises(ValueError, match="duplicate atom map 8"):
            page.reaction_from_smiles(side)
        assert not page.reactions and not board.find(Atom)
        assert tx.flush() is before


@pytest.mark.parametrize("depth", [0, 2])
@pytest.mark.parametrize("reopen", [False, True])
def test_exchange_flattens_only_a_detached_copy_and_preserves_atom_references(
    tmp_path, depth, reopen
):
    board = Canvas()
    target = board.add_page(width=18, height=8)
    for _ in range(depth):
        target = target.group(at=(1, 0.5))
    target.reaction_from_smiles(MAPPED, at=(8, 3))
    if reopen:
        board = Canvas.from_string(board.to_cdxml())
    before = board.flush()
    original = before.to_cdxml()
    for view in (before, board, board.rebuild()):
        native = view.to_document(flatten_reactions=True)
        assert native.root.creation_program == f"CDXML-OM {__version__}"
        assert not native.validate().errors
        (page,) = native.pages
        assert len(page.fragments) == 2 and not page.groups
        (step,) = page.reaction_schemes[0].reaction_steps
        assert step.reactants + step.products == tuple(page.fragments)
        assert all(isinstance(ref, Fragment) for ref in step.reactants + step.products)
        assert [a.isotope for a in step.reaction_step_atom_map] == [18, 18, 13, 13]
        assert step.reaction_step_atom_map_manual == step.reaction_step_atom_map
        path = tmp_path / "exchange.cdxml"
        view.save(path, flatten_reactions=True)
        assert (
            path.read_text("utf-8") == view.to_cdxml(flatten_reactions=True) == native.to_string()
        )
        assert _numbers(Canvas.from_file(path)) == _numbers(board)
        (read,) = rx.ReactionsFromCDXMLBlock(native.to_string(), sanitize=True)
        for mol in (*read.GetReactants(), *read.GetProducts()):
            # The RDKit reader assigns new ordinals in step-pair order.
            assert {a.GetIsotope(): a.GetAtomMapNum() for a in mol.GetAtoms()} == {18: 1, 13: 2}
    assert board.flush() is before
    assert board.to_cdxml() == original
    assert len(board.pages[0].reactions) == 1


def test_exchange_rejects_mixed_ancestor_without_altering_the_snapshot_or_destination(tmp_path):
    canvas = Canvas()
    holder = canvas.add_page(width=18, height=8).group(at=(1, 1))
    holder.text("keep me", at=(2, 2))
    holder.reaction_from_smiles(MAPPED, at=(8, 3))
    previous = canvas.flush()
    path = tmp_path / "exchange.cdxml"
    path.write_text("keep", "utf-8")
    with pytest.raises(ValueError, match="unrelated"):
        canvas.save(path, flatten_reactions=True)
    assert path.read_text("utf-8") == "keep"
    assert canvas.flush() is previous and canvas.to_cdxml() == previous.to_cdxml()
    with pytest.raises(ValueError, match="only to CDXML"):
        canvas.save(tmp_path / "drawing.svg", flatten_reactions=True)


def test_exchange_preview_does_not_publish_rolled_back_atom_maps():
    board = Canvas()
    page = board.add_page(width=18, height=8)
    original = board.to_cdxml()
    with board.transaction() as tx:
        page.reaction_from_smiles("[CH3:47][OH:8].[Na+]>CC.Cl>[CH3:47][O-:8].[Na+]", at=(9, 4))
        trial = tx.flush()
        exchange = trial.to_cdxml(flatten_reactions=True)
        tree = etree.fromstring(exchange.encode())
        assert len(tree.findall("./page/fragment")) == 6
        step = tree.find("./page/scheme/step")
        assert len(step.get("ReactionStepObjectsBelowArrow").split()) == 2
        assert len(step.get("ReactionStepAtomMap").split()) == 4
        tx.rollback()
    assert board.to_cdxml() == original
    assert trial.to_cdxml(flatten_reactions=True) == exchange
    page.molecule_from_smiles("CO", at=(5, 2))
    assert all(a.atom_map is None for a in board.find(Atom))
    assert "cdxml-om.atom-map" not in board.to_cdxml()
