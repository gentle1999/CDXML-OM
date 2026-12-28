"""Safety contracts shared by field, collection, reference and resource operations."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Color, MutationError, ObjectDeletionError, TextRun


def test_automatic_font_assignment_skips_dangling_ids_and_tracks_new_links() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LabelFont="1"><page id="1"><t id="2"><s font="2">old</s></t></page></CDXML>'
    )
    run = doc.find(TextRun)[0]
    font = doc.get_or_create_font("New")
    assert font.id == 3
    assert run.font_id == 2 and doc.root.label_font == 1
    assert [e.code for e in doc.validate().errors] == ["dangling-resource-reference"] * 2
    run.font_id = 4
    assert doc.get_or_create_font("Other").id != 4
    run.font_resource = font
    assert run.font_resource is font
    doc.root.label_font_resource = font
    assert doc.validate().is_valid


@pytest.mark.parametrize(
    "table", ["", '<colortable><color r="0" g="0" b="0"/><color r="1" g="1" b="1"/></colortable>']
)
def test_appending_a_color_cannot_silently_repair_a_dangling_link(table: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML>{table}<page id="1"><t id="2"><s color="4">old</s></t></page></CDXML>'
    )
    before = doc.to_string()
    with pytest.raises(MutationError, match="4"):
        doc.get_or_create_color(0.5, 0.25, 1.0)
    assert doc.to_string() == before
    doc.find(TextRun)[0].color = None
    assert isinstance(doc.get_or_create_color(0.5, 0.25, 1.0), Color)
    assert doc.validate().is_valid


@pytest.mark.parametrize("factory", ["document", "root", "helper"])
def test_default_links_survive_first_table_creation(factory: str) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LabelColor="2"><page id="1"><t id="2"><s color="3">x</s></t></page></CDXML>'
    )
    if factory == "helper":
        doc.get_or_create_color(1.0, 0.0, 0.0)
    else:
        table = (
            doc.create_color_table() if factory == "document" else doc.root.color_tables.create()
        )
        table.colors.create(r=1, g=0, b=0)
    white, black, red = doc.colors
    assert doc.root.label_color_resource is white
    assert doc.find(TextRun)[0].color_resource is black
    assert [(c.r, c.g, c.b) for c in (white, black, red)] == [(1, 1, 1), (0, 0, 0), (1, 0, 0)]
    assert doc.validate().is_valid


@pytest.mark.parametrize("kind", ["color", "font"])
def test_resource_deletion_protects_external_object_links_in_extensions(kind: str) -> None:
    extension = '<vendor><n id="30"/></vendor>'
    if kind == "font":
        table = (
            f'<fonttable><font id="1" name="A">{extension}</font>'
            '<font id="2" name="B"/></fonttable>'
        )
    else:
        table = (
            f'<colortable><color r="1" g="1" b="1">{extension}</color>'
            '<color r="0" g="0" b="0"/></colortable>'
        )
    doc = CDXMLDocument.from_string(
        f'<CDXML>{table}<page id="1"><fragment id="2">'
        '<n id="3"/><b id="4" B="3" E="30"/></fragment></page></CDXML>'
    )
    before = doc.to_string()
    row = (doc.fonts if kind == "font" else doc.colors)[0]
    target = doc.get(30)
    assert target is not None and doc.validate().is_valid
    with pytest.raises(ObjectDeletionError) as exc:
        doc.delete_resource(row)
    assert exc.value.references == doc.references_to(target)
    assert doc.get(30) is target and doc.to_string() == before


def test_stale_collection_writes_rejected_even_when_both_models_support_texts() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><group id="2"><t id="3"><s>keep</s></t></group></page></CDXML>'
    )
    old = doc.pages[0].groups[0]
    saved = old.texts
    text = saved[0]
    old.raw_element.tag = "fragment"
    doc.reindex()
    before = doc.to_string()
    with pytest.raises(MutationError, match="stale"):
        old.texts.create()
    with pytest.raises(MutationError, match="stale"):
        saved.create()
    with pytest.raises(MutationError, match="stale"):
        saved.remove(text)
    assert doc.to_string() == before and doc.validate().is_valid
    assert doc.pages[0].fragments[0].texts[0] is text


def test_processing_instruction_is_not_an_xml_declaration() -> None:
    xml = (
        '<?xml-stylesheet type="text/xsl" href="style.xsl" encoding="GBK"?>\n<CDXML><page/></CDXML>'
    )
    assert (
        CDXMLDocument.from_string(xml).to_string()
        == CDXMLDocument.from_string(xml.encode()).to_string()
    )
