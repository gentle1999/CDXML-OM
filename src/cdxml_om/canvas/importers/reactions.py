"""Adapt reaction participants in their source order, without executing a reaction."""

from __future__ import annotations

import re

from ._rdkit import Atom, Bond, Chemistry, EditableMolecule, Molecule, load, load_reactions
from .model import Depiction, ReactionDepiction, ViewSelector
from .rdkit import depict

# RDKit turns even a concrete RXN element into an atomic-number query. Accept
# just equality predicates representable on the new atom. Fail closed on any
# additional predicate or unrecognised query description.
_ATOM = re.compile(
    r"Atom(?:AtomicNum|Type|HCount|Isotope|FormalCharge|NumRadicalElectrons) -?\d+ = val"
)
_BOND = re.compile(r"(?:SingleOrAromaticBond 1|BondOrder (?:1|2|3|12|17)) = val")
_CONCRETE_BONDS = {"SINGLE", "DOUBLE", "TRIPLE", "AROMATIC", "DATIVE"}


def _element(chem: Chemistry, atom: Atom, index: int) -> Atom:
    conditions = [line.strip() for line in atom.DescribeQuery().splitlines()]
    if not atom.GetAtomicNum() or any(
        test != "AtomAnd" and not _ATOM.fullmatch(test) for test in conditions
    ):
        raise ValueError(f"unsupported SMARTS atom query at index {index}")
    return chem.Atom(atom)


def _replace_bond(chem: Chemistry, mol: EditableMolecule, source: Bond) -> None:
    index = source.GetIdx()
    kind = source.GetBondType()
    if str(kind) not in _CONCRETE_BONDS or not _BOND.fullmatch(source.DescribeQuery().strip()):
        raise ValueError(f"unsupported SMARTS bond query at index {index}")
    # Replace in place to preserve atom order, tetrahedral parity, conformers
    # and bond indices. The stereo neighbours need the bond's owning graph.
    # Parsing a standalone "->" yields a directional token (DATIVER).
    # The graph already encodes direction as the donor and acceptor indices.
    concrete = chem.BondFromSmiles("-")
    concrete.SetBondType(kind)
    mol.ReplaceBond(index, concrete, preserveProps=True)
    bond = mol.GetBondWithIdx(index)
    bond.SetIsAromatic(source.GetIsAromatic())
    bond.SetBondDir(source.GetBondDir())
    neighbors = tuple(source.GetStereoAtoms())
    if len(neighbors) == 2:
        bond.SetStereoAtoms(*neighbors)
    bond.SetStereo(source.GetStereo())


def _concrete(chem: Chemistry, template: Molecule) -> Molecule:
    for i in range(template.GetNumAtoms()):
        atom = template.GetAtomWithIdx(i)
        if (
            atom.HasProp("molInversionFlag")
            and atom.GetProp("molInversionFlag") in ("1", "2")
            and str(atom.GetChiralTag()) == "CHI_UNSPECIFIED"
        ):
            raise ValueError("relative stereochemistry requires a specified chiral centre")
    if not template.HasQuery():
        return template
    result = chem.RWMol(template)
    for i in range(template.GetNumAtoms()):
        atom = template.GetAtomWithIdx(i)
        if atom.HasQuery():
            result.ReplaceAtom(i, _element(chem, atom, i), preserveProps=True)
    for bond in template.GetBonds():
        if bond.HasQuery():
            _replace_bond(chem, result, bond)
    chem.SanitizeMol(result)
    # Implicit valence and aromaticity are known only after sanitization.
    # Confirm the concrete graph actually satisfies every original predicate.
    for i in range(template.GetNumAtoms()):
        atom = template.GetAtomWithIdx(i)
        if atom.HasQuery() and not atom.Match(result.GetAtomWithIdx(i)):
            raise ValueError(f"SMARTS atom query at index {i} is not a concrete element")
    for bond in template.GetBonds():
        if bond.HasQuery() and not bond.Match(result.GetBondWithIdx(bond.GetIdx())):
            raise ValueError(f"SMARTS bond query at index {bond.GetIdx()} is not a concrete bond")
    return result


def depict_reaction(
    reaction: object,
    *,
    explicit_metal_hydrogens: bool = False,
    select_view: ViewSelector | None = None,
    clean_up: bool = False,
    chain_angle: float | None = None,
) -> ReactionDepiction:
    """Adapt a ChemicalReaction, rejecting queries beyond concrete drawings."""
    rx = load_reactions()
    if not isinstance(reaction, rx.ChemicalReaction):
        raise TypeError("expected an RDKit ChemicalReaction")
    reactants, products = reaction.GetReactants(), reaction.GetProducts()
    if not reactants or not products:
        raise ValueError("a reaction requires both reactants and products")
    chem, _ = load()

    def rows(role: str, molecules: tuple[Molecule, ...]) -> tuple[Depiction, ...]:
        drawings: list[Depiction] = []
        for i, mol in enumerate(molecules):
            try:
                drawings.append(
                    depict(
                        _concrete(chem, mol),
                        explicit_metal_hydrogens=explicit_metal_hydrogens,
                        select_view=select_view,
                        clean_up=clean_up,
                        chain_angle=chain_angle,
                    )
                )
            except (ValueError, RuntimeError) as error:
                raise ValueError(f"cannot depict {role} {i}, {error}") from error
        return tuple(drawings)

    return ReactionDepiction(
        rows("reactant", reactants),
        rows("product", products),
        rows("agent", reaction.GetAgents()),
    )
