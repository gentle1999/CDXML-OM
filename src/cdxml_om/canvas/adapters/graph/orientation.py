"""Rank 3D viewpoints and refine their roll before publishing a coordination drawing."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import combinations
from math import atan2, degrees, radians
from typing import NamedTuple

from cdxml_om.core.elements import element_symbol
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.graphics.heads import dative_span
from cdxml_om.geometry.primitives import Vec, bounds
from cdxml_om.geometry.structure.crossings import intersects
from cdxml_om.geometry.text.ink import LabelInk
from cdxml_om.geometry.text.metrics import anchor_fraction
from cdxml_om.geometry.text.placement import Placement, formula_label
from cdxml_om.geometry.text.runs import Span
from cdxml_om.geometry.text.styles import ElementLabel, arial_advance

from ...chemistry import BondKind, BondStyle
from ...coordination import CoordinationView
from ...importers.conformers import MIN_CHORD
from ...importers.model import Depiction
from ...importers.placement import labeled_atoms
from ...stylesheet import StyleSettings
from .chelates import Chelates


@dataclass(frozen=True, slots=True)
class _Label:
    atom: ElementLabel
    glyph: Span
    doublet: bool
    acceptor: bool
    neighbors: tuple[int, ...]

    def place(self, point: Vec, points: tuple[Vec, ...], sheet: StyleSettings) -> Placement:
        degree = len(self.neighbors)
        flanks: tuple[Vec, ...] = ()
        if degree >= 2 and (self.atom.num_hydrogens or self.atom.isotope):
            flanks = tuple((points[j] - point).unit() for j in self.neighbors)
        return formula_label(
            self.atom,
            self.glyph,
            point,
            degree,
            charge=self.atom.charge,
            doublet=self.doublet,
            hide_hydrogens=bool(sheet.hide_implicit_hydrogens),
            acceptor=self.acceptor,
            neighbor=points[self.neighbors[0]] if degree == 1 else None,
            flanks=flanks,
        )


def _labels(drawing: Depiction, sheet: StyleSettings) -> dict[int, _Label]:
    neighbors: list[list[int]] = [[] for _ in drawing.atoms]
    for bond in drawing.bonds:
        neighbors[bond.begin].append(bond.end)
        neighbors[bond.end].append(bond.begin)
    color = "#" + "".join(f"{channel:02x}" for channel in sheet.atom_ink)
    face = (sheet.label_face or 0) & ~96
    labels: dict[int, _Label] = {}
    planar = drawing.planar_acceptor
    for i, (row, _, show) in enumerate(labeled_atoms(drawing, sheet)):
        if show:
            name = element_symbol(row.atomic_number, row.isotope)
            labels[i] = _Label(
                ElementLabel(row.atomic_number, row.isotope or None, row.hydrogens, row.charge),
                Span(name, sheet.label_font, sheet.label_size, face, color),
                bool(row.radical_electrons),
                row.stereo_center is not None or i == planar,
                tuple(neighbors[i]),
            )
    return labels


def _overlap(a: BoundingBox, b: BoundingBox) -> float:
    """Signed penetration on the least crowded separating axis."""
    return min(a.right - b.left, b.right - a.left, a.bottom - b.top, b.bottom - a.top)


def _regions(plan: Placement) -> Iterator[BoundingBox]:
    """The lowered count of an H group does not occupy the whole baseline."""
    for row in plan.rows:
        widths = [arial_advance(s.text, s.em, bold=bool(s.face & 1)) for s in row.spans]
        x = row.origin.x - anchor_fraction(row.anchor) * sum(widths)
        for span, width in zip(row.spans, widths, strict=True):
            y = row.origin.y + span.shift
            space = 0.04 * span.em
            yield BoundingBox(x + space, y - 0.72 * span.em, x + width - space, y)
            x += width


def _intrusion(box: BoundingBox, start: Vec, axis: Vec) -> float:
    """Third separating axis for a segment and an axis-aligned label."""
    dx = box.left + box.right - 2 * start.x
    dy = box.top + box.bottom - 2 * start.y
    span = (box.right - box.left) * abs(axis.y) + (box.bottom - box.top) * abs(axis.x)
    return (span - abs(dx * axis.y - dy * axis.x)) / 2


@dataclass(frozen=True, slots=True)
class _Scene:
    drawing: Depiction
    sheet: StyleSettings
    labels: dict[int, _Label]

    def score(self, points: tuple[Vec, ...]) -> tuple[int, int, int, int, float]:
        """Minimize hidden bonds, then collisions, then squared clearance deficits."""
        margin = self.sheet.margin_width
        width = self.sheet.line_width
        ink: dict[int, LabelInk] = {}
        boxes: list[tuple[int, BoundingBox]] = []
        for i, label in self.labels.items():
            plan = label.place(points[i], points, self.sheet)
            ink[i] = plan.ink
            boxes.extend((i, box) for box in _regions(plan))

        hidden = cramped = strikes = collisions = 0
        penalty = 0.0
        for (i, first), (j, second) in combinations(boxes, 2):
            if i != j:
                depth = _overlap(first, second)
                collisions += depth > 1e-8
                penalty += max(0.0, depth + margin) ** 2
        for bond in self.drawing.bonds:
            i, j = bond.begin, bond.end
            start, end = points[i], points[j]
            delta = end - start
            axis = delta.unit()
            visible = delta.length
            if i in ink:
                visible -= ink[i].distance(start, axis, 0, width)
            if j in ink:
                visible -= ink[j].distance(end, axis * -1, 0, width)
            hidden += visible <= 1e-8
            # A positive sliver can vanish when the saved label replaces
            # implicit lettering. Leave room for both a shaft and a tip.
            cramped += visible < (2 * width if bond.order is BondKind.DATIVE else width)
            if bond.order is BondKind.DATIVE and margin:
                # Inflating a charge or a stacked label can move its corner
                # into an oblique ray. A flat subtraction of 2 * margin
                # misses that discontinuity on the native drawing.
                room = delta.length
                if i in ink:
                    room -= ink[i].distance(start, axis, margin, width)
                if j in ink:
                    room -= ink[j].distance(end, axis * -1, margin, width)
                penalty += max(0.0, dative_span(width) - max(room, 0.0)) ** 2
            target = 10 * width if bond.order is BondKind.DATIVE else width
            if bond.style is BondStyle.HASHED_WEDGE:
                target += self.sheet.hash_spacing
            target += (int(i in ink) + int(j in ink)) * margin
            penalty += max(0.0, target - visible) ** 2

            segment = bounds((start, end))
            for k, box in boxes:
                if k == i or k == j:
                    continue
                depth = _overlap(segment, box)
                if depth + margin + width / 2 > 0:
                    depth = min(depth, _intrusion(box, start, axis)) + width / 2
                    strikes += depth > 1e-8
                    penalty += max(0.0, depth + margin) ** 2
        return hidden, cramped, strikes, collisions, round(penalty, 8)


def _recoverable(drawing: Depiction) -> bool:
    """Admit only layouts whose actual unmarked first shell recovers the input."""
    for i, atom in enumerate(drawing.atoms):
        if center := atom.stereo_center:
            origin = Vec(*atom.position)
            vectors = tuple(
                Vec(*drawing.atoms[b.begin].position) - origin
                for b in drawing.bonds
                if b.end == i and b.order is BondKind.DATIVE
            )
            view = CoordinationView(
                (center.geometry,),
                tuple(degrees(atan2(-v.y, v.x)) for v in vectors),
                (None,) * len(vectors),
                0,
                radii=tuple(v.length for v in vectors),
            )
            return view.candidates() == (center,)
    return False


class _Cost(NamedTuple):
    hidden: int
    crossings: int
    cramped: int
    collisions: int
    arrow_crossings: int
    penalty: float


@dataclass(frozen=True, slots=True)
class _View:
    scene: _Scene
    points: tuple[Vec, ...]
    scale: float
    crossings: int
    arrow_crossings: int
    short: int
    crowded: int
    distortion: float

    @property
    def lower_bound(self) -> _Cost:
        """Ignore label costs. No roll can improve the remaining terms."""
        return _Cost(
            self.short,
            self.crossings,
            self.crowded,
            0,
            self.arrow_crossings,
            round(self.distortion, 8),
        )

    def score(self, roll: float) -> _Cost:
        points = tuple(p.rotate(radians(roll)) for p in self.points)
        hidden, cramped, strikes, overlaps, penalty = self.scene.score(points)
        return _Cost(
            hidden + self.short,
            self.crossings,
            cramped + self.crowded,
            strikes + overlaps,
            self.arrow_crossings,
            round(penalty + self.distortion, 8),
        )

    def finish(self, roll: float) -> Depiction:
        points = tuple(p.rotate(radians(roll)) for p in self.points)
        box = bounds(points)
        center = Vec((box.left + box.right) / 2, (box.top + box.bottom) / 2)
        drawing = self.scene.drawing
        length = self.scene.sheet.bond_length
        atoms = tuple(
            replace(
                row,
                position=((p.x - center.x) / length, (p.y - center.y) / length),
                depth=row.depth * self.scale if row.depth is not None else None,
            )
            for row, p in zip(drawing.atoms, points, strict=True)
        )
        return replace(drawing, atoms=atoms)


def _views(drawings: Iterator[Depiction], sheet: StyleSettings) -> Iterator[_View]:
    topology = None
    candidates: list[tuple[int, tuple[Vec, ...], Depiction]] = []
    for drawing in drawings:
        if drawing.planar_acceptor is not None:
            points = tuple(Vec(*atom.position) * sheet.bond_length for atom in drawing.atoms)
            scene = _Scene(drawing, sheet, _labels(drawing, sheet))
            yield _View(scene, points, 1, 0, 0, 0, 0, 0)
            continue
        if not _recoverable(drawing):
            continue
        if topology is None:
            topology = Chelates.of(drawing)
        points = tuple(Vec(*atom.position) * sheet.bond_length for atom in drawing.atoms)
        candidates.append((topology.separations(points), points, drawing))
    if topology is None:
        return
    # A cis chelate should occupy neighboring rays whenever the topology
    # permits it. A trans pair contributes the same cost from every direction.
    minimum = min(count for count, _, _ in candidates)
    bonded = {tuple(sorted((e.begin, e.end))) for e in candidates[0][2].bonds}
    for count, points, drawing in candidates:
        if count != minimum:
            continue
        scene = _Scene(drawing, sheet, _labels(drawing, sheet))
        for view, factor in topology.paths(drawing, points, sheet.bond_length):
            segments = [(view[e.begin], view[e.end]) for e in drawing.bonds]
            crossings = arrow_crossings = 0
            for left, right in combinations(range(len(segments)), 2):
                if intersects(*segments[left], *segments[right]):
                    crossings += 1
                    arrow_crossings += any(
                        drawing.bonds[j].order is BondKind.DATIVE for j in (left, right)
                    )
            lengths = [(x - y).length / sheet.bond_length for x, y in segments]
            short = sum(length < MIN_CHORD for length in lengths)
            distortion = sum((length - 1) ** 2 for length in lengths)
            # Unlabelled carbons also need separation. This distance is
            # invariant under an in-plane roll, so measure it once per view.
            crowded = 0
            for i, j in combinations(range(len(view)), 2):
                if (i, j) in bonded:
                    continue
                gap = (view[i] - view[j]).length / sheet.bond_length
                crowded += gap < MIN_CHORD
                distortion += max(0, 1 - gap) ** 2
            yield _View(scene, view, factor, crossings, arrow_crossings, short, crowded, distortion)


def _coarse(view: _View) -> tuple[_Cost, int]:
    trials = [(view.score(t), t) for t in range(0, 360, 15)]
    best = min(trials)
    # A shallow single overlap can clear between samples. Give the most
    # promising such interval a chance even if a clear but badly cramped
    # orientation would otherwise win this camera's coarse search.
    near = min(
        ((c.penalty, t) for c, t in trials if c.collisions == 1 and not (c.hidden or c.cramped)),
        default=None,
    )
    if near and (best[0].collisions or near[0] < best[0].penalty):
        for step in (-5, -2, 2, 5):
            roll = near[1] + step
            best = min(best, (view.score(roll), roll))
    return best


def choose(drawings: Iterator[Depiction], sheet: StyleSettings) -> Depiction | None:
    """Compare camera directions first. Refine the best views to one degree."""

    finalists: list[tuple[_Cost, int, _View]] = []
    for view in sorted(_views(drawings, sheet), key=lambda v: v.lower_bound):
        if len(finalists) == 5 and view.lower_bound >= finalists[-1][0]:
            break
        cost, roll = _coarse(view)
        finalists.append((cost, roll, view))
        finalists.sort(key=lambda trial: trial[0])
        del finalists[5:]

    best, result = None, None
    for _, start, view in finalists:
        for roll in range(start - 14, start + 15):
            score = view.score(roll)
            if best is None or score < best:
                # Stay clear of discontinuities in attachment and clipping after rounding.
                score = max(score, view.score(roll - 0.1), view.score(roll + 0.1))
                if best is None or score < best:
                    best, result = score, view.finish(roll)
    return result
