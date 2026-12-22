"""Optional graph-level comparisons between CDXML-OM and RDKit.

This development tool imports RDKit lazily. It is not part of the runtime API
and a reported difference is evidence for investigation, not proof of a CDXML-OM
defect or of RDKit correctness.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from cdxml_om import (
    AltGroup,
    BondDisplay,
    BondOrder,
    BondStereochemistry,
    CDXMLDocument,
    Fragment,
    Group,
    NodeStereochemistry,
    NodeType,
    Point2D,
    Radical,
)
from tools.chemdraw_corpus import Corpus, CorpusError, CorpusFixture, load_corpus

_BOND_ORDER_NAMES = {
    int(BondOrder.SINGLE): "single",
    int(BondOrder.DOUBLE): "double",
    int(BondOrder.TRIPLE): "triple",
    int(BondOrder.AROMATIC): "aromatic",
}
_DEFAULT_COORDINATE_TOLERANCE = 0.01
_MAX_GRAPH_ATOMS = 128
_MAX_ISOMORPHISM_STATES = 50_000
_MAX_ISOMORPHISMS = 64
AtomIdentity = tuple[int, int, int]
NeighborSignature = tuple[AtomIdentity, str]


class RDKitUnavailable(RuntimeError):
    """Raised when the optional RDKit package is not installed."""


class _RDAtom(Protocol):
    def GetAtomicNum(self) -> int: ...

    def GetFormalCharge(self) -> int: ...

    def GetIsotope(self) -> int: ...


class _RDBond(Protocol):
    def GetBeginAtomIdx(self) -> int: ...

    def GetEndAtomIdx(self) -> int: ...

    def GetBondType(self) -> object: ...

    def GetIsAromatic(self) -> bool: ...


class _RDPoint(Protocol):
    x: float
    y: float


class _RDConformer(Protocol):
    def GetAtomPosition(self, index: int) -> _RDPoint: ...


class _RDMolecule(Protocol):
    def GetNumAtoms(self) -> int: ...

    def GetAtomWithIdx(self, index: int) -> _RDAtom: ...

    def GetBonds(self) -> Iterable[_RDBond]: ...

    def GetNumConformers(self) -> int: ...

    def GetConformer(self, id: int = -1) -> _RDConformer: ...


class _RDChemModule(Protocol):
    def MolsFromCDXMLFile(
        self, filename: str, sanitize: bool = True, removeHs: bool = True
    ) -> Iterable[object]: ...

    def HasChemDrawCDXSupport(self) -> bool: ...


class _RDBaseModule(Protocol):
    rdkitVersion: str


@dataclass(frozen=True, slots=True)
class GraphAtom:
    """The atom properties included in this differential subset."""

    atomic_number: int
    formal_charge: int
    isotope: int
    position: tuple[float, float] | None

    @property
    def identity(self) -> AtomIdentity:
        return self.atomic_number, self.formal_charge, self.isotope


@dataclass(frozen=True, slots=True)
class GraphBond:
    """An undirected graph edge with a normalized common bond order."""

    begin: int
    end: int
    order: str


@dataclass(frozen=True, slots=True)
class MolecularGraph:
    """A molecule-like graph; `source_id` is only a local diagnostic label."""

    source_id: str | None
    atoms: tuple[GraphAtom, ...]
    bonds: tuple[GraphBond, ...]


@dataclass(frozen=True, slots=True)
class ExtractionNotice:
    code: str
    message: str
    blocks_comparison: bool = True


@dataclass(frozen=True, slots=True)
class GraphExtraction:
    fragment_count: int
    graphs: tuple[MolecularGraph, ...]
    notices: tuple[ExtractionNotice, ...]
    nested_label_fragment_count: int = 0
    unhandled_fragment_count: int = 0


@dataclass(frozen=True, slots=True)
class _CoordinateResult:
    state: str
    scale_target_to_source: float | None
    relative_rms_error: float | None


@dataclass(frozen=True, slots=True)
class _PairMatch:
    source_index: int
    target_index: int
    mapping: tuple[int, ...]
    coordinate: _CoordinateResult
    mapping_search_truncated: bool


def _graph_edge_map(graph: MolecularGraph) -> dict[tuple[int, int], str]:
    return {
        (min(bond.begin, bond.end), max(bond.begin, bond.end)): bond.order for bond in graph.bonds
    }


def _graph_degree_profile(
    graph: MolecularGraph, atom_index: int
) -> tuple[AtomIdentity, tuple[NeighborSignature, ...]]:
    edges = _graph_edge_map(graph)
    neighbors: list[NeighborSignature] = []
    for neighbor_index, neighbor in enumerate(graph.atoms):
        if neighbor_index == atom_index:
            continue
        edge = (min(atom_index, neighbor_index), max(atom_index, neighbor_index))
        order = edges.get(edge)
        if order is not None:
            neighbors.append((neighbor.identity, order))
    return graph.atoms[atom_index].identity, tuple(sorted(neighbors))


def graph_isomorphisms(
    source: MolecularGraph,
    target: MolecularGraph,
    *,
    max_states: int = _MAX_ISOMORPHISM_STATES,
    max_mappings: int = _MAX_ISOMORPHISMS,
) -> tuple[tuple[tuple[int, ...], ...], bool]:
    """Return source-to-target atom mappings and whether the search was capped."""
    if len(source.atoms) > _MAX_GRAPH_ATOMS or len(target.atoms) > _MAX_GRAPH_ATOMS:
        return (), True
    if len(source.atoms) != len(target.atoms) or len(source.bonds) != len(target.bonds):
        return (), False
    if not source.atoms:
        return ((),), False

    source_edges = _graph_edge_map(source)
    target_edges = _graph_edge_map(target)
    source_profiles = [_graph_degree_profile(source, index) for index in range(len(source.atoms))]
    target_profiles = [_graph_degree_profile(target, index) for index in range(len(target.atoms))]
    candidates = [
        [index for index, profile in enumerate(target_profiles) if profile == source_profile]
        for source_profile in source_profiles
    ]
    if any(not choices for choices in candidates):
        return (), False
    order = sorted(
        range(len(source.atoms)),
        key=lambda index: (len(candidates[index]), -len(source_profiles[index][1])),
    )
    mapping: dict[int, int] = {}
    used_targets: set[int] = set()
    found: list[tuple[int, ...]] = []
    states = 0
    truncated = False

    def search(depth: int) -> None:
        nonlocal states, truncated
        if len(found) >= max_mappings:
            truncated = True
            return
        if states >= max_states:
            truncated = True
            return
        states += 1
        if depth == len(order):
            found.append(tuple(mapping[index] for index in range(len(source.atoms))))
            return
        source_index = order[depth]
        for target_index in candidates[source_index]:
            if target_index in used_targets:
                continue
            compatible = True
            for mapped_source, mapped_target in mapping.items():
                source_order = source_edges.get(
                    (min(source_index, mapped_source), max(source_index, mapped_source))
                )
                target_order = target_edges.get(
                    (min(target_index, mapped_target), max(target_index, mapped_target))
                )
                if source_order != target_order:
                    compatible = False
                    break
            if not compatible:
                continue
            mapping[source_index] = target_index
            used_targets.add(target_index)
            search(depth + 1)
            used_targets.remove(target_index)
            del mapping[source_index]

    search(0)
    return tuple(found), truncated


def _coordinate_shape(
    source: MolecularGraph, target: MolecularGraph, mapping: tuple[int, ...]
) -> _CoordinateResult:
    if len(source.atoms) < 2:
        return _CoordinateResult("not-applicable", None, None)
    if any(atom.position is None for atom in source.atoms):
        return _CoordinateResult("unavailable", None, None)
    if any(atom.position is None for atom in target.atoms):
        return _CoordinateResult("unavailable", None, None)

    source_distances: list[float] = []
    target_distances: list[float] = []
    for first in range(len(source.atoms)):
        source_first = source.atoms[first].position
        target_first = target.atoms[mapping[first]].position
        assert source_first is not None and target_first is not None
        for second in range(first + 1, len(source.atoms)):
            source_second = source.atoms[second].position
            target_second = target.atoms[mapping[second]].position
            assert source_second is not None and target_second is not None
            source_distances.append(math.dist(source_first, source_second))
            target_distances.append(math.dist(target_first, target_second))

    target_square_sum = sum(value * value for value in target_distances)
    if target_square_sum == 0:
        if all(value == 0 for value in source_distances):
            return _CoordinateResult("compared", 1.0, 0.0)
        return _CoordinateResult("compared", None, 1.0)
    scale = (
        sum(
            source * target
            for source, target in zip(source_distances, target_distances, strict=True)
        )
        / target_square_sum
    )
    residuals = [
        source - scale * target
        for source, target in zip(source_distances, target_distances, strict=True)
    ]
    rms_error = math.sqrt(sum(value * value for value in residuals) / len(residuals))
    rms_source = math.sqrt(sum(value * value for value in source_distances) / len(source_distances))
    relative_error = rms_error / rms_source if rms_source > 0 else rms_error
    return _CoordinateResult("compared", scale, relative_error)


def _fragment_graph(
    fragment: Fragment,
) -> tuple[MolecularGraph | None, tuple[ExtractionNotice, ...]]:
    nodes = fragment.nodes.all()
    fragment_id = fragment.id
    label = str(fragment_id) if fragment_id is not None else None
    if not nodes:
        return None, (ExtractionNotice("empty-fragment", "fragment contains no atom nodes"),)
    if len(nodes) > _MAX_GRAPH_ATOMS:
        return None, (
            ExtractionNotice(
                "graph-size-limit",
                f"fragment has {len(nodes)} atoms; the comparison limit is {_MAX_GRAPH_ATOMS}",
            ),
        )

    reasons: list[str] = []
    atoms: list[GraphAtom] = []
    indexes: dict[int, int] = {}
    for index, node in enumerate(nodes):
        if node.node_type != NodeType.ELEMENT:
            reasons.append(f"node {node.id!r} has unsupported type {node.node_type}")
            continue
        atomic_number = int(node.element)
        if not 1 <= atomic_number <= 118:
            reasons.append(f"node {node.id!r} has unsupported atomic number {atomic_number}")
            continue
        position: tuple[float, float] | None = None
        value: Point2D | None = node.position
        if value is not None and math.isfinite(value.x) and math.isfinite(value.y):
            position = (value.x, value.y)
        atoms.append(
            GraphAtom(
                atomic_number=atomic_number,
                formal_charge=int(node.charge),
                isotope=int(node.isotope),
                position=position,
            )
        )
        indexes[id(node)] = index
        if node.as_value not in {NodeStereochemistry.N, NodeStereochemistry.U}:
            reasons.append(f"node {node.id!r} has stereo {node.as_value}, which is not compared")
        if node.radical != Radical.VALUE_NONE:
            reasons.append(f"node {node.id!r} has radical metadata, which is not compared")

    bonds: list[GraphBond] = []
    seen_edges: set[tuple[int, int]] = set()
    for bond in fragment.bonds:
        begin = bond.begin
        end = bond.end
        begin_index = indexes.get(id(begin))
        end_index = indexes.get(id(end))
        if begin_index is None or end_index is None:
            reasons.append(f"bond {bond.id!r} has an endpoint outside the supported atom set")
            continue
        order = _BOND_ORDER_NAMES.get(int(bond.order))
        if order is None:
            reasons.append(f"bond {bond.id!r} has unsupported order {bond.order}")
            continue
        edge = (min(begin_index, end_index), max(begin_index, end_index))
        if begin_index == end_index:
            reasons.append(f"bond {bond.id!r} is a self-edge")
            continue
        if edge in seen_edges:
            reasons.append(f"bond {bond.id!r} duplicates an atom pair")
            continue
        seen_edges.add(edge)
        bonds.append(GraphBond(begin_index, end_index, order))
        if bond.display != BondDisplay.SOLID:
            reasons.append(
                f"bond {bond.id!r} has display/stereo {bond.display}, which is not compared"
            )
        if bond.bs not in {BondStereochemistry.N, BondStereochemistry.U}:
            reasons.append(f"bond {bond.id!r} has stereo {bond.bs}, which is not compared")

    if reasons:
        return None, tuple(ExtractionNotice("unsupported-semantics", reason) for reason in reasons)
    return MolecularGraph(label, tuple(atoms), tuple(bonds)), ()


def _fragments_inside_label_group(group: Group | AltGroup) -> list[Fragment]:
    """Collect fragments nested in a label alternative, including nested groups."""
    fragments = list(group.fragments)
    for nested_group in group.groups:
        fragments.extend(_fragments_inside_label_group(nested_group))
    if isinstance(group, Group):
        for nested_alt_group in group.alt_groups:
            fragments.extend(_fragments_inside_label_group(nested_alt_group))
    return fragments


def _fragments_in_alt_group(alt_group: AltGroup) -> list[Fragment]:
    """Collect alternative fragments, which are not independent molecules."""
    return _fragments_inside_label_group(alt_group)


def _independent_group_fragments(group: Group) -> tuple[list[Fragment], list[Fragment]]:
    """Separate ordinary group molecules from nested alternative label graphs."""
    fragments = list(group.fragments)
    label_fragments: list[Fragment] = []
    for nested_group in group.groups:
        nested_fragments, nested_labels = _independent_group_fragments(nested_group)
        fragments.extend(nested_fragments)
        label_fragments.extend(nested_labels)
    for alt_group in group.alt_groups:
        label_fragments.extend(_fragments_in_alt_group(alt_group))
    return fragments, label_fragments


def extract_cdxml_graphs(document: CDXMLDocument) -> GraphExtraction:
    """Extract ordinary molecules and flag non-independent label alternatives."""
    graphs: list[MolecularGraph] = []
    notices: list[ExtractionNotice] = []
    fragments: list[Fragment] = []
    nested_label_fragments: list[Fragment] = []
    for page in document.pages:
        fragments.extend(page.fragments)
        for group in page.groups:
            group_fragments, group_label_fragments = _independent_group_fragments(group)
            fragments.extend(group_fragments)
            nested_label_fragments.extend(group_label_fragments)
        for alt_group in page.alt_groups:
            nested_label_fragments.extend(_fragments_in_alt_group(alt_group))

    handled_ids = {id(fragment.raw_element) for fragment in (*fragments, *nested_label_fragments)}
    unhandled_fragments = [
        fragment
        for fragment in document.find(Fragment)
        if id(fragment.raw_element) not in handled_ids
    ]

    if nested_label_fragments:
        notices.append(
            ExtractionNotice(
                "nested-label-fragment",
                f"{len(nested_label_fragments)} fragment(s) inside AltGroup label alternatives "
                "are not treated as independent molecules",
            )
        )
    for fragment in unhandled_fragments:
        parent = fragment.raw_element.getparent()
        parent_tag = parent.tag if parent is not None and isinstance(parent.tag, str) else None
        if parent_tag == "n":
            code = "node-expansion-fragment"
            message = (
                f"fragment {fragment.id!r} is nested under a node and may represent an "
                "abbreviation expansion, not an independent molecule"
            )
        else:
            code = "unhandled-nested-fragment"
            message = (
                f"fragment {fragment.id!r} has an unsupported nesting context "
                f"({parent_tag or 'unknown parent'})"
            )
        notices.append(ExtractionNotice(code, message))
    for fragment in fragments:
        graph, fragment_notices = _fragment_graph(fragment)
        notices.extend(fragment_notices)
        if graph is not None:
            graphs.append(graph)

    if (
        len(document.reaction_schemes)
        or len(document.arrows)
        or any(len(page.reaction_steps) for page in document.pages)
    ):
        notices.append(
            ExtractionNotice(
                "reaction-roles-not-compared",
                "reaction steps, arrows, and reactant/product roles are outside this subset",
            )
        )
    return GraphExtraction(
        len(fragments),
        tuple(graphs),
        tuple(notices),
        nested_label_fragment_count=len(nested_label_fragments),
        unhandled_fragment_count=len(unhandled_fragments),
    )


def _rdkit_modules() -> tuple[_RDChemModule, str]:
    try:
        chem = cast(_RDChemModule, importlib.import_module("rdkit.Chem"))
        base = cast(_RDBaseModule, importlib.import_module("rdkit.rdBase"))
    except ModuleNotFoundError as error:
        if error.name is not None and error.name.startswith("rdkit"):
            raise RDKitUnavailable(
                "RDKit is optional; run with `uv run --with 'rdkit>=2024.3' "
                "python -m tools.rdkit_differential`"
            ) from error
        raise
    has_support = getattr(chem, "HasChemDrawCDXSupport", None)
    if callable(has_support) and not has_support():
        raise RDKitUnavailable(
            "this RDKit build lacks the optional ChemDraw CDXML parser extension"
        )
    return chem, str(base.rdkitVersion)


def _rdkit_graph(molecule: _RDMolecule, index: int) -> tuple[MolecularGraph | None, str | None]:
    atom_count = molecule.GetNumAtoms()
    if atom_count > _MAX_GRAPH_ATOMS:
        return (
            None,
            f"RDKit graph has {atom_count} atoms; the comparison limit is {_MAX_GRAPH_ATOMS}",
        )
    atoms: list[GraphAtom] = []
    conformer = molecule.GetConformer() if molecule.GetNumConformers() else None
    for atom_index in range(atom_count):
        atom = molecule.GetAtomWithIdx(atom_index)
        atomic_number = atom.GetAtomicNum()
        if not 1 <= atomic_number <= 118:
            return None, f"RDKit atom {atom_index} is a query/wildcard atom"
        position: tuple[float, float] | None = None
        if conformer is not None:
            point = conformer.GetAtomPosition(atom_index)
            if math.isfinite(point.x) and math.isfinite(point.y):
                position = (float(point.x), float(point.y))
        atoms.append(
            GraphAtom(
                atomic_number=atomic_number,
                formal_charge=atom.GetFormalCharge(),
                isotope=atom.GetIsotope(),
                position=position,
            )
        )

    bonds: list[GraphBond] = []
    seen_edges: set[tuple[int, int]] = set()
    for bond in molecule.GetBonds():
        begin = bond.GetBeginAtomIdx()
        end = bond.GetEndAtomIdx()
        edge = (min(begin, end), max(begin, end))
        if begin == end:
            return None, "RDKit graph contains a self-edge"
        if edge in seen_edges:
            return None, "RDKit graph contains parallel edges"
        seen_edges.add(edge)
        order = "aromatic" if bond.GetIsAromatic() else str(bond.GetBondType()).casefold()
        if order not in {"single", "double", "triple", "aromatic"}:
            return None, f"RDKit bond has unsupported order {order!r}"
        bonds.append(GraphBond(begin, end, order))
    return MolecularGraph(None, tuple(atoms), tuple(bonds)), None


def extract_rdkit_graphs(path: Path) -> tuple[GraphExtraction, str]:
    """Parse a CDXML path through RDKit using its documented file reader."""
    chem, version = _rdkit_modules()
    raw_molecules = chem.MolsFromCDXMLFile(str(path), sanitize=False, removeHs=False)
    molecules = tuple(raw_molecules)
    graphs: list[MolecularGraph] = []
    notices: list[ExtractionNotice] = []
    for index, raw_molecule in enumerate(molecules):
        graph, reason = _rdkit_graph(cast(_RDMolecule, raw_molecule), index)
        if graph is None:
            notices.append(
                ExtractionNotice("rdkit-unsupported-semantics", reason or "molecule was skipped")
            )
        else:
            graphs.append(graph)
    return GraphExtraction(len(molecules), tuple(graphs), tuple(notices)), version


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


def _coordinate_for_mapping(
    source: MolecularGraph,
    target: MolecularGraph,
    mappings: tuple[tuple[int, ...], ...],
) -> tuple[tuple[int, ...], _CoordinateResult]:
    if not mappings:
        return (), _CoordinateResult("unavailable", None, None)
    scored = [(mapping, _coordinate_shape(source, target, mapping)) for mapping in mappings]
    comparable = [
        item
        for item in scored
        if item[1].state == "compared" and item[1].relative_rms_error is not None
    ]
    if comparable:
        return min(comparable, key=lambda item: item[1].relative_rms_error or 0.0)
    return scored[0]


def _pair_graphs(
    source_graphs: tuple[MolecularGraph, ...], target_graphs: tuple[MolecularGraph, ...]
) -> tuple[tuple[_PairMatch, ...], bool]:
    if len(source_graphs) != len(target_graphs):
        return (), False
    options: list[list[tuple[int, tuple[tuple[int, ...], ...], bool]]] = []
    for source in source_graphs:
        source_options: list[tuple[int, tuple[tuple[int, ...], ...], bool]] = []
        for target_index, target in enumerate(target_graphs):
            mappings, truncated = graph_isomorphisms(source, target)
            if mappings:
                source_options.append((target_index, mappings, truncated))
        if not source_options:
            return (), False
        options.append(source_options)

    order = sorted(range(len(options)), key=lambda index: len(options[index]))
    assignment: dict[int, _PairMatch] = {}
    used: set[int] = set()

    def search(depth: int) -> bool:
        if depth == len(order):
            return True
        source_index = order[depth]
        source = source_graphs[source_index]
        for target_index, mappings, truncated in options[source_index]:
            if target_index in used:
                continue
            target = target_graphs[target_index]
            mapping, coordinate = _coordinate_for_mapping(source, target, mappings)
            assignment[source_index] = _PairMatch(
                source_index, target_index, mapping, coordinate, truncated
            )
            used.add(target_index)
            if search(depth + 1):
                return True
            used.remove(target_index)
            del assignment[source_index]
        return False

    if not search(0):
        return (), False
    return tuple(assignment[index] for index in range(len(source_graphs))), True


def compare_graph_extractions(
    source: GraphExtraction,
    target: GraphExtraction,
    *,
    coordinate_tolerance: float = _DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Compare supported graph properties and return JSON-ready findings."""
    if coordinate_tolerance < 0 or not math.isfinite(coordinate_tolerance):
        raise ValueError("coordinate_tolerance must be finite and non-negative")

    findings: list[dict[str, object]] = []
    warnings = [
        {"code": notice.code, "message": notice.message}
        for notice in (*source.notices, *target.notices)
    ]
    comparison_blocked = any(
        notice.blocks_comparison for notice in (*source.notices, *target.notices)
    )
    counts: dict[str, object] = {
        "source_cdxml_fragments": source.fragment_count,
        "source_nested_label_fragments": source.nested_label_fragment_count,
        "source_unhandled_nested_fragments": source.unhandled_fragment_count,
        "rdkit_molecules": target.fragment_count,
        "source_supported_graphs": len(source.graphs),
        "rdkit_supported_graphs": len(target.graphs),
    }

    if comparison_blocked:
        return {
            "outcome": "inconclusive",
            "counts": counts,
            "findings": findings,
            "warnings": warnings,
            "graph_pairs": [],
        }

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

    if source.fragment_count != target.fragment_count:
        findings.append(
            {
                "code": "fragment-count",
                "source": source.fragment_count,
                "rdkit": target.fragment_count,
                "message": "CDXML fragments and RDKit parsed molecules have different counts.",
            }
        )
    if source_atoms != target_atoms:
        findings.append(
            {
                "code": "atom-properties",
                "source": _counter_records(source_atoms),
                "rdkit": _counter_records(target_atoms),
                "message": "Element, formal-charge, or isotope counts differ.",
            }
        )
    if source_bonds != target_bonds:
        findings.append(
            {
                "code": "bond-orders",
                "source": dict(sorted(source_bonds.items())),
                "rdkit": dict(sorted(target_bonds.items())),
                "message": "Supported bond-order counts differ.",
            }
        )
    if source_components != target_components:
        findings.append(
            {
                "code": "connected-components",
                "source": source_components,
                "rdkit": target_components,
                "message": "The supported graphs have different connected-component counts.",
            }
        )

    pairs: tuple[_PairMatch, ...] = ()
    paired = False
    truncated = False
    if len(source.graphs) == len(target.graphs):
        pairs, paired = _pair_graphs(source.graphs, target.graphs)
        if not paired:
            # A search cap is conservative: report an inconclusive investigation,
            # rather than turning an unresolved large graph into a claimed mismatch.
            truncated = any(
                graph_isomorphisms(source_graph, target_graph)[1]
                for source_graph in source.graphs
                for target_graph in target.graphs
            )
            if truncated:
                warnings.append(
                    {
                        "code": "graph-isomorphism-search-limit",
                        "message": "Graph matching reached its search cap; topology is unresolved.",
                    }
                )
                comparison_blocked = True
            else:
                findings.append(
                    {
                        "code": "graph-topology",
                        "source": "supported CDXML graph set",
                        "rdkit": "parsed RDKit graph set",
                        "message": "No atom/bond-labelled graph isomorphism was found.",
                    }
                )
    else:
        if len(source.graphs) != len(target.graphs):
            findings.append(
                {
                    "code": "molecule-count",
                    "source": len(source.graphs),
                    "rdkit": len(target.graphs),
                    "message": "The supported CDXML and RDKit graph counts differ.",
                }
            )

    pair_records: list[dict[str, object]] = []
    if paired:
        for pair in pairs:
            coordinate = pair.coordinate
            pair_records.append(
                {
                    "source_fragment_id": source.graphs[pair.source_index].source_id,
                    "rdkit_molecule_index": pair.target_index,
                    "coordinate_state": coordinate.state,
                    "coordinate_scale_target_to_source": coordinate.scale_target_to_source,
                    "coordinate_relative_rms_error": coordinate.relative_rms_error,
                }
            )
            if pair.mapping_search_truncated:
                warnings.append(
                    {
                        "code": "graph-isomorphism-mappings-truncated",
                        "message": "Only an initial set of equivalent atom mappings was evaluated.",
                    }
                )
                comparison_blocked = True
            if coordinate.state == "unavailable":
                warnings.append(
                    {
                        "code": "coordinates-unavailable",
                        "message": "A complete 2D coordinate-shape comparison was not possible.",
                    }
                )
                comparison_blocked = True
            elif coordinate.state == "not-applicable":
                warnings.append(
                    {
                        "code": "coordinates-not-applicable",
                        "message": (
                            "A single-atom graph has no pairwise coordinate shape to compare."
                        ),
                    }
                )
            elif (
                coordinate.relative_rms_error is not None
                and coordinate.relative_rms_error > coordinate_tolerance
            ):
                findings.append(
                    {
                        "code": "coordinate-shape",
                        "source": "CDXML pairwise distances",
                        "rdkit": {
                            "scale_target_to_source": coordinate.scale_target_to_source,
                            "relative_rms_error": coordinate.relative_rms_error,
                        },
                        "message": "2D coordinate shape differs beyond the configured tolerance.",
                    }
                )

    if findings:
        outcome = "investigation"
    elif comparison_blocked:
        outcome = "inconclusive"
    else:
        outcome = "matched"
    return {
        "outcome": outcome,
        "counts": counts,
        "findings": findings,
        "warnings": warnings,
        "graph_pairs": pair_records,
    }


def compare_fixture(
    fixture: CorpusFixture,
    repository_root: Path,
    *,
    coordinate_tolerance: float = _DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Run one optional RDKit parse and compare its supported graph subset."""
    fixture_path = repository_root / fixture.file
    record: dict[str, object] = {
        "fixture_id": fixture.fixture_id,
        "file": fixture.file,
        "sha256": fixture.sha256,
        "source_application_claim": {
            "application": fixture.application,
            "version": fixture.application_version,
            "platform": fixture.platform,
            "metadata_basis": fixture.application_metadata_basis,
            "independently_verified": fixture.independently_verified,
        },
    }
    try:
        source = extract_cdxml_graphs(CDXMLDocument.from_file(fixture_path))
        target, version = extract_rdkit_graphs(fixture_path)
        record["rdkit_version"] = version
        record.update(
            compare_graph_extractions(source, target, coordinate_tolerance=coordinate_tolerance)
        )
    except RDKitUnavailable:
        raise
    except Exception as error:
        record.update(
            {
                "outcome": "inconclusive",
                "counts": {},
                "findings": [],
                "warnings": [
                    {
                        "code": "comparison-error",
                        "message": f"{type(error).__name__}: {error}",
                    }
                ],
                "graph_pairs": [],
            }
        )
    return record


def run_differential(
    corpus: Corpus,
    *,
    fixture_ids: tuple[str, ...] = (),
    coordinate_tolerance: float = _DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Run all or selected registered corpus files and return a JSON-ready report."""
    selected = set(fixture_ids)
    by_id = {fixture.fixture_id: fixture for fixture in corpus.fixtures}
    missing = selected - by_id.keys()
    if missing:
        raise CorpusError(f"unknown corpus fixture IDs: {', '.join(sorted(missing))}")
    fixtures = (
        [by_id[fixture_id] for fixture_id in fixture_ids] if fixture_ids else list(corpus.fixtures)
    )
    _, version = _rdkit_modules()
    reports = [
        compare_fixture(
            fixture,
            corpus.repository_root,
            coordinate_tolerance=coordinate_tolerance,
        )
        for fixture in fixtures
    ]
    return {
        "schema_version": 1,
        "tool": "cdxml-om-rdkit-differential",
        "rdkit_version": version,
        "comparison_scope": [
            "atomic numbers",
            "formal charges",
            "isotopes",
            "common covalent bond orders",
            "atom/bond topology",
            "connected components",
            "2D coordinate shape up to rotation, reflection, translation, and uniform scale",
        ],
        "not_compared": [
            "stereochemistry",
            "reaction roles and atom maps",
            "query atoms and bonds",
            "implicit-hydrogen and valence semantics",
            "rich text, graphics, resources, and other document presentation objects",
        ],
        "coordinate_relative_rms_tolerance": coordinate_tolerance,
        "fixtures": reports,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, help="corpus manifest path")
    parser.add_argument("--fixture", action="append", default=[], help="fixture ID to compare")
    parser.add_argument("--coordinate-tolerance", type=float, default=_DEFAULT_COORDINATE_TOLERANCE)
    parser.add_argument("--output", type=Path, help="write JSON report to this path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        corpus = load_corpus(args.manifest) if args.manifest is not None else load_corpus()
        report = run_differential(
            corpus,
            fixture_ids=tuple(args.fixture),
            coordinate_tolerance=args.coordinate_tolerance,
        )
    except (CorpusError, OSError, ValueError, RDKitUnavailable) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output is None:
        sys.stdout.write(encoded)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
        outcomes = Counter(
            str(item["outcome"]) for item in cast(list[dict[str, object]], report["fixtures"])
        )
        print(
            f"Wrote RDKit differential report: {args.output} "
            f"({dict(sorted(outcomes.items()))}); differences are investigation evidence."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
