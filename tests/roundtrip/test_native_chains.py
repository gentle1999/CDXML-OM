"""Diagram layout of contracted ChemDraw residues, including native dictionary expansion."""

from itertools import pairwise
from xml.etree import ElementTree as ET

import pytest
from tests.roundtrip.cleanup_cases import (
    CHAINS,
    clean,
    distance,
    opened,
    points,
    read,
    recording,
    source,
)

from cdxml_om.canvas import Canvas, Molecule


def _assert_chain(board, case):
    kind, labels, _ = CHAINS[case]
    chain, *definitions = board.find(Molecule)
    assert chain.spec.sequence_inferred and chain.spec.sequence == kind
    assert [a.symbol for a in chain.atoms] == list(labels)
    assert [(b.start, b.end) for b in chain.bonds] == list(pairwise(chain.atoms))
    assert len(definitions) == (0 if kind == "Biopolymer" else len(labels))
    assert "SequenceType" not in ET.fromstring(board.to_cdxml()).find("page/fragment").attrib


@pytest.mark.parametrize("case", CHAINS)
def test_native_dictionary_expansion_and_backbone_survive_another_cleanup(case):
    native = opened(case, "native-again")
    project = opened(case, "project-again")
    log = recording(f"repeat/{case}")
    assert log["commandID"] == 2160 and log["enabled"] and log["executed"]
    repeated = Canvas.from_string(read(f"repeat/{case}-native-again.cdxml"), unit="pt")
    for board in (native, project, repeated):
        _assert_chain(board, case)
    expected = points(project)
    if case in ("Bline1", "Bline2"):
        # In these recordings the native command sends the lone last residue
        # far below the grid. Keep a regular last line, including after Save As.
        assert abs(points(native)[-1] - expected[-1]) > 50
        _, _, wrap = CHAINS[case]
        starts = expected[::wrap]
        assert starts[-1].real == pytest.approx(starts[0].real)
        assert [b.imag - a.imag for a, b in pairwise(starts)] == pytest.approx(
            [21.54] * 3, abs=0.01
        )
    else:
        assert distance(points(native), expected) <= 0.021
        assert distance(points(repeated), expected) <= (1.02 if case == "BBiopolymer" else 0.023)
    svg = ET.fromstring(project.to_svg(strict=True))
    turns = svg.findall(".//*[@data-cdxml-tag='b']/{*}path")
    assert [p.get("d").count("L") for p in turns] == ([] if case in ("Bline1", "Bline2") else [5])
    clean(project, case)
    assert distance(points(project), expected) < 0.01
    _assert_chain(Canvas.from_string(project.rebuild().to_cdxml()), case)


@pytest.mark.parametrize("case", CHAINS)
def test_new_chains_use_the_verified_dictionary_names_and_serialization_order(case):
    kind, labels, wrap = CHAINS[case]
    board = Canvas(unit="pt")
    chain = board.add_page(width=700, height=450).biopolymer_from_sequence(
        labels, kind=kind, at=(320, 220), residues_per_line=wrap
    )
    assert [a.symbol for a in chain.atoms] == list(labels)

    def identity(raw):
        nodes = ET.fromstring(raw).findall("page/fragment/n")
        assert all(n.find("t").get("InterpretChemically") != "no" for n in nodes)
        return [(n.get("GenericNickname"), n.findtext("t/s")) for n in nodes]

    assert identity(board.to_cdxml()) == identity(source(case, "input"))
    assert [a.symbol for a in Canvas.from_string(board.to_cdxml()).find(Molecule)[0].atoms] == list(
        labels
    )


@pytest.mark.parametrize("case", ("BDNA", "BRNA"))
def test_old_nucleotide_order_actually_reversed_when_cleaned_in_chemdraw(case):
    def heading(suffix):
        board = Canvas.from_string(read(f"repeat/{case}{suffix}.cdxml"))
        start, second, *_ = points(board)
        return second.real - start.real

    assert heading("-old") > 0 > heading("-old-again")
    assert heading("-native-again") > 0


@pytest.mark.parametrize("case", ("BDNA-plain", "BRNA-labels", "BPeptide1-labels"))
def test_older_element_like_labels_move_without_retyping_the_user_graph(case):
    raw = read(f"labels/{case}-native.cdxml")
    board = Canvas.from_string(raw, unit="pt")
    chain = board.find(Molecule)[0]

    def chemistry(xml):
        return [
            (
                n.get("NodeType"),
                n.get("Element"),
                n.get("Isotope"),
                n.get("Warning"),
                n.findtext("t/s"),
            )
            for n in ET.fromstring(xml).findall("page/fragment/n")
        ]

    original = chemistry(raw)
    assert any(kind is None for kind, *_ in original)
    board.clean_up_biopolymer(chain, residues_per_line=3)
    assert points(board)[3].imag > points(board)[2].imag
    assert chemistry(board.to_cdxml()) == chemistry(board.rebuild().to_cdxml()) == original


@pytest.mark.parametrize("kind", [0, 1])
@pytest.mark.parametrize("suffix", ["", "-save"])
def test_observed_staggered_routing_for_short_and_long_row_changes(kind, suffix):
    raw = read(f"connectors/B{kind}{suffix}.cdxml")
    svg = ET.fromstring(Canvas.from_string(raw).to_svg(strict=True))
    bonds = svg.findall(".//*[@data-cdxml-tag='b']")
    assert len(bonds) == 36
    turns = {}
    for i, bond in enumerate(bonds):
        if (path := bond.find("{*}path")) is not None:
            assert i % 3 == 1
            turns[i // 3] = path.get("d").count("L")
    # B0 uses the observed pitch of its generic residues. B1 uses BondLength.
    assert turns == {i: 5 for i in range(12) if i not in ({8, 9} if kind == 0 else {1, 8, 9})}
