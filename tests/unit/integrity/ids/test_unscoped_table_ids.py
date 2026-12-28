"""The XML id of a resource table is not the identity of a resource or document row."""

import pytest

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.models import unwrap
from cdxml_om.core.schema.attributes import AttributeEdit


@pytest.mark.parametrize("field", ["color_tables", "font_tables"])
def test_table_xml_ids_use_registration_without_becoming_lookup_targets(field):
    doc = CDXMLDocument.from_string('<CDXML><page id="10"/></CDXML>')
    numbers = doc.objects.ids.document
    table = getattr(doc.root, field).create(xml_id=1)
    assert table.xml_id == 1 and doc.get(1) is None and numbers.next_available() == 2
    table.xml_id = 2
    assert doc.get(2) is None and numbers.next_available() == 3
    if field == "font_tables":
        assert table.fonts.create(name="A").id == 1
        assert table.fonts.create(name="B").id == 2
    saved = doc.to_string()
    reopened = CDXMLDocument.from_string(saved)
    assert getattr(reopened.root, field)[0].xml_id == 2
    assert reopened.get(2) is None and reopened.objects.ids.document.is_reserved(2)
    with doc.transaction() as tx:
        table.xml_id = 3
        tx.flush()
        assert numbers.is_reserved(3) and doc.get(3) is None
        tx.rollback()
    assert doc.to_string() == saved and numbers.next_available() == 3
    table.xml_id = None
    assert "id" not in table.raw_attributes
    assert doc.pages[0].graphics.create().id == 3


@pytest.mark.parametrize("tag", ["colortable", "fonttable"])
@pytest.mark.parametrize("observed", [False, True])
def test_changed_table_xml_id_protects_a_clashing_object_until_cleared(tag, observed):
    doc = CDXMLDocument.from_string(f'<CDXML><{tag}/><page id="10"/></CDXML>')
    table = doc.font_table if tag == "fonttable" else doc.color_table
    if observed:
        assert doc.tree.find(tag) is not None
    page = doc.get(10)
    table.xml_id = 10
    assert doc.get(10) is page
    with pytest.raises(MutationError, match="ambiguous"):
        doc.rename_id(page, 11)
    table.xml_id = None
    doc.rename_id(page, 11)
    assert doc.get(11) is page


@pytest.mark.parametrize("tag", ["colortable", "fonttable"])
def test_a_wrong_property_cannot_impersonate_an_unscoped_table_id(tag):
    doc = CDXMLDocument.from_string(f'<CDXML><{tag}/><page id="10"/></CDXML>')
    table = doc.font_table if tag == "fonttable" else doc.color_table
    plan = MutationPlan(doc.objects, "wrong table property")
    plan.attributes([AttributeEdit(unwrap(table), "common.id", "id", "1")])
    with pytest.raises(MutationError, match="rolled back"):
        plan.commit()
    assert table.xml_id is None and doc.objects.ids.document.next_available() == 1
