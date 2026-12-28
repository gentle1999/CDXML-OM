"""Locate the substituent bonds of a labelled axis in either molecular graph."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from typing import TypeVar

_Vertex = TypeVar("_Vertex", bound=Hashable)
_Edge = TypeVar("_Edge", bound=Hashable)


def terminals(
    center: _Vertex, contacts: Callable[[_Vertex], Iterable[tuple[_Edge, _Vertex, object]]]
) -> tuple[tuple[_Vertex, tuple[_Edge, ...]], tuple[_Vertex, tuple[_Edge, ...]]]:
    """Follow both halves to the same depth, preserving local substituent order."""
    seen = {center}
    ends: list[tuple[_Vertex, tuple[_Edge, ...]]] = []
    distances: list[int] = []
    for link, current, order in contacts(center):
        depth = 1
        while order == 2 and current not in seen:
            seen.add(current)
            edges = [row for row in contacts(current) if row[0] != link]
            if len(edges) == 1 and edges[0][2] == 2:
                link, current, order = edges[0]
                depth += 1
                continue
            if len(edges) in (1, 2) and all(row[2] == 1 for row in edges):
                ends.append((current, tuple(row[0] for row in edges)))
                distances.append(depth)
                break
            raise ValueError("incomplete allene stereochemistry")
        else:
            raise ValueError("invalid allene axis")
    if len(ends) != 2 or distances[0] != distances[1]:
        raise ValueError("allene tag must be at the middle of the axis")
    return ends[0], ends[1]
