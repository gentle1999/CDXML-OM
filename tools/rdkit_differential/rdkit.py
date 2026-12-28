"""Read RDKit molecules behind a lazy, optional dependency."""

from __future__ import annotations

import importlib
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol, cast

from .graphs import ExtractionNotice, GraphAtom, GraphBond, GraphExtraction, MolecularGraph
from .matching import MAX_GRAPH_ATOMS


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


def rdkit_modules() -> tuple[_RDChemModule, str]:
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
    if atom_count > MAX_GRAPH_ATOMS:
        return (
            None,
            f"RDKit graph has {atom_count} atoms; the comparison limit is {MAX_GRAPH_ATOMS}",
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
    chem, version = rdkit_modules()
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
