"""Pair whole molecules by matching topology first and preserving compatible shapes."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from .graphs import MolecularGraph
from .matching import graph_isomorphisms


@dataclass(frozen=True, slots=True)
class _CoordinateResult:
    state: str
    scale_target_to_source: float | None
    relative_rms_error: float | None


@dataclass(frozen=True, slots=True)
class PairMatch:
    source_index: int
    target_index: int
    mapping: tuple[int, ...]
    coordinate: _CoordinateResult
    mapping_search_truncated: bool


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


@dataclass(frozen=True, slots=True)
class Pairing:
    pairs: tuple[PairMatch, ...] | None
    capped: bool


def _augment(
    options: list[list[PairMatch]],
    start: int,
    selected: dict[int, PairMatch],
    occupied: dict[int, int],
) -> bool:
    """Reassign along an alternating path ending at an unused target."""
    queue = deque([start])
    reached: dict[int, PairMatch] = {}
    while queue:
        for pair in options[queue.popleft()]:
            right = pair.target_index
            if right in reached:
                continue
            reached[right] = pair
            if right in occupied:
                queue.append(occupied[right])
                continue
            while True:
                edge = reached[right]
                old = selected.get(edge.source_index)
                selected[edge.source_index] = edge
                occupied[right] = edge.source_index
                if old is None:
                    return True
                right = old.target_index
    return False


def _assign(options: list[list[PairMatch]]) -> tuple[PairMatch, ...] | None:
    """Find a one-to-one assignment with the most constrained graphs first."""
    selected: dict[int, PairMatch] = {}
    occupied: dict[int, int] = {}
    for start in sorted(range(len(options)), key=lambda i: len(options[i])):
        if not _augment(options, start, selected, occupied):
            return None
    return tuple(selected[i] for i in range(len(options)))


def _fits(match: PairMatch, tolerance: float) -> bool:
    error = match.coordinate.relative_rms_error
    return match.coordinate.state == "not-applicable" or (error is not None and error <= tolerance)


def pair_graphs(
    source_graphs: tuple[MolecularGraph, ...],
    target_graphs: tuple[MolecularGraph, ...],
    tolerance: float,
) -> Pairing:
    """Prefer a full shape-compatible pairing when multiple topologies are equal."""
    if len(source_graphs) != len(target_graphs):
        return Pairing(None, False)
    options: list[list[PairMatch]] = []
    capped = False
    for i, source in enumerate(source_graphs):
        choices: list[PairMatch] = []
        for j, target in enumerate(target_graphs):
            mappings, truncated = graph_isomorphisms(source, target)
            capped |= truncated
            if mappings:
                mapping, coordinate = _coordinate_for_mapping(source, target, mappings)
                choices.append(PairMatch(i, j, mapping, coordinate, truncated))
        options.append(choices)
    compatible = [[pair for pair in choices if _fits(pair, tolerance)] for choices in options]
    pairs = _assign(compatible)
    if pairs is None:
        pairs = _assign(options)
    return Pairing(pairs, capped)
