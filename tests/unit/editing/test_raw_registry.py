"""The registry publishes pending geometry only when it hands out native XML."""

import pytest

from cdxml_om import (
    CDXMLDocument,
    CDXMLElement,
    MutationError,
    ObjectRegistry,
    Point2D,
    Text,
    TextRun,
)
from cdxml_om.core.editing.layout import GeometrySession

SOURCE = (
    '<CDXML><fonttable><font id="17" name="Arial"/></fonttable>'
    '<colortable><color r="1" g="0" b="0"/></colortable>'
    '<page id="1"><t id="5" p="10 20"><s font="17" color="2">Hi</s></t></page>'
    '<page id="2"><t id="6" p="50 60" Vendor="keep"><s>Other</s></t></page></CDXML>'
)


@pytest.mark.parametrize(
    "method",
    ["root", "members", "root_children", "positions", "font", "color", "local_rows"],
)
@pytest.mark.parametrize("read_first", [False, True])
def test_held_registry_views_synchronize_on_each_raw_read(method, read_first):
    doc = CDXMLDocument.from_string(SOURCE)
    collections, resources = doc.objects.collections, doc.objects.resources
    table = doc.font_table.raw_element
    doc.reindex()
    text = doc.get(5)

    def access():
        if method == "root":
            return collections.root
        if method == "members":
            return collections.members(None, "text")[0]
        if method == "root_children":
            return collections.root_children("page")[0]
        if method == "positions":
            return next(iter(collections.positions(table, "font")))
        if method == "local_rows":
            return resources.local_rows(table, 17)[0]
        return next(iter(resources.users(method, 17 if method == "font" else 2)))[0]

    for offset in (0, 1):
        text.geometry.translate(5, 0)
        doc.get(6).geometry.translate(-1, 0)
        if read_first:
            assert text.position == Point2D(15 if not offset else 82, 20 if not offset else 44)
        assert doc.layout_pending and not doc.objects.raw_exposed
        tree = access().getroottree()
        assert not doc.layout_pending and doc.objects.raw_exposed
        node = tree.find("page/t")
        assert node.get("p") == ("15 20" if not offset else "82 44")
        assert tree.find("page[2]/t").get("p") == f"{49 - offset} 60"
        node.set("p", "77 44")
        doc.reindex()
        assert text.position == Point2D(77, 44)
        assert not doc.objects.raw_exposed
        assert CDXMLDocument.from_string(doc.to_string()).get(5).position == Point2D(77, 44)
    assert 'Vendor="keep"' in doc.to_string()


def test_typed_navigation_and_numeric_queries_leave_geometry_pending(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(5)
    text.geometry.translate(5, 0)

    def reject(*args, **kwargs):
        pytest.fail("Typed navigation exposed the native XML")

    monkeypatch.setattr(GeometrySession, "synchronize", reject)
    assert doc.root is doc.root
    assert doc.pages[0].texts[0] is text
    assert doc.find(Text) == [text, doc.get(6)]
    assert doc.objects.by_id(5) is text
    assert doc.objects.ids.document.is_reserved(5)
    assert doc.objects.collections is doc.objects.collections
    resources = doc.objects.resources
    assert resources.values("font") == {17}
    assert resources.values("color") == {2}
    resources.require_parseable("font")
    run = doc.find(TextRun)[0]
    assert run.font_resource is doc.font_table.fonts[0]
    assert run.color_resource is doc.color_table.colors[0]
    assert doc.layout_pending and not doc.objects.raw_exposed


def test_public_lookups_never_share_mutable_index_storage():
    doc = CDXMLDocument.from_string(SOURCE)
    table = doc.font_table.raw_element
    positions = doc.objects.collections.positions(table, "font")
    values = doc.objects.resources.values("font")
    users = doc.objects.resources.users("font", 17)
    assert isinstance(values, frozenset)
    assert isinstance(users, tuple)
    with pytest.raises(TypeError):
        positions[table[0]] = 33
    assert not hasattr(doc.objects.collections, "clear")
    assert not hasattr(doc.objects.resources, "clear")
    doc.reindex()
    doc.font_table.fonts.create(name="Other")
    doc.find(TextRun)[0].font_resource = doc.font_table.fonts[-1]
    assert len(positions) == 1 and positions[table[0]] == 0
    assert len(users) == 1 and values == {17}
    assert not doc.objects.resources.users("font", 17)
    assert len(doc.objects.collections.positions(table, "font")) == 2


@pytest.mark.parametrize("method", ["xml", "reindex"])
def test_public_xml_and_reindex_hooks_cannot_discard_pending_geometry(method):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(5)
    text.geometry.translate(5, 0)
    if method == "xml":
        doc.objects.note_raw_access()
        assert doc.objects.raw_exposed
    else:
        doc.objects.reindex()
        assert not doc.objects.raw_exposed
    assert not doc.layout_pending
    raw = text.raw_element
    assert raw.get("p") == "15 20"
    raw.set("p", "30 40")
    raw.set("id", "16")
    doc.objects.reindex()
    assert not doc.objects.raw_exposed and doc.get(5) is None
    assert doc.get(16) is text and text.position == Point2D(30, 40)
    text.geometry.translate(2, 0)
    assert doc.layout_pending
    assert doc.objects.collections.root.find("page/t").get("p") == "32 40"


def test_failed_registry_exposure_retries_without_losing_the_pending_edit(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    view = doc.objects.resources
    text = doc.get(5)
    text.geometry.translate(5, 0)
    update = ObjectRegistry.update_property

    def stop(registry, element, field):
        update(registry, element, field)
        raise RuntimeError("failure after writing XML")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "update_property", stop)
        with pytest.raises(MutationError, match="rolled back"):
            view.users("font", 17)
    assert not doc.objects.raw_exposed
    assert text.position == Point2D(15, 20)
    run, _ = view.users("font", 17)[0]
    assert doc.objects.raw_exposed
    assert run.getparent().get("p") == "15 20"


@pytest.mark.parametrize("method", ["targets", "references", "candidates"])
@pytest.mark.parametrize("started", [False, True])
def test_lazy_xml_cursor_rechecks_exposure_after_reindex(method, started, monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3" p="10 20"/>'
        '<n id="4" p="30 20"/><b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    if method == "targets":
        cursor = iter(doc.objects.reference_targets(doc.get(5).raw_element))
    elif method == "references":
        cursor = iter(doc.objects.reference_elements())
    else:
        cursor = iter(doc.objects.candidates(CDXMLElement))
    if started:
        next(cursor)
    doc.reindex()
    doc.get(3).geometry.translate(5, 0)
    assert doc.layout_pending and not doc.objects.raw_exposed

    def stop(*args):
        raise RuntimeError("failure while handing off a deferred XML cursor")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "update_property", stop)
        with pytest.raises(MutationError, match="rolled back"):
            next(cursor)
    assert not doc.objects.raw_exposed
    row = next(cursor)
    element = row[0] if method == "references" else row
    node = element.getroottree().find(".//n")
    assert node.get("p") == "15 20" and doc.objects.raw_exposed
    node.set("p", "77 44")
    doc.reindex()
    assert doc.get(3).position == Point2D(77, 44)
