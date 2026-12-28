"""No internal mutation may install an ID outside its own registered batch."""

from contextlib import ExitStack

import pytest

from cdxml_om import CDXMLDocument, Font, MutationError, Text
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.models import unwrap
from cdxml_om.core.schema.attributes import AttributeEdit

SOURCE = (
    '<CDXML><fonttable><font id="7" name="A"/><font id="8" name="B"/></fonttable>'
    '<page id="10"><t id="11"><s font="7">x</s></t></page></CDXML>'
)


@pytest.mark.parametrize("kind", ["omitted", "renumbered", "retagged", "subtree", "other batch"])
def test_insertion_accepts_only_the_original_rows_and_their_own_staged_numbers(kind):
    doc = CDXMLDocument.from_string(SOURCE)
    root = unwrap(doc.pages[0])
    other = root.makeelement("graphic")
    first = root.makeelement("graphic")
    plan = MutationPlan(doc.objects, "unregistered insertion")
    plan.ids.assign(root, "graphic", [(first, None)])
    if kind == "omitted":
        other.set("id", "2")
    elif kind == "other batch":
        doc.objects.ids.batch().assign(root, "graphic", [(other, 2)])
    else:
        plan.ids.assign(root, "graphic", [(other, None)])
        if kind == "renumbered":
            other.set("id", "3")
        elif kind == "retagged":
            other.tag = "t"
        else:
            other.append(root.makeelement("graphic", id="3"))
    before = doc.to_string()
    plan.insert(root, [first, other], None, append_state=None)
    with pytest.raises(MutationError, match="rolled back"):
        plan.commit()
    assert doc.to_string() == before
    assert doc.get(1) is doc.get(2) is doc.get(3) is None
    assert doc.pages[0].graphics.create().id == 1


@pytest.mark.parametrize("local", [False, True])
def test_a_deferred_field_cannot_bypass_renaming(local):
    doc = CDXMLDocument.from_string(SOURCE)
    row = doc.fonts[0] if local else doc.get(11)
    key = Font.id.property_id if local else Text.id.property_id
    edit = AttributeEdit(unwrap(row), key, "id", "1")
    plan = MutationPlan(doc.objects, "derived ID update")
    plan.derived_attributes(lambda _undo: (edit,))
    before = doc.to_string()
    with pytest.raises(MutationError, match="rolled back"):
        plan.commit()
    assert doc.to_string() == before
    assert doc.get(11).runs[0].font_resource is doc.fonts[0]
    assert doc.pages[0].graphics.create().id == doc.font_table.fonts.create(name="C").id == 1


def test_assigning_a_row_twice_cannot_burn_an_additional_id():
    doc = CDXMLDocument.from_string(SOURCE)
    page = unwrap(doc.pages[0])
    row = page.makeelement("graphic")
    batch = doc.objects.ids.batch()
    batch.assign(page, "graphic", [(row, None)])
    with pytest.raises(MutationError, match="unnumbered"):
        batch.assign(page, "graphic", [(row, None)])
    sibling = page.makeelement("graphic")
    batch.assign(page, "graphic", [(sibling, None)])
    assert row.get("id") == "1" and sibling.get("id") == "2"


@pytest.mark.parametrize("operation", ["assignment", "rename"])
def test_same_spelling_no_op_validates_the_owner_first(operation):
    doc = CDXMLDocument.from_string(SOURCE.replace('id="8"', 'id="7"'))
    row = doc.fonts[0]
    before = doc.to_string()
    with pytest.raises(MutationError, match="ambiguous"):
        if operation == "assignment":
            row.id = 7
        else:
            doc.rename_font_id(row, 7)
    assert doc.to_string() == before


def test_external_undo_stack_cannot_revert_an_already_committed_edit():
    doc = CDXMLDocument.from_string(SOURCE)
    run = doc.get(11).runs[0]
    with ExitStack() as foreign:
        with doc.transaction():
            plan = MutationPlan(doc.objects, "text update")
            plan.text(unwrap(run), "external", clear_tails=False)
            with pytest.raises(RuntimeError, match="active document journal"):
                plan.commit(transaction=foreign)
            run.content = "committed"
    assert run.content == "committed"


def test_nested_failure_reverts_inner_id_and_row_even_if_the_outer_transaction_commits():
    doc = CDXMLDocument.from_string(SOURCE)
    original = doc.to_string()
    with doc.transaction():
        outer = MutationPlan(doc.objects, "fail after nested insertion")

        def add_then_fail(_undo):
            item = doc.pages[0].graphics.create()
            assert doc.get(1) is item
            raise RuntimeError("injected failure")

        outer.dependent(add_then_fail)
        with pytest.raises(MutationError, match="rolled back"):
            outer.commit()
        assert doc.get(1) is None and doc.to_string() == original
        assert doc.pages[0].graphics.create().id == 1
    assert len(doc.pages[0].graphics) == 1
