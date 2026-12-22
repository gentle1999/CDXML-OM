"""Scoped font/color resolution over retained CDXML resource tables."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from importlib import import_module
from types import MappingProxyType
from typing import cast

import pytest

from cdxml_om import (
    BuiltinColor,
    CDXMLDocument,
    Color,
    MutationError,
    ResourceResolutionError,
    TextRun,
)
from cdxml_om._generated.schema_metadata import ObjectMetadata, ResourceReferenceMetadata


def _run_at(document: CDXMLDocument, index: int = 0) -> TextRun:
    wrapper = document.wrap(document.tree.xpath("//s")[index])
    assert isinstance(wrapper, TextRun)
    return wrapper


def _run(document: CDXMLDocument) -> TextRun:
    return _run_at(document)


def test_font_and_color_relationships_resolve_in_their_distinct_scopes() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="9" name="Serif"/></fonttable>'
        '<colortable><color r="0.25" g="0.5" b="0.75"/></colortable>'
        '<page id="1"><t id="2"><s font="9" color="2">x</s></t></page></CDXML>'
    )
    run = _run(document)
    assert document.font_table is not None
    assert document.color_table is not None
    font = document.font_table.fonts[0]
    color = document.color_table.colors[0]

    assert run.font_id == 9
    assert run.font_resource is font
    assert run.color == 2
    assert run.color_resource is color
    assert document.fonts == (font,)
    assert document.colors == (color,)


def test_color_reserved_and_absent_table_default_indexes_resolve_as_values() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><t id="2"><s color="0">black</s>'
        '<s color="1">white</s><s color="2">default white</s>'
        '<s color="3">default black</s></t></page></CDXML>'
    )
    assert [_run_at(document, index).color_resource for index in range(4)] == [
        BuiltinColor.BLACK,
        BuiltinColor.WHITE,
        BuiltinColor.WHITE,
        BuiltinColor.BLACK,
    ]
    assert document.colors == ()
    assert document.color_table is None


@pytest.mark.parametrize(
    ("source", "property_id", "reason"),
    [
        (
            '<CDXML><page id="1"><t id="2"><s font="8"/></t></page></CDXML>',
            "text_run.font_id",
            "missing",
        ),
        (
            '<CDXML><page id="1"><t id="2"><s color="8"/></t></page></CDXML>',
            "text_run.color",
            "missing",
        ),
        (
            '<CDXML><colortable><color r="0" g="0" b="0"/></colortable>'
            '<colortable><color r="1" g="1" b="1"/></colortable>'
            '<page id="1"><t id="2"><s color="2"/></t></page></CDXML>',
            "text_run.color",
            "ambiguous",
        ),
        (
            '<CDXML><fonttable><font id="7" name="A"/><font id="7" name="B"/>'
            '</fonttable><page id="1"><t id="2"><s font="7"/></t></page></CDXML>',
            "text_run.font_id",
            "ambiguous",
        ),
        (
            '<CDXML><page id="1"><t id="2"><s color="oops"/></t></page></CDXML>',
            "text_run.color",
            "invalid",
        ),
    ],
)
def test_resource_resolution_reports_missing_invalid_and_ambiguous_links(
    source: str, property_id: str, reason: str
) -> None:
    document = CDXMLDocument.from_string(source)
    run = _run(document)

    with pytest.raises(ResourceResolutionError) as caught:
        if property_id == "text_run.font_id":
            _ = run.font_resource
        else:
            _ = run.color_resource

    assert caught.value.property_id == property_id
    assert caught.value.reason == reason


def test_font_tables_are_local_and_multiple_tables_are_ambiguous() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="4" name="A"/></fonttable>'
        '<fonttable><font id="4" name="B"/></fonttable>'
        '<page id="1"><t id="2"><s font="4"/></t></page></CDXML>'
    )
    run = _run(document)

    with pytest.raises(ResourceResolutionError, match="multiple root 'fonttable'"):
        _ = run.font_resource
    with pytest.raises(ResourceResolutionError):
        _ = document.fonts
    local_duplicate = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="4" name="A"/><font id="4" name="B"/></fonttable></CDXML>'
    ).validate()
    assert any(
        issue.code == "duplicate-local-id" and issue.category == "resources"
        for issue in local_duplicate.issues
    )


def test_resource_setters_encode_wrappers_and_reject_foreign_or_ambiguous_rows() -> None:
    source = (
        '<CDXML><fonttable><font id="4" name="A"/></fonttable>'
        '<colortable><color r="1" g="1" b="1"/>'
        '<color r="0" g="0" b="0"/></colortable>'
        '<page id="1"><t id="2"><s/></t></page></CDXML>'
    )
    document = CDXMLDocument.from_string(source)
    run = _run(document)
    assert document.font_table is not None
    assert document.color_table is not None
    font = document.font_table.fonts[0]
    color = document.color_table.colors[1]

    run.font_resource = font
    run.color_resource = color
    assert run.font_id == 4
    assert run.color == 3
    assert run.font_resource is font
    assert run.color_resource is color

    other = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="4" name="Other"/></fonttable></CDXML>'
    )
    assert other.font_table is not None
    before = document.to_string()
    with pytest.raises(MutationError, match="different document"):
        run.font_resource = other.font_table.fonts[0]
    assert document.to_string() == before

    run.color_resource = BuiltinColor.WHITE
    assert run.color == 1
    assert run.color_resource is BuiltinColor.WHITE


def test_resource_setters_reject_duplicate_font_ids_atomically() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="3" name="A"/><font id="3" name="B"/></fonttable>'
        '<page id="1"><t id="2"><s font="1"/></t></page></CDXML>'
    )
    run = _run(document)
    assert document.font_table is not None
    before = document.to_string()

    with pytest.raises(MutationError, match="ambiguous"):
        run.font_resource = document.font_table.fonts[0]
    assert document.to_string() == before


def test_resource_scope_resolution_accepts_any_generated_root_child_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><annotation Name="resource row"/>'
        '<t id="2"><s color="0"/></t></page></CDXML>'
    )
    run = _run(document)
    page = document.pages[0]
    resource_metadata = ResourceReferenceMetadata(
        field_name="color_resource",
        target="annotation",
        scope="page",
        selector="position",
        index_offset=0,
        provenance=(),
    )
    document_module = import_module("cdxml_om.core.document")
    metadata_attribute = "OBJECT_METADATA"
    original_metadata = cast(
        Mapping[str, ObjectMetadata], getattr(document_module, metadata_attribute)
    )
    object_metadata = dict(original_metadata)
    text_run_metadata = object_metadata["text_run"]
    text_run_properties = dict(text_run_metadata.properties)
    text_run_properties["text_run.color"] = replace(
        text_run_properties["text_run.color"], resource_reference=resource_metadata
    )
    object_metadata["text_run"] = replace(
        text_run_metadata, properties=MappingProxyType(text_run_properties)
    )
    monkeypatch.setattr(document_module, "OBJECT_METADATA", MappingProxyType(object_metadata))

    row = document.wrap(document.tree.xpath("//annotation")[0])
    assert run.color_resource is row
    field_name = "color_resource"
    setattr(run, field_name, row)
    assert run.color == 0
    assert run.color_resource is row
    assert row.parent is page


@pytest.mark.parametrize("resource_kind", ["font", "color"])
@pytest.mark.parametrize("failure", ["foreign", "detached", "stale"])
def test_resource_setter_rejects_foreign_detached_and_stale_rows_atomically(
    resource_kind: str, failure: str
) -> None:
    source = (
        '<CDXML><fonttable><font id="1" name="Local"/></fonttable>'
        '<colortable><color r="0.1" g="0.2" b="0.3"/></colortable>'
        '<page id="1"><t id="2"><s font="1" color="2"/></t></page></CDXML>'
    )
    document = CDXMLDocument.from_string(source)
    run = _run(document)
    assert document.font_table is not None
    assert document.color_table is not None
    target = (
        document.font_table.fonts[0] if resource_kind == "font" else document.color_table.colors[0]
    )

    if failure == "foreign":
        other = CDXMLDocument.from_string(source)
        assert other.font_table is not None
        assert other.color_table is not None
        target = (
            other.font_table.fonts[0] if resource_kind == "font" else other.color_table.colors[0]
        )
    elif failure == "detached":
        if resource_kind == "font":
            document.font_table.fonts.remove(target)  # type: ignore[arg-type]
        else:
            document.color_table.colors.remove(target)  # type: ignore[arg-type]
    else:
        target.raw_element.tag = "vendor-resource"
        document.reindex()

    before = document.to_string()
    with pytest.raises(MutationError):
        if resource_kind == "font":
            run.font_resource = target  # type: ignore[assignment]
        else:
            run.color_resource = target  # type: ignore[assignment]
    assert document.to_string() == before


def test_resource_validation_is_categorized_and_read_only() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><t id="2"><s font="99" color="9"/></t></page></CDXML>'
    )
    before = document.to_string()

    report = document.validate()
    issues = {issue.property_id: issue for issue in report.issues}

    assert issues["text_run.font_id"].code == "dangling-resource-reference"
    assert issues["text_run.color"].code == "dangling-resource-reference"
    assert {issue.category for issue in issues.values()} == {"resources"}
    assert document.to_string() == before


def test_get_or_create_font_deduplicates_exact_rows_and_preserves_opaque_rows() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="4" name="Serif"/>'
        '<font id="5" name="Vendor" VendorFont="keep">'
        '<v:meta xmlns:v="urn:vendor"/></font></fonttable></CDXML>'
    )
    assert document.font_table is not None
    table = document.font_table
    original_vendor = table.fonts[1]

    assert document.get_or_create_font("Serif") is table.fonts[0]
    created_vendor_name = document.get_or_create_font("Vendor")
    assert created_vendor_name is not original_vendor
    assert original_vendor.raw_attributes["VendorFont"] == "keep"
    assert len(original_vendor.raw_element) == 1
    assert len(table.fonts) == 3


def test_font_helper_does_not_deduplicate_rows_with_opaque_content_only() -> None:
    document = CDXMLDocument.from_string(
        "<CDXML><fonttable>"
        '<font id="1" name="Child"><v:meta xmlns:v="urn:v"/></font>'
        '<font id="2" name="Comment"><!--keep--></font>'
        '<font id="3" name="Instruction"><?keep value?></font>'
        '<font id="4" name="Text">opaque text</font>'
        "</fonttable></CDXML>"
    )
    assert document.font_table is not None
    table = document.font_table
    original_rows = tuple(table.fonts)

    for name, original in zip(
        ("Child", "Comment", "Instruction", "Text"), original_rows, strict=True
    ):
        assert document.get_or_create_font(name) is not original
    assert len(table.fonts) == 8


def test_resource_assignments_round_trip_and_clear_raw_numeric_fields() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="5" name="Serif"/></fonttable>'
        '<colortable><color r="0.1" g="0.2" b="0.3"/></colortable>'
        '<page id="1"><t id="2"><s/></t></page></CDXML>'
    )
    assert document.font_table is not None
    assert document.color_table is not None
    run = _run(document)
    font = document.font_table.fonts[0]
    color = document.color_table.colors[0]
    run.font_resource = font
    run.color_resource = color

    reloaded = CDXMLDocument.from_string(document.to_string())
    restored_run = _run(reloaded)
    assert reloaded.font_table is not None
    assert reloaded.color_table is not None
    assert restored_run.font_id == 5
    assert restored_run.color == 2
    assert restored_run.font_resource is reloaded.font_table.fonts[0]
    assert restored_run.color_resource is reloaded.color_table.colors[0]

    run.font_resource = None
    run.color_resource = None
    assert run.font_id is None
    assert run.color is None


def test_get_or_create_font_refuses_exact_but_ambiguous_local_id() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="4" name="Serif"/>'
        '<font id="4" name="Serif"/></fonttable></CDXML>'
    )

    with pytest.raises(ResourceResolutionError) as caught:
        document.get_or_create_font("Serif")
    assert caught.value.reason == "ambiguous"


def test_get_or_create_font_skips_exact_rows_without_usable_local_ids() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font name="Arial"/></fonttable>'
        '<page id="1"><t id="2"><s/></t></page></CDXML>'
    )
    assert document.font_table is not None
    malformed = document.font_table.fonts[0]
    before = dict(malformed.raw_element.attrib)

    created = document.get_or_create_font("Arial")

    assert created is not malformed
    assert created.id is not None
    assert len(document.font_table.fonts) == 2
    assert dict(malformed.raw_element.attrib) == before
    run = _run(document)
    run.font_resource = created
    assert run.font_resource is created


def test_get_or_create_color_preserves_defaults_and_deduplicates_only_plain_rows() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><t id="2"><s color="2"/><s color="3"/></t></page></CDXML>'
    )
    run2, run3 = _run_at(document, 0), _run_at(document, 1)
    assert run2.color_resource is BuiltinColor.WHITE
    assert run3.color_resource is BuiltinColor.BLACK
    assert document.get_or_create_color(1.0, 1.0, 1.0) is BuiltinColor.WHITE
    assert document.color_table is None

    custom = document.get_or_create_color(0.25, 0.5, 0.75)
    assert isinstance(custom, Color)
    assert document.color_table is not None
    assert len(document.color_table.colors) == 3
    assert document.color_table.colors[0].r == 1.0
    assert document.color_table.colors[1].r == 0.0
    assert run2.color_resource is document.color_table.colors[0]
    assert run3.color_resource is document.color_table.colors[1]
    assert document.get_or_create_color(0.25, 0.5, 0.75) is custom
    assert document.get_or_create_color(1.0, 1.0, 1.0) is document.color_table.colors[0]

    white_table = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="1" g="1" b="1"/></colortable></CDXML>'
    )
    assert white_table.color_table is not None
    assert white_table.get_or_create_color(1.0, 1.0, 1.0) is white_table.color_table.colors[0]

    with_vendor = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="0.25" g="0.5" b="0.75" Vendor="keep"/></colortable></CDXML>'
    )
    assert isinstance(with_vendor.get_or_create_color(0.25, 0.5, 0.75), Color)
    assert with_vendor.color_table is not None
    assert len(with_vendor.color_table.colors) == 2
    assert with_vendor.color_table.colors[0].raw_attributes["Vendor"] == "keep"


def test_color_helper_does_not_deduplicate_rows_with_opaque_content_only() -> None:
    document = CDXMLDocument.from_string(
        "<CDXML><colortable>"
        '<color r="0.1" g="0.2" b="0.3"><v:meta xmlns:v="urn:v"/></color>'
        '<color r="0.2" g="0.3" b="0.4"><!--keep--></color>'
        '<color r="0.3" g="0.4" b="0.5"><?keep value?></color>'
        '<color r="0.4" g="0.5" b="0.6">opaque text</color>'
        "</colortable></CDXML>"
    )
    assert document.color_table is not None
    table = document.color_table
    requests = ((0.1, 0.2, 0.3), (0.2, 0.3, 0.4), (0.3, 0.4, 0.5), (0.4, 0.5, 0.6))

    for request, original in zip(requests, tuple(table.colors), strict=True):
        assert document.get_or_create_color(*request) is not original
    assert len(table.colors) == 8


def test_resource_helpers_validate_inputs_before_mutating_the_tree() -> None:
    document = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    before = document.to_string()

    with pytest.raises(MutationError):
        document.get_or_create_font("invalid\x00name")
    with pytest.raises(MutationError):
        document.get_or_create_color(1.1, 0.0, 0.0)
    assert document.to_string() == before
    assert document.font_table is None
    assert document.color_table is None


def test_validation_categories_keep_positional_severity_compatibility_and_info_bucket() -> None:
    from cdxml_om import ValidationIssue, ValidationReport

    issue = ValidationIssue("code", "message", None, "property", "info")
    report = ValidationReport((issue,))

    assert issue.severity == "info"
    assert issue.category == "schema"
    assert report.infos == (issue,)
    assert report.errors == ()
    assert report.warnings == ()
    assert report.is_valid
