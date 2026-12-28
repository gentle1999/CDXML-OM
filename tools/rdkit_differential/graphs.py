"""Value objects shared by the two independent graph extractors."""

from __future__ import annotations

from dataclasses import dataclass

AtomIdentity = tuple[int, int, int]
NeighborSignature = tuple[AtomIdentity, str]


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
