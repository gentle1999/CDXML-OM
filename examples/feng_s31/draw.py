"""Draw Feng et al., supporting figure S31, from an empty canvas, in centimetres.

Run with an installed cdxml-om: python examples/feng_s31/draw.py [output_directory]

Drawing and measurements adapted from Bin Feng et al., Angew. Chem. Int. Ed.
65 (2026), e4646822, https://doi.org/10.1002/anie.4646822 (CC BY 4.0).
Changes: local coordinates, reusable molecular motifs and new editable objects.
See README.md for the source, conversion and accuracy of this reconstruction.
"""

from __future__ import annotations

import argparse
from math import cos, radians, sin
from pathlib import Path

from cdxml_om.canvas import Atom, Canvas, Level, Molecule, Page, Point, Span, sub, sup

PREVIEW = (5512, 3484)
DPI = 600
SIZE_CM = (PREVIEW[0] * 2.54 / DPI, PREVIEW[1] * 2.54 / DPI)
BLUE, RED, BLACK = "blue", "red", "black"
GRAY, GREEN, MAGENTA = "gray", "green", "magenta"


def energy_diagram(page: Page) -> None:
    # The published heights are illustrative. Preserve both the value in kcal/mol
    # and its position on the page. Caption offsets are relative to the level.
    diagram = page.energy_profile(width=1.016)

    def level(
        at: Point,
        value: float,
        name: tuple[str | Span, ...],
        *,
        number_at: Point,
        label_at: Point,
        color: str = BLACK,
    ) -> Level:
        mark = diagram.level(at=at, color=color)
        mark.text(f"{value:.1f}", at=number_at, color=color, bold=True)
        mark.text(*name, at=label_at, color=color, bold=True)
        return mark

    def ts(site: str, step: str) -> tuple[str | Span, ...]:
        return sup("5"), "TS", sub("K"), sup(site), sub(step)

    start = level(
        (0.87701, 8.78099),
        0.0,
        ("1-K'",),
        number_at=(-0.21731, -0.15875),
        label_at=(-0.30974, 0.45755),
    )
    finish = level(
        (22.44408, 9.26183),
        -1.1,
        ("3-K",),
        number_at=(-0.3489, -0.11465),
        label_at=(-0.25753, 0.47837),
    )

    # Each path shares the same reactant and product. The red path passes on top.
    alpha1 = level(
        (6.26145, 4.02731),
        22.4,
        ts("α", "1-2"),
        color=BLUE,
        number_at=(-0.29845, 0.47696),
        label_at=(-0.53799, 0.9271),
    )
    alpha = level(
        (11.41518, 8.01088),
        3.2,
        ("2-K", sup("α")),
        color=BLUE,
        number_at=(-0.254, -0.11289),
        label_at=(-0.28716, 0.57185),
    )
    alpha2 = level(
        (16.31915, 2.07998),
        24.0,
        ts("α", "2-3"),
        color=BLUE,
        number_at=(-0.26106, -0.10583),
        label_at=(-0.49318, 0.57256),
    )
    diagram.path(start, alpha1, alpha, alpha2, finish, color=BLUE)

    gamma1 = level(
        (6.1916, 2.25319),
        23.6,
        ts("γ", "1-2"),
        number_at=(-0.25188, -0.17639),
        label_at=(-0.55139, -0.67063),
    )
    gamma = level(
        (11.36156, 6.76663),
        7.6,
        ("2-K", sup("γ")),
        number_at=(-0.19297, -0.10301),
        label_at=(-0.23813, 0.49107),
    )
    gamma2 = level(
        (16.31033, 1.2767),
        25.5,
        ts("γ", "2-3"),
        number_at=(-0.29633, -0.14993),
        label_at=(-0.59584, -0.68792),
    )
    diagram.path(start, gamma1, gamma, gamma2, finish)

    beta1 = level(
        (6.19619, 3.01837),
        23.2,
        ts("β", "1-2"),
        color=RED,
        number_at=(-0.32138, -0.08396),
        label_at=(-0.44662, 0.48683),
    )
    beta = level(
        (11.36262, 6.07801),
        8.1,
        ("2-K", sup("β")),
        color=RED,
        number_at=(-0.1905, -0.21167),
        label_at=(-0.3048, -0.67451),
    )
    beta2 = level(
        (16.31915, 3.00179),
        23.4,
        ts("β", "2-3"),
        color=RED,
        number_at=(-0.27869, 0.46284),
        label_at=(-0.49918, 1.02658),
    )
    diagram.path(start, beta1, beta, beta2, finish, color=RED)


def legend_and_stages(page: Page) -> None:
    page.arrow((0.12982, 4.09363), (0.12982, 0.07479))
    page.text("ΔG", sub("sol "), "(kcal/mol)\n(T = 323.15 K)", at=(0.46179, 0.79269))
    page.rectangle(at=(0.44344, 1.56563), size=(3.49673, 2.00166), radius=0.127, dashed=True)
    for site, color, center, offset in (
        ("α", BLUE, (1.22343, 1.99496), (0.62089, 0.08396)),
        ("β", RED, (1.21673, 2.60421), (0.62089, 0.08361)),
        ("γ", BLACK, (1.22343, 3.25049), (0.69144, 0.07479)),
    ):
        swatch = page.energy_profile(width=1.016).level(at=center, color=color)
        swatch.text(f"{site}-selectivity", at=offset, color=color)

    for x in (0.85796, 11.3792, 22.36823):
        page.stage_divider(at=(x, 9.93599), height=0.508)
    for left, right in (
        (4.11621, 0.88406),
        (7.80309, 11.37849),
        (15.64781, 11.37849),
        (17.81739, 22.32731),
    ):
        page.arrow((left, 10.20304), (right, 10.20304))
    page.text("C-H bond activation", at=(4.49157, 10.33004), italic=True)
    page.text("Deuteration", at=(15.84184, 10.32933))


def ring(
    m: Molecule,
    atoms: list[Atom],
    *,
    doubles: tuple[int, ...] = (0, 2, 4),
    bold: tuple[int, ...] = (),
    color: str = BLACK,
) -> None:
    """Bond indexes start at the edge from the first atom to the second."""
    for i, atom in enumerate(atoms):
        m.bond(
            atom,
            atoms[(i + 1) % len(atoms)],
            order=2 if i in doubles else 1,
            style="bold" if i in bold else "solid",
            color=color,
        )


def pyridine(page: Page, center: Point, *, angle: float = 0, deuterium: int | None = None) -> None:
    mol = page.molecule(at=center)

    def radial(i: int, radius: float = 0.508) -> Point:
        theta = radians(angle + 180 - 60 * i)
        return radius * cos(theta), radius * sin(theta)

    atoms = [
        mol.atom("N", at=radial(i), color=BLUE) if i == 3 else mol.atom("C", at=radial(i))
        for i in range(6)
    ]
    ring(mol, atoms)
    if deuterium is not None:
        d = mol.atom("D", at=radial(deuterium, 1.016), color=MAGENTA)
        mol.bond(atoms[deuterium], d)


def reagents_and_products(page: Page) -> None:
    pyridine(page, (2.08527, 4.4577))
    pyridine(page, (20.08120, 3.28859), angle=30, deuterium=0)
    pyridine(page, (21.24924, 4.43054), angle=30, deuterium=2)
    pyridine(page, (22.54358, 6.26992), angle=30, deuterium=1)
    # The compact label has a real, expandable seven-atom structure.
    amine = page.molecule().condensed(
        sup("t", italic=True),
        "Bu",
        Span("N", color=BLUE),
        Span("D", color=MAGENTA),
        sub("2", color=MAGENTA),
        at=(12.27773, 2.87726),
    )
    c = amine.atom("C", at=(0, 0))
    n = amine.atom("N", at=(-0.44, -0.254), color=BLUE)
    amine.bond(c, n)
    for point in ((0.44, -0.254), (0.44, 0.254), (0, 0.508)):
        amine.bond(c, amine.atom("C", at=point))
    for point in ((-0.88, 0), (-0.44, -0.762)):
        amine.bond(n, amine.atom("D", at=point, color=MAGENTA))

    page.arc((2.8381, 4.69371), (4.01779, 4.77449), sweep=-112.1)
    page.arc((2.39677, 5.08106), (3.85727, 5.47264), sweep=-98, color=RED)
    page.arc((1.97767, 5.24016), (3.7211, 6.24664), sweep=-120, color=BLUE)
    page.arc((13.39674, 2.89948), (14.63746, 2.89948), sweep=-90)
    page.arc((13.10146, 3.27484), (14.94649, 3.40395), sweep=-98, color=BLUE)
    page.arc((12.81113, 3.39796), (14.1224, 4.32294), sweep=-100.4, color=RED)
    page.arrow((18.36879, 3.69676), (19.73792, 3.69676), sweep=-90)
    page.arrow((19.25144, 5.51145), (20.79131, 5.28426), sweep=-73.2, color=BLUE)
    page.arrow((20.03848, 6.93632), (21.48487, 6.93632), sweep=-90, color=RED)


def reactant(page: Page) -> None:
    """The 1-K' drawing has a different perspective from the other four complexes."""
    group = page.group(at=(1.07033, 12.57617))
    m = group.molecule()
    boron = m.atom("B", at=(0, 0))
    m.bond(boron, m.atom("Ph", at=(-0.49071, 0.13159), align="right"))
    fe = m.atom("Fe", at=(1.56139, -0.03634), color=RED, align="center")
    n = m.atom("N", at=(2.02142, 0.42721), color=BLUE)
    k = m.atom("K", at=(1.31163, 1.04846), color=GREEN)
    m.bond(fe, n)
    m.bond(k, n)

    aryl = [
        m.atom("C", at=p)
        for p in (
            (2.58304, 0.32456),
            (2.90724, 0.58067),
            (3.39584, 0.44238),
            (3.56023, 0.04762),
            (3.24626, -0.16263),
            (2.75766, -0.02399),
        )
    ]
    ring(m, aryl)
    m.bond(aryl[1], m.atom("iPr", at=(2.65324, 1.02059), align="right"))
    m.bond(aryl[5], m.atom("iPr", at=(2.39854, -0.38312), align="right"))
    m.bond(n, aryl[0])

    phenyl = [
        m.atom("C", at=p)
        for p in (
            (0.30409, 1.62454),
            (0.57997, 1.31727),
            (0.47202, 0.82127),
            (0.08819, 0.63182),
            (-0.14076, 0.93274),
            (-0.03281, 1.42875),
        )
    ]
    ring(m, phenyl)
    m.bond(boron, phenyl[3])
    m.bond(m.atom("C", at=(0.20144, 1.14441)), k, style="dashed")

    back = [
        m.atom("N", at=(-0.39793, -0.82409), color=GRAY),
        m.atom("C", at=(0.12418, -0.86431), color=GRAY),
        m.atom("N", at=(0.28081, -1.28764), color=GRAY),
        m.atom("C", at=(-0.18239, -1.50989), color=GRAY),
        m.atom("C", at=(-0.5521, -1.25624), color=GRAY),
    ]
    ring(m, back, doubles=(3,), color=GRAY)
    m.bond(back[2], m.atom("tBu", at=(0.78881, -1.28764), color=GRAY), color=GRAY)
    m.bond(boron, back[0], style="hashed-wedge", color=GRAY)
    m.bond(fe, back[1], color="#9d9d9d")

    front = [
        m.atom("C", at=(1.2633, -0.44768)),
        m.atom("N", at=(1.40864, -0.87489), color=BLUE),
        m.atom("C", at=(0.9398, -1.08479)),
        m.atom("C", at=(0.57714, -0.82127), color=GRAY),
        m.atom("N", at=(0.70838, -0.33126), color=BLUE),
    ]
    ring(m, front, doubles=(2,))
    m.bond(front[0], fe)
    m.bond(front[1], m.atom("tBu", at=(1.89936, -1.00648)))
    m.bond(boron, front[4], style="wedge")
    group.arc((0.11042, -1.14794), (-0.19156, -0.94156), sweep=120, color=GRAY)
    group.arc((1.22802, -0.72178), (0.92639, -0.51506), sweep=120)
    group.text("1-K'", at=(1.15887, 1.95862), bold=True)


def iron_scaffold(m: Molecule, *, upper_butyl: Point) -> Atom:
    """One local boron origin for the four repeated Fe complexes."""
    boron = m.atom("B", at=(0, 0))
    m.bond(boron, m.atom("Ph", at=(-0.43321, -0.45438), align="right"))
    m.bond(boron, m.atom("Ph", at=(-0.41204, 0.42263), align="right"))
    rear = [
        m.atom("N", at=(0.40146, -0.45438), color=GRAY),
        m.atom("C", at=(0.92463, -0.47731), color=GRAY),
        m.atom("N", at=(1.09537, -0.895), color=GRAY),
        m.atom("C", at=(0.63959, -1.13242), color=GRAY),
        m.atom("C", at=(0.26176, -0.89182), color=GRAY),
    ]
    front = [
        m.atom("N", at=(0.46496, 0.43321), color=BLUE),
        m.atom("C", at=(0.375, 0.95638)),
        m.atom("C", at=(0.75353, 1.14476)),
        m.atom("N", at=(1.19733, 0.80645), color=BLUE),
        m.atom("C", at=(0.97719, 0.36442)),
    ]
    m.bond(boron, rear[0], color=GRAY)
    m.bond(boron, front[0])
    ring(m, front, doubles=(1,))
    ring(m, rear, doubles=(3,), color=GRAY)
    iron = m.atom("Fe", at=(1.37971, -0.10266), color=RED)
    m.bond(iron, front[4], style="wedge")
    m.bond(iron, rear[1], style="hashed-wedge", color=GRAY)
    m.bond(front[3], m.atom("tBu", at=(1.70533, 0.80645)))
    m.bond(rear[2], m.atom("tBu", at=upper_butyl, color=GRAY), color=GRAY)
    return iron


def aryl_amide(m: Molecule, nitrogen: Atom) -> None:
    """Local offsets from the amide nitrogen, common to the four structures."""
    x, y = nitrogen.position
    aryl = [
        m.atom("C", at=(x + dx, y + dy))
        for dx, dy in (
            (0.2339, 0.56903),
            (0.06633, 0.94650),
            (0.32174, 1.38536),
            (0.74542, 1.44674),
            (0.87066, 1.09044),
            (0.6149, 0.65123),
        )
    ]
    ring(m, aryl)
    m.bond(aryl[1], m.atom("iPr", at=(x - 0.42403, y + 0.81492), align="right"))
    m.bond(aryl[5], m.atom("iPr", at=(x + 0.74613, y + 0.16052)))
    m.bond(nitrogen, aryl[0])


def coordinated_pyridine(m: Molecule, site: str, iron: Atom, potassium: Atom) -> None:
    """Draw the three views of the coordinated pyridine, including contact bonds."""
    if site == "α":
        atoms = [
            m.atom("C", at=(2.20663, -1.58891)),
            m.atom("C", at=(1.85702, -1.22061)),
            m.atom("C", at=(1.9498, -0.78211)),
            m.atom("N", at=(2.39254, -0.71155), color=BLUE),
            m.atom("C", at=(2.74249, -1.07985)),
            m.atom("C", at=(2.64971, -1.51871)),
        ]
        ring(m, atoms, bold=(0, 1))
        m.bond(atoms[2], iron)
        m.bond(atoms[3], potassium, style="dashed", color=GRAY)
        return

    if site == "β":
        atoms = [
            m.atom("C", at=(2.59539, -1.57586)),
            m.atom("C", at=(2.159, -1.57127)),
            m.atom("C", at=(1.86761, -1.15499), color=GRAY),
            m.atom("C", at=(2.0126, -0.74366)),
            m.atom("C", at=(2.44863, -0.74824)),
            m.atom("N", at=(2.74002, -1.16452), color=BLUE),
        ]
        contact = m.atom("C", at=(2.28847, -1.1938))
    else:
        atoms = [
            m.atom("N", at=(2.76472, -1.39065), color=BLUE),
            m.atom("C", at=(2.33468, -1.44709)),
            m.atom("C", at=(1.98085, -1.08232)),
            m.atom("C", at=(1.97591, -0.70379)),
            m.atom("C", at=(2.39148, -0.67345)),
            m.atom("C", at=(2.67088, -0.94403), color=BLUE),
        ]
        contact = m.atom("C", at=(2.35232, -1.05869))
    m.bond(atoms[3], iron)
    m.bond(potassium, contact, style="dashed", color=GRAY)
    ring(m, atoms, bold=(4, 5))


def complex_at(
    page: Page,
    site: str,
    at: Point,
    nitrogen: Point,
    potassium: Point,
    hydrogen: Point,
    upper_arc: tuple[Point, Point],
    lower_arc: tuple[Point, Point],
    title: Point,
    color: str,
) -> None:
    group = page.group(at=at)
    m = group.molecule()
    upper_butyl = (1.53529, -1.14194) if site == "α" else (1.58609, -1.02658)
    iron = iron_scaffold(m, upper_butyl=upper_butyl)
    n = m.atom("N", at=nitrogen, color=BLUE)
    k = m.atom("K", at=potassium, color=GREEN)
    m.bond(n, k, style="dashed", color=GRAY)
    m.bond(iron, n)
    aryl_amide(m, n)
    m.bond(n, m.atom("H", at=hydrogen))
    if site == "product":
        ligand = m.atom("N", at=(2.03235, -0.83326), color=BLUE)
        m.bond(ligand, m.atom("D", at=(1.52435, -0.83326), color=MAGENTA))
        m.bond(ligand, m.atom("tBu", at=(2.16359, -1.32397), color=GRAY), color=GRAY)
        m.bond(ligand, iron)
        m.bond(ligand, k, style="dashed", color=GRAY)
        group.text("3-K", at=title, bold=True)
    else:
        coordinated_pyridine(m, site, iron, k)
        group.text("2-K", sup(site), at=title, color=color, bold=True)
    group.arc(*upper_arc, sweep=120, color=GRAY)
    group.arc(*lower_arc, sweep=120)


def build() -> Canvas:
    """Start with an empty sheet. Dimensions match the published 600 dpi crop."""
    canvas = Canvas()
    page = canvas.add_page(width=SIZE_CM[0], height=SIZE_CM[1])
    draw_on(page)
    return canvas


def draw_on(page: Page) -> None:
    """Apply the same recipe to a new, previously previewed or reopened page."""
    if page.units.unit != "cm":
        raise ValueError("set canvas.unit = 'cm' before drawing S31")
    energy_diagram(page)
    legend_and_stages(page)
    reagents_and_products(page)
    reactant(page)
    complex_at(
        page,
        "α",
        at=(5.77039, 12.33417),
        color=BLUE,
        nitrogen=(2.33892, 0.44097),
        potassium=(2.78659, -0.17956),
        hydrogen=(2.82963, 0.30974),
        upper_arc=((0.90029, -0.76941), (0.59866, -0.56268)),
        lower_arc=((0.64523, 0.54434), (0.98601, 0.74119)),
        title=(1.39771, 2.2606),
    )
    complex_at(
        page,
        "β",
        at=(10.41823, 12.38709),
        color=RED,
        nitrogen=(2.37878, 0.40146),
        potassium=(2.81764, -0.35878),
        hydrogen=(2.81869, 0.14746),
        upper_arc=((0.90911, -0.78246), (0.60748, -0.57609)),
        lower_arc=((0.6671, 0.54434), (1.00824, 0.74119)),
        title=(1.37125, 2.20768),
    )
    complex_at(
        page,
        "γ",
        at=(15.08372, 12.37544),
        color=BLACK,
        nitrogen=(2.36537, 0.40146),
        potassium=(2.81764, -0.35877),
        hydrogen=(2.80564, 0.14746),
        upper_arc=((0.89606, -0.77541), (0.59408, -0.56868)),
        lower_arc=((0.6671, 0.52493), (1.00824, 0.72178)),
        title=(1.38007, 2.21932),
    )
    complex_at(
        page,
        "product",
        at=(19.80706, 12.32359),
        color=BLACK,
        nitrogen=(2.32622, 0.41451),
        potassium=(2.62326, -0.34537),
        hydrogen=(2.81693, 0.28293),
        upper_arc=((0.90876, -0.78458), (0.60713, -0.57785)),
        lower_arc=((0.6798, 0.51082), (1.02094, 0.70767)),
        title=(1.18992, 2.21121),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("build/feng-s31"))
    directory = parser.parse_args().output
    directory.mkdir(parents=True, exist_ok=True)
    drawing = build().layout()
    drawing.save(directory / "FigS31.cdxml")
    drawing.save(directory / "FigS31.svg", raster_size=PREVIEW)
    drawing.save(directory / "FigS31.vector.svg")


if __name__ == "__main__":
    main()
