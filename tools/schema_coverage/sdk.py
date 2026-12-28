"""Validate the SDK-only catalog against the original SDK property inventory."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from .cases import SDKCase, TestNodes
from .sources import CoverageError, mapping, read_json, sha256, string, string_list

SDK_EXTENSION_CASE_CATALOG_RELATIVE_PATH = "tests/coverage/sdk_extension_cases.json"
SDK_EXTENSION_CASE_FORMAT = "cdxml-om-sdk-extension-feature-cases"
SDK_EXTENSION_CASE_FORMAT_VERSION = 1
SDK_EXTENSION_PAIR_COUNT = 23
_SDK_TYPED_ASSERTIONS = frozenset(
    {
        "typed_read_value_and_python_type",
        "typed_mutation",
        "mutation_lexical_value",
        "serialization_reload_typed_readback",
    }
)
_SDK_RAW_ASSERTIONS = frozenset(
    {"raw_lexical_read", "unrelated_edit_preserves_raw", "serialization_reload_preserves_raw"}
)


def _source_pairs(root: Path) -> set[tuple[str, str]]:
    evidence = read_json(root / "schema" / "sources" / "sdk" / "evidence.json", "SDK evidence")
    evidence_rows = evidence.get("sdk_only_properties")
    if not isinstance(evidence_rows, list):
        raise CoverageError("SDK evidence must contain sdk_only_properties")
    expected_pairs: set[tuple[str, str]] = set()
    for index, raw in enumerate(cast(list[object], evidence_rows)):
        fact = mapping(raw, f"SDK evidence sdk_only_properties[{index}]")
        if fact.get("classification") not in {
            "sdk_documented_xml_attribute_not_in_pinned_dtd",
            "case_variant_of_dtd_xml_attribute",
        }:
            continue
        expected_pairs.add(
            (
                string(fact.get("owner_xml_name"), "SDK evidence owner_xml_name"),
                string(fact.get("xml_name"), "SDK evidence xml_name"),
            )
        )
    return expected_pairs


def sdk_extension_cases(nodes: TestNodes) -> tuple[dict[tuple[str, str], SDKCase], str]:
    root = nodes.root
    path = root / SDK_EXTENSION_CASE_CATALOG_RELATIVE_PATH
    catalog = read_json(path, "SDK-extension feature-case catalog")
    if (
        catalog.get("format") != SDK_EXTENSION_CASE_FORMAT
        or catalog.get("version") != SDK_EXTENSION_CASE_FORMAT_VERSION
    ):
        raise CoverageError("SDK-extension feature-case catalog format or version is unsupported")
    raw_cases = catalog.get("cases")
    if not isinstance(raw_cases, list):
        raise CoverageError("SDK-extension feature-case catalog requires a cases array")
    if catalog.get("source_evidence") != "schema/sources/sdk/evidence.json":
        raise CoverageError("SDK-extension feature catalog names an unexpected source catalog")
    expected_pairs = _source_pairs(root)
    cases: dict[tuple[str, str], SDKCase] = {}
    for index, raw in enumerate(cast(list[object], raw_cases)):
        location = f"sdk_extension_cases[{index}]"
        item = mapping(raw, location)
        owner = string(item.get("owner_tag"), f"{location}.owner_tag")
        xml_name = string(item.get("xml_attribute"), f"{location}.xml_attribute")
        key = (owner, xml_name)
        if key in cases:
            raise CoverageError(f"SDK-extension catalog repeats owner-attribute pair {key!r}")
        case_id = string(item.get("case_id"), f"{location}.case_id")
        expected_case_id = f"feature-sdk:{owner}@{xml_name}"
        if case_id != expected_case_id:
            raise CoverageError(f"SDK-extension case ID must be {expected_case_id!r}")
        string(item.get("source_xml"), f"{location}.source_xml")
        string(item.get("sdk_type"), f"{location}.sdk_type")

        raw_assertions = string_list(item.get("assertions"), f"{location}.assertions")
        if frozenset(raw_assertions) != _SDK_RAW_ASSERTIONS:
            raise CoverageError(f"SDK-extension case {case_id!r} has unsupported raw assertions")
        raw_node_id = string(item.get("pytest_nodeid"), f"{location}.pytest_nodeid")
        if not raw_node_id.endswith(f"[{case_id}]"):
            raise CoverageError(f"SDK-extension raw pytest node ID must end in [{case_id}]")
        nodes.register(raw_node_id, ("sdk_raw", owner, xml_name))

        recipe = mapping(item.get("typed_recipe"), f"{location}.typed_recipe")
        string(recipe.get("expected_python_type"), f"{location}.typed_recipe.expected_python_type")
        if "expected_python_value" not in recipe or "mutation_python_value" not in recipe:
            raise CoverageError(f"SDK-extension typed recipe {case_id!r} lacks typed values")
        string(recipe.get("mutation_xml"), f"{location}.typed_recipe.mutation_xml")
        required = string_list(
            recipe.get("required_assertions"), f"{location}.typed_recipe.required_assertions"
        )
        if set(required) - _SDK_TYPED_ASSERTIONS:
            raise CoverageError(f"SDK-extension typed recipe {case_id!r} has unknown assertions")
        typed_node_raw = recipe.get("pytest_nodeid")
        typed_node: str | None = None
        if typed_node_raw not in (None, ""):
            typed_node = string(typed_node_raw, f"{location}.typed_recipe.pytest_nodeid")
            if not typed_node.endswith(f"[{case_id}]"):
                raise CoverageError(f"SDK-extension typed pytest node ID must end in [{case_id}]")
            nodes.register(typed_node, ("sdk_typed", owner, xml_name))
        cases[key] = {
            "case_id": case_id,
            "pytest_nodeid": typed_node,
            "raw_pytest_nodeid": raw_node_id,
            "assertions": required,
            "chemdraw_evidence": (),
        }
    if len(cases) != SDK_EXTENSION_PAIR_COUNT:
        raise CoverageError(
            "SDK-extension catalog must contain "
            f"{SDK_EXTENSION_PAIR_COUNT} rows, found {len(cases)}"
        )
    if set(cases) != expected_pairs:
        missing = sorted(expected_pairs - set(cases))
        extra = sorted(set(cases) - expected_pairs)
        raise CoverageError(
            "SDK-extension feature catalog does not match source-evidence inventory "
            f"(missing={missing!r}, extra={extra!r})"
        )
    return cases, sha256(path.read_bytes())
