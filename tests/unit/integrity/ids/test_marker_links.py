"""An explicit attachment is a typed object reference throughout its lifetime."""

import pytest
from tests.exports import marked_cdxml

from cdxml_om import Annotation, CDXMLDocument, MutationError, ObjectDeletionError
from cdxml_om.canvas import Canvas

SOURCE = (
    '<CDXML><page id="30" BoundingBox="0 0 100 120">'
    '<graphic id="3" GraphicType="Oval" BoundingBox="0 0 10 10"/>'
    '<graphic id="4" GraphicType="Oval" BoundingBox="20 0 30 10">'
    '<annotation id="5" Keyword="cdxml-om.follow" Content="3"/></graphic>'
    '<graphic id="6" GraphicType="Oval" BoundingBox="40 0 50 10"/>'
    "</page></CDXML>"
)


@pytest.mark.parametrize("source", ["before", "after", "reopened"])
def test_follow_marker_is_indexed_renamed_and_protects_its_target(source):
    document = CDXMLDocument.from_string(SOURCE)
    if source != "before":
        document.rename_id(document.get(3), 13)
    if source == "reopened":
        document = CDXMLDocument.from_string(document.to_string())
    driver = document.get(3 if source == "before" else 13)
    marker = document.get(5)
    assert marker.raw_reference_id(Annotation.content.property_id) == driver.id
    assert marker.content == str(driver.id)
    assert [r.source for r in document.references_to(driver)] == [marker]
    original = document.to_string()
    with pytest.raises(ObjectDeletionError):
        document.delete(driver)
    assert document.validate().is_valid and document.to_string() == original


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("101", "dangling-reference"),
        ("30", "wrong-reference-target"),
        ("5", "wrong-reference-target"),
        ("3", "ambiguous-reference"),
    ],
)
def test_marker_links_use_the_same_validation_and_reservation_as_native_fields(content, code):
    source = SOURCE.replace('Content="3"', f'Content="{content}"')
    if code == "ambiguous-reference":
        source = source.replace('id="6"', 'id="3"')
    doc = CDXMLDocument.from_string(source)
    assert code in [issue.code for issue in doc.validate().issues]
    assert doc.objects.ids.document.is_reserved(int(content))
    if code == "dangling-reference":
        with pytest.raises(MutationError):
            doc.rename_id(doc.get(3), int(content))
        assert doc.get(5).content == content


@pytest.mark.parametrize("content", ["vendor", "-1", "4294967296", ""])
def test_malformed_marker_content_is_retained_without_binding(content):
    document = CDXMLDocument.from_string(SOURCE.replace('Content="3"', f'Content="{content}"'))
    before = document.to_string()
    assert document.references_to(document.get(3)) == ()
    assert document.validate().is_valid
    assert Canvas.from_document(document).to_cdxml() == marked_cdxml(document)
    assert document.to_string() == before
    document.rename_id(document.get(3), 13)
    assert document.get(5).content == content


@pytest.mark.parametrize("kind", ["wrong-owner", "wrong-keyword", "foreign-tag"])
def test_other_metadata_does_not_reserve_ids_or_get_rewritten(kind):
    row = '<annotation id="5" Keyword="cdxml-om.follow" Content="3"/>'
    if kind == "wrong-owner":
        source = SOURCE.replace(row, "").replace("</page>", row + "</page>")
    elif kind == "wrong-keyword":
        source = SOURCE.replace("cdxml-om.follow", "metadata")
    else:
        source = SOURCE.replace("<annotation", '<vendor:annotation xmlns:vendor="urn:test"')
    doc = CDXMLDocument.from_string(source)
    assert not doc.references_to(doc.get(3))
    doc.rename_id(doc.get(3), 13)
    assert 'Content="3"' in doc.to_string()
    doc.get(13).geometry.translate(5, 0)
    assert doc.get(4).geometry.position.x == 25


@pytest.mark.parametrize("op", ["assign", "rename", "release", "keyword"])
def test_rollback_restores_reserved_links_and_owners(op):
    doc = CDXMLDocument.from_string(SOURCE)
    old, follower, marker, other = (doc.get(i) for i in (3, 4, 5, 6))
    old.geometry.translate(2, 0)
    before = doc.to_string()
    doc.begin()
    if op == "rename":
        doc.rename_id(old, 200)
        assert marker.content == "200"
    elif op == "release":
        doc.delete(marker)
        assert not doc.references_to(old)
    elif op == "keyword":
        marker.keyword = "other"
        assert not doc.references_to(old)
    else:
        marker.content = "6"
        assert doc.references_to(other)[0].source is marker
    old.geometry.translate(4, 0)
    other.geometry.translate(8, 0)
    doc.flush()
    assert (
        follower.geometry.position.x
        == {"assign": 35, "rename": 31, "release": 27, "keyword": 27}[op]
    )
    doc.rollback()
    assert doc.to_string() == before
    assert doc.references_to(old)[0].source is marker
    assert not doc.references_to(other)
    assert not doc.objects.ids.document.is_reserved(200)
    other.geometry.translate(16, 0)
    old.geometry.translate(3, 0)
    assert follower.geometry.position.x == 30


def test_marker_schema_matches_primary_bindings_of_registered_components():
    from cdxml_om.canvas import Component
    from cdxml_om.canvas.adapters.protocol import definitions
    from cdxml_om.canvas.coordinates import Placed
    from cdxml_om.core.markers import Hint
    from cdxml_om.core.schema.annotations import LINKS

    drivers = {
        primary.__spec_id__
        for kind, adapter in definitions.items()
        if issubclass(kind, Placed)
        for primary in adapter.primary
    }
    rule = LINKS[Hint.FOLLOW]
    assert rule.owners == {item.__spec_id__ for item in definitions[Component].primary}
    assert rule.targets == drivers
