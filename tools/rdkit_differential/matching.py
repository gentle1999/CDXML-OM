"""Match atoms in a single molecular graph with explicit search limits."""

from __future__ import annotations

from .graphs import AtomIdentity, MolecularGraph, NeighborSignature

MAX_GRAPH_ATOMS = 128
_MAX_ISOMORPHISM_STATES = 50_000
_MAX_ISOMORPHISMS = 64


def _graph_edge_map(graph: MolecularGraph) -> dict[tuple[int, int], str]:
    return {
        (min(bond.begin, bond.end), max(bond.begin, bond.end)): bond.order for bond in graph.bonds
    }


def _profiles(
    graph: MolecularGraph, edges: dict[tuple[int, int], str]
) -> list[tuple[AtomIdentity, tuple[NeighborSignature, ...]]]:
    neighbors: list[list[NeighborSignature]] = [[] for _ in graph.atoms]
    for (left, right), order in edges.items():
        neighbors[left].append((graph.atoms[right].identity, order))
        neighbors[right].append((graph.atoms[left].identity, order))
    return [
        (atom.identity, tuple(sorted(adjacent)))
        for atom, adjacent in zip(graph.atoms, neighbors, strict=True)
    ]


def graph_isomorphisms(
    source: MolecularGraph,
    target: MolecularGraph,
    *,
    max_states: int = _MAX_ISOMORPHISM_STATES,
    max_mappings: int = _MAX_ISOMORPHISMS,
) -> tuple[tuple[tuple[int, ...], ...], bool]:
    """Return source-to-target atom mappings and whether the search was capped."""
    if len(source.atoms) > MAX_GRAPH_ATOMS or len(target.atoms) > MAX_GRAPH_ATOMS:
        return (), True
    if len(source.atoms) != len(target.atoms) or len(source.bonds) != len(target.bonds):
        return (), False
    if not source.atoms:
        return ((),), False

    source_edges = _graph_edge_map(source)
    target_edges = _graph_edge_map(target)
    source_profiles = _profiles(source, source_edges)
    target_profiles = _profiles(target, target_edges)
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
