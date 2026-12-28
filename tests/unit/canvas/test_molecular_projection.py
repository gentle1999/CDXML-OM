"""Independent sessions must derive chemistry and lettering from logical controls alone."""

from __future__ import annotations

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Bond, BondDisplay, BondOrder, Node, Point2D, Point3D
from cdxml_om.canvas import Atom, BondKind, Canvas, EnergyProfile, Molecule
from cdxml_om.core.errors import MutationError

CHEMDRAW = FIXTURES / "chemdraw"
AUTOMATED = CHEMDRAW / "automated" / "25.5.0.5789-windows-x64"


def verify(board):
    retained = board.layout()
    fresh = board.rebuild()
    doc = fresh.to_document()
    assert not doc.validate().errors
    for index in range(1, len(board.pages) + 1):
        assert svg_without_cdxml_ids(retained.to_svg(page=index)) == svg_without_cdxml_ids(
            fresh.to_svg(page=index)
        )
    return doc


def test_unplaced_site_retains_its_chemistry_without_adding_a_fake_control_point():
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 130 80">'
        '<fragment id="2" ConnectionOrder="3 4 5">'
        '<n id="3" p="20 35" Element="11" BondOrdering="6 7"/>'
        '<n id="4" p="50 70" Element="17"/>'
        '<n id="5" NodeType="MultiAttachment" Attachments="3 4">'
        '<t p="55 28" BoundingBox="55 18 84 30"><s size="10" face="96">M</s></t></n>'
        '<b id="6" B="3" E="4" Order="1 2" BondCircularOrdering="7 0 0 0"/>'
        '<b id="7" B="5" E="3" Display="Dash" Order="threecenter"/>'
        "</fragment></page></CDXML>"
    )
    assert len(board.find(Atom)) == 2
    graph = board.rebuild().to_document().pages[0].fragments[0]
    a, b, site = graph.nodes
    first, last = graph.bonds
    assert graph.connection_order == (a, b, site)
    assert site.position is None and site.xyz is None and site.attachments == (a, b)
    assert site.texts[0].plain_text == "M"
    assert a.bond_ordering == (first, last)
    assert first.bond_circular_ordering == (last, None, None, None)
    assert first.order == BondOrder.SINGLE | BondOrder.DOUBLE
    assert (last.begin, last.end, last.order) == (site, a, BondOrder.THREE_CENTER)


def test_spatial_atoms_and_reversed_strokes_keep_their_endpoint_roles():
    board = Canvas.from_string(
        '<CDXML><page BoundingBox="0 0 140 90"><fragment>'
        '<n id="3" xyz="10 20 -3" NodeType="ExternalConnectionPoint"/>'
        '<n id="4" p="50 20" Element="8"/><b id="5" B="3" E="4" '
        'Order="1.5" Display="HollowWedgeEnd" BeginAttach="2" EndAttach="3"/>'
        "</fragment></page></CDXML>",
        unit="pt",
    )
    atom = board.get(3)
    assert atom.symbol == "*"
    for drawing in (board.layout(), board.rebuild()):
        edge = next(iter(drawing.to_document().find(Bond)))
        assert edge.begin.position is None and edge.begin.xyz == Point3D(10, 20, -3)
    atom.translate(5, 2)
    # The first planar gesture establishes p. A later edit to xyz must leave
    # this endpoint in the same place after reopening either projection.
    for drawing in (board.rebuild(), board.layout()):
        edge = next(iter(drawing.to_document().find(Bond)))
        assert edge.begin.position == Point2D(15, 22) and edge.begin.xyz == Point3D(15, 22, -3)
        assert edge.end.element == 8
        assert edge.order == BondOrder.AROMATIC and edge.display == BondDisplay.HOLLOW_WEDGE_END
        assert (edge.begin_attach, edge.end_attach) == (2, 3)


@pytest.mark.parametrize("rebuild_first", [False, True])
def test_edited_crossing_hints_are_replaced_when_either_end_moves(rebuild_first):
    path = CHEMDRAW / "experiments" / "03" / "paired" / "inputs" / "C25.cdxml"
    board = Canvas.from_file(path, unit="pt")
    if rebuild_first:
        assert all(b.crossing_bonds for b in verify(board).find(Bond))
    board.get(36).translate(2, 3)
    assert all(not b.crossing_bonds for b in verify(board).find(Bond))


@pytest.mark.parametrize(
    "name",
    [
        "bonds/bond-dative",
        "documents/document-crossing-bonds",
        "reactions/reaction-multiple-reactants-products",
    ],
)
def test_chemical_contacts_use_the_reference_and_final_poses_even_with_previews(name):
    def draw(preview):
        board = Canvas.from_file(AUTOMATED / f"{name}.cdxml", unit="pt")
        atom = board.find(Atom)[0]
        atom.translate(2, 3)
        if preview:
            board.layout()
        atom.molecule.rotate(43)
        if preview:
            board.layout()
        atom.molecule.scale(1.2)
        verify(board)
        return svg_without_cdxml_ids(board.to_svg())

    assert draw(False) == draw(True)


def test_remeasuring_a_replacement_uses_its_final_contact_and_font_metrics():
    board = Canvas.from_file(AUTOMATED / "bonds/bond-dative.cdxml", unit="pt")
    first = board.find(Atom)[0]
    first.symbol = "Cl"
    verify(board)
    first.molecule.rotate(43)
    doc = verify(board)
    assert next(iter(doc.find(Node))).texts[0].plain_text == "Cl"


def test_new_nested_group_and_private_definition_after_the_first_layout():
    board = Canvas(unit="pt")
    root = board.add_page(width=400, height=400).group(at=(20, 30))
    board.layout()
    group = root.group(at=(150, 120))
    graph = group.molecule(at=(10, 10))
    graph.atom("C", at=(0, 0))
    private = graph.condensed("CO", at=(40, 10))
    graph.bond(*graph.atoms)
    private.bond(private.atom("C", at=(1, 2)), private.atom("O", at=(31, 2)))
    group.rotate(30)
    root.scale(1.5)
    verify(board)
    private.atoms[-1].symbol = "Cl"
    private.atoms[0].translate(2, 3)
    root.rotate(19)
    graph.scale(1.1)
    check = verify(board)
    internal = next(node.fragments[0] for node in check.find(Node) if node.fragments)
    assert internal.nodes[-1].element == 17
    assert internal.nodes[0].position.x == pytest.approx(3)
    assert internal.nodes[0].position.y == pytest.approx(5)


def test_profile_colours_direction_and_original_segment_order_survive_a_new_path():
    board = Canvas.from_string(
        '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="0" b="1"/>'
        '</colortable><page id="90" BoundingBox="0 0 220 140"><fragment id="20">'
        '<n id="1" p="20 40"/><n id="2" p="40 40" color="3"/><n id="3" p="60 40"/>'
        '<n id="4" p="150 100"/><n id="5" p="170 100"/><n id="6" p="190 100"/>'
        '<b id="12" B="3" E="2" Display="Bold" color="3" Z="17"/>'
        '<b id="11" B="2" E="1" Display="Bold" color="2" Z="11"/>'
        '<b id="15" B="4" E="3" color="3" Z="19"/>'
        '<b id="14" B="6" E="5" Display="Bold"/><b id="13" B="5" E="4" Display="Bold"/>'
        "</fragment></page></CDXML>",
        unit="pt",
    )
    profile = board.get(20)
    assert isinstance(profile, EnergyProfile)
    profile.path(*reversed(profile.levels), color="blue")
    graph = verify(board).pages[0].fragments[0]
    assert len(graph.bonds) == 6
    assert [edge.z for edge in graph.bonds][:3] == [17, 11, 19]
    assert [edge.begin.position.x for edge in graph.bonds][:3] == [60, 40, 150]
    profile.levels[0].color = "red"
    first, second, *_ = verify(board).pages[0].fragments[0].bonds
    assert first.color == second.color


@pytest.mark.parametrize(
    "sample",
    [
        "bonds/bond-dative",
        "bonds/bond-wavy",
        "reactions/reaction-multiple-reactants-products",
    ],
)
def test_returning_to_the_source_element_restores_hydrogens_and_manual_alignment(sample):
    board = Canvas.from_file(AUTOMATED / f"{sample}.cdxml", unit="pt")
    original = svg_without_cdxml_ids(board.to_svg())
    atom = next(part for part in board.find(Atom) if part.symbol != "C")
    symbol = atom.symbol
    for value in ("Cl", "O", symbol):
        atom.symbol = value
        verify(board)
    assert svg_without_cdxml_ids(board.to_svg()) == original


def test_reverting_an_atom_with_no_explicit_text_does_not_invent_a_label_or_a_frame():
    for manual in ("", '<t p="15 18"><s face="96">F</s></t>'):
        board = Canvas.from_string(
            '<CDXML><page BoundingBox="0 0 140 90"><fragment>'
            f'<n id="3" p="15 24" Element="9">{manual}</n><n id="4" p="45 24"/>'
            '<b id="5" B="3" E="4"/></fragment></page></CDXML>',
            unit="pt",
        )
        original = svg_without_cdxml_ids(board.to_svg())
        board.get(3).symbol = "Cl"
        board.to_svg()
        board.get(3).symbol = "F"
        restored = next(iter(board.to_document().find(Node)))
        assert len(restored.texts) == int(bool(manual))
        if manual:
            assert restored.texts[0].bounding_box is None
        verify(board)
        assert svg_without_cdxml_ids(board.to_svg()) == original


def test_restoring_a_one_way_crossing_does_not_remove_a_new_crossing():
    source = (
        '<CDXML><page BoundingBox="0 0 150 100"><fragment>'
        '<n id="1" p="10 40"/><n id="2" p="100 40"/>'
        '<n id="3" p="40 20"/><n id="4" p="40 70"/>'
        '<b id="5" B="1" E="2" CrossingBonds="6"/><b id="6" B="3" E="4"/>'
        "</fragment></page></CDXML>"
    )
    board = Canvas.from_string(source, unit="pt")
    driver = board.get(3)
    driver.translate(150, 0)
    verify(board)
    graph = driver.molecule
    graph.bond(graph.atom("C", at=(70, 20)), graph.atom("C", at=(70, 60)))
    board.layout()
    driver.translate(-150, 0)
    for doc in (board.to_document(), verify(board)):
        first, second, new = doc.find(Bond)
        assert set(first.crossing_bonds) == {second, new}
        assert not second.crossing_bonds
        assert new.crossing_bonds == (first,)


def test_reversing_a_motion_restores_the_source_and_its_other_reaction_participants():
    path = AUTOMATED / "reactions/reaction-multiple-reactants-products.cdxml"
    board = Canvas.from_file(path, unit="pt")
    atom = board.find(Atom)[0]
    original = svg_without_cdxml_ids(board.to_svg())
    for sign in (1, -1):
        atom.translate(sign * 2, sign * 3)
        atom.molecule.rotate(sign * 43)
        atom.molecule.scale(1.2**sign)
        verify(board)
    assert svg_without_cdxml_ids(board.to_svg()) == original


@pytest.mark.parametrize(
    ("sample", "key", "reason"),
    [
        ("01/saved/E10", 5, "cannot synchronize this atom label automatically"),
        ("01/inputs/B08", 14665, "update_atom requires an elemental atom"),
        ("02/probes/inputs/G81", 14, "cannot synchronize this atom label automatically"),
    ],
)
@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize("order", ["translate-first", "rotate-first", "substitute-first"])
def test_refusal_of_ambiguous_chemistry_keeps_the_pending_edit_and_previous_snapshot(
    sample, key, reason, preview, order
):
    board = Canvas.from_file(CHEMDRAW / "experiments" / f"{sample}.cdxml", unit="pt")
    driver = board.find(Atom)[0]
    target = board.get(key)
    initial = target.symbol
    if order == "translate-first":
        driver.translate(2, 3)
    elif order == "rotate-first":
        driver.molecule.rotate(43)
    snapshot = board.layout() if preview else None
    previous = snapshot.to_cdxml() if snapshot else None
    target.symbol = "Cl"
    if order == "substitute-first":
        driver.molecule.rotate(43)
    for project in (board.rebuild, board.layout, board.rebuild):
        with pytest.raises(MutationError, match=reason):
            project()
        assert target.symbol == "Cl"
        if snapshot:
            assert snapshot.to_cdxml() == previous
    target.symbol = initial
    target.translate(1, -1)
    target.color = "red"
    verify(board)


def test_explicit_atom_colour_bindings_and_label_layer_survive_reprojection():
    board = Canvas.from_string(
        '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="0" b="1"/>'
        '</colortable><page BoundingBox="0 0 100 100"><fragment id="1">'
        '<n id="2" p="12 23" Element="8" color="2">'
        '<t p="11 22" color="2" Z="19"><s face="96" color="2">O</s></t>'
        "</n></fragment></page></CDXML>"
    )
    for colour in (None, "blue", "black"):
        if colour:
            board.get(2).color = colour
        for doc in (board.to_document(), verify(board)):
            node = doc.find(Node)[0]
            text = node.texts[0]
            assert text.z == 19
            assert node.color is not None
            assert text.color == text.runs[0].color == node.color


@pytest.mark.parametrize("kind", ["dative", BondKind.DATIVE])
def test_hand_drawn_dative_bonds_are_typed_and_directed_without_rdkit(kind):
    board = Canvas(unit="pt")
    molecule = board.add_page(width=200, height=100).molecule(at=(80, 50))
    donor = molecule.atom("N", at=(0, 0))
    acceptor = molecule.atom("Cu", at=(34, 0))
    edge = molecule.bond(donor, acceptor, order=kind)
    assert edge.order is BondKind.DATIVE
    (stored,) = verify(board).find(Bond)
    assert (stored.order, stored.begin.element, stored.end.element) == (BondOrder.DATIVE, 7, 29)
    restored = Canvas.from_string(board.to_cdxml(), unit="pt")
    (original,) = restored.find(Molecule)
    (link,) = original.bonds
    assert link.order is BondKind.DATIVE
    assert (link.start.symbol, link.end.symbol) == ("N", "Cu")
    original.rotate(40)
    (tilted,) = verify(restored).find(Bond)
    assert tilted.order == BondOrder.DATIVE


@pytest.mark.parametrize("order", [None, True, False, 0, -1, 4, 1.5, "1", "unknown"])
def test_bad_orders_leave_both_atoms_free_to_connect(order):
    board = Canvas(unit="pt")
    molecule = board.add_page(width=200, height=100).molecule(at=(80, 50))
    a = molecule.atom("C", at=(0, 0))
    b = molecule.atom("O", at=(34, 0))
    with pytest.raises(ValueError):
        molecule.bond(a, b, order=order)
    assert not molecule.bonds
    assert molecule.bond(a, b, order=2).order == 2
    verify(board)
