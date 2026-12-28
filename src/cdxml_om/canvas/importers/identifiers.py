"""Check mass and mapping fields before a reader can narrow or truncate them."""

from __future__ import annotations

import re

from ..chemistry import MAX_ATOM_MAP

# The ChemDraw isotope property stores the absolute mass as a signed INT16.
_MAX_MASS = (1 << 15) - 1


def check_atom(isotope: int, atom_map: int, where: str) -> None:
    if not 0 <= isotope <= _MAX_MASS:
        raise ValueError(f"{where}: isotope must be between 0 and {_MAX_MASS}")
    if not 0 <= atom_map <= MAX_ATOM_MAP:
        raise ValueError(f"{where}: atom map must be between 0 and {MAX_ATOM_MAP}")


def check_smiles(token: str, kind: str) -> None:
    # A bracket mass of 65536 can already be zero in the parsed RDKit atom.
    for match in re.finditer(r"\[([0-9]+)", token):
        check_atom(int(match[1]), 0, kind)


def check_v2000(lines: list[str], kind: str) -> None:
    """Use the original columns, including leading coordinate padding."""
    try:
        count = int(lines[3][:3])
    except ValueError as error:
        raise ValueError(f"invalid V2000 atom count in {kind}") from error
    for row in lines[4 : 4 + count]:
        # Some writers let a map such as 1000 spill out of columns 61-63.
        # Reading those three columns alone would silently pair it with 100.
        if len(row.rstrip()) > 69 and row[60:64].isdigit():
            raise ValueError(f"V2000 atom map overflows three columns in {kind}, use V3000")
        if row[60:63].strip():
            check_atom(0, int(row[60:63]), kind)
    for row in lines[4 + count :]:
        if row.startswith("M  ISO"):
            size = int(row[6:9])
            if len(row.rstrip()) > 9 + 8 * size:
                raise ValueError(f"V2000 isotope overflows four columns in {kind}, use V3000")
            for offset in range(13, 13 + 8 * size, 8):
                check_atom(int(row[offset : offset + 4]), 0, kind)


def check_v3000(lines: list[str], kind: str) -> None:
    """Inspect only atom records, including continued lines and RXN participants."""
    atoms = False
    pending: list[str] = []
    for line in lines:
        data = line.removeprefix("M  V30 ")
        if data.endswith("-"):
            pending.append(data[:-1])
            continue
        if pending:
            data = "".join((*pending, data))
            pending.clear()
        if data == "BEGIN ATOM":
            atoms = True
        elif data == "END ATOM":
            atoms = False
        elif atoms:
            fields = data.split()
            if len(fields) < 6:
                raise ValueError(f"incomplete V3000 atom in {kind}")
            check_atom(0, int(fields[5]), kind)
            for field in fields[6:]:
                key, _, mass = field.partition("=")
                if key.upper() == "MASS":
                    if not re.fullmatch(r"[0-9]+(?:\.0+)?", mass):
                        raise ValueError(f"invalid V3000 isotope in {kind}")
                    check_atom(int(mass.partition(".")[0]), 0, kind)
