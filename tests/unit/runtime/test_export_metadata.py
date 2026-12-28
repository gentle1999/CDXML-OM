"""Program credits belong to exported drawings and never to a borrowed source."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from lxml import etree
from tests.exports import marked_cdxml
from tests.unit.svg.support import artwork

from cdxml_om import BoundingBox, CDXMLDocument, __version__
from cdxml_om.canvas import Canvas, Drawing, StyleSheet
from cdxml_om.svg import render_page
from cdxml_om.svg.__main__ import main

_PROGRAM = f"CDXML-OM {__version__}"
_SOURCE = (
    '<!DOCTYPE CDXML><?kept value?><CDXML CreationProgram="ChemDraw 25.5" '
    'ModificationProgram="Previous" CreationUserName="chemist" CreationDate="1999" '
    'ModificationUserName="author" ModificationDate="2000" Custom="other">'
    '<page id="1" BoundingBox="0 0 120 60"><t id="2" p="20 30">'
    "<s><![CDATA[Cu & N]]></s></t></page></CDXML><!--end-->"
)


def test_new_document_and_canvas_have_the_installed_program_version(tmp_path: Path) -> None:
    doc = CDXMLDocument.new()
    assert doc.root.creation_program == _PROGRAM and doc.root.modification_program is None
    doc.pages.create()
    path = tmp_path / "native.cdxml"
    doc.to_file(path, encoding="UTF-16")
    assert CDXMLDocument.from_file(path).to_string() == doc.to_string()
    assert not list(artwork(doc.to_svg()))
    board = Canvas()
    board.add_page(width=12, height=6).text("Cu", at=(3, 2))
    for export in (board, board.flush(), board.rebuild()):
        xml = export.to_cdxml()
        svg = export.to_svg()
        assert export.to_document().to_string() == xml
        assert xml.count('CreationProgram="') == 1
        assert export.to_document().root.creation_program == _PROGRAM
        assert export.to_document().root.modification_program is None
        assert "".join(artwork(svg).itertext()) == "Cu"
        for ext, content in (("CDXML", xml), ("SVG", svg)):
            target = tmp_path / f"figure.{ext}"
            export.save(target)
            assert target.read_text(encoding="utf-8") == content
        assert Canvas.from_string(xml).to_cdxml() == xml


@pytest.mark.parametrize("via", ["file", "string", "document", "drawing"])
def test_import_credits_the_export_and_retains_the_original_creator(via, tmp_path: Path):
    path = tmp_path / "source.cdxml"
    path.write_bytes(_SOURCE.encode())
    original = CDXMLDocument.from_file(path)
    raw, version = original.to_string(), original.geometry_version
    assert StyleSheet.from_document(original) == StyleSheet()
    if via == "file":
        drawing = Canvas.from_file(path).layout()
    elif via == "document":
        drawing = Canvas.from_document(original).layout()
    elif via == "string":
        drawing = Canvas.from_string(raw).layout()
    else:
        drawing = Drawing(original, (BoundingBox(0, 0, 120, 60),), 0)
    expected = raw.replace('ModificationProgram="Previous"', f'ModificationProgram="{_PROGRAM}"')
    assert drawing.to_cdxml() == expected == marked_cdxml(original)
    branch = drawing.to_document()
    assert branch.to_string() == expected
    assert branch.root.creation_program == "ChemDraw 25.5"
    assert branch.root.modification_program == _PROGRAM
    assert Canvas.from_string(expected).to_cdxml() == expected
    assert "chemist" not in drawing.to_svg()
    assert "".join(artwork(drawing.to_svg()).itertext()) == "Cu & N"
    assert original.geometry_version == version
    assert original.to_string() == raw and path.read_bytes() == _SOURCE.encode()
    original.to_file(tmp_path / "copy.cdxml")
    assert (tmp_path / "copy.cdxml").read_text("utf-8") == raw


@pytest.mark.parametrize("creator", ["", "   ", "ChemDraw 25.5", "CDXML-OM 0.0.1", _PROGRAM])
def test_native_credit_is_an_explicit_idempotent_transactional_edit(creator):
    doc = CDXMLDocument.from_string(f'<CDXML CreationProgram="{creator}"><page/></CDXML>')
    source = doc.to_string()
    with doc.transaction() as tx:
        doc.mark_generator()
        exported = doc.to_string()
        assert doc.root.creation_program == (creator.strip() or _PROGRAM)
        assert doc.root.modification_program == (
            _PROGRAM if creator.strip() and creator != _PROGRAM else None
        )
        doc.mark_generator()
        assert doc.to_string() == exported
        tx.rollback()
    assert doc.to_string() == source
    assert Canvas.from_document(doc).to_cdxml() == exported


def test_preview_and_repeated_reads_keep_credit_out_of_edit_history():
    board = Canvas.from_string(_SOURCE)
    view = board.flush()
    xml, svg = view.to_cdxml(), view.to_svg()
    stats = board.last_layout
    with board.transaction() as tx:
        board.get(2).translate(1, 0)
        preview = tx.flush()
        changed = preview.to_cdxml()
        assert changed != xml and _PROGRAM in changed
        assert preview.to_svg() != svg
        tx.rollback()
    assert preview.to_cdxml() == changed
    assert view.to_cdxml() == board.to_cdxml() == xml
    assert view.to_svg() == board.to_svg() == svg
    assert board.last_layout == stats


@pytest.mark.parametrize("file", [True, False])
def test_svg_command_line_uses_the_same_metadata_as_each_page(
    file, tmp_path: Path, capsys, monkeypatch
):
    source, dest = tmp_path / "in.cdxml", tmp_path / "out.svg"
    source.write_text(_SOURCE.replace("</CDXML>", '<page id="3"/></CDXML>'), encoding="utf-8")
    doc = CDXMLDocument.from_file(source)
    args = ["cdxml_om.svg", str(source), "--page", "2", "--raster-size", "320", "160"]
    monkeypatch.setattr(sys, "argv", args + (["-o", str(dest)] if file else []))
    main()
    content = dest.read_text("utf-8") if file else capsys.readouterr().out
    assert content == doc.to_svg(page=2, raster_size=(320, 160))
    assert content == render_page(doc.pages[1], raster_size=(320, 160)).svg
    assert not list(artwork(content))
    assert len(etree.fromstring(content.encode()).findall(".//{*}metadata")) == 1
