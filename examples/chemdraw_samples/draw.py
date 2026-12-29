"""Create all 30 page element kinds in the ChemDraw 26 samples without source files."""

from __future__ import annotations

import argparse
from base64 import b64decode
from pathlib import Path

from cdxml_om import (
    ArrowheadSide,
    BioShapeType,
    BondOrder,
    BracketType,
    GraphicType,
    Justification,
    LineType,
    OrbitalType,
    Side,
    SymbolType,
    TagType,
)
from cdxml_om.canvas import Canvas, Part, PartKey

# A one-pixel PNG swatch. The drawing has no external image or font table dependencies.
_SWATCH = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
_INK = "#173d4b"
_GREEN = "#087b72"
_BLUE = "#286ca0"


def _scheme(canvas: Canvas) -> tuple[Part, ...]:
    """Two resonance contributors. All links use page-local identities."""
    part = canvas.part
    left, right, arrow, opening, closing, caption = (PartKey() for _ in range(6))

    def contributor(key: PartKey, x: float, charged: int) -> tuple[Part, Part]:
        atoms = [PartKey() for _ in range(3)]
        edges = tuple(PartKey() for _ in range(3))
        points = ((x, 69), (x - 18, 100), (x + 18, 100))
        bonds = [
            part(
                "bond",
                key=edges[i],
                begin=atoms[i],
                end=atoms[(i + 1) % 3],
                order=BondOrder.DOUBLE if (i + 2) % 3 == charged else BondOrder.SINGLE,
            )
            for i in range(3)
        ]
        nodes = [
            part(
                "node",
                part("object_tag", name="description", value="cation"),
                key=key,
                position=points[i],
                charge=1,
            )
            if i == charged
            else part("node", key=key, position=points[i])
            for i, key in enumerate(atoms)
        ]
        area = part("colored_molecular_area", basis_objects=edges, bgcolor="#c3eee4")
        # Forward references are intentional, including bonds preceding the atoms.
        ring = part("fragment", *bonds, *nodes, area, key=key)
        px, py = points[charged]
        if charged == 2:
            px += 3
        symbol = part(
            "graphic",
            part("represent", attribute_id="Charge", object_reference=atoms[charged]),
            graphic_type=GraphicType.SYMBOL,
            symbol_type=SymbolType.CIRCLE_PLUS,
            bounding_box=(px, py - 8, px + 6, py - 2),
            color=_GREEN,
        )
        return ring, symbol

    return (
        part(
            "reaction_scheme",
            part("reaction_step", reactants=(left,), products=(right,), arrows=(arrow,)),
        ),
        *contributor(left, 53, 0),
        part(
            "arrow",
            tail_3d=(84, 86, 0),
            head_3d=(139, 86, 0),
            key=arrow,
            head_size=1000,
            arrowhead_head=ArrowheadSide.FULL,
            arrowhead_tail=ArrowheadSide.FULL,
        ),
        *contributor(right, 170, 2),
        part(
            "graphic",
            graphic_type=GraphicType.BRACKET,
            bracket_type=BracketType.SQUARE,
            bounding_box=(24, 106, 24, 55),
            key=opening,
        ),
        part(
            "graphic",
            graphic_type=GraphicType.BRACKET,
            bracket_type=BracketType.SQUARE,
            bounding_box=(200, 55, 200, 106),
            key=closing,
        ),
        part(
            "bracketed_group",
            part("bracket_attachment", graphic_id=opening),
            part("bracket_attachment", graphic_id=closing),
            bracketed_object_ids=(left, right),
        ),
        part(
            "chemical_property",
            basis_objects=(left,),
            chemical_property_display_id=caption,
            chemical_property_type=1,
            chemical_property_is_active=True,
        ),
        part(
            "text",
            part("text_run", content="C₃H₃⁺", font_id="Arial", size=10, color=_GREEN),
            part("annotation", keyword="sample", content="formula"),
            justification=Justification.CENTER,
            position=(111, 103),
            key=caption,
        ),
    )


def build() -> Canvas:
    canvas = Canvas(unit="pt")
    part = canvas.part

    def lane(values: tuple[int, ...], color: str) -> Part:
        return part(
            "gep_lane",
            *(
                part(
                    "gep_band",
                    part("marker", name="standard"),
                    band_value=str(value),
                    curve_type=128,
                    width=16 * 65536,
                    height=2.5 * 65536,
                    color=color,
                )
                for value in values
            ),
        )

    def cell(i: int, label: str) -> Part:
        dx, dy = 350 + 42 * (i % 2), 161 + 24 * (i // 2)
        return part(
            "page",
            *(
                part("border", side=side, color="#569d9a")
                for side in (Side.LEFT, Side.RIGHT, Side.TOP, Side.BOTTOM)
            ),
            part(
                "text",
                part("text_run", content=label, size=10, font_id="Arial", color=_INK),
                justification=Justification.CENTER,
                position=(21, 16),
            ),
            bounds_in_parent=(dx, dy, dx + 42, dy + 24),
            bounding_box=(dx, dy, dx + 42, dy + 24),
        )

    parts = (
        *_scheme(canvas),
        part("embedded_object", bounding_box=(20, 19, 27, 26), png=_SWATCH),
        part(
            "curve",
            curve_points=((247, 82), (247, 82), (266, 21), (298, 143), (317, 82), (317, 82)),
            line_type=LineType.DASHED_BOLD,
            color=_BLUE,
        ),
        part(
            "graphic",
            graphic_type=GraphicType.ORBITAL,
            orbital_type=OrbitalType.LOBE_SHADED,
            bounding_box=(406, 57, 378, 105),
            color=_BLUE,
        ),
        part(
            "bio_shape",
            bio_shape_type=BioShapeType.RECEPTOR,
            bounding_box=(36, 161, 86, 211),
            xyz=(61, 186, 0),
            major_axis_end_3d=(86, 186, 0),
            minor_axis_end_3d=(61, 161, 0),
            fade_percent=300,
            color=_GREEN,
            neck_width=25,
        ),
        part(
            "plasmid_map",
            part(
                "plasmid_region",
                region_start=30,
                region_end=1350,
                color=_GREEN,
                arrow_shaft_spacing=650,
                fade_percent=300,
                arrowhead_tail=ArrowheadSide.FULL,
            ),
            part(
                "plasmid_region",
                region_start=1600,
                region_end=3000,
                color=_BLUE,
                arrow_shaft_spacing=650,
                fade_percent=300,
                arrowhead_tail=ArrowheadSide.FULL,
            ),
            part(
                "plasmid_marker",
                part(
                    "text",
                    part("text_run", content="450", size=9, font_id="Arial", color=_INK),
                    justification=Justification.CENTER,
                    position=(199, 155),
                ),
                part(
                    "curve",
                    curve_points=((185, 168),) * 3 + ((198, 158),) * 3,
                    color=_INK,
                ),
                tag_type=TagType.LONG,
                name="marker",
                value=450,
                marker_offset=2260,
            ),
            position=(166, 187),
            ring_radius=27 * 65536,
            number_base_pairs=3600,
            color=_INK,
        ),
        part(
            "gep_plate",
            lane((8, 15, 31, 68), _BLUE),
            lane((8, 23, 41, 86), _GREEN),
            top_left=(228, 155),
            top_right=(336, 155),
            bottom_left=(228, 215),
            bottom_right=(336, 215),
            bounding_box=(228, 155, 336, 215),
            unit_id="2",
            start_range="5",
            end_range="100",
            show_borders=True,
            color=_INK,
        ),
        part(
            "table",
            *(cell(i, label) for i, label in enumerate(("A1", "A2", "B1", "B2"))),
            bounding_box=(350, 161, 434, 209),
        ),
    )
    page = canvas.add_page(width=454, height=316, parts=parts)
    group = page.group(at=(0, 0))
    group.text("Canvas component atlas", at=(34, 28), size=16, bold=True, color=_INK)
    group.text("30 CDXML element types", at=(434, 27), align="right", size=10, color=_GREEN)
    for y in (41, 138):
        group.line((20, y), (434, y), color="#b9d6d5")
    for y, labels in (
        (124, ((112, "Resonance"), (282, "Bézier curve"), (392, "Orbital"))),
        (235, ((61, "Receptor"), (166, "Plasmid map"), (282, "Gel lanes"), (392, "Table cells"))),
    ):
        for x, title in labels:
            group.text(title, at=(x, y), size=10, bold=True, align="center", color=_INK)
    # High-level handles can be edited alongside the immutable parts.
    group.rectangle(at=(20, 252), size=(414, 46), radius=6, color="#6aabaa")
    molecule = group.molecule(at=(53, 275))
    a = molecule.atom("C", at=(0, 0))
    b = molecule.atom("C", at=(19, -11))
    oxygen = molecule.atom("O", at=(38, 0))
    molecule.bond(a, b)
    molecule.bond(b, oxygen, order=2)
    group.arrow((118, 275), (165, 275), color=_GREEN)
    group.text("Editable molecule, arrow and text", at=(190, 279), size=12, color=_INK)
    return canvas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--export-native",
        action="store_true",
        help="export all three copies through ChemDraw on macOS, then compare",
    )
    mode.add_argument(
        "--compare-native", action="store_true", help="compare against verified ChemDraw exports"
    )
    args = parser.parse_args()
    output = Path("build/chemdraw-samples")
    output.mkdir(parents=True, exist_ok=True)
    drawing = build().rebuild()
    drawing.save(output / "components.cdxml")
    drawing.save(output / "components.svg", source_color_space="mac-generic-rgb")
    if args.export_native or args.compare_native:
        from tools.chemdraw_corpus.samples import example

        raise SystemExit(example(output / "components.cdxml", export_native=args.export_native))
