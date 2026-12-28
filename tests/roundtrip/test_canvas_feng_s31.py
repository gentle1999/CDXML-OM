"""Reconstruct Feng S31 with only canvas commands. The reference is an oracle only."""

from __future__ import annotations

import json
from collections import Counter
from math import hypot
from pathlib import Path

import pytest
from examples.feng_s31.draw import PREVIEW, build
from examples.feng_s31.verify import REGIONS, sources
from lxml import etree
from tests.paths import FIXTURES, ROOT
from tools.svg_compare import svg_without_cdxml_ids
from tools.svg_coverage.evidence import Pixels

from cdxml_om import Bond, BondDisplay, CDXMLDocument, Fragment, Node, Text
from cdxml_om.canvas import Canvas, EnergyProfile, Molecule
from cdxml_om.geometry.page import PagePlan

REFERENCE = FIXTURES / "literature/feng-2026/FigS31.cdxml"
EXAMPLE = ROOT / "examples/feng_s31"
# The top-left of the independently measured 600 dpi ChemDraw crop, in points.
LEFT, TOP = 172.56, 210.96


def _top(doc: CDXMLDocument) -> list[Fragment]:
    return [f for f in doc.find(Fragment) if not isinstance(f.parent, Node)]


def _identity(node: Node) -> tuple[object, ...]:
    return (node.node_type, node.element, node.isotope, tuple(t.plain_text for t in node.texts))


def _expanded(fragment: Fragment) -> Counter[tuple[object, ...]]:
    # Describes each atom and its incident elements and orders independently of atom ids.
    return Counter(
        (
            _identity(n),
            frozenset(
                Counter(
                    (b.order, _identity(b.end if b.begin is n else b.begin))
                    for b in fragment.bonds
                    if n in (b.begin, b.end)
                ).items()
            ),
        )
        for n in fragment.nodes
    )


def _distance(a: Node, b: Node) -> float:
    return hypot(a.position.x - LEFT - b.position.x, a.position.y - TOP - b.position.y)


def _style(bond: Bond) -> tuple[BondDisplay, Node | None]:
    # Reversing both endpoints and the wedge must preserve the narrow end.
    display = bond.display
    if display in (BondDisplay.WEDGE_BEGIN, BondDisplay.WEDGE_END):
        return (
            BondDisplay.WEDGE_BEGIN,
            bond.begin if display == BondDisplay.WEDGE_BEGIN else bond.end,
        )
    if display in (BondDisplay.WEDGED_HASH_BEGIN, BondDisplay.WEDGED_HASH_END):
        return (
            BondDisplay.WEDGED_HASH_BEGIN,
            bond.begin if display == BondDisplay.WEDGED_HASH_BEGIN else bond.end,
        )
    return display, None


@pytest.fixture(scope="module")
def redrawn() -> CDXMLDocument:
    return CDXMLDocument.from_string(build().layout().to_cdxml())


def test_build_uses_no_reference_or_native_document_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("the drawing recipe attempted to read an existing file or document")

    with monkeypatch.context() as m:
        m.setattr(CDXMLDocument, "from_file", unexpected)
        m.setattr(CDXMLDocument, "from_string", unexpected)
        m.setattr(Path, "read_bytes", unexpected)
        m.setattr(Path, "read_text", unexpected)
        canvas = build()
        assert isinstance(canvas, Canvas) and canvas.unit == "cm"
        drawing = canvas.layout()
        xml = drawing.to_cdxml()
        svg = drawing.to_svg(raster_size=PREVIEW)
    drawing.save(tmp_path / "FigS31.cdxml")
    drawing.save(tmp_path / "FigS31.svg", raster_size=PREVIEW)
    assert (tmp_path / "FigS31.svg").read_text(encoding="utf-8") == svg
    fresh = CDXMLDocument.from_file(tmp_path / "FigS31.cdxml")
    assert fresh.to_string() == xml
    assert fresh.to_svg(padding=0, strict=True, raster_size=PREVIEW) == svg
    assert fresh.to_svg(padding=0, strict=True) == drawing.to_svg()


def test_physical_sheet_counts_captions_and_no_image_substitution(redrawn: CDXMLDocument) -> None:
    original = CDXMLDocument.from_file(REFERENCE)
    assert not redrawn.validate().issues
    assert len(redrawn.pages) == 1
    assert len(_top(redrawn)) == 17
    assert len(redrawn.find(Fragment)) == 48
    assert len(redrawn.find(Node)) == 404
    assert len(redrawn.find(Bond)) == 397
    assert len(redrawn.find(Text)) == 123
    assert Counter(t.plain_text for t in original.find(Text)) == Counter(
        t.plain_text for t in redrawn.find(Text)
    )
    svg = etree.fromstring(redrawn.to_svg(strict=True, padding=0).encode())
    assert svg.get("viewBox") == "0 0 661.44 418.08"
    assert not svg.findall(".//{*}image")
    assert not svg.findall(".//{*}foreignObject")
    visible = Counter(g.get("data-cdxml-tag") for g in svg.iter("{*}g"))
    assert visible == {"b": 254, "t": 120, "n": 87, "arrow": 24, "graphic": 1}
    reference_svg = etree.fromstring(original.to_svg(strict=True).encode())

    def paints(root: etree.Element) -> Counter[tuple[object, ...]]:
        # The browser compares masks. Independently check glyphs, colours and style runs.
        result: Counter[tuple[object, ...]] = Counter()
        for group in root.iter("{*}g"):
            tag = group.get("data-cdxml-tag")
            if tag == "t":
                for span in group.iter("{*}tspan"):
                    result[
                        (
                            tag,
                            span.text,
                            span.get("font-size"),
                            span.get("font-weight"),
                            span.get("font-style"),
                            span.get("fill"),
                        )
                    ] += 1
            else:
                color = next(
                    (
                        e.get("stroke") or e.get("fill")
                        for e in group.iter()
                        if e.get("stroke") or e.get("fill")
                    ),
                    None,
                )
                result[(tag, color)] += 1
        return result

    assert paints(svg) == paints(reference_svg)
    content = "".join(svg.itertext())
    for text in ("ΔGsol", "kcal/mol", "C-H bond activation", "Deuteration", "α", "β", "γ"):
        assert text in content


def test_correspondence_covers_positions_connectivity_and_all_crossings(
    redrawn: CDXMLDocument,
) -> None:
    reference = CDXMLDocument.from_file(REFERENCE)
    old_nodes = [n for f in _top(reference) for n in f.nodes]
    new_nodes = [n for f in _top(redrawn) for n in f.nodes]
    mapping = {n: min(new_nodes, key=lambda other: _distance(n, other)) for n in old_nodes}
    assert len(old_nodes) == len(new_nodes) == len(set(mapping.values())) == 239
    for source, target in mapping.items():
        # The same local motifs are reused even where the source rounded copies differently.
        assert _distance(source, target) <= 0.03, source.id
        assert _identity(source) == _identity(target), source.id
        assert len(source.fragments) == len(target.fragments)
        for left, right in zip(source.fragments, target.fragments, strict=True):
            assert _expanded(left) == _expanded(right), source.id

    old_bonds = [b for f in _top(reference) for b in f.bonds]
    new_bonds = {frozenset((b.begin, b.end)): b for f in _top(redrawn) for b in f.bonds}
    pairs = {b: new_bonds[frozenset((mapping[b.begin], mapping[b.end]))] for b in old_bonds}
    assert len(old_bonds) == len(new_bonds) == len(set(pairs.values())) == 254
    for source, target in pairs.items():
        assert source.order == target.order
        style, origin = _style(source)
        assert _style(target) == (style, mapping[origin] if origin else None)
        assert {pairs[other] for other in source.crossing_bonds} == set(target.crossing_bonds)
        for other in source.crossing_bonds:
            assert (source.z < other.z) == (target.z < pairs[other].z)
        assert source.begin_attach == target.begin_attach
        assert source.end_attach == target.end_attach


def test_png_evidence_binds_exact_raster_svg_and_all_eight_regions() -> None:
    data = json.loads((EXAMPLE / "measurements.json").read_text(encoding="utf-8"))
    drawing = build().layout()
    assert data["source"] == sources(drawing.to_svg(raster_size=PREVIEW))
    whole = Pixels.parse(data["whole"], "S31", PREVIEW[0] * PREVIEW[1])
    assert whole.ref > 0 and whole.near == 1 and whole.exact > 0.97
    assert data["regions"].keys() == REGIONS.keys() and len(REGIONS) == 8
    for name, counts in data["regions"].items():
        left, top, right, bottom = REGIONS[name].box
        region = Pixels.parse(counts, name, (right - left) * (bottom - top), local=True)
        assert region.near == 1 and region.ref > 0
    negative = Pixels.parse(data["displaced"], "displaced", PREVIEW[0] * PREVIEW[1])
    assert negative.ref == whole.ref and negative.near < 0.97


def test_moving_a_level_preserves_attachment_and_the_prior_export() -> None:
    canvas = build()
    profile = next(x for x in canvas.pages[0].children if isinstance(x, EnergyProfile))
    assert len(profile.levels) == 11 and len(profile.paths) == 3
    assert len({p.levels[0] for p in profile.paths}) == 1
    assert len({p.levels[-1] for p in profile.paths}) == 1
    ts = profile.paths[0].levels[1]
    initial = canvas.layout()
    previous = initial.to_cdxml()
    canvas.unit = "mm"
    ts.translate(2.54, 0)
    old = CDXMLDocument.from_string(previous)
    new = canvas.to_document()
    assert initial.to_cdxml() == previous
    assert new.to_string() != previous
    moved = [
        n.position.x - o.position.x for o, n in zip(old.find(Node), new.find(Node), strict=True)
    ]
    assert sum(abs(x - 7.2) < 1e-6 for x in moved) == 3
    assert sum(abs(x) < 1e-6 for x in moved) == 401
    shifts = [
        n.position.x - o.position.x for o, n in zip(old.find(Text), new.find(Text), strict=True)
    ]
    assert sum(abs(x - 7.2) < 1e-6 for x in shifts) == 2
    assert sum(abs(x) < 1e-6 for x in shifts) == 121
    assert not new.validate().issues
    assert new.to_svg(strict=True) == CDXMLDocument.from_string(new.to_string()).to_svg(strict=True)


def _edit(canvas: Canvas, operation: str) -> None:
    if operation == "profile":
        profile = next(x for x in canvas.find(EnergyProfile) if len(x.paths) > 1)
        profile.scale(0.88, origin=(10, 6))
        return
    molecule = max(canvas.find(Molecule), key=lambda part: len(part.bonds))
    anchor = molecule.atoms[0].page_position
    if operation == "translate":
        molecule.translate(0.1, 0)
    elif operation == "rotate":
        molecule.rotate(10, origin=anchor)
    elif operation == "scale":
        molecule.scale(1.1, origin=anchor)
    else:
        assert operation == "atom"
        nitrogen = next(a for a in molecule.atoms if a.symbol in ("O", "N"))
        assert nitrogen.symbol == "N"
        nitrogen.symbol = "C"


def _painted(canvas: Canvas) -> str:
    # A retired label already had a document ID if we previewed the drawing.
    return svg_without_cdxml_ids(canvas.to_svg(raster_size=PREVIEW))


@pytest.mark.parametrize("operation", ["translate", "rotate", "scale", "profile", "atom"])
def test_final_paint_is_independent_of_observing_intermediate_s31(operation: str) -> None:
    direct = build()
    _edit(direct, operation)
    expected = _painted(direct)
    established = build()
    established.to_svg(raster_size=PREVIEW)
    restored = Canvas.from_string(established.to_cdxml())
    for drawing in (established, restored):
        _edit(drawing, operation)
        assert _painted(drawing) == expected
        assert not drawing.to_document().validate().errors


@pytest.mark.parametrize("source", ["new", "reopened", "reference"])
def test_s31_substitution_publishes_just_the_changed_atom_and_its_bonds(
    source: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    canvas = Canvas.from_file(REFERENCE) if source == "reference" else build()
    if source == "reopened":
        canvas = Canvas.from_string(canvas.to_cdxml())
    canvas.to_svg()
    molecule = max(canvas.find(Molecule), key=lambda part: len(part.bonds))
    nitrogen = next(a for a in molecule.atoms if a.symbol == "N")
    expected = {canvas.object_id(item) for item in (nitrogen, *molecule.incident(nitrogen))}
    assert len(expected) == 4 and None not in expected
    compute = PagePlan._compute
    measured: list[int] = []

    def visit(plan, item):
        measured.append(item.id)
        return compute(plan, item)

    monkeypatch.setattr(PagePlan, "_compute", visit)
    _edit(canvas, "atom")
    assert not measured
    canvas.layout()
    assert canvas.last_layout.controls == 1
    first = canvas.to_svg()
    assert Counter(measured) == Counter(expected)
    measured.clear()
    assert canvas.to_svg() == first
    assert not measured
    atom = canvas.to_document().get(Node, canvas.object_id(nitrogen))
    assert atom.element == 6
    assert [t.plain_text for t in atom.texts] == (["C"] if source == "reference" else [])
