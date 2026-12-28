"""Keep the bilingual documentation navigable and its examples executable."""

from __future__ import annotations

import ast
import json
import re
import tomllib
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import cast
from urllib.parse import unquote, urlsplit

import pytest
from tests.paths import ROOT

from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
INLINE_CODE_SPAN_RE = re.compile(r"(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)", re.DOTALL)
LINK_RE = re.compile(
    r"!?\[(?P<label>(?:`+[^`]*`+|\\.|[^\]])+)\]"
    r"\(\s*(?P<destination><[^>]+>|(?:\\.|[^()\s])+)(?:\s+(?P<quote>['\"]).*?(?P=quote))?\s*\)"
)
TABLE_MARKUP_RE = re.compile(r"`([^`]*)`|\[([^\]]+)\]\([^)]*\)|<[^>]+>")

PAGE_PAIRS = (
    ("README.md", "README.zh-CN.md"),
    ("docs/index.md", "docs/zh-CN/index.md"),
    ("docs/architecture.md", "docs/zh-CN/architecture.md"),
    ("docs/schema.md", "docs/zh-CN/schema.md"),
    ("docs/compatibility.md", "docs/zh-CN/compatibility.md"),
    ("docs/coverage.md", "docs/zh-CN/coverage.md"),
    ("docs/ingestion.md", "docs/zh-CN/ingestion.md"),
    ("docs/specification-baseline.md", "docs/zh-CN/specification-baseline.md"),
    ("docs/feature-support.md", "docs/zh-CN/feature-support.md"),
    ("docs/feature-tests.md", "docs/zh-CN/feature-tests.md"),
    ("docs/api-naming.md", "docs/zh-CN/api-naming.md"),
    ("docs/performance.md", "docs/zh-CN/performance.md"),
    ("docs/chemdraw-corpus.md", "docs/zh-CN/chemdraw-corpus.md"),
    ("docs/xml-fidelity.md", "docs/zh-CN/xml-fidelity.md"),
    ("docs/schema-maintenance.md", "docs/zh-CN/schema-maintenance.md"),
    ("docs/release-audit.md", "docs/zh-CN/release-audit.md"),
    ("docs/user-guide.md", "docs/zh-CN/user-guide.md"),
    ("docs/layout.md", "docs/zh-CN/layout.md"),
    ("docs/geometry.md", "docs/zh-CN/geometry.md"),
    ("docs/canvas.md", "docs/zh-CN/canvas.md"),
    ("docs/stylesheets.md", "docs/zh-CN/stylesheets.md"),
    ("docs/chemistry.md", "docs/zh-CN/chemistry.md"),
    ("docs/stereochemistry.md", "docs/zh-CN/stereochemistry.md"),
    ("docs/cleanup.md", "docs/zh-CN/cleanup.md"),
    ("docs/examples.md", "docs/zh-CN/examples.md"),
    ("docs/roadmap.md", "docs/zh-CN/roadmap.md"),
    ("docs/releasing.md", "docs/zh-CN/releasing.md"),
    ("docs/svg.md", "docs/zh-CN/svg.md"),
    ("docs/svg-coverage.md", "docs/zh-CN/svg-coverage.md"),
    ("docs/developer-guide.md", "docs/zh-CN/developer-guide.md"),
    ("docs/rdkit-differential.md", "docs/zh-CN/rdkit-differential.md"),
    (
        "docs/adr/0001-conservative-reference-and-content-boundaries.md",
        "docs/zh-CN/adr/0001-conservative-reference-and-content-boundaries.md",
    ),
    (
        "docs/adr/0002-semantic-static-metadata.md",
        "docs/zh-CN/adr/0002-semantic-static-metadata.md",
    ),
)


def _markdown_files() -> tuple[Path, ...]:
    files = [ROOT / "README.md", ROOT / "README.zh-CN.md", ROOT / "CHANGELOG.md"]
    files.extend((ROOT / "docs").rglob("*.md"))
    files.extend((ROOT / "examples").rglob("*.md"))
    return tuple(sorted(set(files)))


def _fenced_blocks(markdown: str) -> list[tuple[str, str]]:
    """Return language/content pairs for fenced blocks, supporting backticks and tildes."""
    lines = markdown.splitlines()
    blocks: list[tuple[str, str]] = []
    index = 0
    while index < len(lines):
        opening = FENCE_RE.match(lines[index])
        if opening is None:
            index += 1
            continue

        fence = opening.group(1)
        language = (
            opening.group(2).strip().split(maxsplit=1)[0].lower()
            if opening.group(2).strip()
            else ""
        )
        content: list[str] = []
        index += 1
        while index < len(lines):
            closing = re.match(r"^\s*(`+|~+)\s*$", lines[index])
            if (
                closing is not None
                and closing.group(1)[0] == fence[0]
                and len(closing.group(1)) >= len(fence)
            ):
                blocks.append((language, "\n".join(content)))
                index += 1
                break
            content.append(lines[index])
            index += 1
        else:
            raise AssertionError("unclosed fenced code block in Markdown")
    return blocks


def _without_fences(markdown: str) -> str:
    lines = markdown.splitlines()
    visible: list[str] = []
    index = 0
    while index < len(lines):
        opening = FENCE_RE.match(lines[index])
        if opening is None:
            visible.append(lines[index])
            index += 1
            continue
        fence = opening.group(1)
        index += 1
        while index < len(lines):
            closing = re.match(r"^\s*(`+|~+)\s*$", lines[index])
            if (
                closing is not None
                and closing.group(1)[0] == fence[0]
                and len(closing.group(1)) >= len(fence)
            ):
                index += 1
                break
            index += 1
        else:
            raise AssertionError("unclosed fenced code block in Markdown")
    return "\n".join(visible)


def _local_destinations(
    markdown_path: Path, markdown: str
) -> Iterator[tuple[str, Path | None, str]]:
    visible = _without_fences(markdown)
    code_spans = [match.span() for match in INLINE_CODE_SPAN_RE.finditer(visible)]
    for match in LINK_RE.finditer(visible):
        if any(start <= match.start() < end for start, end in code_spans):
            continue
        destination = match.group("destination")
        if destination.startswith("<") and destination.endswith(">"):
            destination = destination[1:-1]
        destination = destination.replace(r"\(", "(").replace(r"\)", ")")
        parsed = urlsplit(destination)
        if parsed.scheme or parsed.netloc:
            continue
        path_text = unquote(parsed.path)
        target = None
        if path_text:
            base = ROOT if path_text.startswith("/") else markdown_path.parent
            target = (base / path_text.lstrip("/")).resolve()
        label = match.group("label").replace("`", "")
        yield label, target, unquote(parsed.fragment)


def _markdown_links(markdown_path: Path, markdown: str) -> list[tuple[str, Path]]:
    return [
        (label, target)
        for label, target, _ in _local_destinations(markdown_path, markdown)
        if target is not None
    ]


@cache
def _heading_ids(path: Path) -> set[str]:
    """Match the heading forms used in our Markdown, including repeated titles."""
    visible = _without_fences(path.read_text(encoding="utf-8"))
    headings: set[str] = set()
    for title in re.findall(r"^#{1,6} +(.+)$", visible, flags=re.MULTILINE):
        plain = LINK_RE.sub(r"\g<label>", title.strip()).lower()
        slug = re.sub(r"[^\w -]", "", plain).replace(" ", "-")
        unique = slug
        suffix = 0
        while unique in headings:
            suffix += 1
            unique = f"{slug}-{suffix}"
        headings.add(unique)
    return headings


def _link_paths(markdown_path: Path, markdown: str) -> set[Path]:
    return {target for _, target in _markdown_links(markdown_path, markdown)}


def _plain_table_cell(cell: str) -> str:
    def replace_markup(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        if match.group(2) is not None:
            return match.group(2)
        return match.group(0)[1:-1]

    return TABLE_MARKUP_RE.sub(replace_markup, cell).strip()


def _feature_table(markdown: str) -> dict[str, str]:
    lines = markdown.splitlines()
    rows: dict[str, str] = {}
    found_table = False
    for index, line in enumerate(lines[:-1]):
        header = [_plain_table_cell(cell).casefold() for cell in line.strip().strip("|").split("|")]
        if len(header) < 2 or tuple(header[:2]) not in {
            ("xml tag", "public model"),
            ("xml 标签", "公开模型"),
        }:
            continue
        found_table = True
        for row in lines[index + 2 :]:
            if not row.strip().startswith("|"):
                break
            cells = [_plain_table_cell(cell) for cell in row.strip().strip("|").split("|")]
            if len(cells) < 2 or all(set(cell.replace(":", "")) <= {"-", " "} for cell in cells):
                continue
            tag, model = cells[:2]
            if tag and model:
                assert tag not in rows, f"duplicate XML tag {tag!r} in feature table"
                rows[tag] = model
    assert found_table, "feature-support page must contain an XML tag / Public model table"
    return rows


def _table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_table_separator(cells: list[str]) -> bool:
    return bool(cells) and all(set(cell.replace(":", "")) <= {"-", " "} for cell in cells)


def _feature_id(label: str, prefix: str) -> str | None:
    match = re.search(rf"{re.escape(prefix)}:[^\]\s]+", label)
    return match.group(0) if match is not None else None


def _test_source_path(nodeid: str) -> Path:
    module = nodeid.split("::", maxsplit=1)[0]
    return (ROOT / module).resolve()


def _nodeid_function(nodeid: str) -> str:
    assert "::" in nodeid, f"invalid pytest node ID {nodeid!r}"
    return nodeid.split("::", maxsplit=1)[1].split("[", maxsplit=1)[0]


def _test_function_names(relative: str) -> set[str]:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _json_catalog(relative: str) -> dict[str, object]:
    data = json.loads((ROOT / relative).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return cast(dict[str, object], data)


def _catalog_records(relative: str, key: str) -> list[dict[str, object]]:
    rows = _json_catalog(relative).get(key)
    assert isinstance(rows, list), f"{relative} has no {key!r} array"
    result: list[dict[str, object]] = []
    for row in cast(list[object], rows):
        assert isinstance(row, dict)
        result.append(cast(dict[str, object], row))
    return result


def _catalog_string(row: dict[str, object], key: str) -> str:
    value = row.get(key)
    assert isinstance(value, str), f"catalog entry has no string {key!r}"
    return value


def _nested_catalog_string(row: dict[str, object], parent: str, key: str) -> str:
    nested = row.get(parent)
    assert isinstance(nested, dict), f"catalog entry has no {parent!r} object"
    return _catalog_string(cast(dict[str, object], nested), key)


def _element_test_references(relative: str) -> dict[str, tuple[str, str, Path]]:
    markdown_path = ROOT / relative
    markdown = markdown_path.read_text(encoding="utf-8")
    lines = markdown.splitlines()
    result: dict[str, tuple[str, str, Path]] = {}
    for index, line in enumerate(lines[:-1]):
        header = [_plain_table_cell(cell).casefold() for cell in _table_cells(line)]
        if len(header) < 3 or tuple(header[:2]) not in {
            ("xml tag", "public model"),
            ("xml 标签", "公开模型"),
        }:
            continue
        for row in lines[index + 2 :]:
            if not row.strip().startswith("|"):
                break
            cells = _table_cells(row)
            if _is_table_separator(cells) or len(cells) < 3:
                continue
            tag, model = (_plain_table_cell(cell) for cell in cells[:2])
            references = [
                (label, target)
                for label, target in _markdown_links(markdown_path, row)
                if _feature_id(label, "feature-element") is not None
            ]
            assert len(references) == 1, (
                f"{relative} element row {tag!r} needs one feature test link"
            )
            label, target = references[0]
            assert tag not in result, f"duplicate element test reference for {tag!r} in {relative}"
            result[tag] = (model, label, target)
    assert result, f"{relative} has no element test references"
    return result


def _sdk_test_references(relative: str) -> dict[str, tuple[str, str, str, Path]]:
    markdown_path = ROOT / relative
    result: dict[str, tuple[str, str, str, Path]] = {}
    for line in markdown_path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        links = [
            (label, target)
            for label, target in _markdown_links(markdown_path, line)
            if _feature_id(label, "feature-sdk") is not None
        ]
        if not links:
            continue
        cells = _table_cells(line)
        assert len(cells) >= 3
        assert len(links) == 1, f"{relative} SDK row must link one typed feature case"
        label, target = links[0]
        case_id = _feature_id(label, "feature-sdk")
        assert case_id is not None
        assert case_id not in result, f"duplicate SDK feature reference {case_id!r} in {relative}"
        result[case_id] = (
            _plain_table_cell(cells[0]),
            _plain_table_cell(cells[1]),
            label,
            target,
        )
    assert result, f"{relative} has no SDK feature references"
    return result


def _character_data_references(relative: str) -> dict[str, tuple[str, Path, Path | None]]:
    markdown_path = ROOT / relative
    result: dict[str, tuple[str, Path, Path | None]] = {}
    for line in markdown_path.read_text(encoding="utf-8").splitlines():
        if "feature-character:" not in line:
            continue
        links = _markdown_links(markdown_path, line)
        function_targets = [
            target
            for label, target in links
            if label == "test_character_data_parse_read_mutate_serialize_reload"
        ]
        for label, target in links:
            case_id = _feature_id(label, "feature-character")
            if case_id is None:
                continue
            assert case_id not in result, (
                f"duplicate character-data reference {case_id!r} in {relative}"
            )
            result[case_id] = (
                label,
                target,
                function_targets[0] if len(function_targets) == 1 else None,
            )
    assert result, f"{relative} has no PCDATA references"
    return result


def _appendix_case_references(relative: str) -> dict[tuple[str, str], tuple[str, Path]]:
    markdown_path = ROOT / relative
    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    owner: str | None = None
    result: dict[tuple[str, str], tuple[str, Path]] = {}
    for line in lines:
        if line.startswith("### XML owner:"):
            owner = line.split(":", maxsplit=1)[1].strip().strip(chr(96))
        elif line.startswith("### XML 所属标签："):
            owner = line.split("：", maxsplit=1)[1].strip().strip(chr(96))
        if owner is None or not line.strip().startswith("|"):
            continue
        cells = _table_cells(line)
        if len(cells) < 2 or _is_table_separator(cells):
            continue
        header = [_plain_table_cell(cell).casefold() for cell in cells[:2]]
        if header in (
            ["xml attribute", "feature id / test source"],
            ["xml 属性", "特性 id / 测试源码"],
        ):
            continue
        attribute = _plain_table_cell(cells[0])
        references = [
            (label, target)
            for label, target in _markdown_links(markdown_path, line)
            if _feature_id(label, "feature") is not None
        ]
        if not references:
            continue
        assert len(references) == 1, f"{relative} DTD row needs one feature ID link"
        label, target = references[0]
        case_id = _feature_id(label, "feature")
        assert case_id is not None
        key = (owner, attribute)
        assert key not in result, f"duplicate DTD feature reference {key!r} in {relative}"
        result[key] = (case_id, target)
    assert result, f"{relative} has no DTD attribute feature index"
    return result


def test_all_local_markdown_links_resolve() -> None:
    markdown_files = _markdown_files()
    assert markdown_files
    missing_pages = [
        path.relative_to(ROOT).as_posix() for path in markdown_files if not path.is_file()
    ]
    assert not missing_pages, f"missing documentation pages: {missing_pages}"

    broken: list[str] = []
    for path in markdown_files:
        for _, linked, fragment in _local_destinations(path, path.read_text(encoding="utf-8")):
            target = linked or path
            if not target.exists():
                broken.append(f"{path.relative_to(ROOT)} -> {target}")
            elif fragment and target.suffix == ".md" and fragment not in _heading_ids(target):
                broken.append(f"{path.relative_to(ROOT)} -> {target.relative_to(ROOT)}#{fragment}")
    assert not broken, "broken local Markdown links:\n" + "\n".join(broken)


def test_project_author_matches_the_documentation_entry_points() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    (author,) = metadata["authors"]
    for filename in ("README.md", "README.zh-CN.md", "docs/index.md", "docs/zh-CN/index.md"):
        markdown = (ROOT / filename).read_text(encoding="utf-8")
        assert author["name"] in markdown
        assert f"mailto:{author['email']}" in markdown


def test_guide_images_have_captions_and_match_between_languages() -> None:
    images: dict[str, list[str]] = {}
    for page in _markdown_files():
        relative = page.relative_to(ROOT).as_posix()
        images[relative] = []
        visible = _without_fences(page.read_text(encoding="utf-8"))
        for alt, source in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", visible):
            if urlsplit(source).scheme:
                continue
            assert alt.strip(), relative
            path = (page.parent / source).resolve()
            assert path.is_file(), (relative, source)
            images[relative].append(path.relative_to(ROOT).as_posix())

    for english, chinese in PAGE_PAIRS:
        localized = [p.replace("/guide/en/", "/guide/zh/") for p in images[english]]
        assert localized == images[chinese], english
    used = {path for paths in images.values() for path in paths}
    for path in (ROOT / "docs/assets").rglob("*.svg"):
        assert path.relative_to(ROOT).as_posix() in used, path


def test_bilingual_selectors_and_navigation_are_bidirectional() -> None:
    page_text = {
        ROOT / relative: (ROOT / relative).read_text(encoding="utf-8")
        for pair in PAGE_PAIRS
        for relative in pair
    }
    for english, chinese in PAGE_PAIRS:
        english_path = ROOT / english
        chinese_path = ROOT / chinese
        assert chinese_path.resolve() in _link_paths(english_path, page_text[english_path]), english
        assert english_path.resolve() in _link_paths(chinese_path, page_text[chinese_path]), chinese

    english_index = _link_paths(ROOT / "docs/index.md", page_text[ROOT / "docs/index.md"])
    chinese_index = _link_paths(
        ROOT / "docs/zh-CN/index.md", page_text[ROOT / "docs/zh-CN/index.md"]
    )
    for english, chinese in PAGE_PAIRS[2:]:
        if english.endswith("/index.md"):
            continue
        assert (ROOT / english).resolve() in english_index, f"English navigation omits {english}"
        assert (ROOT / chinese).resolve() in chinese_index, f"Chinese navigation omits {chinese}"


@pytest.mark.parametrize("relative", ("docs/feature-support.md", "docs/zh-CN/feature-support.md"))
def test_feature_support_table_matches_generated_tag_model_registry(relative: str) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    actual = _feature_table(markdown)
    expected = {tag: model.__name__ for tag, model in OBJECT_BY_XML_TAG.items()}
    assert len(expected) == 53
    assert len(actual) == len(expected), (
        f"{relative} lists {len(actual)} rows; expected {len(expected)}"
    )
    assert actual == expected


def test_bilingual_element_rows_link_the_catalog_lifecycle_cases() -> None:
    catalog_rows = _catalog_records("tests/coverage/feature_cases.json", "element_cases")
    assert len(catalog_rows) == len(OBJECT_BY_XML_TAG) == 53
    expected_models = {tag: model.__name__ for tag, model in OBJECT_BY_XML_TAG.items()}
    expected: dict[str, tuple[str, str, str]] = {}
    for row in catalog_rows:
        tag = _catalog_string(row, "xml_name")
        case_id = _catalog_string(row, "case_id")
        nodeid = _catalog_string(row, "pytest_nodeid")
        model = _catalog_string(row, "expected_model")
        assert case_id == f"feature-element:{tag}"
        assert model == expected_models[tag]
        function = _nodeid_function(nodeid)
        expected_function = (
            "test_root_creation_mutation_round_trip"
            if tag == "CDXML"
            else "test_element_create_remove_round_trip"
        )
        assert function == expected_function
        assert nodeid == (
            f"tests/coverage/test_full_schema_feature_evidence.py::{function}[{case_id}]"
        )
        expected[tag] = (case_id, function, nodeid)

    source_functions = _test_function_names("tests/coverage/test_full_schema_feature_evidence.py")
    actual_by_language: list[dict[str, tuple[str, Path]]] = []
    for relative in ("docs/feature-support.md", "docs/zh-CN/feature-support.md"):
        markdown = (ROOT / relative).read_text(encoding="utf-8")
        assert "test_element_create_remove_round_trip[feature-element:<tag>]" in markdown
        assert "test_root_creation_mutation_round_trip[feature-element:CDXML]" in markdown
        refs = _element_test_references(relative)
        assert set(refs) == set(expected)
        actual: dict[str, tuple[str, Path]] = {}
        for tag, (model, label, target) in refs.items():
            case_id = _feature_id(label, "feature-element")
            assert case_id is not None
            expected_case_id, function, nodeid = expected[tag]
            assert model == expected_models[tag]
            assert case_id == expected_case_id
            assert label in {case_id, f"{function}[{case_id}]"}
            assert target == _test_source_path(nodeid)
            assert function in source_functions
            actual[tag] = (case_id, target)
        actual_by_language.append(actual)
    assert actual_by_language[0] == actual_by_language[1]


def test_bilingual_sdk_rows_link_all_typed_extension_cases() -> None:
    catalog_rows = _catalog_records("tests/coverage/sdk_extension_cases.json", "cases")
    expected: dict[str, tuple[str, str, str, str]] = {}
    for row in catalog_rows:
        case_id = _catalog_string(row, "case_id")
        owner = _catalog_string(row, "owner_tag")
        attribute = _catalog_string(row, "xml_attribute")
        nodeid = _nested_catalog_string(row, "typed_recipe", "pytest_nodeid")
        function = _nodeid_function(nodeid)
        assert row.get("typed_status") == "typed"
        assert case_id == f"feature-sdk:{owner}@{attribute}"
        assert function == "test_sdk_extension_typed_mutation_roundtrip"
        assert nodeid == (
            f"tests/coverage/test_sdk_extension_feature_evidence.py::{function}[{case_id}]"
        )
        assert case_id not in expected
        expected[case_id] = (owner, attribute, function, nodeid)
    assert len(expected) == 23

    source_functions = _test_function_names("tests/coverage/test_sdk_extension_feature_evidence.py")
    actual_by_language: list[dict[str, tuple[str, str, Path]]] = []
    for relative in ("docs/feature-support.md", "docs/zh-CN/feature-support.md"):
        markdown = (ROOT / relative).read_text(encoding="utf-8")
        assert "test_sdk_extension_typed_mutation_roundtrip" in markdown
        refs = _sdk_test_references(relative)
        assert set(refs) == set(expected)
        actual: dict[str, tuple[str, str, Path]] = {}
        for case_id, (owner, attribute, label, target) in refs.items():
            expected_owner, expected_attribute, function, nodeid = expected[case_id]
            assert (owner, attribute) == (expected_owner, expected_attribute)
            assert label in {case_id, f"{function}[{case_id}]"}
            assert target == _test_source_path(nodeid)
            assert function in source_functions
            actual[case_id] = (owner, attribute, target)
        actual_by_language.append(actual)
    assert actual_by_language[0] == actual_by_language[1]


def test_bilingual_pcdata_rows_link_both_typed_roundtrip_cases() -> None:
    catalog_rows = _catalog_records("tests/coverage/feature_cases.json", "character_data_cases")
    expected: dict[str, tuple[str, str, str]] = {}
    for row in catalog_rows:
        tag = _catalog_string(row, "xml_name")
        case_id = _catalog_string(row, "case_id")
        nodeid = _catalog_string(row, "pytest_nodeid")
        function = _nodeid_function(nodeid)
        assert case_id == f"feature-character:{tag}"
        assert function == "test_character_data_parse_read_mutate_serialize_reload"
        assert nodeid == (
            f"tests/coverage/test_full_schema_feature_evidence.py::{function}[{case_id}]"
        )
        expected[case_id] = (tag, function, nodeid)
    assert set(expected) == {"feature-character:s", "feature-character:spectrum"}

    source_functions = _test_function_names("tests/coverage/test_full_schema_feature_evidence.py")
    actual_by_language: list[dict[str, tuple[str, Path]]] = []
    for relative in ("docs/feature-support.md", "docs/zh-CN/feature-support.md"):
        refs = _character_data_references(relative)
        assert set(refs) == set(expected)
        actual: dict[str, tuple[str, Path]] = {}
        for case_id, (label, target, function_target) in refs.items():
            _, function, nodeid = expected[case_id]
            assert label == case_id
            assert target == _test_source_path(nodeid)
            assert function_target == _test_source_path(nodeid)
            assert function in source_functions
            actual[case_id] = (label, target)
        actual_by_language.append(actual)
    assert actual_by_language[0] == actual_by_language[1]


def test_bilingual_attribute_test_indexes_match_all_762_catalog_cases() -> None:
    catalog_rows = _catalog_records("tests/coverage/feature_cases.json", "cases")
    assert len(catalog_rows) == 762
    expected: dict[tuple[str, str], tuple[str, str]] = {}
    nodeids_by_case_id: dict[str, str] = {}
    for row in catalog_rows:
        owner = _catalog_string(row, "owner_tag")
        attribute = _catalog_string(row, "xml_attribute")
        case_id = _catalog_string(row, "case_id")
        nodeid = _catalog_string(row, "pytest_nodeid")
        function = _nodeid_function(nodeid)
        key = (owner, attribute)
        assert case_id == f"feature:{owner}@{attribute}"
        assert function == "test_mapped_pair_parse_read_mutate_serialize_reload"
        assert nodeid == (
            f"tests/coverage/test_full_schema_feature_evidence.py::{function}[{case_id}]"
        )
        assert key not in expected
        expected[key] = (case_id, nodeid)
        nodeids_by_case_id[case_id] = nodeid
    assert len(expected) == 762

    source_functions = _test_function_names("tests/coverage/test_full_schema_feature_evidence.py")
    function = "test_mapped_pair_parse_read_mutate_serialize_reload"
    assert function in source_functions
    sample_nodeid = nodeids_by_case_id["feature:n@Element"]
    actual_by_language: list[dict[tuple[str, str], tuple[str, Path]]] = []
    for relative in ("docs/feature-tests.md", "docs/zh-CN/feature-tests.md"):
        path = ROOT / relative
        markdown = path.read_text(encoding="utf-8")
        assert markdown.endswith("\n")
        assert not markdown.endswith("\n\n"), f"{relative} has a blank line at EOF"
        assert f"{function}[<feature-case-id>]" in markdown
        assert sample_nodeid in markdown
        refs = _appendix_case_references(relative)
        assert set(refs) == set(expected), f"{relative} owner/attribute cases differ from catalog"
        actual: dict[tuple[str, str], tuple[str, Path]] = {}
        for key, (case_id, target) in refs.items():
            expected_case_id, nodeid = expected[key]
            assert case_id == expected_case_id
            assert target == _test_source_path(nodeid)
            actual[key] = (case_id, target)
        actual_by_language.append(actual)
    assert actual_by_language[0] == actual_by_language[1]


def test_schema_override_guide_describes_existing_reviewed_overrides() -> None:
    guide = (ROOT / "schema/overrides/README.md").read_text(encoding="utf-8")
    overrides = (ROOT / "schema/overrides/full_schema.yaml").read_text(encoding="utf-8")
    assert "No overrides are currently defined" not in guide
    for section in (
        "object_models:",
        "reference_targets:",
        "property_type_families:",
        "sdk_property_conflicts:",
        "source_anomalies:",
    ):
        assert section in overrides
        assert section.removesuffix(":") in guide
    assert guide.endswith("\n")
    assert not guide.endswith("\n\n")


def test_coverage_docs_state_scope_counts_and_application_boundary() -> None:
    english = (ROOT / "docs/coverage.md").read_text(encoding="utf-8")
    chinese = (ROOT / "docs/zh-CN/coverage.md").read_text(encoding="utf-8")
    for count in (53, 762, 2, 20, 23, 3):
        assert re.search(rf"(?<!\d){count}(?!\d)", english), f"English coverage doc omits {count}"
        assert re.search(rf"(?<!\d){count}(?!\d)", chinese), f"Chinese coverage doc omits {count}"

    assert re.search(
        r"ChemDraw.{0,140}(?:not|no|separate|unverified|\b0\b)", english, re.I | re.S
    ) or re.search(r"(?:not|no|separate|unverified).{0,140}ChemDraw", english, re.I | re.S), (
        "English coverage text must distinguish mapper evidence from ChemDraw verification"
    )
    assert "ChemDraw" in chinese
    assert re.search(
        r"ChemDraw.{0,100}(?:不代表|不等于|未验证|并非|尚未|\b0\b)", chinese, re.S
    ) or re.search(r"(?:不代表|不等于|未验证|并非|尚未).{0,100}ChemDraw", chinese, re.S), (
        "Chinese coverage text must distinguish mapper evidence from ChemDraw verification"
    )


def test_bilingual_readme_runs_the_same_canvas_examples() -> None:
    def examples(page: str) -> list[str]:
        markdown = (ROOT / page).read_text(encoding="utf-8")
        return [
            ast.dump(ast.parse(code)) for lang, code in _fenced_blocks(markdown) if lang == "python"
        ]

    english = examples("README.md")
    assert english and english == examples("README.zh-CN.md")


def _check_picture(name: str, svg: str) -> None:
    from tools.svg_compare import documentation_svg

    preview = (ROOT / "docs/assets" / f"{name}.svg").read_text(encoding="utf-8")
    raw = preview.replace(' style="background:white"', "", 1)
    assert documentation_svg(raw) == documentation_svg(svg), name


@pytest.mark.parametrize("relative", ("README.md", "README.zh-CN.md"))
def test_readme_draws_and_reopens_a_profile_in_millimeters(
    relative: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools.svg_compare import svg_without_cdxml_ids

    from cdxml_om.canvas import Canvas, EnergyProfile

    monkeypatch.chdir(tmp_path)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    draw, edit, *_ = (code for language, code in _fenced_blocks(markdown) if language == "python")
    exec(compile(draw, relative, "exec"), {})
    original = Path("profile.cdxml").read_bytes()
    exec(compile(edit, relative, "exec"), {})
    assert Path("profile.cdxml").read_bytes() == original
    for name, x in (("profile", 60), ("edited", 65)):
        board = Canvas.from_file(f"{name}.cdxml", unit="mm")
        assert board.to_document().validate().is_valid
        (profile,) = board.find(EnergyProfile)
        start, peak, end = profile.paths[0].levels
        assert start.position == pytest.approx((15, 30))
        assert peak.position == pytest.approx((x, 12))
        assert peak.children[0].page_position == pytest.approx((x, 9))
        assert end.position == pytest.approx((105, 40))
        svg = Path(f"{name}.svg").read_text(encoding="utf-8")
        assert "TS  +18.0" in svg
        _check_picture(name, svg)
        assert svg_without_cdxml_ids(svg) == svg_without_cdxml_ids(board.to_svg())


@pytest.mark.parametrize("relative", ("docs/svg.md", "docs/zh-CN/svg.md"))
def test_svg_guide_reopens_a_canvas_bond_and_checks_both_renders(
    relative: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools.svg_compare import svg_without_cdxml_ids

    from cdxml_om import CDXMLDocument, Point2D

    monkeypatch.chdir(tmp_path)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    (example,) = (
        code
        for lang, code in _fenced_blocks(markdown)
        if lang == "python" and 'drawing.save("carbonyl.svg")' in code
    )
    scope: dict[str, str] = {}
    exec(compile(example, relative, "exec"), scope)
    document = CDXMLDocument.from_file("carbonyl.cdxml")
    assert document.validate().is_valid
    (fragment,) = document.pages[0].fragments
    carbon, oxygen = fragment.nodes
    (bond,) = fragment.bonds
    assert bond.begin is carbon and bond.end is oxygen
    assert (carbon.element, oxygen.element, bond.order.value) == (6, 8, 2)
    assert (carbon.position, oxygen.position) == (Point2D(20, 20), Point2D(60, 36))
    saved = Path("carbonyl.svg").read_text(encoding="utf-8")
    assert saved == scope["second"]
    assert svg_without_cdxml_ids(saved) == svg_without_cdxml_ids(
        document.to_svg(strict=True, frame="page", padding=0)
    )
    for key, name in (("first", "carbonyl"), ("second", "carbonyl-moved")):
        _check_picture(name, scope[key])


@pytest.mark.parametrize("relative", ("docs/geometry.md", "docs/zh-CN/geometry.md"))
def test_geometry_guide_groups_transforms_and_reopens(relative: str, tmp_path: Path, monkeypatch):
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    scope: dict[str, object] = {}
    monkeypatch.chdir(tmp_path)
    for language, code in _fenced_blocks(markdown):
        if language == "python":
            exec(compile(code, relative, "exec"), scope)
    assert (tmp_path / "grouped.cdxml").is_file()
    assert (tmp_path / "grouped.svg").read_text(encoding="utf-8").startswith("<svg")
    assert "restored" in scope


@pytest.mark.parametrize("relative", ("docs/canvas.md", "docs/zh-CN/canvas.md"))
def test_canvas_guide_executes_from_blank_page(relative: str, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    scope: dict[str, object] = {}
    for language, code in _fenced_blocks((ROOT / relative).read_text(encoding="utf-8")):
        if language == "python":
            exec(compile(code, relative, "exec"), scope)
    from cdxml_om import CDXMLDocument

    doc = CDXMLDocument.from_file(tmp_path / "profile.cdxml")
    assert not doc.validate().issues
    assert doc.to_svg(strict=True, padding=0) == (tmp_path / "profile.svg").read_text("utf-8")
    _check_picture("guide/peak-65", (tmp_path / "profile.svg").read_text("utf-8"))
    _check_picture("guide/peak-70", (tmp_path / "edited.svg").read_text("utf-8"))


@pytest.mark.parametrize("relative", ("docs/stylesheets.md", "docs/zh-CN/stylesheets.md"))
def test_current_style_settings_example(relative: str) -> None:
    from cdxml_om import CDXMLDocument

    markdown = (ROOT / relative).read_text(encoding="utf-8")
    current = next(
        code
        for language, code in _fenced_blocks(markdown)
        if language == "python" and "doc.root.caption_size" in code
    )
    scope: dict[str, object] = {}
    exec(compile(current, relative, "exec"), scope)
    xml = scope["cdxml"]
    assert isinstance(xml, str)
    saved = CDXMLDocument.from_string(xml)
    assert saved.root.caption_size == 18
    assert saved.root.line_width == 1.6
    a, b, c = saved.pages[0].texts
    assert [item.runs[0].size for item in (a, b, c)] == [None, 15, 18]
    assert saved.to_svg(strict=True, padding=0) == scope["svg"]


@pytest.mark.parametrize("relative", ("docs/stylesheets.md", "docs/zh-CN/stylesheets.md"))
def test_start_a_canvas_from_a_style_template(relative: str, monkeypatch) -> None:
    from cdxml_om.canvas import Canvas

    monkeypatch.chdir(ROOT)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    template, *_ = (code for language, code in _fenced_blocks(markdown) if language == "python")
    scope: dict[str, object] = {}
    exec(compile(template, relative, "exec"), scope)
    board, other = scope["board"], scope["other"]
    assert isinstance(board, Canvas) and isinstance(other, Canvas)
    assert board.stylesheet.bond_length == 18
    assert other.stylesheet.bond_length == 14.4
    assert board.to_document().validate().is_valid
    assert "Methanol" in board.to_svg()


@pytest.mark.parametrize("relative", ("docs/layout.md", "docs/zh-CN/layout.md"))
def test_layout_guide_roundtrip_example(relative: str, tmp_path: Path, monkeypatch) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    transaction, edit, inspect_page = (
        code for language, code in _fenced_blocks(markdown) if language == "python"
    )
    scope: dict[str, object] = {}
    monkeypatch.chdir(tmp_path)
    exec(compile(transaction, relative, "exec"), {})
    exec(compile(edit, relative, "exec"), scope)
    assert (tmp_path / "edited.cdxml").is_file()
    exec(compile(inspect_page, relative, "exec"), scope)
    assert "view" in scope


@pytest.mark.parametrize("relative", ("docs/architecture.md", "docs/zh-CN/architecture.md"))
def test_architecture_bond_roundtrip_example(relative: str) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    examples = [
        code
        for language, code in _fenced_blocks(markdown)
        if language == "python" and ".rename_id(" in code
    ]
    assert len(examples) == 1, f"{relative} needs one bond round-trip example"
    exec(compile(examples[0], relative, "exec"), {})


@pytest.mark.parametrize("relative", ("docs/user-guide.md", "docs/zh-CN/user-guide.md"))
def test_typed_document_and_canvas_keep_independent_drawings(
    relative: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cdxml_om import CDXMLDocument, Node, Point2D

    source = Path("examples/render_samples/01_before_after.cdxml")
    data = (ROOT / source).read_bytes()
    monkeypatch.chdir(tmp_path)
    source.parent.mkdir(parents=True)
    source.write_bytes(data)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    scope: dict[str, object] = {}
    for lang, block in _fenced_blocks(markdown):
        if lang == "python":
            exec(compile(block, relative, "exec"), scope)
            if 'drawing.save("annotated.svg")' in block:
                break
    assert source.read_bytes() == data
    for name in ("shifted", "annotated"):
        document = CDXMLDocument.from_file(f"{name}.cdxml")
        assert document.validate().is_valid
        carbon = document.get(Node, 6)
        assert carbon is not None and carbon.position == Point2D(140, 276)
        assert ("Edited copy" in document.to_string()) == (name == "annotated")
    assert "Edited copy" in Path("annotated.svg").read_text(encoding="utf-8")


@pytest.mark.parametrize("relative", ("docs/user-guide.md", "docs/zh-CN/user-guide.md"))
def test_user_guide_validation_example_executes_with_current_issue_fields(
    relative: str, capsys: pytest.CaptureFixture[str]
) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    examples = [
        code
        for language, code in _fenced_blocks(markdown)
        if language == "python"
        and "report = document.validate()" in code
        and "issue.element.xml_tag" in code
    ]
    assert len(examples) == 1, f"{relative} needs one executable validation example"

    namespace: dict[str, object] = {}
    exec(compile(examples[0], relative + " validation example", "exec"), namespace)

    from cdxml_om import ValidationReport

    report = namespace["report"]
    assert isinstance(report, ValidationReport)
    assert len(report.errors) == 1
    assert report.errors[0].code == "invalid-value"
    assert report.errors[0].category == "schema"
    assert report.errors[0].severity == "error"
    assert report.errors[0].element is not None
    assert report.errors[0].element.xml_tag == "n"
    assert "invalid-value" in capsys.readouterr().out


@pytest.mark.parametrize("relative", ("docs/user-guide.md", "docs/zh-CN/user-guide.md"))
def test_user_guide_resource_example_executes_for_both_language_pages(relative: str) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    examples = [
        code
        for language, code in _fenced_blocks(markdown)
        if language == "python"
        and "get_or_create_font" in code
        and "get_or_create_color" in code
        and "font_resource" in code
        and "color_resource" in code
    ]
    assert len(examples) == 1, f"{relative} needs one executable font/color example"

    namespace: dict[str, object] = {}
    exec(compile(examples[0], relative + " font/color example", "exec"), namespace)

    from cdxml_om import BuiltinColor, CDXMLDocument, Color, Font, TextRun

    document = namespace["document"]
    font = namespace["font"]
    color = namespace["color"]
    white = namespace["white"]
    assert isinstance(document, CDXMLDocument)
    assert isinstance(font, Font)
    assert isinstance(color, Color)
    assert white is BuiltinColor.WHITE
    assert document.color_table is not None
    assert len(document.fonts) == 1
    assert len(document.colors) == 3
    run = document.texts[0].runs[0]
    assert isinstance(run, TextRun)
    assert run.font_resource is font
    assert run.color_resource is color
    assert run.font_id == font.id == 7
    assert run.color == 4
    assert document.colors[-1] is color
    loaded = CDXMLDocument.from_string(document.to_string())
    restored = loaded.texts[0].runs[0]
    assert restored.font_resource is loaded.fonts[0]
    assert restored.color_resource is loaded.colors[-1]
    assert loaded.validate().is_valid


def test_markdown_link_parser_ignores_fences_and_handles_fragment_and_title() -> None:
    markdown_path = ROOT / "docs" / "probe.md"
    markdown = (
        "`[inline](missing-inline.md)`\n\n"
        "```text\n[example](missing-fenced.md)\n```\n\n"
        '[coverage](coverage.md#scope "optional title") and [top](#heading)'
    )

    assert _link_paths(markdown_path, markdown) == {(ROOT / "docs" / "coverage.md").resolve()}


def test_markdown_link_parser_keeps_code_labeled_links_and_skips_inline_code_links() -> None:
    markdown_path = ROOT / "docs" / "feature-support.md"
    markdown = (
        "`[fake](missing-inline.md)`\n\n"
        "[`test_element_create_remove_round_trip[feature-element:n]`]("
        '../tests/coverage/test_full_schema_feature_evidence.py "test source")'
    )

    assert _markdown_links(markdown_path, markdown) == [
        (
            "test_element_create_remove_round_trip[feature-element:n]",
            (ROOT / "tests/coverage/test_full_schema_feature_evidence.py").resolve(),
        )
    ]


def test_feature_table_parser_aggregates_groups_and_rejects_duplicate_tags() -> None:
    grouped = """\
### First group

| XML tag | Public model |
| --- | --- |
| `CDXML` | `CDXMLRoot` |

### Second group

| XML tag | Public model |
| --- | --- |
| `page` | `Page` |

### 第三组

| XML 标签 | 公开模型 |
| --- | --- |
| `annotation` | `Annotation` |
"""
    assert _feature_table(grouped) == {
        "CDXML": "CDXMLRoot",
        "page": "Page",
        "annotation": "Annotation",
    }

    duplicated = (
        grouped
        + "\n### Fourth group\n\n| XML 标签 | 公开模型 |\n| --- | --- |\n| `page` | `Page` |\n"
    )
    with pytest.raises(AssertionError, match="duplicate XML tag 'page'"):
        _feature_table(duplicated)


@pytest.mark.parametrize("relative", ("docs/user-guide.md", "docs/zh-CN/user-guide.md"))
def test_user_guide_batch_example_checks_identity_and_rollback(relative: str) -> None:
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    (example,) = [
        code
        for language, code in _fenced_blocks(markdown)
        if language == "python" and "fragment.annotations.create_many(" in code
    ]
    namespace: dict[str, object] = {}
    exec(compile(example, relative, "exec"), namespace)
    assert namespace["document"].to_string() == namespace["before"]
    source, review = namespace["fragment"].annotations
    assert (source.keyword, review.keyword) == ("source", "review")
    assert source.id != review.id


@pytest.mark.parametrize("relative", ("docs/user-guide.md", "docs/zh-CN/user-guide.md"))
def test_user_guide_reaction_resolves_actual_sample_ids(relative, monkeypatch):
    monkeypatch.chdir(ROOT)
    markdown = (ROOT / relative).read_text(encoding="utf-8")
    (example,) = (
        code
        for lang, code in _fenced_blocks(markdown)
        if lang == "python" and "02_reaction_and_resources.cdxml" in code
    )
    scope = {}
    exec(compile(example, relative, "exec"), scope)
    step = scope["step"]
    assert [item.id for item in step.reactants] == [3]
    assert [item.id for item in step.products] == [10]
