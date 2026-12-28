"""A drawing standard is a portable value shared by creation, projection and import."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
from examples.rdkit_drawing.draw import TEMPLATE
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, CodecError, ResourceResolutionError
from cdxml_om.canvas import Canvas, FontFace, StyleSheet, Unit
from cdxml_om.canvas.style import RGB

SOURCE = """
<CDXML id="99" BondLength="22.5" LineWidth="1.25" BoldWidth="3.7" HashSpacing="2.3"
       MarginWidth="0" LabelFont="45" LabelSize="12" LabelFace="97" LabelColor="4"
       CaptionFont="11" CaptionFace="2" CaptionSize="13" CaptionColor="5" color="6"
       bgcolor="7" ChainAngle="110" BondSpacing="13" ShowTerminalCarbonLabels="yes"
       ShowNonTerminalCarbonLabels="no" HideImplicitHydrogens="yes" Magnification="1500">
  <colortable>
    <color r="1" g="1" b="1"/><color r="0" g="0" b="0"/>
    <color r="1" g="0" b="0"/><color r="0" g="0" b="1"/>
    <color r="0" g="0.4" b="0.2"/><color r="1" g="1" b="0.8"/>
  </colortable>
  <fonttable>
    <font id="11" name="Georgia"/><font id="45" name="DejaVu Sans"/>
    <font id="77" name="Unused"/>
  </fonttable>
  <page id="75" BoundingBox="0 0 240 80">
    <t id="28" p="8 15"><s font="77" size="24">Old art</s></t>
  </page>
</CDXML>
"""


def test_stylesheet_extracts_resources_and_physical_values_without_copying_artwork(tmp_path: Path):
    original = CDXMLDocument.from_string(SOURCE)
    before = original.to_string()
    file = tmp_path / "paper.cdxml"
    file.write_text(SOURCE)
    sheet = StyleSheet.from_document(original)
    assert original.to_string() == before
    assert sheet == StyleSheet.from_file(file)
    assert sheet == StyleSheet.from_string(SOURCE.encode())
    assert sheet == Canvas.from_document(original).stylesheet
    assert sheet == StyleSheet(
        line_width=1.25,
        bold_width=3.7,
        margin_width=0,
        hash_spacing=2.3,
        bond_length=22.5,
        bond_spacing=13,
        chain_angle=110,
        foreground="#006633",
        background="#FFFFCC",
        label_color="red",
        label_font="DejaVu Sans",
        label_size=12,
        label_face=FontFace.BOLD | FontFace.CHEMICAL,
        caption_color="blue",
        caption_font="Georgia",
        caption_size=13,
        caption_face=FontFace.ITALIC,
        show_terminal_carbon_labels=True,
        show_non_terminal_carbon_labels=False,
        hide_implicit_hydrogens=True,
    )
    with pytest.raises(FrozenInstanceError):
        sheet.line_width = 2
    original.root.caption_size = 21
    assert sheet.caption_size == 13
    board = Canvas(stylesheet=sheet)
    board.add_page(width=6, height=4)
    out = board.to_document()
    assert not out.validate().errors
    assert "Old art" not in out.to_string()
    assert "Unused" not in out.to_string()
    assert not out.root.is_explicit(type(out.root).magnification)
    assert out.root.label_font != 45 and out.root.label_font_resource.name == sheet.label_font
    assert out.root.caption_font != 11 and out.root.caption_font_resource.name == sheet.caption_font
    assert out.root.label_color != 4
    assert StyleSheet.from_document(out) == sheet
    assert Canvas.from_string(board.to_cdxml()).stylesheet == sheet


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("unit", list(Unit))
def test_existing_and_blank_pages_take_the_same_defaults(imported, unit):
    style = StyleSheet.from_string(SOURCE)
    board = (
        Canvas.from_string(SOURCE, unit=unit) if imported else Canvas(unit=unit, stylesheet=style)
    )
    length = style.bond_length_in(unit)
    page = board.pages[0] if imported else board.add_page(width=10 * length, height=5 * length)
    if imported:
        board.flush()
    with board.transaction():
        root = page.group(at=(length, length))
        title = root.text("Demo", at=(length, length))
        line = root.line((length, 2 * length), (4 * length, 2 * length))
        box = root.rectangle(at=(5 * length, length), size=(length, length))
        molecule = root.molecule(at=(6 * length, length))
        n = molecule.atom("N", at=(0, 0))
        o = molecule.atom("O", at=(length, 0))
        bond = molecule.bond(n, o, order=2)
        assert n.color == o.color == RGB(255, 0, 0)
        assert bond.color == line.color == box.color == RGB(0, 102, 51)
        assert title.lettering.color == RGB(0, 0, 255)
        assert title.size == pytest.approx(Unit.PT.convert(13, unit))
        assert line.stroke_width == pytest.approx(Unit.PT.convert(1.25, unit))
        assert board.stylesheet == style
    xml = board.to_cdxml()
    svg = board.to_svg()
    doc = etree.fromstring(svg.encode())
    words = {t.text: t for t in doc.iter("{*}tspan")}
    assert words["Demo"].get("font-family").startswith("Georgia")
    assert words["Demo"].get("font-style") == "italic"
    assert words["Demo"].get("font-size") == "13"
    assert words["Demo"].get("fill") == "#0000ff"
    assert words["N"].get("font-family").startswith("DejaVu Sans")
    assert words["N"].get("font-weight") == "bold"
    assert words["N"].get("font-size") == "12"
    assert words["N"].get("fill") == "#ff0000"
    assert 'stroke="#006633"' in svg and 'stroke-width="1.25"' in svg
    assert 'fill="#ffffcc"' in svg
    assert ("Old art" in xml) is imported
    assert board.to_cdxml() == xml
    assert svg_without_cdxml_ids(svg) == svg_without_cdxml_ids(board.rebuild().to_svg())
    reopened = Canvas.from_string(xml, unit=unit)
    assert reopened.stylesheet == style
    assert reopened.to_svg() == svg


def test_overrides_and_unit_changes_do_not_modify_the_shared_standard():
    sheet = StyleSheet.from_file(TEMPLATE)
    first = Canvas(stylesheet=sheet, unit="pt")
    page = first.add_page(width=300, height=150)
    new = page.text("Custom", at=(24, 78), color="green", bold=True, size=15)
    shape = page.line((14, 30), (190, 30), color="blue")
    shape.stroke_width = 2.5
    first.unit = "mm"
    later = page.text("Normal", at=(42, 20))
    assert later.size == pytest.approx(Unit.PT.convert(sheet.caption_size, "mm"))
    assert new.size == pytest.approx(Unit.PT.convert(15, "mm"))
    assert new.lettering.bold and not later.lettering.bold
    assert 'stroke-width="2.5"' in first.to_svg()
    assert 'stroke="#0000ff"' in first.to_svg()
    second = Canvas(stylesheet=sheet)
    assert second.add_page(width=8, height=6).line((1, 1), (2, 2)).stroke_width == pytest.approx(
        Unit.PT.convert(sheet.line_width, "cm")
    )
    assert first.stylesheet is second.stylesheet is sheet
    assert StyleSheet.from_string(first.to_cdxml()) == sheet


@pytest.mark.parametrize("spacing", [None, 2.75])
def test_absolute_spacing_is_a_distinct_mode_on_creation(spacing):
    sheet = StyleSheet(bond_spacing=22, bond_spacing_abs=spacing)
    board = Canvas(stylesheet=sheet, unit="pt")
    board.add_page(width=100, height=50)
    root = board.to_document().root
    assert root.is_explicit(type(root).bond_spacing_abs) is (spacing is not None)
    assert root.is_explicit(type(root).bond_spacing) is (spacing is None)
    assert StyleSheet.from_string(board.to_cdxml()) == sheet
    assert replace(sheet, bond_spacing_abs=None, bond_spacing=11).bond_spacing == 11


def test_read_style_in_a_transaction_sees_only_the_requested_snapshot():
    source = CDXMLDocument.from_string(SOURCE)
    before = source.to_string()
    with source.transaction() as tx:
        source.root.line_width = 2.5
        change = StyleSheet.from_document(source)
        assert change.line_width == 2.5
        tx.rollback()
    assert source.to_string() == before
    assert change.line_width == 2.5
    assert StyleSheet.from_document(source).line_width == 1.25


@pytest.mark.parametrize("invalid", [False, True])
def test_style_reads_do_not_change_the_precision_of_later_native_edits(invalid):
    color = 'color="99"' if invalid else ""
    xml = f'<CDXML {color}><page><fragment><n id="1" p="1.375 2"/></fragment></page></CDXML>'
    source = CDXMLDocument.from_string(xml)
    control = CDXMLDocument.from_string(xml)
    if invalid:
        with pytest.raises(ResourceResolutionError):
            StyleSheet.from_document(source)
    else:
        assert StyleSheet.from_document(source) == StyleSheet()
    for doc in (source, control):
        doc.get(1).geometry.translate(0.125, 0)
    assert source.to_string() == control.to_string()
    assert 'p="1.500 2"' in source.to_string()


@pytest.mark.parametrize(
    ("attr", "value"),
    [
        ("foreground", "bad"),
        ("background", "#xyz"),
        ("label_color", 3),
        ("label_font", " "),
        ("label_face", -1),
        ("caption_face", True),
        ("line_width", 0),
        ("bold_width", -1),
        ("bond_length", float("nan")),
        ("bond_spacing", True),
        ("bond_spacing", 65536),
        ("bond_spacing_abs", float("inf")),
        ("margin_width", -1),
        ("caption_size", False),
        ("hash_spacing", 0),
        ("chain_angle", 0),
        ("chain_angle", 181),
        ("show_terminal_carbon_labels", 1),
    ],
)
def test_invalid_styles_fail_before_creating_any_document(attr, value):
    with pytest.raises((TypeError, ValueError)):
        StyleSheet(**{attr: value})


@pytest.mark.parametrize(
    ("attribute", "exc"),
    [
        ('LabelFont="88"', ResourceResolutionError),
        ('CaptionColor="88"', ResourceResolutionError),
        ('BondLength="zero"', CodecError),
        ('LineWidth="0"', ValueError),
        ('CaptionSize="-1"', ValueError),
        ('BondSpacing="0"', ValueError),
    ],
)
def test_explicit_template_loading_does_not_guess_invalid_defaults(attribute, exc):
    source = CDXMLDocument.from_string(f"<CDXML {attribute}/>")
    before = source.to_string()
    with pytest.raises(exc):
        StyleSheet.from_document(source)
    assert source.to_string() == before


def test_empty_template_and_wrong_type():
    assert StyleSheet.from_string("<CDXML/>") == StyleSheet()
    with pytest.raises(TypeError, match="StyleSheet"):
        Canvas(stylesheet="not a sheet")


def test_only_graph_converters_require_the_optional_package(monkeypatch):
    from cdxml_om.canvas.importers import _rdkit

    original = _rdkit.importlib.import_module

    def without_package(name, *args, **kwargs):
        if name.startswith("rdkit"):
            raise ModuleNotFoundError(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(_rdkit.importlib, "import_module", without_package)
    board = Canvas(stylesheet=StyleSheet.from_file(TEMPLATE))
    page = board.add_page(width=16, height=12)
    molecule = page.molecule()
    molecule.bond(molecule.atom("O", at=(3, 4)), molecule.atom("C", at=(3.5, 4)))
    snapshot = board.flush()
    for create, value in (
        (page.molecule_from_smiles, "CO"),
        (page.molecule_from_rdkit, object()),
        (page.reaction_from_smiles, "CO>>C=O"),
        (page.reaction_from_rdkit, object()),
    ):
        with pytest.raises(ImportError, match=r"cdxml-om\[rdkit\]"):
            create(value)
    assert board.flush() is snapshot
    assert Canvas.from_string(board.to_cdxml()).to_svg() == snapshot.to_svg()
