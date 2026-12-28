"""Standalone ChemDraw stationery uses the same drawing defaults as CDXML."""

from __future__ import annotations

from pathlib import Path
from struct import pack

import pytest
from lxml import etree
from tests.paths import ROOT
from tests.unit.canvas.cds_data import cds, fixed, font, obj, prop, stationery
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import CDXMLDocument, ParseError, ResourceResolutionError
from cdxml_om.canvas import Canvas, FontFace, StyleSheet, Unit

EXPECTED = StyleSheet(
    bond_length=16.8,
    chain_angle=119.6,
    bond_spacing=15.7,
    line_width=0.8,
    bold_width=2.65,
    hash_spacing=2.1,
    margin_width=1.55,
    label_font="Arial",
    label_face=FontFace.CHEMICAL | FontFace.BOLD,
    label_size=9.75,
    caption_font="Georgia",
    caption_face=FontFace.ITALIC,
    caption_size=12.3,
    foreground="#223344",
    background="#ffefce",
    label_color="#446688",
    caption_color="#994422",
    show_terminal_carbon_labels=True,
    show_non_terminal_carbon_labels=False,
    hide_implicit_hydrogens=True,
)


def test_project_stationery_is_self_contained():
    assert StyleSheet.from_file(ROOT / "examples/rdkit_drawing/journal.cds") == StyleSheet(
        bond_length=21.6,
        chain_angle=120,
        bond_spacing=16.5,
        line_width=0.85,
        bold_width=2.7,
        margin_width=1.6,
        hash_spacing=2.4,
        label_font="Arial",
        label_face=FontFace.CHEMICAL,
        label_size=10,
        caption_font="Times New Roman",
        caption_face=FontFace.ITALIC,
        caption_size=11.5,
        foreground="#153e52",
        background="#ffffff",
        show_terminal_carbon_labels=False,
        show_non_terminal_carbon_labels=False,
        hide_implicit_hydrogens=False,
    )


@pytest.mark.parametrize(
    "angle,expected", [(111.3712, 111.371), (3.141592, 3.14159), (119.6, 119.6)]
)
def test_angle_precision_is_independent_of_length_precision(angle, expected):
    sheet = StyleSheet.from_string(cds(fixed(0x0803, angle), fixed(0x0805, 15.123)))
    assert sheet.chain_angle == expected and sheet.bond_length == 15.12


def test_binary_template_and_xml_have_the_same_portable_values(tmp_path: Path):
    file = tmp_path / "绘图标准.CDS"
    data = stationery()
    file.write_bytes(data)
    assert StyleSheet.from_file(file) == EXPECTED
    assert StyleSheet.from_string(data) == EXPECTED
    assert StyleSheet.from_string(bytearray(data)) == EXPECTED
    with pytest.raises(ParseError):
        CDXMLDocument.from_file(file)
    for make in (Canvas.from_file, Canvas.from_stylesheet):
        board = make(str(file), unit="pt")
        assert board.unit is Unit.PT and not board.pages
        assert board.stylesheet == EXPECTED
        page = board.add_page(width=135, height=110)
        with board.transaction():
            page.text("Caption", at=(12, 90))
            mol = page.group(at=(10, 5)).molecule()
            mol.bond(mol.atom("C", at=(20, 30)), mol.atom("C", at=(50, 30)), order=2)
        xml = board.to_cdxml()
        assert "Unused" not in xml
        assert StyleSheet.from_string(xml) == EXPECTED
        assert not board.to_document().validate().errors
        svg = board.to_svg()
        root = etree.fromstring(svg.encode())
        caption, first, last = root.iter("{*}tspan")
        assert caption.get("fill") == "#994422" and caption.get("font-style") == "italic"
        assert caption.get("font-family").startswith("Georgia")
        for label in (first, last):
            assert label.get("fill") == "#446688" and label.get("font-weight") == "bold"
            assert label.get("font-size") == "9.75"
        assert root.find("{*}rect").get("fill") == "#ffefce"
        a, b = root.iter("{*}line")
        assert a.get("stroke") == "#223344" and a.get("stroke-width") == "0.8"
        assert abs(float(a.get("y1")) - float(b.get("y1"))) == pytest.approx(30 * 0.157)
        assert ink(Canvas.from_string(xml).to_svg()) == ink(board.rebuild().to_svg()) == ink(svg)
    assert file.read_bytes() == data


def test_drawing_and_template_open_modes_are_independent(tmp_path: Path):
    path = tmp_path / "original.cdxml"
    path.write_text(
        '<CDXML ChainAngle="109.5" BondSpacing="15.7"><page id="9" BoundingBox="0 0 40 25">'
        '<t id="8" p="1 12"><s>Art</s></t></page></CDXML>'
    )
    source = Canvas.from_file(path)
    assert len(source.pages) == 1
    blank = Canvas.from_stylesheet(path)
    assert blank.stylesheet == source.stylesheet == StyleSheet(bond_spacing=15.7, chain_angle=109.5)
    assert not blank.pages and blank.unit is Unit.CM
    blank.add_page(width=6, height=4)
    assert "Art" not in blank.to_cdxml()
    assert "Art" in source.to_cdxml()


@pytest.mark.parametrize("reserved", [10, 16])
def test_only_root_settings_are_read_even_after_large_or_deep_records(reserved):
    opaque = fixed(0x0805, 123) + bytes(65536)
    nested = pack("<HI", 0x8001, 123) * 2048 + fixed(0x0805, 99) + bytes(2 * 2048)
    data = cds(
        prop(0x4100, opaque, extended=True),
        nested,
        prop(0x0900, b""),
        fixed(0x0805, 14.4),
        reserved=reserved,
    )
    assert StyleSheet.from_string(data) == StyleSheet(bond_length=14.4)


@pytest.mark.parametrize(
    "raw, charset, family",
    [
        ("思源黑体".encode(), 1252, "思源黑体"),
        ("宋体".encode("gbk"), 936, "宋体"),
        ("Café".encode("cp1252"), 1252, "Café"),
    ],
)
def test_sparse_fonts_and_foreground_text(raw: bytes, charset: int, family: str):
    data = cds(
        prop(0x080A, pack("<HHHH", 22, 0, 199, 3)),
        prop(0x0100, pack("<HH", 1, 1) + font(22, raw, charset)),
        prop(0x0301, pack("<H", 1)),
        prop(0x0302, pack("<H", 0)),
    )
    assert StyleSheet.from_string(data) == StyleSheet(
        foreground="white", background="black", label_font=family, label_size=9.95
    )


def test_fixed_spacing_sign_is_confined_to_the_wire_format(tmp_path: Path):
    # ChemDraw stores both the distance and a derived percentage. A positive
    # BondSpacingAbs next to a percentage does not select the fixed mode.
    path = tmp_path / "fixed.cds"
    path.write_bytes(cds(fixed(0x0822, -1.728), prop(0x0804, pack("<h", 160)), fixed(0x0805, 10.8)))
    board = Canvas.from_file(path, unit="pt")
    expected = StyleSheet(bond_spacing_abs=1.73, bond_length=10.8)
    assert board.stylesheet == expected
    assert (
        StyleSheet.from_string('<CDXML BondLength="10.8" BondSpacing="16" BondSpacingAbs="-1.73"/>')
        == expected
    )
    assert StyleSheet.from_string('<CDXML BondSpacing="16" BondSpacingAbs="1.73"/>') == StyleSheet(
        bond_spacing=16
    )
    page = board.add_page(width=120, height=90)
    for y, length in [(25, 30), (65, 80)]:
        m = page.molecule()
        m.bond(m.atom("C", at=(20, y)), m.atom("C", at=(20 + length, y)), order=2)
    assert board.to_document().root.bond_spacing_abs == -1.73
    reopened = Canvas.from_string(board.to_cdxml())
    assert reopened.stylesheet == expected
    for view in (board, reopened):
        y1, y2, y3, y4 = (
            float(line.get("y1"))
            for line in etree.fromstring(view.to_svg().encode()).iter("{*}line")
        )
        assert (y2 - y1, y4 - y3) == pytest.approx((1.73, 1.73))


def test_malformed_binary_is_never_read_as_a_partial_or_default_style(tmp_path: Path):
    file = tmp_path / "broken.cds"
    with pytest.raises(ParseError, match="broken.cds"):
        Canvas.from_file(file)
    data = stationery()
    for end in range(len(data)):
        with pytest.raises(ParseError):
            StyleSheet.from_string(data[:end])
    file.write_bytes(b"not stationery")
    with pytest.raises(ParseError, match="broken.cds"):
        Canvas.from_stylesheet(file)


@pytest.mark.parametrize(
    "data",
    [
        cds()[:8] + b"\x01\x02\x03\x04" + cds()[12:],
        cds()[:22] + obj(0x8001) + bytes(2),
        cds() + b"x",
        cds()[:-2] + b"\x01\x00",
        cds(pack("<HHI", 0x4444, 0xFFFF, 0xFFFFFFFF)),
        cds(prop(0x0805, bytes(3))),
        cds(prop(0x0803, bytes(6))),
        cds(prop(0x080A, bytes(7))),
        cds(prop(0x0444, b"\x02")),
        cds(prop(0x0300, pack("<H", 1) + bytes(5))),
        cds(prop(0x0100, pack("<HH", 0, 1))),
        cds(prop(0x0100, pack("<HH", 0, 1) + font(9, b"A\x00B"))),
        cds(prop(0x0100, pack("<HH", 1, 2) + font(9, b"A") + font(9, b"B"))),
        cds(prop(0x0100, pack("<HH", 1, 1) + font(9, b"\xff", 65001))),
        cds(fixed(0x0805, 22), fixed(0x0805, 24)),
    ],
)
def test_bad_cds_framing_and_tables_raise_parse_error(data: bytes):
    with pytest.raises(ParseError):
        StyleSheet.from_string(data)


@pytest.mark.parametrize(
    "record",
    [prop(0x080B, pack("<HHHH", 100, 0, 200, 3)), prop(0x0301, pack("<H", 7))],
)
def test_cds_resource_errors_use_the_same_diagnostics_as_cdxml(record: bytes):
    with pytest.raises(ResourceResolutionError):
        StyleSheet.from_string(cds(record))
