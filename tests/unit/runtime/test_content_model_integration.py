"""Integration of canonical DTD content models with metadata and retained XML."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from lxml import etree
from tests.paths import ROOT
from tools.schema_compiler.ir import ContentModelSpec
from tools.schema_compiler.loader import load_schema
from tools.schema_importer.candidate import ContentModelCandidate
from tools.schema_importer.dtd_importer import import_dtd

from cdxml_om import CDXMLDocument
from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG
from cdxml_om.core.content_model import ContentModel
from cdxml_om.core.errors import MutationError


def _shape(
    node: ContentModelSpec | ContentModel,
) -> tuple[str, str, str | None, tuple[object, ...]]:
    return (
        node.kind,
        node.occurrence,
        node.name,
        tuple(_shape(child) for child in node.children),
    )


def _candidate_shape(node: ContentModelCandidate | None, declaration_type: str) -> object:
    if node is None:
        assert declaration_type == "empty"
        return ("empty", "once", None, ())
    return (
        node.kind,
        node.occurrence,
        node.name,
        tuple(_candidate_shape(child, declaration_type) for child in node.children),
    )


def _content_issues(document: CDXMLDocument) -> set[str]:
    return {
        issue.code
        for issue in document.validate().issues
        if issue.code
        in {
            "invalid-child-order",
            "invalid-child-choice",
            "invalid-content-model",
        }
    }


def test_content_models_match_pinned_dtd_plus_observed_children() -> None:
    schema = load_schema(ROOT)
    declarations = import_dtd("schema/sources/revvity-CDXML.dtd").dtd_elements
    by_tag = {item.xml_name: item for item in declarations}

    assert len(schema.objects) == len(declarations) == 53
    extensions = {
        "marker": ("arrow", "chemdraw13_human_insulin"),
        "plasmidmarker": ("arrow", "chemdraw25_n49"),
        "group": ("b", "chemdraw25_h02"),
    }
    for obj in schema.objects:
        declaration = by_tag[obj.xml_tag]
        assert obj.content_model is not None
        model = declaration.content_model
        if obj.xml_tag in extensions:
            # Keep the complete DTD subtree and add one file-backed alternative.
            tag, source = extensions[obj.xml_tag]
            assert model is not None and (model.kind, model.occurrence) == ("or", "mult")
            assert tag not in declaration.children
            assert any(ref.source == source for ref in obj.provenance)
            child = ContentModelCandidate(kind="element", occurrence="once", name=tag)
            model = replace(model, children=(child, *model.children))
        expected = _candidate_shape(model, declaration.declaration_type)
        assert _shape(obj.content_model) == expected
        runtime_model = OBJECT_METADATA[obj.id].content_model
        assert isinstance(runtime_model, ContentModel)
        assert _shape(runtime_model) == expected


def test_empty_and_required_root_content_validate_completely() -> None:
    empty = CDXMLDocument.from_string("<CDXML/>")
    assert "invalid-content-model" in _content_issues(empty)
    assert any(issue.code == "child-cardinality" for issue in empty.validate().errors)

    complete = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    assert complete.validate().is_valid


def test_root_children_insert_in_dtd_order_and_validate() -> None:
    document = CDXMLDocument.from_string("<CDXML/>")
    root = document.root
    page = root.pages.create()
    fragment = page.fragments.create()
    carbon = fragment.nodes.create(element=6)
    oxygen = fragment.nodes.create(element=8)
    bond = fragment.bonds.create(begin=carbon, end=oxygen, order=1)
    root.template_grids.create()
    root.color_tables.create().colors.create(r=0, g=0, b=0)
    root.font_tables.create().fonts.create(name="Arial")

    assert [child.tag for child in root.raw_element] == [
        "colortable",
        "fonttable",
        "page",
        "templategrid",
    ]
    assert document.pages[0] is page
    assert document.wrap(page.raw_element) is page
    assert document.get(page.id) is page
    assert document.get(carbon.id) is carbon
    assert bond.begin is carbon
    assert document.validate().is_valid

    reloaded = CDXMLDocument.from_string(document.to_string())
    reloaded_bond = reloaded.pages[0].fragments[0].bonds[0]
    assert reloaded_bond.begin is reloaded.pages[0].fragments[0].nodes[0]
    assert reloaded.validate().is_valid


def test_validation_reports_child_order_and_known_illegal_child_choice() -> None:
    wrong_order = CDXMLDocument.from_string(
        '<CDXML><page id="1"/><fonttable><font id="1" name="Arial"/></fonttable></CDXML>'
    )
    before_order = etree.tostring(wrong_order.tree)
    order_report = wrong_order.validate()
    assert any(issue.code == "invalid-child-order" for issue in order_report.errors)
    assert etree.tostring(wrong_order.tree) == before_order

    wrong_choice = CDXMLDocument.from_string('<CDXML><n id="1"/></CDXML>')
    before_choice = etree.tostring(wrong_choice.tree)
    choice_report = wrong_choice.validate()
    assert any(issue.code == "invalid-child-choice" for issue in choice_report.errors)
    assert etree.tostring(wrong_choice.tree) == before_choice


def test_mixed_text_and_source_known_unmodeled_bracket_remain_valid() -> None:
    text_run = CDXMLDocument.from_string(
        '<CDXML><page id="1"><t id="2"><s>body</s></t></page></CDXML>'
    )
    assert not _content_issues(text_run)

    direct_text = CDXMLDocument.from_string(
        '<CDXML><page id="1"><t id="2">direct<s>body</s></t></page></CDXML>'
    )
    assert "invalid-child-choice" in _content_issues(direct_text)

    spectrum = CDXMLDocument.from_string(
        '<CDXML><page id="1"><spectrum id="2">400 0.2 500 0.5</spectrum></page></CDXML>'
    )
    assert not _content_issues(spectrum)

    bracket = CDXMLDocument.from_string(
        '<CDXML><page id="1"><altgroup id="2"><bracket/></altgroup></page></CDXML>'
    )
    assert "bracket" not in OBJECT_BY_XML_TAG
    assert "invalid-content-model" not in _content_issues(bracket)
    assert "invalid-child-choice" not in _content_issues(bracket)


def test_typed_creation_places_bracket_attachments_before_existing_groups() -> None:
    document = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    outer = document.pages[0].bracketed_groups.create()
    nested = outer.bracketed_groups.create()
    outer.bracket_attachments.create()
    nested.bracket_attachments.create()

    assert [child.tag for child in outer.raw_element] == ["bracketattachment", "bracketedgroup"]
    assert [child.tag for child in nested.raw_element] == ["bracketattachment"]
    assert document.validate().is_valid


def test_impossible_create_leaves_dom_and_id_allocator_unchanged() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="10"/><fonttable><font id="1" name="Arial"/></fonttable></CDXML>'
    )
    root = document.root
    before = etree.tostring(root.raw_element)

    with pytest.raises(MutationError, match="DTD content model"):
        root.pages.create()

    assert etree.tostring(root.raw_element) == before
    root.raw_element.remove(root.raw_element[-1])
    document.reindex()
    assert root.pages.create(id=11).id == 11


def test_unknown_extensions_comments_and_tails_survive_ordered_creation() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><!--keep--><?keep inside?><x:extension xmlns:x="urn:vendor"/> \n '
        '<page id="1"/></CDXML>'
    )
    root = document.root.raw_element
    original = tuple(root)
    original_tails = tuple(child.tail for child in original)

    font_table = document.root.font_tables.create()
    font_table.fonts.create(name="Arial")

    assert tuple(child for child in root if child is not font_table.raw_element) == original
    assert tuple(child.tail for child in original) == original_tails
    assert root[0].tag is etree.Comment
    assert root[1].tag is etree.ProcessingInstruction
    assert root[2].tag == "{urn:vendor}extension"
    assert [child.tag for child in root if isinstance(child.tag, str)] == [
        "{urn:vendor}extension",
        "fonttable",
        "page",
    ]
    assert document.validate().is_valid
    reloaded = CDXMLDocument.from_string(document.to_string())
    assert [child.tag for child in reloaded.root.raw_element if isinstance(child.tag, str)] == [
        "{urn:vendor}extension",
        "fonttable",
        "page",
    ]
    assert reloaded.validate().is_valid


@pytest.mark.parametrize(
    "source",
    [
        '<CDXML><!--keep-->significant<page id="1"/></CDXML>',
        '<CDXML><x:extension xmlns:x="urn:vendor"/>significant<page id="1"/></CDXML>',
    ],
)
def test_significant_comment_and_extension_tails_are_reported_without_repair(
    source: str,
) -> None:
    document = CDXMLDocument.from_string(source)
    before = etree.tostring(document.tree)

    report = document.validate()

    assert any(issue.code == "invalid-child-choice" for issue in report.errors)
    assert etree.tostring(document.tree) == before


def test_developer_ir_content_model_is_optional_for_older_schemas(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "objects.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["objects"][0].pop("content_model")
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    assert load_schema(tmp_path).objects[0].content_model is None
