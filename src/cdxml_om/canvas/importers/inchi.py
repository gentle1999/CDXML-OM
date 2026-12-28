"""Check isotopic InChI records against the native writer before publishing a Mol."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from itertools import repeat

from ._rdkit import Inchi, Molecule

_MIXED = re.compile(r"(?:[TDH][0-9]*){2,}")
_MASS = {"H": 1, "D": 2, "T": 3}


def _reference_masses(native: Molecule, text: str, read: Callable[[str], Molecule]) -> None:
    """Identify explicit zero shifts even when the reader equates them to absence."""
    # A second read with a unit shift locates these atoms without assuming
    # that InChI canonical numbers are RDKit indices (especially in salts).
    shifted = re.sub(r"/i[^/]*", lambda m: m[0].replace("+0", "+1"), text)
    if shifted == text:
        return
    probe = read(shifted)
    if probe.GetNumAtoms() != native.GetNumAtoms():
        raise ValueError("InChI isotope substitution changed the atom count")
    for index in range(native.GetNumAtoms()):
        atom = native.GetAtomWithIdx(index)
        other = probe.GetAtomWithIdx(index)
        if atom.GetAtomicNum() != other.GetAtomicNum():
            raise ValueError("InChI isotope substitution changed the atom order")
        if not atom.GetIsotope() and other.GetIsotope():
            atom.SetIsotope(other.GetIsotope() - 1)


def _hydrogens(group: str) -> Iterator[tuple[int, int]]:
    for symbol, digits in re.findall(r"([TDH])([0-9]*)", group):
        count = int(digits or "1")
        if count <= 0:
            raise ValueError("invalid InChI isotope count")
        yield _MASS[symbol], count


def _masses(layer: str) -> Iterator[int]:
    """Expand an isotope layer lazily, including repeated components like 2*1TD."""
    for part in re.split(r"[;/]", layer):
        runs = [run for group in _MIXED.findall(part) for run in _hydrogens(group)]
        if not runs:
            continue
        multiplier = re.match(r"([0-9]+)\*", part)
        repeats = int(multiplier[1]) if multiplier else 1
        for _ in range(repeats):
            for mass, count in runs:
                yield from repeat(mass, count)


def _mixed_hydrogens(text: str, read: Callable[[str], Molecule]) -> Molecule | None:
    """Read all H sites when a reader only retains one isotope per host atom."""
    prefix, _, layer = text.partition("/i")
    if not _MIXED.search(layer):
        return None
    rest = _MIXED.sub("", layer)
    marker = next((symbol for symbol in _MASS if symbol not in rest), None)
    if marker is None:
        return None

    def combine(match: re.Match[str]) -> str:
        count = sum(n for _, n in _hydrogens(match[0]))
        return f"{marker}{count}"

    # Have InChI place the full number of hydrogens. Restore only masses on
    # those sites and leave connectivity, charges and stereochemistry alone.
    compact = prefix + "/i" + _MIXED.sub(combine, layer)
    candidate = read(compact)
    _reference_masses(candidate, compact, read)
    masses = _masses(layer)
    for i in range(candidate.GetNumAtoms()):
        atom = candidate.GetAtomWithIdx(i)
        if atom.GetAtomicNum() == 1 and atom.GetIsotope() == _MASS[marker]:
            mass = next(masses, None)
            if mass is None:
                return None
            atom.SetIsotope(mass)
    if next(masses, None) is not None:
        return None
    return candidate


def read_isotopes(inchi: Inchi, text: str, read: Callable[[str], Molecule]) -> Molecule:
    """Accept a recovery only if the complete canonical identifier is identical."""
    native = read(text)
    if "/i" not in text:
        return native
    options = ["/AuxNone"]
    if "/f" in text:
        options.append("/FixedH")
    if "/r" in text:
        options.append("/RecMet")

    def matches(mol: Molecule) -> bool:
        # Inspect the writer status directly. The high-level wrapper logs
        # valence warnings even on intermediate candidates with logLevel=None.
        actual, status, _, _, _ = inchi.rdinchi.MolToInchi(mol, " ".join(options))
        # A writer warning (e.g. unspecified stereo) is acceptable only with
        # identical layers. Version 1 records can have a legacy prefix.
        if status not in (0, 1):
            return False
        if text.startswith("InChI=1/"):
            return actual.partition("/")[2] == text.partition("/")[2]
        return actual == text

    if matches(native):
        return native
    if "+0" in text:
        _reference_masses(native, text, read)
        if matches(native):
            return native
    if "/f" not in text and "/r" not in text:
        candidate = _mixed_hydrogens(text, read)
        if candidate is not None and matches(candidate):
            return candidate
    raise ValueError("cannot preserve the complete InChI isotope layer, use SMILES or a MolBlock")
