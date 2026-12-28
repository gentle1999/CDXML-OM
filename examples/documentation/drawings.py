"""Recreate chemical illustrations with the same public operations as the guides."""

from pathlib import Path
from tempfile import TemporaryDirectory

from examples.feng_s31 import draw as feng
from examples.rdkit_drawing import cleanup, draw, stereochemistry
from lxml import etree
from tools.svg_coverage.drawings import render
from tools.svg_coverage.samples import references, samples

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, EnergyProfile, StyleSheet

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "examples" / "render_samples"
STATIONERY = draw.TEMPLATE.with_name("journal.cds")
INK = "#172B42"
TEAL = "#036E6E"
MATRIX_EXAMPLES = ("B01", "B10", "B29", "D84", "H02", "N25", "N46", "mol-isotope-13c")


def profile() -> Canvas:
    board = Canvas()
    page = board.add_page(width=12, height=5)
    diagram = page.energy_profile(width=1.4)
    start = diagram.level(at=(1.5, 3))
    peak = diagram.level(at=(6, 1.2), color="#036e6e")
    end = diagram.level(at=(10.5, 4))
    diagram.path(start, peak, end)
    for level, label in [(start, "A  0.0"), (peak, "TS  +18.0"), (end, "B  −10.0")]:
        level.text(label, at=(0, -0.3), align="center")
    return board


def carbonyl() -> dict[str, str]:
    board = Canvas(unit="pt", stylesheet=StyleSheet(line_width=1.3, bond_spacing=18))
    page = board.add_page(width=96, height=56)
    molecule = page.molecule(at=(20, 20))
    carbon = molecule.atom("C", at=(0, 0))
    oxygen = molecule.atom("O", at=(40, 0))
    molecule.bond(carbon, oxygen, order=2)
    first = board.to_svg()
    oxygen.page_position = (60, 36)
    return {"carbonyl": first, "carbonyl-moved": board.to_svg()}


def canvas_guide() -> dict[str, str]:
    """Show the two saved pages in the canvas guide at the same scale."""
    board = Canvas()
    page = board.add_page(width=12, height=6)
    graph = page.energy_profile(width=1.2)
    start = graph.level(at=(1.5, 4))
    peak = graph.level(at=(6, 1.5), color="blue")
    end = graph.level(at=(10.5, 4.5))
    graph.path(start, peak, end, color="blue")
    peak.text("22.4", at=(0, -0.25), align="center", bold=True, color="blue")
    peak.move_to((6.5, 1.5))
    drawing = board.layout()

    reopened = Canvas.from_string(drawing.to_cdxml(), unit="mm")
    transition = reopened.find(EnergyProfile)[0].paths[0].levels[1]
    transition.translate(5, 0)
    transition.children[0].value = "22.6"
    return {"guide/peak-65": drawing.to_svg(), "guide/peak-70": reopened.to_svg()}


def chemistry():
    from rdkit import Chem
    from rdkit.Chem import rdChemReactions

    board = Canvas.from_stylesheet(draw.TEMPLATE)
    page = board.add_page(width=18, height=9)
    source = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
    rxn = rdChemReactions.ReactionFromSmarts(
        "[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]", useSmiles=True
    )
    with board.transaction():
        page.molecule_from_rdkit(source, at=(6, 2))
        page.molecule_from_smiles("CCO", at=(11, 2))
        block = Chem.MolToMolBlock(Chem.MolFromSmiles("COC"))
        page.molecule_from_molblock(block, at=(15, 2))
        step = page.reaction_from_rdkit(rxn, at=(9, 6))
        step.group.translate(0, 0.25)
    return board


def coordination(*, hydrogens: bool) -> Canvas:
    board = Canvas(
        unit="pt",
        stylesheet=StyleSheet(
            line_width=1.15, foreground=INK, label_color=INK, label_size=13, caption_size=12
        ),
    )
    page = board.add_page(width=540, height=138 if hydrogens else 184)
    for side, x in enumerate((135, 405)):
        if hydrogens:
            page.molecule_from_smiles(
                "F[Pt@SP1H]Cl", at=(x, 53), bond_length=33, explicit_metal_hydrogens=bool(side)
            )
            label = f"explicit_metal_hydrogens={bool(side)}"
        else:
            tag = ("@OH4", "@OH1")[side]
            page.molecule_from_smiles(
                f"[Co{tag}+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N", at=(x, 80), bond_length=27
            )
            label = tag
        page.text(label, at=(x, 121 if hydrogens else 169), color=TEAL, align="center", bold=True)
    return board


def from_examples() -> dict[str, str]:
    board = profile()
    edited = Canvas.from_string(board.to_cdxml(), unit="mm")
    edited.find(EnergyProfile)[0].paths[0].levels[1].translate(5, 0)

    reaction = Canvas.from_file(STATIONERY)
    page = reaction.add_page(width=18, height=5)
    page.reaction_from_smiles("CC(=O)O.CCO>[H+]>CC(=O)OCC.O", at=(9, 2.5))

    copper = Canvas.from_file(STATIONERY)
    page = copper.add_page(width=18, height=8)
    page.reaction_from_smiles("N.[Cu+2]>>N->[Cu+2]", at=(9, 4))

    original = cleanup.draw(preserve_input=True)
    with TemporaryDirectory() as work:
        source = Path(work) / "original.cdxml"
        original.save(source)
        manual = cleanup.tidy_copy(source)

    gallery = {
        "teal": draw.build(StyleSheet.from_file(draw.TEMPLATE)),
        "compact": draw.build(StyleSheet()),
        "reaction": reaction,
        "chemistry": chemistry(),
        "stereochemistry": stereochemistry.build(),
        "hydrogens": coordination(hydrogens=True),
        "chelates": coordination(hydrogens=False),
        "original": original,
        "manual": manual,
        "automatic": cleanup.draw(),
        "profile": board,
        "edited": edited,
        "FigS31": feng.build(),
    }
    previews = {name: canvas.to_svg(strict=True) for name, canvas in gallery.items()}
    previews["coordination"] = copper.to_svg(frame="content", padding=10)
    return previews | carbonyl() | canvas_guide()


def render_samples() -> dict[str, str]:
    """Pair native reference images with SVGs rendered on their original pixel grid."""
    cases = references(samples())
    output = {}
    for name in MATRIX_EXAMPLES:
        case = cases[name]
        result = render(case).result
        assert case.raster_size is not None
        width, height = case.raster_size
        # Use the native display size for the Markdown table. Keep the vector viewBox.
        svg = etree.fromstring(result.svg.encode())
        svg.set("width", str(width))
        svg.set("height", str(height))
        output[f"render/{name}"] = etree.tostring(svg, encoding="unicode")
    for source in sorted(SAMPLES.glob("0*.cdxml")):
        doc = CDXMLDocument.from_file(source)
        output[f"render/{source.stem}"] = doc.to_svg(frame="content", padding=6)
    return output
