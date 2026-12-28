"""Reverse link, local ID and positional indexes across edits and recovery."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, MutationError, TextRun
from cdxml_om.core.editing.resources import plans as resource_edits
from cdxml_om.core.ids import IdManager


@pytest.mark.parametrize("explicit", [False, True])
def test_single_font_appends_use_cached_reservations(
    monkeypatch: pytest.MonkeyPatch, explicit: bool
) -> None:
    from cdxml_om.core.ids import registry

    doc = CDXMLDocument.from_string('<CDXML LabelFont="2"><page id="1"/></CDXML>')
    fonts = doc.create_font_table().fonts
    calls = 0
    original = registry.local_row_id

    def count(element, spec):
        nonlocal calls
        calls += 1
        return original(element, spec)

    monkeypatch.setattr(registry, "local_row_id", count)
    expected = [1, *range(3, 130)]
    created = [fonts.create(name=f"F{i}", id=i if explicit else None) for i in expected]
    assert calls <= len(created)
    assert [row.id for row in created] == expected
    created[-1].raw_element.set("id", "130")
    previous = calls
    doc.reindex()
    assert calls >= previous + len(created)
    assert fonts.create(name="last").id == 131


@pytest.mark.parametrize("access", ["tree", "registry", "table", "row"])
def test_local_allocation_defends_against_raw_collisions_until_reindex(access: str) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="1" name="A"/></fonttable><page id="1"/></CDXML>'
    )
    table = doc.font_table
    assert table is not None
    if access == "tree":
        raw = doc.tree.xpath("//font")[0]
    elif access == "registry":
        raw = doc.objects.tree.xpath("//font")[0]
    elif access == "table":
        raw = table.raw_element[0]
    else:
        raw = table.fonts[0].raw_element
    raw.set("id", "2")
    assert table.fonts.create(name="B").id == 3
    raw.set("id", "4")
    with pytest.raises(MutationError, match="reserved"):
        table.fonts.create(id=4, name="C")
    doc.reindex()
    assert table.fonts.create(name="C").id == 5
    assert doc.validate().is_valid


SOURCE = (
    '<CDXML LabelFont="7" LabelColor="2">'
    '<colortable><color r="1" g="0" b="0"/> <!--gap-->'
    '<color r="0" g="1" b="0"/>  </colortable>'
    '<fonttable><font id="007" name="A"/><font id="2" name="B"/></fonttable>'
    '<page id="1"><t id="2"><s font="7" color="3">sample</s></t></page></CDXML>'
)


def test_rename_to_the_same_font_id_keeps_original_spelling() -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    before = doc.to_string()
    doc.rename_font_id(doc.fonts[0], 7)
    doc.fonts[0].id = 7
    assert doc.to_string() == before
    with pytest.raises(MutationError):
        doc.rename_font_id(doc.fonts[0], True)


def test_assignment_and_rename_share_the_local_identity_guard() -> None:
    doc = CDXMLDocument.from_string(SOURCE.replace('id="2" name="B"', 'id="7" name="B"'))
    first, second = doc.fonts
    before = doc.to_string()
    for destination in (7, 15):
        with pytest.raises(MutationError, match="ambiguous"):
            first.id = destination
        with pytest.raises(MutationError, match="ambiguous"):
            doc.rename_font_id(first, destination)
        assert doc.to_string() == before
    # The remaining row becomes unique without a full document reindex.
    doc.font_table.fonts.remove(second)
    first.id = 15
    assert doc.root.label_font_resource is first
    assert doc.root.label_font == 15
    assert doc.validate().is_valid


def test_raw_duplicate_cannot_redirect_a_previously_unambiguous_font_link() -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    first, second = doc.fonts
    second.raw_element.set("id", "7")
    before = doc.to_string()
    with pytest.raises(MutationError, match="ambiguous"):
        first.id = 15
    with pytest.raises(MutationError, match="ambiguous"):
        doc.rename_font_id(first, 15)
    assert doc.to_string() == before
    second.raw_element.set("id", "2")
    doc.reindex()
    first.id = 15
    assert doc.root.label_font_resource is first


def test_local_ids_are_scoped_to_the_parent_table_in_both_directions() -> None:
    doc = CDXMLDocument.from_string(
        SOURCE.replace(
            "</page>", '<opaque><fonttable><font id="7" name="C"/></fonttable></opaque></page>'
        )
    )
    first = doc.fonts[0]
    assert doc.root.label_font_resource is first
    first.id = 15
    assert doc.root.label_font_resource is first
    assert doc.tree.xpath("//opaque/fonttable/font/@id") == ["7"]
    doc.reindex()
    assert doc.root.label_font_resource is first


def test_failed_local_id_reservation_restores_links_and_makes_the_id_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    font = doc.fonts[0]
    run = doc.find(TextRun)[0]
    reserve = IdManager.reserve
    before = doc.to_string()

    def fail_after_reservation(self, value):
        reserve(self, value)
        if value == 11:
            raise RuntimeError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(IdManager, "reserve", fail_after_reservation)
        with pytest.raises(MutationError, match="rolled back"):
            doc.rename_font_id(font, 11)
    assert doc.to_string() == before
    assert doc.root.label_font_resource is run.font_resource is font
    assert run.font_id == font.id == 7
    font.id = 11
    assert doc.root.label_font == run.font_id == 11
    assert doc.root.label_font_resource is run.font_resource is font


def test_invalid_link_stops_blocking_safe_edits_after_correction_or_removal() -> None:
    doc = CDXMLDocument.from_string(SOURCE.replace('font="7"', 'font="invalid"'))
    font = doc.fonts[0]
    with pytest.raises(MutationError, match="text_run.font_id"):
        font.id = 11
    run = doc.find(TextRun)[0]
    run.font_resource = font
    font.id = 11
    assert run.font_id == doc.root.label_font == 11
    run.raw_element.set("font", "invalid")
    doc.reindex()
    with pytest.raises(MutationError, match="text_run.font_id"):
        font.id = 12
    doc.delete(doc.texts[0])
    font.id = 12
    assert doc.root.label_font == 12
    assert doc.validate().is_valid


def test_positional_writes_stay_correct_after_append_move_delete_and_reindex() -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    red, green = doc.colors
    run = doc.find(TextRun)[0]
    run.color_resource = red
    assert run.color == 2
    table = doc.color_table
    assert table is not None
    blue = table.colors.create(r=0, g=0, b=1)
    run.color_resource = blue
    assert run.color == 4
    doc.move_color(red, 4)
    assert run.color == 3 and run.color_resource is blue
    run.color_resource = red
    assert run.color == 4
    doc.delete_resource(green)
    assert run.color == 3 and run.color_resource is red
    run.color_resource = blue
    assert run.color == 2
    table.raw_element.append(blue.raw_element)
    doc.reindex()
    run.color_resource = blue
    assert run.color == 3 and run.color_resource is blue


def test_failed_color_permutation_restores_positions_and_gap_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    first, second = doc.colors
    run = doc.find(TextRun)[0]
    run.color_resource = second
    before = doc.to_string()
    install = resource_edits._install_rows

    def fail_after_move(table, rows, tails):
        install(table, rows, tails)
        if rows[0] is second.raw_element:
            raise RuntimeError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(resource_edits, "_install_rows", fail_after_move)
        with pytest.raises(MutationError, match="rolled back"):
            doc.move_color(second, 2)
    assert doc.to_string() == before
    assert doc.root.label_color_resource is first and run.color_resource is second
    run.color_resource = first
    assert run.color == 2
    doc.move_color(second, 2)
    assert run.color == 3 and run.color_resource is first
