"""Optional graph-level comparisons between CDXML-OM and RDKit.

This development tool imports RDKit lazily. It is not part of the runtime API
and a reported difference is evidence for investigation, not proof of a CDXML-OM
defect or of RDKit correctness.
"""

from .cli import main
from .comparison import compare_graph_extractions
from .graphs import (
    AtomIdentity,
    ExtractionNotice,
    GraphAtom,
    GraphBond,
    GraphExtraction,
    MolecularGraph,
    NeighborSignature,
)
from .matching import graph_isomorphisms
from .rdkit import RDKitUnavailable, extract_rdkit_graphs
from .report import compare_fixture, run_differential
from .source import extract_cdxml_graphs

__all__ = [
    "AtomIdentity",
    "ExtractionNotice",
    "GraphAtom",
    "GraphBond",
    "GraphExtraction",
    "MolecularGraph",
    "NeighborSignature",
    "RDKitUnavailable",
    "compare_fixture",
    "compare_graph_extractions",
    "extract_cdxml_graphs",
    "extract_rdkit_graphs",
    "graph_isomorphisms",
    "main",
    "run_differential",
]
