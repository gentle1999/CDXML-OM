"""Adapt the visible sequence and the independent names in ChemDraw's dictionary."""

from __future__ import annotations

from itertools import pairwise

from cdxml_om._generated.enums import (
    Connectivity,
    ExternalConnectionType,
    Justification,
    LabelJustification,
    NodeType,
    SequenceType,
)
from cdxml_om._generated.models import Fragment, Node

from ...chemistry import (
    AtomSpec,
    AtomText,
    BondSpec,
    Glyph,
    MoleculeSpec,
    SequenceDrawing,
    TypeStyle,
)
from ...coordinates import Unit
from ...stylesheet import StyleSettings
from ..readers import optional
from .values import explicit

_PEPTIDE = dict(
    zip(
        "ARNDCQEGHILKMFPSTWYV",
        "Ala Arg Asn Asp Cys Gln Glu Gly His Ile Leu Lys Met Phe Pro Ser Thr Trp Tyr Val".split(),
        strict=True,
    )
)
_NUCLEIC = (ExternalConnectionType.DNA, ExternalConnectionType.RNA)
_TYPES = {
    ExternalConnectionType.PEPTIDE: SequenceType.PEPTIDE,
    ExternalConnectionType.DNA: SequenceType.DNA,
    ExternalConnectionType.RNA: SequenceType.RNA,
    ExternalConnectionType.RESIDUE: SequenceType.BIOPOLYMER,
}


def _nickname(sequence: SequenceType, label: str) -> str:
    # A bare C, S, T or U can be parsed as an element or isotope on open.
    # Only translate known one-letter codes, never a user's custom alias.
    if len(label) == 1:
        if sequence is SequenceType.PEPTIDE1:
            return _PEPTIDE.get(label, label)
        if sequence is SequenceType.DNA and label in "ACGT":
            return "d" + label
        if sequence is SequenceType.RNA and label in "ACGU":
            return "r" + label
    return label


def inferred_sequence(graph: Fragment) -> SequenceType | None:
    """Native Save As often keeps the residue roles but omits SequenceType."""
    kind = None
    widths: set[int] = set()
    for node in graph.nodes:
        role = explicit(node, Node.external_connection_type)
        if role is ExternalConnectionType.TERMINUS:
            continue
        if role not in _TYPES or (kind is not None and role is not kind):
            return None
        if len(node.texts) != 1 or not (label := node.texts[0].plain_text):
            return None
        kind = role
        widths.add(len(label))
    if kind is ExternalConnectionType.PEPTIDE:
        if widths == {1}:
            return SequenceType.PEPTIDE1
        if widths == {3}:
            return SequenceType.PEPTIDE3
    return _TYPES[kind] if kind is not None else None


def reverse_nucleotides(graph: Fragment) -> bool:
    """Undo native storage order only for a complete reverse-directed path."""
    if len(graph.nodes) < 2 or len(graph.bonds) != len(graph.nodes) - 1:
        return False
    role = explicit(graph.nodes[0], Node.external_connection_type)
    if role not in _NUCLEIC or any(
        explicit(node, Node.external_connection_type) is not role for node in graph.nodes
    ):
        return False
    links = optional(lambda: {(bond.end, bond.begin) for bond in graph.bonds})
    return links is not None and all(pair in links for pair in pairwise(graph.nodes))


def sequence_drawing(kind: str, labels: tuple[str, ...], sheet: StyleSettings) -> SequenceDrawing:
    sequence = next((s for s in SequenceType if s.casefold() == kind.casefold()), None)
    if sequence is None:
        raise ValueError(f"unknown sequence type {kind!r}")
    connection = {
        SequenceType.PEPTIDE: ExternalConnectionType.PEPTIDE,
        SequenceType.PEPTIDE1: ExternalConnectionType.PEPTIDE,
        SequenceType.PEPTIDE3: ExternalConnectionType.PEPTIDE,
        SequenceType.DNA: ExternalConnectionType.DNA,
        SequenceType.RNA: ExternalConnectionType.RNA,
        SequenceType.BIOPOLYMER: ExternalConnectionType.RESIDUE,
    }.get(sequence)
    if connection is None:
        raise ValueError("a contracted chain needs a known sequence type")
    size = Unit.PT.convert(sheet.label_size, Unit.CM)
    style = TypeStyle(font=sheet.label_font, size_cm=size, face=(sheet.label_face or 0) & ~96)
    residues: list[AtomSpec] = []
    for label in labels:
        caption = AtomText(
            glyphs=(Glyph(label, style, inherited_size=True),),
            offset_cm=(0.0, 0.39 * size),
            alignment=LabelJustification.CENTER,
            justification=Justification.CENTER,
        )
        residues.append(
            AtomSpec(
                kind=NodeType.GENERIC_NICKNAME,
                nickname=_nickname(sequence, label),
                connection_type=connection,
                letters=(caption,),
                inherited_color=sheet.atom_ink,
            )
        )
    return SequenceDrawing(
        MoleculeSpec(sequence=sequence, reverse_sequence_nodes=connection in _NUCLEIC),
        tuple(residues),
        BondSpec(connectivity=Connectivity.STAGGERED, inherited_color=sheet.ink),
    )
