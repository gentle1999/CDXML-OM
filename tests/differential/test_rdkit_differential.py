"""Tests for the optional CDXML-OM/RDKit investigation tool."""

from __future__ import annotations

from pathlib import Path

import pytest
from tools.chemdraw_corpus import load_corpus
from tools.rdkit_differential import (
    GraphAtom,
    GraphBond,
    GraphExtraction,
    MolecularGraph,
    RDKitUnavailable,
    compare_graph_extractions,
    extract_cdxml_graphs,
    graph_isomorphisms,
    run_differential,
)

from cdxml_om import CDXMLDocument

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = Path(__file__).parent / "fixtures/synthetic-subset.cdxml"


def test_synthetic_subset_extracts_charge_isotope_topology_and_fragment_count() -> None:
    """This hand-authored test file makes no ChemDraw provenance claim."""
    extraction = extract_cdxml_graphs(CDXMLDocument.from_file(SYNTHETIC))
    assert extraction.fragment_count == 3
    assert len(extraction.graphs) == 3
    assert [len(graph.atoms) for graph in extraction.graphs] == [2, 1, 2]
    assert extraction.graphs[0].bonds == (GraphBond(0, 1, "single"),)
    assert extraction.graphs[1].atoms[0].identity == (7, 1, 15)
    assert extraction.graphs[1].atoms[0].position == (5.0, 5.0)
    assert extraction.graphs[2].bonds == (GraphBond(0, 1, "double"),)
    assert extraction.notices == ()


def test_altgroup_fragments_are_reported_as_non_independent_label_graphs() -> None:
    xml = (
        '<CDXML><page id="100">'
        '<fragment id="10"><n id="1" Element="6" /></fragment>'
        '<altgroup id="20"><fragment id="21">'
        '<n id="2" Element="8" />'
        "</fragment></altgroup></page></CDXML>"
    )
    extraction = extract_cdxml_graphs(CDXMLDocument.from_string(xml))

    assert extraction.fragment_count == 1
    assert extraction.nested_label_fragment_count == 1
    assert len(extraction.graphs) == 1
    assert extraction.graphs[0].atoms[0].atomic_number == 6
    report = compare_graph_extractions(extraction, GraphExtraction(1, extraction.graphs, ()))
    assert report["outcome"] == "inconclusive"
    assert report["counts"]["source_nested_label_fragments"] == 1
    assert any(warning["code"] == "nested-label-fragment" for warning in report["warnings"])


def test_node_expansion_fragments_block_subset_comparison() -> None:
    xml = (
        '<CDXML><page id="100"><fragment id="10">'
        '<n id="1" Element="6"><fragment id="11">'
        '<n id="2" Element="8" />'
        "</fragment></n></fragment></page></CDXML>"
    )
    extraction = extract_cdxml_graphs(CDXMLDocument.from_string(xml))

    assert extraction.fragment_count == 1
    assert extraction.unhandled_fragment_count == 1
    assert len(extraction.graphs) == 1
    report = compare_graph_extractions(extraction, GraphExtraction(1, extraction.graphs, ()))
    assert report["outcome"] == "inconclusive"
    assert report["counts"]["source_unhandled_nested_fragments"] == 1
    assert any(warning["code"] == "node-expansion-fragment" for warning in report["warnings"])


def test_bilingual_differential_guide_has_reciprocal_language_links() -> None:
    english = ROOT / "docs/rdkit-differential.md"
    chinese = ROOT / "docs/zh-CN/rdkit-differential.md"
    assert "[简体中文](zh-CN/rdkit-differential.md)" in english.read_text(encoding="utf-8")
    assert "[English](../rdkit-differential.md)" in chinese.read_text(encoding="utf-8")


def test_graph_matcher_handles_atom_reordering_and_detects_property_differences() -> None:
    source = MolecularGraph(
        "source",
        (
            GraphAtom(6, 0, 0, (0.0, 0.0)),
            GraphAtom(8, -1, 18, (1.0, 0.0)),
            GraphAtom(7, 1, 15, (2.0, 0.0)),
        ),
        (GraphBond(0, 1, "single"), GraphBond(1, 2, "double")),
    )
    reordered = MolecularGraph(
        None,
        (
            GraphAtom(7, 1, 15, (2.0, 0.0)),
            GraphAtom(6, 0, 0, (0.0, 0.0)),
            GraphAtom(8, -1, 18, (1.0, 0.0)),
        ),
        (GraphBond(1, 2, "single"), GraphBond(2, 0, "double")),
    )
    mappings, capped = graph_isomorphisms(source, reordered)
    assert mappings == ((1, 2, 0),)
    assert not capped

    matched = compare_graph_extractions(
        GraphExtraction(1, (source,), ()),
        GraphExtraction(1, (reordered,), ()),
    )
    assert matched["outcome"] == "matched"
    pair = matched["graph_pairs"][0]
    assert pair["coordinate_relative_rms_error"] == pytest.approx(0.0)

    changed = MolecularGraph(
        None,
        (
            GraphAtom(7, 1, 15, (0.0, 0.0)),
            GraphAtom(6, 0, 0, (1.0, 0.0)),
            GraphAtom(8, -1, 17, (2.0, 0.0)),
        ),
        reordered.bonds,
    )
    report = compare_graph_extractions(
        GraphExtraction(1, (source,), ()),
        GraphExtraction(1, (changed,), ()),
    )
    assert report["outcome"] == "investigation"
    assert any(finding["code"] == "atom-properties" for finding in report["findings"])


@pytest.mark.parametrize(
    ("bond_markup", "expected_fragment"),
    [
        ('<b id="3" B="1" E="1" Order="1" />', "self-edge"),
        (
            '<b id="3" B="1" E="2" Order="1" /><b id="4" B="1" E="2" Order="2" />',
            "duplicates an atom pair",
        ),
    ],
)
def test_extractor_rejects_self_edges_and_parallel_bonds(
    bond_markup: str, expected_fragment: str
) -> None:
    xml = (
        '<CDXML><page id="100"><fragment id="10">'
        '<n id="1" p="0 0" Element="6"/><n id="2" p="1 0" Element="6"/>'
        f"{bond_markup}</fragment></page></CDXML>"
    )
    extraction = extract_cdxml_graphs(CDXMLDocument.from_string(xml))
    assert extraction.graphs == ()
    assert any(expected_fragment in notice.message for notice in extraction.notices)


def test_reordering_equal_topologies_keeps_their_compatible_shapes() -> None:
    def chain(label: str, last: tuple[float, float]) -> MolecularGraph:
        return MolecularGraph(
            label,
            (
                GraphAtom(6, 0, 0, (0.0, 0.0)),
                GraphAtom(7, 0, 0, (1.0, 0.0)),
                GraphAtom(8, 0, 0, last),
            ),
            (GraphBond(0, 1, "single"), GraphBond(1, 2, "single")),
        )

    linear = chain("linear", (2.0, 0.0))
    bent = chain("bent", (1.0, 1.0))
    source = GraphExtraction(2, (linear, bent), ())
    report = compare_graph_extractions(source, GraphExtraction(2, (bent, linear), ()))
    assert report["outcome"] == "matched"
    assert [pair["rdkit_molecule_index"] for pair in report["graph_pairs"]] == [1, 0]
    changed = compare_graph_extractions(source, GraphExtraction(2, (bent, bent), ()))
    assert changed["outcome"] == "investigation"
    assert any(finding["code"] == "coordinate-shape" for finding in changed["findings"])


def test_graph_matcher_caps_large_inputs_as_inconclusive() -> None:
    atoms = tuple(GraphAtom(6, 0, 0, None) for _ in range(129))
    large = MolecularGraph("large", atoms, ())
    mappings, capped = graph_isomorphisms(large, large)
    assert mappings == ()
    assert capped

    report = compare_graph_extractions(
        GraphExtraction(1, (large,), ()),
        GraphExtraction(1, (large,), ()),
    )
    assert report["outcome"] == "inconclusive"
    assert any(
        warning["code"] == "graph-isomorphism-search-limit" for warning in report["warnings"]
    )


def test_real_corpus_report_is_optional_and_keeps_differences_nonfatal() -> None:
    pytest.importorskip("rdkit")
    try:
        report = run_differential(load_corpus(), fixture_ids=("atom-query", "mol1"))
    except RDKitUnavailable as error:
        pytest.skip(str(error))
    assert report["rdkit_version"]
    results = {record["fixture_id"]: record for record in report["fixtures"]}
    assert set(results) == {"atom-query", "mol1"}
    assert results["atom-query"]["outcome"] == "inconclusive"
    assert any("ElementList" in warning["message"] for warning in results["atom-query"]["warnings"])
    assert results["mol1"]["outcome"] == "matched"
    assert results["mol1"]["source_application_claim"]["independently_verified"] is False
    assert results["mol1"]["counts"]["source_atoms"] == 5
    assert results["mol1"]["counts"]["source_bonds"] == 5
    assert results["mol1"]["counts"]["source_connected_components"] == 1


def test_synthetic_subset_matches_rdkit_when_optional_package_is_available() -> None:
    pytest.importorskip("rdkit")
    source = extract_cdxml_graphs(CDXMLDocument.from_file(SYNTHETIC))
    # The public tool intentionally reads registered corpus fixtures only. For
    # this authored fixture, exercise the RDKit adapter directly without adding
    # it to the ChemDraw provenance manifest.
    from tools.rdkit_differential import extract_rdkit_graphs

    try:
        target, _version = extract_rdkit_graphs(SYNTHETIC)
    except RDKitUnavailable as error:
        pytest.skip(str(error))
    report = compare_graph_extractions(source, target)
    assert report["outcome"] == "matched"
    assert report["counts"]["source_connected_components"] == 3
    assert report["counts"]["rdkit_connected_components"] == 3
