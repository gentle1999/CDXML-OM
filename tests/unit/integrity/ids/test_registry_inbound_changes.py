"""A typed ID edit must not orphan a raw link introduced since the last index."""

import pytest

from cdxml_om import CDXMLDocument, MutationError, ObjectDeletionError
from cdxml_om.core.ids import registry

SOURCE = (
    '<CDXML><colortable><color r="1"/><color r="0"/></colortable>'
    '<fonttable><font id="5" name="A"/><font id="6" name="B"/></fonttable>'
    '<page id="10"><t id="13"><s font="5" color="2">x</s>'
    '<annotation Keyword="cdxml-om.level" Content="15"/></t>'
    '<fragment><n id="14"/><n id="15"/><n id="17"/><b id="16" B="14" E="15"/></fragment>'
    "</page></CDXML>"
)


def _retarget(doc, kind):
    text = doc.get(13)
    if kind == "node":
        doc.get(16).raw_element.set("B", "17")
    elif kind == "annotation":
        text.annotations[0].raw_element.set("Content", "17")
    else:
        text.runs[0].raw_element.set(kind, "6" if kind == "font" else "3")


def _edit(doc, kind, delete):
    if kind == "font":
        target = doc.fonts[1]
        if delete:
            doc.delete_resource(target)
        else:
            doc.rename_font_id(target, 20)
    elif kind == "color":
        target = doc.colors[1]
        if delete:
            doc.delete_resource(target)
        else:
            doc.move_color(target, 2)
    elif delete:
        doc.delete(doc.get(17))
    else:
        doc.rename_id(doc.get(17), 20)


@pytest.mark.parametrize("kind", ["node", "font", "annotation", "color"])
@pytest.mark.parametrize("delete", [False, True])
def test_pending_raw_reference_requires_reindex_before_an_indexed_edit(kind, delete):
    doc = CDXMLDocument.from_string(SOURCE)
    _retarget(doc, kind)
    original = doc.to_string()
    with pytest.raises(MutationError, match="reindex"):
        _edit(doc, kind, delete)
    assert doc.to_string() == original
    assert not doc.objects.ids.document.is_reserved(20)

    doc.reindex()
    if delete:
        with pytest.raises(MutationError):
            _edit(doc, kind, delete)
        assert doc.to_string() == original
    else:
        _edit(doc, kind, delete)
        loaded = CDXMLDocument.from_string(doc.to_string())
        if kind == "node":
            assert loaded.get(16).begin is loaded.get(20)
        elif kind == "annotation":
            (note,) = loaded.get(13).annotations
            assert note.content == "20" and loaded.references_to(loaded.get(20))[0].source is note
        elif kind == "font":
            assert loaded.get(13).runs[0].font_id == 20
            assert loaded.get(13).runs[0].font_resource.name == "B"
        else:
            assert loaded.get(13).runs[0].color == 2
            assert loaded.get(13).runs[0].color_resource.r == 0


@pytest.mark.parametrize("initial", [' id="3"', ""])
@pytest.mark.parametrize("branch", [False, True])
def test_safe_deletion_cannot_skip_a_target_and_link_renumbered_together(initial, branch):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page id="10"><fragment id="12"><n{initial}/></fragment>'
        '<fragment id="13"><b id="16" B="3"/></fragment></page></CDXML>'
    )
    fragment = doc.get(12)
    node = fragment.nodes[0]
    node.raw_element.set("id", "17")
    doc.get(16).raw_element.set("B", "17")
    original = doc.to_string()
    with pytest.raises(MutationError, match="reindex"):
        doc.delete(fragment if branch else node)
    assert doc.to_string() == original
    doc.reindex()
    with pytest.raises(MutationError, match="external reference"):
        doc.delete(fragment if branch else node)
    assert doc.get(16).begin is doc.get(17)


@pytest.mark.parametrize("source", ["outside", "member", "annotation"])
@pytest.mark.parametrize("renumber", [False, True])
def test_ungroup_checks_the_departing_id_and_keeps_links_to_promoted_members(source, renumber):
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><group id="2"><t id="3" p="15 15"><s>member</s></t></group>'
        '<t id="4" p="25 25"><s>outside</s><annotation Keyword="cdxml-om.level"/></t>'
        '<t id="5" p="40 40" SupersededBy="3"><s>stable</s></t></page></CDXML>'
    )
    group, member, outside = doc.get(2), doc.get(3), doc.get(4)
    key = 99 if renumber else 2
    if renumber:
        group.raw_element.set("id", str(key))
    owner = member if source == "member" else outside
    name = "SupersededBy"
    if source == "annotation":
        owner = outside.annotations[0]
        name = "Content"
    owner.raw_element.set(name, str(key))
    before = doc.to_string()
    with pytest.raises(MutationError, match="reindex"):
        doc.ungroup(group)
    assert doc.to_string() == before and member.parent is group
    doc.reindex()
    with pytest.raises(ObjectDeletionError) as error:
        doc.ungroup(group)
    assert error.value.target_id == key
    assert error.value.references[0].source is owner
    assert doc.to_string() == before and member.parent is group

    owner.raw_element.attrib.pop(name)
    doc.reindex()
    assert doc.ungroup(group) == (member,)
    assert doc.get(5).superseded_by is member
    assert not CDXMLDocument.from_string(doc.to_string()).validate().errors


def test_color_append_does_not_acquire_an_unindexed_dangling_position():
    doc = CDXMLDocument.from_string(SOURCE)
    doc.get(13).runs[0].raw_element.set("color", "4")
    with pytest.raises(MutationError, match="dangling"):
        doc.color_table.colors.create(r=0.5, g=0.0, b=0.0)
    assert len(doc.colors) == 2


def test_ordinary_typed_requests_never_fall_back_to_scanning_xml(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)

    def unexpected_scan(*args, **kwargs):
        pytest.fail("scanned XML for a typed edit")

    monkeypatch.setattr(registry, "live_links", unexpected_scan)
    monkeypatch.setattr(registry, "conflicting_owner", unexpected_scan)
    monkeypatch.setattr(registry, "document_numbers", unexpected_scan)
    with doc.transaction():
        doc.rename_id(doc.get(14), 20)
        doc.rename_font_id(doc.fonts[0], 20)
        doc.delete(doc.get(17))
        doc.move_color(doc.colors[1], 2)
        assert doc.pages[0].graphics.create().id == 1
        assert doc.font_table.fonts.create(name="C").id == 1
    assert doc.get(16).begin is doc.get(20)
    assert doc.get(13).runs[0].font_id == 20
