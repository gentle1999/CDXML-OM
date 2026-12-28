"""Resource operations preserve resolved values and opaque parts of the XML."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, MutationError, ResourceResolutionError, TextRun

DRAWING = (
    '<CDXML LabelColor="4" CaptionColor="0" LabelFont="7">'
    '<colortable><color r="1" g="1" b="1"/>\n<!--keep-->'
    '<color r="0" g="0" b="0"/><vendor color="4"/>'
    '<color r="1" g="0" b="0" Unknown="yes"/>  <?keep position?>'
    '<color r="0" g="0" b="1"/></colortable>'
    '<fonttable><font id="7" name="A"/><font id="8" name="B"/></fonttable>'
    '<page id="7"><t id="9"><s color="5" font="7">abc</s>'
    '<s color="1">def</s></t><other color="4" font="7"/></page></CDXML>'
)


def test_move_preserves_rows_wrappers_opaque_children_and_resolved_colors() -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    table = doc.color_table
    assert table is not None
    colors = table.colors
    white, black, red, blue = colors
    run = doc.find(TextRun)[0]
    before = doc.to_string()
    doc.move_color(black, 5)
    assert colors.all() == [white, red, blue, black]
    assert doc.root.label_color_resource is red and doc.root.label_color == 3
    assert run.color_resource is blue and run.color == 4
    assert doc.root.caption_color == 0 and doc.find(TextRun)[1].color == 1
    assert red.raw_attributes["Unknown"] == "yes"
    assert doc.tree.xpath("//vendor/@color") == ["4"]
    assert doc.tree.xpath("//other/@color") == ["4"]
    assert table.raw_element[1].text == "keep"
    assert table.raw_element[3].tag == "vendor"
    assert table.raw_element[5].target == "keep"
    assert table.raw_element[0].tail == "\n" and table.raw_element[4].tail == "  "
    doc.move_color(black, 3)
    assert doc.to_string() == before


def test_delete_unused_color_updates_later_indexes_and_protects_referenced_rows() -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    white, black, red, blue = doc.colors
    doc.delete_resource(black)
    assert doc.colors == (white, red, blue)
    assert doc.root.label_color_resource is red
    run = doc.find(TextRun)[0]
    assert run.color == 4 and run.color_resource is blue
    assert black.parent is None
    before = doc.to_string()
    for protected in (red, blue, black):
        with pytest.raises(MutationError):
            doc.delete_resource(protected)
        assert doc.to_string() == before


def test_rename_and_delete_font_use_only_the_table_scope() -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    font, unused = doc.fonts
    run = doc.find(TextRun)[0]
    assert run.font_resource is font
    page = doc.get(7)
    doc.rename_font_id(font, 9)
    assert run.font_id == 9 and run.font_resource is font
    assert doc.root.label_font == 9 and doc.root.label_font_resource is font
    assert doc.tree.xpath("//other/@font") == ["7"]
    assert doc.get(7) is page and doc.get(9) is run.parent
    before = doc.to_string()
    for bad in [7, 8, -1, True, 2**32]:
        with pytest.raises(MutationError):
            doc.rename_font_id(font, bad)
        assert doc.to_string() == before
    with pytest.raises(MutationError):
        doc.delete_resource(font)
    doc.delete_resource(unused)
    assert doc.fonts == (font,)
    saved = CDXMLDocument.from_string(doc.to_string())
    assert saved.find(TextRun)[0].font_resource is saved.fonts[0]


@pytest.mark.parametrize("bad", [1, 6, -1, True, 3.0, "3"])
def test_invalid_color_destination_leaves_tree_untouched(bad: object) -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    before = doc.to_string()
    with pytest.raises(MutationError):
        doc.move_color(doc.colors[-1], bad)  # type: ignore[arg-type]
    assert doc.to_string() == before


def test_resource_edits_reject_foreign_rows_and_malformed_links_before_writing() -> None:
    doc = CDXMLDocument.from_string(DRAWING.replace('color="5"', 'color="bad"'))
    foreign = CDXMLDocument.from_string(DRAWING)
    before = doc.to_string()
    with pytest.raises(MutationError):
        doc.move_color(foreign.colors[0], 4)
    with pytest.raises(MutationError):
        doc.delete_resource(foreign.fonts[0])
    with pytest.raises(MutationError):
        doc.rename_font_id(foreign.fonts[0], 12)
    with pytest.raises(MutationError):
        doc.move_color(doc.colors[0], 4)
    with pytest.raises(MutationError):
        doc.delete_resource(doc.colors[0])
    assert doc.to_string() == before


def test_ambiguous_font_edits_and_accidental_dangling_id_capture_are_rejected() -> None:
    for xml in (
        DRAWING.replace('id="8" name="B"', 'id="7" name="B"'),
        DRAWING.replace('font="7">abc', 'font="42">abc'),
    ):
        doc = CDXMLDocument.from_string(xml)
        before = doc.to_string()
        with pytest.raises(MutationError):
            doc.rename_font_id(doc.fonts[0], 42)
        assert doc.to_string() == before


@pytest.mark.parametrize("target", ["font", "color"])
def test_first_resource_failure_removes_the_entire_new_table(
    monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    from cdxml_om import ObjectRegistry

    doc = CDXMLDocument.from_string('<CDXML><!--keep--><page id="1"/></CDXML>')
    original = ObjectRegistry.index_subtree
    before = doc.to_string()
    calls = 0

    def fail_on_last_row(self, element):
        nonlocal calls
        original(self, element)
        if element.tag == target:
            calls += 1
            if calls == (3 if target == "color" else 1):
                raise RuntimeError("failed while indexing requested row")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "index_subtree", fail_on_last_row)
        with pytest.raises(MutationError, match="rolled back"):
            if target == "color":
                doc.get_or_create_color(1.0, 0.0, 0.0)
            else:
                doc.get_or_create_font("First")
    assert doc.to_string() == before
    assert doc.font_table is None and doc.color_table is None
    assert doc.get_or_create_font("First").id == 1
    assert doc.pages.create().id == 2


def test_failed_table_removal_retains_previous_local_reservations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om import ObjectRegistry

    doc = CDXMLDocument.from_string(DRAWING)
    table = doc.font_table
    assert table is not None
    doc.delete_resource(table.fonts[1])
    original = ObjectRegistry.unindex_subtree

    def fail_after_index(self, element):
        original(self, element)
        raise RuntimeError("injected table detach failure")

    monkeypatch.setattr(ObjectRegistry, "unindex_subtree", fail_after_index)
    with pytest.raises(MutationError, match="rolled back"):
        doc.remove_child(doc.root.raw_element, "font_table", table)
    assert doc.font_table is table
    with pytest.raises(MutationError, match="reserved"):
        table.fonts.create(id=8, name="Previously taken")


def test_duplicate_table_diagnostics_are_consistent_with_row_access() -> None:
    doc = CDXMLDocument.from_string("<CDXML><colortable/><colortable/><page/></CDXML>")
    for attr in ("color_table", "colors"):
        with pytest.raises(ResourceResolutionError) as caught:
            getattr(doc, attr)
        assert caught.value.reason == "ambiguous"


def test_color_move_rolls_back_even_after_changing_positions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om.core.editing.resources import plans as resource_edits

    doc = CDXMLDocument.from_string(DRAWING)
    before = doc.to_string()
    colors = doc.colors
    install = resource_edits._install_rows
    calls = 0

    def fail_once(*args):
        nonlocal calls
        install(*args)
        calls += 1
        if calls == 1:
            raise RuntimeError("injected row commit failure")

    monkeypatch.setattr(resource_edits, "_install_rows", fail_once)
    with pytest.raises(MutationError, match="color move failed"):
        doc.move_color(colors[1], 5)
    assert calls == 2
    assert doc.find(TextRun)[0].color_resource is colors[3]
    assert doc.to_string() == before
    assert doc.colors == colors
    assert doc.root.label_color_resource is colors[2]


@pytest.mark.parametrize("source", range(2, 6))
@pytest.mark.parametrize("destination", range(2, 6))
def test_every_color_move_survives_reload_and_preserves_row_identity(
    source: int, destination: int
) -> None:
    xml = (
        "<CDXML><colortable>"
        + "".join(f'<color r="0" g="0" b="0" Label="{i}"/>' for i in range(2, 6))
        + '</colortable><page id="9"><t id="10">'
        + "".join(f'<s color="{i}">{i}</s>' for i in range(2, 6))
        + "</t></page></CDXML>"
    )
    doc = CDXMLDocument.from_string(xml)
    old = doc.colors
    expected = list(old)
    row = expected.pop(source - 2)
    expected.insert(destination - 2, row)
    doc.move_color(row, destination)
    assert doc.colors == tuple(expected)
    for run, target in zip(doc.find(TextRun), old, strict=True):
        assert run.color_resource is target
        assert run.color == expected.index(target) + 2
    saved = CDXMLDocument.from_string(doc.to_string())
    assert saved.validate().is_valid
    assert saved.tree.xpath("//s/@color") == [str(expected.index(target) + 2) for target in old]
    assert saved.tree.xpath("//color/@Label") == [item.raw_attributes["Label"] for item in expected]


def test_deleting_last_resource_would_leave_an_invalid_empty_table() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="0" g="0" b="0"/></colortable>'
        '<fonttable><font id="1" name="A"/></fonttable><page id="1"/></CDXML>'
    )
    before = doc.to_string()
    for row in [doc.fonts[0], doc.colors[0]]:
        with pytest.raises(MutationError, match="last row"):
            doc.delete_resource(row)
        assert doc.to_string() == before


def test_font_edits_respect_raw_changes_and_keep_departed_ids_reserved() -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    a, b = doc.fonts
    b.raw_element.set("id", "14")
    with pytest.raises(MutationError, match="reserved"):
        doc.rename_font_id(a, 14)
    b.raw_element.set("id", "15")
    doc.delete_resource(b)
    doc.rename_font_id(a, 20)
    doc.reindex()
    for old_id in (7, 8, 14, 15):
        with pytest.raises(MutationError, match="reserved"):
            doc.rename_font_id(a, old_id)
    assert a.id == 20 and doc.root.label_font == 20


def test_failed_resource_detach_preserves_spacing_and_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om import ObjectRegistry

    doc = CDXMLDocument.from_string(DRAWING)
    before = doc.to_string()
    colors = doc.colors
    original = ObjectRegistry.unindex_subtree

    def fail_once(self, element):
        original(self, element)
        raise RuntimeError("injected detach failure")

    monkeypatch.setattr(ObjectRegistry, "unindex_subtree", fail_once)
    with pytest.raises(MutationError, match="rolled back"):
        doc.delete_resource(colors[0])
    assert doc.to_string() == before
    assert doc.colors == colors
    assert doc.root.label_color_resource is colors[2]
