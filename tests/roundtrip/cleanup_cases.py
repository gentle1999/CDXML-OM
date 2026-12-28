"""Read the three branches of each live ChemDraw command recording."""

import json
from zipfile import ZipFile

from tests.paths import FIXTURES

from cdxml_om.canvas import Canvas, Molecule, Text

ARCHIVE = FIXTURES / "rdkit/native-cleanup.zip"
METALS = {
    "Ssquare": "@SP1",
    "Sdative": "@TB11",
    "Schelate": "@OH23",
    "STB1": "@TB1",
    "STB2": "@TB2",
    "STB6": "@TB6",
    "SOH1": "@OH1",
    "SOH2": "@OH2",
    "SOH6": "@OH6",
}
STRUCTURES = (
    "Sring",
    "Schain",
    "Schiral",
    "SalkeneE",
    "SalkeneZ",
    "Sallene",
    "Slabels",
    "Soxo",
    "Sreverse",
    "Svinyl",
    *METALS,
)
# Reactants, products, agents, signs, objects above, objects below, atom pairs.
REACTIONS = {
    "Rsimple": (1, 1, 0, 0, 0, 0, 0),
    "Ragents": (1, 1, 2, 0, 0, 2, 0),
    "Rcaption": (1, 1, 0, 0, 1, 1, 0),
    "Rester": (2, 2, 1, 2, 0, 1, 0),
    "Rlarge": (1, 1, 2, 0, 0, 2, 0),
    "Rstack": (1, 1, 2, 0, 0, 2, 0),
    "Rstack3": (1, 1, 3, 0, 0, 3, 0),
    "Rmapped": (2, 2, 0, 2, 0, 0, 3),
    "Rmulti": (2, 2, 2, 2, 0, 2, 0),
    "Rpluses": (2, 2, 1, 2, 0, 1, 0),
}
CHAINS = {
    "BDNA": ("DNA", "ACGTACGT", 4),
    "BRNA": ("RNA", "ACGUACGU", 4),
    "BPeptide1": ("Peptide1", "GASLKAVG", 4),
    "BPeptide3": ("Peptide3", "Gly Ala Ser Leu Thr Val Asp Lys".split(), 4),
    "BBiopolymer": ("Biopolymer", ("X1", "X2", "X3") * 2, 4),
    "Bline1": ("Peptide1", "GASL", 1),
    "Bline2": ("DNA", "AGCTGTA", 2),
}


def read(path):
    with ZipFile(ARCHIVE) as archive:
        return archive.read(path)


def recording(path):
    return json.loads(read(path + ".json").decode("utf-8-sig"))


def source(name, mode):
    if mode in ("input", "clean"):
        folder = "input" if mode == "input" else "project"
        return read(f"{folder}/{name}.cdxml")
    if mode in ("repeat", "repeat-again"):
        return read(f"repeat/{name}-{mode.replace('repeat', 'native')}.cdxml")
    return read(f"chemdraw/{name}-{mode}.cdxml")


def opened(name, mode):
    return Canvas.from_string(source(name, mode), unit="pt")


def clean(board, name):
    if name in REACTIONS:
        (step,) = board.pages[0].reactions
        board.clean_up_reaction(step)
    elif name in CHAINS:
        board.clean_up_biopolymer(board.find(Molecule)[0])
    else:
        (molecule,) = board.find(Molecule)
        board.clean_up_structure(molecule)


def points(board, *, relative=False, signs=True):
    """Keep directed backbone order and optionally align only the arrow midpoints."""
    if not board.pages[0].reactions:
        return [complex(*a.page_position) for a in board.find(Molecule)[0].atoms]
    (step,) = board.pages[0].reactions
    arrow = [complex(*step.arrow.page_position), complex(*step.arrow.end)]
    origin = sum(arrow) / 2 if relative else 0
    participants = step.reactants + step.products + step.agents
    atoms = [a for m in participants for a in m.atoms]
    captions = [t for t in step.above + step.below if isinstance(t, Text)]
    marks = [*atoms, *captions, *(step.pluses if signs else ())]
    return [p - origin for p in arrow + [complex(*obj.page_position) for obj in marks]]


def distance(first, second):
    return max((abs(a - b) for a, b in zip(first, second, strict=True)), default=0)
