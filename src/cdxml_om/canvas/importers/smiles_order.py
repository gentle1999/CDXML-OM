"""Translate between SMILES encounter order and graph-local stereochemistry."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..stereochemistry import StereoCenter, StereoClass
from . import axial, coordination
from ._rdkit import Atom, Molecule, load

# RDKit handles chemical syntax. A ring digit occupies its neighbour slot
# immediately, even if the corresponding edge is created much later.
_ITEM = re.compile(r"\[[^]]+\]|Br|Cl|[A-Za-z*]|%\([0-9]+\)|%[0-9]{2}|[0-9().]")
_TAG = re.compile(r"@(SP|TB|OH)([0-9]*)")
_ELEMENT = re.compile(r"\[([0-9]*[A-Z][a-z]?)(?:@(?:SP|TB|OH|AL)[0-9]*|@@?)?")


@dataclass(frozen=True, slots=True)
class _Visit:
    token: re.Match[str]
    incoming: int
    neighbors: list[int]


def _visits(text: str, count: int) -> list[_Visit]:
    atoms: list[_Visit] = []
    branches: list[int | None] = []
    rings: dict[int, tuple[int, int]] = {}
    current: int | None = None
    for match in _ITEM.finditer(text):
        token = match[0]
        if token == "(":
            branches.append(current)
        elif token == ")":
            current = branches.pop()
        elif token == ".":
            current = None
        elif token[0].isdigit() or token[0] == "%":
            if current is None:
                raise ValueError("ring label without an atom in SMILES")
            label = int(token.strip("%()"))
            if label in rings:
                other, slot = rings.pop(label)
                atoms[other].neighbors[slot] = current
                atoms[current].neighbors.append(other)
            else:
                rings[label] = current, len(atoms[current].neighbors)
                atoms[current].neighbors.append(-1)
        else:
            index = len(atoms)
            atoms.append(_Visit(match, int(current is not None), []))
            if current is not None:
                atoms[current].neighbors.append(index)
                atoms[index].neighbors.append(current)
            current = index
    if len(atoms) != count or rings or branches:
        raise ValueError("cannot match stereochemical SMILES to the parsed atoms")
    return atoms


def _indices(
    atom: Atom, i: int, center: StereoCenter, neighbors: list[int], incoming: int
) -> tuple[int, ...]:
    target = {b.GetOtherAtomIdx(i): j for j, b in enumerate(atom.GetBonds())}
    if set(neighbors) != target.keys() or len(neighbors) != center.degree:
        raise ValueError(f"cannot match coordination ligands at atom {i}")
    # In SMILES, virtual sites follow the incoming atom (first at a root).
    # Keep bracket H before vacancies in both orders, so adding explicit H
    # as new edges does not move H to another site.
    indices = [target[n] for n in neighbors]
    indices[incoming:incoming] = range(center.degree, center.capacity)
    return tuple(indices)


def _allene(mol: Molecule, i: int, number: int, neighbors: list[list[int]]) -> int:
    """Exchanging two terminal substituents reverses the sense in either direction."""
    if not number:
        return 0
    links = tuple(b.GetOtherAtomIdx(i) for b in mol.GetAtomWithIdx(i).GetBonds())
    reversed_axis = neighbors[i][0] != links[0]
    for end, edges in axial.allene_ends(mol, i):
        if len(edges) == 1:
            # Implicit H follows the near substituent but precedes the far one.
            flipped = reversed_axis
        else:
            first, last = (mol.GetBondWithIdx(j).GetOtherAtomIdx(end) for j in edges)
            flipped = neighbors[end].index(first) > neighbors[end].index(last)
        if flipped:
            number = 3 - number
    return number


def read_order(text: str, molecules: tuple[Molecule, ...]) -> None:
    """Read the original declaration once, independent of parser release."""
    if not _TAG.search(text) and not ("@" in text and text.count("=") >= 2):
        return
    atoms = _visits(text, sum(mol.GetNumAtoms() for mol in molecules))
    offset = 0
    for mol in molecules:
        part = atoms[offset : offset + mol.GetNumAtoms()]
        neighbors = [[n - offset for n in item.neighbors] for item in part]
        for i, item in enumerate(part):
            atom = mol.GetAtomWithIdx(i)
            if match := _TAG.search(item.token[0]):
                if not atom.HasProp("_chiralPermutation"):
                    raise ValueError(f"lost coordination stereochemistry at atom {i}")
                center = StereoCenter(StereoClass(match[1]), int(match[2] or 0), atom.GetDegree())
                indices = _indices(atom, i, center, neighbors[i], item.incoming)
                normalized = center.remap(indices).normalized(atom.GetNumExplicitHs())
                atom.SetIntProp("_chiralPermutation", normalized.permutation)
            elif str(atom.GetChiralTag()) == "CHI_ALLENE":
                number = int(atom.GetProp("_chiralPermutation"))
                atom.SetIntProp("_chiralPermutation", _allene(mol, i, number, neighbors))
        offset += mol.GetNumAtoms()


def _tagged(token: str, tag: str) -> str:
    if not token.startswith("["):
        return f"[{token}{tag}]"
    match = _ELEMENT.match(token)
    if match is None:
        raise ValueError(f"cannot assign {tag} to {token}")
    return f"[{match[1]}{tag}{token[match.end() :]}"


def write_smiles(mol: Molecule, *, canonical: bool) -> str:
    """Keep RDKit's complete spelling except for output-order-dependent descriptors."""
    if any(str(b.GetStereo()) in axial.ATROP for b in mol.GetBonds()):
        raise ValueError("plain SMILES cannot encode atropisomeric bonds, use to_rdkit()")
    chem, _ = load()
    centers = coordination.centers(mol)
    text = chem.MolToSmiles(mol, canonical=canonical, isomericSmiles=True)
    if not centers:
        return text
    # Older RDKit releases terminate this list with an extra comma.
    order = [int(n) for n in re.findall(r"[0-9]+", mol.GetProp("_smilesAtomOutputOrder"))]
    if sorted(order) != list(range(mol.GetNumAtoms())):
        raise ValueError("incomplete SMILES atom output order")
    atoms = _visits(text, len(order))
    neighbors: list[list[int]] = [[] for _ in order]
    for i, item in zip(order, atoms, strict=True):
        neighbors[i] = [order[n] for n in item.neighbors]
    parts: list[str] = []
    start = 0
    for i, item in zip(order, atoms, strict=True):
        if not (center := centers.get(i)):
            continue
        if center.geometry is StereoClass.ALLENE:
            number = _allene(mol, i, center.permutation, neighbors)
            tag = StereoCenter(center.geometry, number, center.degree).tag
        else:
            indices = _indices(mol.GetAtomWithIdx(i), i, center, neighbors[i], item.incoming)
            inverse = tuple(indices.index(j) for j in range(len(indices)))
            tag = center.remap(inverse).tag
        parts.append(text[start : item.token.start()])
        parts.append(_tagged(item.token[0], tag))
        start = item.token.end()
    return "".join((*parts, text[start:]))
