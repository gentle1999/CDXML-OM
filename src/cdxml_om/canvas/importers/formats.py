"""Read one complete molecular or reaction record, preserving explicit H atoms."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TypeVar

from ..stereochemistry import StereoClass
from . import coordination
from ._rdkit import Chemistry, Molecule, Reaction, load, load_inchi, load_reactions
from .identifiers import check_smiles, check_v2000, check_v3000
from .inchi import read_isotopes
from .smiles_order import read_order

_T = TypeVar("_T")


def _text(text: object, kind: str) -> str:
    if not isinstance(text, str):
        raise TypeError(f"{kind} input must be text")
    if not text.strip() or "\0" in text:
        raise ValueError(f"expected one complete {kind} record")
    return text


def _token(text: str, kind: str) -> str:
    token = _text(text, kind).strip()
    if not token.isascii() or not token.isprintable() or " " in token or "|" in token:
        raise ValueError(f"expected one {kind} without trailing names or extra records")
    return token


def _block(text: str, kind: str) -> tuple[str, list[str]]:
    block = _text(text, kind).replace("\r\n", "\n").replace("\r", "\n").rstrip() + "\n"
    # Preserve the title line. It is often blank, and it is positional.
    raw = block.splitlines()
    lines = [line.strip() for line in raw]
    if len(lines) < 5 or lines[-1] != "M  END" or "$$$$" in lines:
        raise ValueError(f"expected one complete {kind} ending in M  END")
    if kind == "RXNBlock" and lines[0] == "$RXN":
        # RDKit can put a V3000 molecule (e.g. a dative bond) alongside
        # V2000 participants in the same $RXN envelope.
        markers = [i for i, line in enumerate(lines) if line == "$MOL"]
        if not markers or markers[0] != 5:
            raise ValueError("expected an RXNBlock with $MOL records")
        for start, stop in zip(markers, [*markers[1:], len(lines)], strict=True):
            _connection_table(raw[start + 1 : stop], kind)
    else:
        _connection_table(raw, kind, reaction=kind == "RXNBlock")
    return block, lines


def _connection_table(raw: list[str], kind: str, *, reaction: bool = False) -> None:
    # Strict RDKit readers can skip unknown M records or data after the
    # final reaction section. Require a complete, representable connection table.
    lines = [line.strip() for line in raw]
    if len(lines) < 5 or lines[-1] != "M  END" or lines.count("M  END") != 1:
        raise ValueError(f"expected one complete connection table in {kind}")
    if not reaction and not lines[3].endswith(("V2000", "V3000")):
        raise ValueError(f"expected a V2000 or V3000 connection table in {kind}")
    if reaction or lines[3].endswith("V3000"):
        if any(not line.startswith("M  V30 ") for line in lines[4:-1]):
            raise ValueError(f"unexpected data in V3000 {kind}")
        if lines[-2] not in ("M  V30 END CTAB", "M  V30 END PRODUCT", "M  V30 END AGENT"):
            raise ValueError(f"incomplete V3000 {kind}")
        check_v3000(lines[4:-1], kind)
    elif any(
        line.startswith("M  ")
        and line != "M  END"
        and line[:6] not in ("M  CHG", "M  ISO", "M  RAD")
        for line in lines[4:]
    ):
        raise ValueError(f"unsupported V2000 property in {kind}")
    else:
        check_v2000(raw, kind)


def _parse(kind: str, parser: Callable[[], _T | None]) -> _T:
    try:
        item = parser()
    except (ValueError, RuntimeError, OverflowError) as error:
        raise ValueError(f"invalid {kind} input, {error}") from error
    if item is None:
        raise ValueError(f"invalid {kind} input")
    return item


def _check(mol: Molecule, kind: str, *, block: bool = False) -> Molecule:
    n = mol.GetNumAtoms()
    if not n:
        raise ValueError(f"empty molecule in {kind}")
    if block and n > 1:
        # An unlaid-out MDL record can store zeros for every coordinate.
        # Only this sentinel is absent geometry. Preserve actual drawings.
        conf = next(iter(mol.GetConformers()), None)
        if conf is None:
            return mol
        points = (conf.GetAtomPosition(i) for i in range(n))
        if all(p.x == p.y == p.z == 0 for p in points):
            mol.RemoveAllConformers()
    return mol


def _check_stereo(chem: Chemistry, token: str) -> None:
    if re.search(r"@(?:SP|TB|OH|AL)", token) and not chem.GetAllowNontetrahedralChirality():
        raise ValueError("non-tetrahedral stereochemistry is disabled in RDKit")


def _allenes(chem: Chemistry, raw: Molecule, result: Molecule) -> None:
    # SMILES also allows @ and @@ on a two-double-bond centre. Unlike an
    # explicit @AL tag these can disappear entirely on RDKit sanitization.
    for i, center in coordination.centers(raw).items():
        if center.geometry is StereoClass.ALLENE:
            atom = result.GetAtomWithIdx(i)
            atom.SetChiralTag(chem.ChiralType.CHI_ALLENE)
            atom.SetIntProp("_chiralPermutation", center.permutation)


def molecule_from_smiles(text: str) -> Molecule:
    """Read one plain SMILES, with neither CX extensions nor a record name."""
    token = _token(text, "SMILES")
    check_smiles(token, "SMILES")
    chem, _ = load()
    _check_stereo(chem, token)
    options = chem.SmilesParserParams()
    options.allowCXSMILES = False
    options.parseName = False
    options.removeHs = False
    mol = _parse("SMILES", lambda: chem.MolFromSmiles(token, options))
    if "@" in token and token.count("=") >= 2:
        options.sanitize = False
        raw = _parse("SMILES", lambda: chem.MolFromSmiles(token, options))
        _allenes(chem, raw, mol)
    read_order(token, (mol,))
    return _check(mol, "SMILES")


def molecule_from_molblock(text: str) -> Molecule:
    """Read exactly one V2000 or V3000 molfile block."""
    block, _ = _block(text, "MolBlock")
    chem, _ = load()
    mol = _parse(
        "MolBlock",
        lambda: chem.MolFromMolBlock(block, sanitize=True, removeHs=False, strictParsing=True),
    )
    return _check(mol, "MolBlock", block=True)


def molecule_from_inchi(text: str) -> Molecule:
    """Read a complete InChI, rejecting partial interpretations and warnings."""
    token = _token(text, "InChI")
    if not token.startswith(("InChI=1/", "InChI=1S/")) or token.endswith("/"):
        raise ValueError("expected one complete InChI")
    inchi = load_inchi()

    def read(value: str) -> Molecule:
        return _parse(
            "InChI",
            lambda: inchi.MolFromInchi(
                value, sanitize=True, removeHs=False, logLevel=None, treatWarningAsError=True
            ),
        )

    try:
        mol = read_isotopes(inchi, token, read)
    except inchi.InchiReadWriteError as error:
        raise ValueError("could not read InChI without warnings") from error
    except (RuntimeError, OverflowError) as error:
        raise ValueError("could not verify InChI isotope data") from error
    return _check(mol, "InChI")


def reaction_from_smiles(text: str) -> Reaction:
    """Read reactants>agents>products, requiring both sides of the arrow."""
    token = _token(text, "reaction SMILES")
    check_smiles(token, "reaction SMILES")
    # The arrow in a donor->acceptor bond belongs to one molecule.
    sides = re.split(r"(?<!-)>", token)
    if len(sides) != 3 or not sides[0] or not sides[2]:
        raise ValueError("reaction SMILES require reactants>agents>products")
    if any(side.startswith(".") or side.endswith(".") or ".." in side for side in sides):
        raise ValueError("empty component in reaction SMILES")
    chem, _ = load()
    _check_stereo(chem, token)
    rx = load_reactions()
    # ReactionFromSmarts(useSmiles=True) is available throughout supported RDKit releases.
    reaction = _parse("reaction SMILES", lambda: rx.ReactionFromSmarts(token, useSmiles=True))
    roles = reaction.GetReactants(), reaction.GetAgents(), reaction.GetProducts()
    for text_side, role in zip(sides, roles, strict=True):
        for mol in role:
            _check(mol, "reaction SMILES")
            if "@" in token and token.count("=") >= 2:
                _allenes(chem, mol, mol)
            chem.SanitizeMol(mol)
        read_order(text_side, role)
    return reaction


def reaction_from_rxnblock(text: str) -> Reaction:
    """Read exactly one V2000 or V3000 MDL reaction, including its agents."""
    block, lines = _block(text, "RXNBlock")
    if lines[0] not in ("$RXN", "$RXN V3000") or any(line.startswith("$RXN") for line in lines[1:]):
        raise ValueError("expected a single V2000 or V3000 RXNBlock")
    rx = load_reactions()
    reaction = _parse(
        "RXNBlock",
        lambda: rx.ReactionFromRxnBlock(block, sanitize=True, removeHs=False, strictParsing=True),
    )
    roles = reaction.GetReactants(), reaction.GetProducts(), reaction.GetAgents()
    if not roles[0] or not roles[1]:
        raise ValueError("RXNBlock requires reactants and products")
    count = sum(map(len, roles))
    if lines[0] == "$RXN":
        complete = lines.count("$MOL") == lines.count("M  END") == count
    else:
        complete = lines.count("M  END") == 1 and (
            lines.count("M  V30 BEGIN CTAB") == lines.count("M  V30 END CTAB") == count
        )
    if not complete:
        raise ValueError("RXNBlock component counts do not match its complete records")
    for role in roles:
        for mol in role:
            _check(mol, "RXNBlock", block=True)
    return reaction
