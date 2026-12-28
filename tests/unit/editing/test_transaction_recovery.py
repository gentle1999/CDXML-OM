"""The next edit must see the same tree and indexes after a failed commit."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from cdxml_om import CDXMLDocument, MutationError, ObjectDeletionError, ObjectRegistry
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.ids import IdManager, IdRegistry
from cdxml_om.core.registry.membership import MemberIndex

DRAWING = (
    '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="0" b="1"/></colortable>'
    '<fonttable><font id="7" name="A"/></fonttable>'
    '<page id="1"><fragment id="2"><n id="3"/><n id="4"/><b id="5" B="3" E="4"/>'
    '</fragment><t id="6"><s font="7" color="2">label</s></t></page></CDXML>'
)


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize(
    "operation, hook",
    [
        ("batch", "index_subtree"),
        ("rename", "update_property"),
        ("endpoint", "update_property"),
        ("delete", "unindex_subtree"),
        ("font", "update_property"),
    ],
)
def test_failure_after_partial_index_update_preserves_next_edit(operation, hook, failure) -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    fragment = doc.pages[0].fragments[0]
    nodes = fragment.nodes
    first, second = nodes
    bond = fragment.bonds[0]
    font = doc.fonts[0]
    run = doc.texts[0].runs[0]
    original = doc.to_string()
    update = getattr(ObjectRegistry, hook)
    calls = 0

    def fail_after_write(registry, *args):
        nonlocal calls
        update(registry, *args)
        calls += 1
        if calls == (2 if operation == "batch" else 1):
            raise failure("injected after index write")

    expected = MutationError if failure is RuntimeError else failure
    with patch.object(ObjectRegistry, hook, fail_after_write), pytest.raises(expected):
        if operation == "batch":
            nodes.create_many([{}, {}, {}])
        elif operation == "rename":
            doc.rename_id(first, 10)
        elif operation == "endpoint":
            bond.begin = second
        elif operation == "delete":
            doc.delete(fragment)
        else:
            doc.rename_font_id(font, 11)

    assert doc.to_string() == original
    assert doc.get(2) is fragment and doc.get(3) is first and doc.get(4) is second
    assert not any(doc.get(key) for key in (7, 8, 9, 10))
    assert nodes.all() == [first, second]
    assert bond.begin is first and bond.end is second
    assert [r.source for r in doc.references_to(first)] == [bond]
    assert [r.source for r in doc.references_to(second)] == [bond]
    with pytest.raises(ObjectDeletionError):
        doc.delete(first)
    assert run.font_resource is font
    doc.rename_font_id(font, 11)
    assert run.font_id == 11 and run.font_resource is font
    created = nodes.create()
    assert created.id == 7 and doc.get(7) is created
    assert doc.validate().is_valid
    assert CDXMLDocument.from_string(doc.to_string()).validate().is_valid


def test_interrupted_reservation_releases_ids_and_staged_font_table() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    original = doc.to_string()
    reserve = IdManager.reserve

    def interrupt(self, value):
        reserve(self, value)
        if self is not doc.objects.ids.document:
            raise KeyboardInterrupt

    with patch.object(IdManager, "reserve", interrupt), pytest.raises(KeyboardInterrupt):
        doc.get_or_create_font("A")
    assert doc.to_string() == original and doc.font_table is None
    assert not doc.objects.ids._local
    assert doc.get_or_create_font("B").id == 1


def test_preflight_does_not_publish_a_table_before_commit() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    original = doc.to_string()
    wrap = ObjectRegistry.wrap

    def interrupt(self, element):
        if element.tag == "fonttable":
            assert not doc.objects.ids._local
            raise KeyboardInterrupt
        return wrap(self, element)

    with patch.object(ObjectRegistry, "wrap", interrupt), pytest.raises(KeyboardInterrupt):
        doc.get_or_create_font("A")
    assert doc.to_string() == original and not doc.objects.ids._local
    assert doc.get_or_create_font("B").id == 1


def test_interrupted_row_invalidation_restores_color_order_and_links() -> None:
    doc = CDXMLDocument.from_string(DRAWING)
    run = doc.texts[0].runs[0]
    red, blue = doc.colors
    run.color_resource = red  # populate the positional cache
    original = doc.to_string()
    invalidate = MemberIndex.invalidate

    def stop(self, *args, **kwargs):
        invalidate(self, *args, **kwargs)
        raise KeyboardInterrupt

    with patch.object(MemberIndex, "invalidate", stop), pytest.raises(KeyboardInterrupt):
        doc.move_color(red, 3)
    assert doc.to_string() == original
    assert doc.colors == (red, blue)
    assert run.color_resource is red
    run.color_resource = blue
    assert run.color == 3 and run.color_resource is blue


@pytest.mark.parametrize("value", ["", "0"])
def test_failed_assignment_does_not_materialize_a_dtd_default(value: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<!DOCTYPE CDXML [<!ATTLIST n Charge CDATA "{value}">]>' + DRAWING
    )
    node = doc.pages[0].fragments[0].nodes[0]
    original = doc.to_string()
    with (
        patch.object(ObjectRegistry, "update_property", side_effect=RuntimeError),
        pytest.raises(MutationError),
    ):
        node.charge = 2
    assert "Charge" not in node.raw_attributes
    assert doc.to_string() == original


def test_interrupted_text_replacement_preserves_lexical_cdata() -> None:
    doc = CDXMLDocument.from_string(
        "<CDXML><page><t><s>ordinary<![CDATA[<mark>]]>more</s></t></page></CDXML>"
    )
    run = doc.texts[0].runs[0]
    before = doc.to_string()
    with (
        patch.object(MemberIndex, "set_append_state", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        run.content = "cancelled"
    assert doc.to_string() == before
    assert run is doc.texts[0].runs[0]
    run.content = "kept"
    assert run.content == "kept"


@pytest.mark.parametrize("prefix", ["", "<!--keep-->", "<?vendor preserve?>"])
def test_deleting_a_child_keeps_adjacent_cdata_and_restores_it_on_interrupt(prefix: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML><page id="1"><spectrum id="2">{prefix}text<![CDATA[x]]>pre'
        '<objecttag id="3" Name="x"/>middle<![CDATA[<y>]]>end'
        "</spectrum></page></CDXML>"
    )
    target = doc.get(3)
    assert target is not None
    before = doc.to_string()
    with (
        patch.object(IdRegistry, "forget_table", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        doc.delete(target)
    assert doc.to_string() == before and doc.get(3) is target
    doc.delete(target)
    assert f"{prefix}text<![CDATA[x]]>premiddle<![CDATA[<y>]]>end" in doc.to_string()
    assert target.tail is None


def test_color_move_preserves_cdata_by_position_even_for_equal_decoded_tails() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="1"/><![CDATA[gap]]><color r="0"/>gap</colortable>'
        "<page/></CDXML>"
    )
    red, other = doc.colors
    before = doc.to_string()
    doc.move_color(red, 3)
    assert doc.colors == (other, red)
    assert '<color r="0"/><![CDATA[gap]]><color r="1"/>gap' in doc.to_string()
    doc.move_color(red, 2)
    assert doc.to_string() == before


def test_interrupted_mixed_content_edit_preserves_opaque_children_and_their_tails() -> None:
    doc = CDXMLDocument.from_string(
        '<!DOCTYPE CDXML [<!ENTITY saved "retained">]>'
        '<CDXML xmlns:x="urn:vendor"><page id="1"><spectrum id="2">a<![CDATA[α]]>'
        '<x:extra key="1"><empty/></x:extra>b<![CDATA[β]]>&saved;<![CDATA[γ]]>c'
        "<!--keep--><![CDATA[δ]]><?pi data?>d<![CDATA[ε]]></spectrum></page></CDXML>"
    )
    spectrum = doc.get(2)
    assert spectrum is not None
    element = spectrum.raw_element
    original = tuple(element)
    before = doc.to_string()
    plan = MutationPlan(doc.objects, "injected fault after text replacement")
    plan.text(element, "discard", clear_tails=True)
    plan.ids.claim(99)
    with (
        patch.object(IdManager, "commit", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        plan.commit()
    assert doc.to_string() == before
    assert tuple(element) == original
    assert doc.get(2) is spectrum
