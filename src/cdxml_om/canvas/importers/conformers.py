"""Select an explicit drawing or generate a private 2D conformer for depiction."""

from __future__ import annotations

from math import dist, isfinite

from ..coordinates import Point
from ._rdkit import Chemistry, Conformer, Depictor, Molecule, load_coordgen
from .model import normalize


def select(mol: Molecule, selected: int | None) -> Conformer | None:
    if selected is not None:
        if type(selected) is not int:
            raise TypeError("conformer must be a 2D conformer ID or None")
        if selected < 0:
            raise ValueError("conformer ID must be nonnegative")
    chosen = None
    for index, conf in enumerate(mol.GetConformers()):
        if selected is None:
            if chosen is None and not conf.Is3D():
                chosen = conf
        elif conf.GetId() == selected:
            if chosen is not None:
                raise ValueError(f"ambiguous conformer ID {selected}")
            chosen = conf
        # Different conformers may share the same ID. RDKit's stereo API
        # selects by ID, so disambiguate the private copy before calling it.
        conf.SetId(index)
    if chosen is None and selected is not None:
        raise ValueError(f"no conformer with ID {selected}")
    if chosen is not None and chosen.Is3D():
        raise ValueError(f"conformer {selected} is 3D, select a 2D conformer")
    return chosen


def coordinates(mol: Molecule, conf: Conformer) -> tuple[Point, ...]:
    points: list[Point] = []
    plane = conf.GetAtomPosition(0).z
    for i in range(mol.GetNumAtoms()):
        p = conf.GetAtomPosition(i)
        if not isfinite(p.z):
            raise ValueError(f"non-finite coordinates for atom {i}")
        if p.z != plane:
            raise ValueError("a 2D conformer must have constant z coordinates")
        points.append((p.x, -p.y))
    edges = tuple((bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()) for bond in mol.GetBonds())
    normalized = normalize(tuple(points), edges)
    # Floating-point noise in a computed ring intersection can hide a
    # collision that becomes exact after conversion to page coordinates.
    if len({(round(x, 9), round(y, 9)) for x, y in normalized}) != len(normalized):
        raise ValueError("degenerate 2D coordinates contain coincident atoms")
    return normalized


def _shortest(mol: Molecule, points: tuple[Point, ...] | None) -> float:
    """Measure a generated drawing in median bond lengths, zero for a failed trial."""
    if points is None:
        return 0.0
    return min(
        (dist(points[b.GetBeginAtomIdx()], points[b.GetEndAtomIdx()]) for b in mol.GetBonds()),
        default=1.0,
    )


# Below this fraction of the median length, a nonzero chord in a bridged
# ring can still put one atom inside the adjacent element label.
MIN_CHORD = 0.6


def _coordgen(chem: Chemistry, mol: Molecule) -> Conformer:
    engine = load_coordgen()
    options = engine.CoordGenParams()
    options.treatNonterminalBondsToMetalAsZOBs = True
    trial = chem.Mol(mol)
    trial.RemoveAllConformers()
    engine.AddCoords(trial, options)
    return trial.GetConformer(-1)


def generate(
    chem: Chemistry, depictor: Depictor, mol: Molecule, *, anchors: dict[int, object] | None = None
) -> tuple[Conformer, tuple[Point, ...]]:
    """Preserve graph order and stereo when retrying a crowded automatic layout."""
    if anchors:
        index = depictor.Compute2DCoords(mol, forceRDKit=True, coordMap=anchors, canonOrient=False)
        conf = mol.GetConformer(index)
        return conf, coordinates(mol, conf)
    conf = mol.GetConformer(depictor.Compute2DCoords(mol, forceRDKit=True))
    try:
        points = coordinates(mol, conf)
    except ValueError:
        points = None
    # A highly coordinated centre tends to collapse neighboring branches,
    # even when each individual bond has the requested length.
    crowded = any(
        (atom := mol.GetAtomWithIdx(i)).GetAtomicNum() > 18
        and atom.GetDegree() >= 4
        and str(atom.GetChiralTag()) == "CHI_UNSPECIFIED"
        for i in range(mol.GetNumAtoms())
    )
    if not crowded:
        if points is not None and _shortest(mol, points) >= MIN_CHORD:
            return conf, points
        # Retry the ring traversal without reordering the original graph.
        ranks = chem.CanonicalRankAtoms(mol)
        order = sorted(range(mol.GetNumAtoms()), key=ranks.__getitem__, reverse=True)
        trial = chem.RenumberAtoms(mol, order)
        index = depictor.Compute2DCoords(trial, forceRDKit=True, useRingTemplates=True)
        retry = trial.GetConformer(index)
        try:
            candidate = coordinates(trial, retry)
        except ValueError:
            candidate = None
        if _shortest(trial, candidate) > _shortest(mol, points):
            for i, original in enumerate(order):
                conf.SetAtomPosition(original, retry.GetAtomPosition(i))
            points = coordinates(mol, conf)
            if _shortest(mol, points) >= MIN_CHORD:
                return conf, points
    # Some RDKit builds do not ship CoordGen. Keep a valid prior drawing
    # in that case, and never copy a failed trial over it.
    try:
        retry = _coordgen(chem, mol)
        candidate = coordinates(mol, retry)
    except (RuntimeError, ValueError):
        if points is None:
            raise
        return conf, points
    if points is not None and _shortest(mol, candidate) < min(MIN_CHORD, _shortest(mol, points)):
        return conf, points
    for i in range(mol.GetNumAtoms()):
        conf.SetAtomPosition(i, retry.GetAtomPosition(i))
    return conf, candidate
