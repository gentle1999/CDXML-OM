"""Collect composition, topology and coordinate evidence into a single comparison."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .graphs import AtomIdentity, GraphExtraction, MolecularGraph
from .pairing import PairMatch, pair_graphs

DEFAULT_COORDINATE_TOLERANCE = 0.01


def _atom_counter(graphs: tuple[MolecularGraph, ...]) -> Counter[AtomIdentity]:
    return Counter(atom.identity for graph in graphs for atom in graph.atoms)


def _bond_counter(graphs: tuple[MolecularGraph, ...]) -> Counter[str]:
    return Counter(bond.order for graph in graphs for bond in graph.bonds)


def _component_count(graphs: tuple[MolecularGraph, ...]) -> int:
    count = 0
    for graph in graphs:
        neighbors: list[set[int]] = [set() for _ in graph.atoms]
        for bond in graph.bonds:
            neighbors[bond.begin].add(bond.end)
            neighbors[bond.end].add(bond.begin)
        visited: set[int] = set()
        for start in range(len(graph.atoms)):
            if start in visited:
                continue
            count += 1
            stack = [start]
            visited.add(start)
            while stack:
                current = stack.pop()
                for neighbor in neighbors[current] - visited:
                    visited.add(neighbor)
                    stack.append(neighbor)
    return count


def _counter_records(counter: Counter[AtomIdentity]) -> list[dict[str, int]]:
    return [
        {
            "atomic_number": key[0],
            "formal_charge": key[1],
            "isotope": key[2],
            "count": counter[key],
        }
        for key in sorted(counter)
    ]


@dataclass(slots=True)
class _Comparison:
    source: GraphExtraction
    target: GraphExtraction
    tolerance: float
    counts: dict[str, object] = field(default_factory=dict[str, object])
    warnings: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    findings: list[dict[str, object]] = field(default_factory=list[dict[str, object]])
    graph_pairs: list[dict[str, object]] = field(default_factory=list[dict[str, object]])
    blocked: bool = False

    def warn(self, code: str, message: str, *, blocks: bool = True) -> None:
        self.warnings.append({"code": code, "message": message})
        self.blocked |= blocks

    def difference(self, code: str, source: object, target: object, message: str) -> None:
        if source != target:
            self.findings.append(
                {"code": code, "source": source, "rdkit": target, "message": message}
            )

    def summarize(self) -> None:
        source, target = self.source, self.target
        for notice in (*source.notices, *target.notices):
            self.warn(notice.code, notice.message, blocks=notice.blocks_comparison)
        self.counts = {
            "source_cdxml_fragments": source.fragment_count,
            "source_nested_label_fragments": source.nested_label_fragment_count,
            "source_unhandled_nested_fragments": source.unhandled_fragment_count,
            "rdkit_molecules": target.fragment_count,
            "source_supported_graphs": len(source.graphs),
            "rdkit_supported_graphs": len(target.graphs),
        }

    def composition(self) -> None:
        source, target = self.source, self.target
        counts = self.counts
        source_atoms = _atom_counter(source.graphs)
        target_atoms = _atom_counter(target.graphs)
        source_bonds = _bond_counter(source.graphs)
        target_bonds = _bond_counter(target.graphs)
        source_components = _component_count(source.graphs)
        target_components = _component_count(target.graphs)
        counts["source_atoms"] = sum(source_atoms.values())
        counts["rdkit_atoms"] = sum(target_atoms.values())
        counts["source_bonds"] = sum(source_bonds.values())
        counts["rdkit_bonds"] = sum(target_bonds.values())
        counts["source_connected_components"] = source_components
        counts["rdkit_connected_components"] = target_components

        self.difference(
            "fragment-count",
            source.fragment_count,
            target.fragment_count,
            "CDXML fragments and RDKit parsed molecules have different counts.",
        )
        self.difference(
            "atom-properties",
            _counter_records(source_atoms),
            _counter_records(target_atoms),
            "Element, formal-charge, or isotope counts differ.",
        )
        self.difference(
            "bond-orders",
            dict(sorted(source_bonds.items())),
            dict(sorted(target_bonds.items())),
            "Supported bond-order counts differ.",
        )
        self.difference(
            "connected-components",
            source_components,
            target_components,
            "The supported graphs have different connected-component counts.",
        )

    def topology(self) -> None:
        source, target = self.source.graphs, self.target.graphs
        if len(source) != len(target):
            self.difference(
                "molecule-count",
                len(source),
                len(target),
                "The supported CDXML and RDKit graph counts differ.",
            )
            return
        result = pair_graphs(source, target, self.tolerance)
        if result.pairs is not None:
            for pair in result.pairs:
                self.coordinates(pair)
        elif result.capped:
            self.warn(
                "graph-isomorphism-search-limit",
                "Graph matching reached its search cap; topology is unresolved.",
            )
        else:
            self.difference(
                "graph-topology",
                "supported CDXML graph set",
                "parsed RDKit graph set",
                "No atom/bond-labelled graph isomorphism was found.",
            )

    def coordinates(self, pair: PairMatch) -> None:
        coordinate = pair.coordinate
        self.graph_pairs.append(
            {
                "source_fragment_id": self.source.graphs[pair.source_index].source_id,
                "rdkit_molecule_index": pair.target_index,
                "coordinate_state": coordinate.state,
                "coordinate_scale_target_to_source": coordinate.scale_target_to_source,
                "coordinate_relative_rms_error": coordinate.relative_rms_error,
            }
        )
        if pair.mapping_search_truncated:
            self.warn(
                "graph-isomorphism-mappings-truncated",
                "Only an initial set of equivalent atom mappings was evaluated.",
            )
        if coordinate.state == "unavailable":
            self.warn(
                "coordinates-unavailable",
                "A complete 2D coordinate-shape comparison was not possible.",
            )
        elif coordinate.state == "not-applicable":
            self.warn(
                "coordinates-not-applicable",
                "A single-atom graph has no pairwise coordinate shape to compare.",
                blocks=False,
            )
        elif (
            coordinate.relative_rms_error is not None
            and coordinate.relative_rms_error > self.tolerance
        ):
            self.difference(
                "coordinate-shape",
                "CDXML pairwise distances",
                {
                    "scale_target_to_source": coordinate.scale_target_to_source,
                    "relative_rms_error": coordinate.relative_rms_error,
                },
                "2D coordinate shape differs beyond the configured tolerance.",
            )

    def report(self) -> dict[str, object]:
        if self.findings:
            outcome = "investigation"
        elif self.blocked:
            outcome = "inconclusive"
        else:
            outcome = "matched"
        return {
            "outcome": outcome,
            "counts": self.counts,
            "findings": self.findings,
            "warnings": self.warnings,
            "graph_pairs": self.graph_pairs,
        }


def compare_graph_extractions(
    source: GraphExtraction,
    target: GraphExtraction,
    *,
    coordinate_tolerance: float = DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Compare supported graph properties and return JSON-ready findings."""
    if coordinate_tolerance < 0 or not math.isfinite(coordinate_tolerance):
        raise ValueError("coordinate_tolerance must be finite and non-negative")

    result = _Comparison(source, target, coordinate_tolerance)
    result.summarize()
    if not result.blocked:
        result.composition()
        result.topology()
    return result.report()
