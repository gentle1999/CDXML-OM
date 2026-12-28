"""A branch may consume an isolated projection but must never borrow the live tree."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Point2D, Text, TextRun
from cdxml_om.core.registry import versions

SOURCE = (
    '<!--before--><CDXML><page><t id="1" p="10 20" Vendor="yes">'
    "<s>O</s></t></page></CDXML><?after text?><!--end-->"
)


@pytest.mark.parametrize("materialize", [False, True])
@pytest.mark.parametrize("warm", [False, True])
def test_branch_copies_once_and_never_leaks_a_cache_entry(monkeypatch, materialize, warm):
    source = CDXMLDocument.from_string(SOURCE)
    text = source.get(Text, 1)
    if materialize:
        text.geometry.translate(2, 3)
    clones = []
    original = versions.deepcopy

    def track(tree):
        clones.append(tree)
        return original(tree)

    monkeypatch.setattr(versions, "deepcopy", track)
    before = source.to_string() if warm else None
    branch = source.copy()
    assert len(clones) == 1
    assert branch.get(1) is not text
    assert branch.get(1).position == (Point2D(12, 23) if materialize else Point2D(10, 20))
    saved = branch.to_string()
    assert saved.endswith("<?after text?><!--end-->")
    if warm:
        assert saved == before
    branch.get(1).geometry.translate(-5, -6)
    branch.get(1).runs[0].content = "Cl"
    assert source.to_string() == saved
    prior = branch.to_string()
    text.geometry.translate(3, 7)
    assert branch.to_string() == prior
    assert source.to_string() != saved


@pytest.mark.parametrize(
    "extension",
    [
        "raw text",
        "<!--vendor-->",
        "<?retain target?>",
        "<Vendor/>",
        "<s>abc</s>tail",
        '<s xmlns="urn:external">abc</s>',
        '<fragment id="20"/>',
    ],
)
def test_native_extensions_are_detected_without_writable_xml(extension):
    source = CDXMLDocument.from_string(
        f'<CDXML><page><t id="1" p="1 2">{extension}</t></page></CDXML>'
    )
    text = source.get(Text, 1)
    assert text.has_extra_data(Text.id.property_id, Text.position.property_id)
    assert not source.objects.raw_exposed


def test_declared_children_and_local_properties_are_independently_checkable():
    source = CDXMLDocument.from_string(
        '<CDXML><page><t id="1" p="1 2">\n<s>abc</s>\n</t></page></CDXML>'
    )
    text = source.get(Text, 1)
    assert text.has_extra_data(Text.id.property_id)
    assert not text.has_extra_data(Text.id.property_id, Text.position.property_id)
    assert text.runs[0].has_extra_data()
    assert not text.runs[0].has_extra_data(TextRun.content.property_id)
    assert not source.objects.raw_exposed
