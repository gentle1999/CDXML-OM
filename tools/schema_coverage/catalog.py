"""Load one validated feature catalog for both pytest execution and reporting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import cast

from tools.schema_importer.candidate import DTDElementCandidate

from .cases import Case, SDKCase, TestNodes, chemdraw_evidence
from .sdk import sdk_extension_cases
from .sources import (
    PINNED_DTD_SHA256,
    CoverageError,
    mapping,
    pinned_inventory,
    read_json,
    sha256,
    string,
    string_list,
)

CASE_CATALOG_RELATIVE_PATH = "tests/coverage/feature_cases.json"
CASE_FORMAT = "cdxml-om-full-schema-feature-cases"
CASE_FORMAT_VERSION = 1
_ATTRIBUTE_ASSERTIONS = frozenset(
    {
        "exact_wrapper_type",
        "source_lexical_value",
        "typed_read_value_and_python_type",
        "typed_mutation",
        "mutation_lexical_value",
        "serialization_reload_readback",
        "unknown_content_and_order_preserved",
    }
)
_ELEMENT_ASSERTIONS = frozenset(
    {
        "exact_wrapper_type",
        "element_creation",
        "element_removal",
        "element_round_trip",
        "root_creation",
        "root_mutation",
    }
)
_CHARACTER_ASSERTIONS = frozenset(
    {
        "storage_lexical_value",
        "typed_read_value_and_python_type",
        "typed_mutation",
        "mutation_lexical_value",
        "serialization_reload_readback",
    }
)


@dataclass(frozen=True, slots=True)
class FeatureCatalog:
    elements: dict[str, Case]
    attributes: dict[tuple[str, str], Case]
    characters: dict[str, Case]
    extensions: dict[tuple[str, str], SDKCase]
    node_ids: tuple[str, ...]
    sha256: str
    sdk_sha256: str


def _case(
    nodes: TestNodes,
    item: dict[str, object],
    location: str,
    owner: tuple[str, ...],
    expected_id: str,
    allowed: frozenset[str],
) -> Case:
    kind = owner[0]
    feature = "@".join(owner[1:])
    case_id = string(item.get("case_id"), f"{location}.case_id")
    if case_id != expected_id:
        raise CoverageError(f"{kind} case ID must be {expected_id!r}")
    assertions = string_list(item.get("assertions"), f"{location}.assertions")
    if set(assertions) - allowed:
        raise CoverageError(f"{kind} case {feature!r} contains unsupported assertions")
    raw_node_id = item.get("pytest_nodeid")
    node_id = None
    if assertions:
        node_id = string(raw_node_id, f"{location}.pytest_nodeid")
        if not node_id.endswith(f"[{case_id}]"):
            raise CoverageError(f"{kind} pytest node ID must end in [{case_id}]")
        nodes.register(node_id, owner)
    elif raw_node_id not in (None, ""):
        raise CoverageError(f"untested {kind} case {feature!r} cannot name a pytest node")
    return Case(
        case_id=case_id,
        pytest_nodeid=node_id,
        assertions=assertions,
        chemdraw_evidence=chemdraw_evidence(
            item.get("chemdraw_evidence", []), nodes.root, f"{kind} case {feature}"
        ),
    )


def _elements(
    nodes: TestNodes,
    rows: list[object],
    tags: set[str],
) -> dict[str, Case]:
    elements: dict[str, Case] = {}
    for index, raw in enumerate(rows):
        location = f"element_cases[{index}]"
        item = mapping(raw, location)
        tag = string(item.get("xml_name"), f"{location}.xml_name")
        if tag not in tags:
            raise CoverageError(f"feature-case catalog names non-DTD element {tag!r}")
        if tag in elements:
            raise CoverageError(f"feature-case catalog repeats element {tag!r}")
        case = _case(
            nodes, item, location, ("element", tag), f"feature-element:{tag}", _ELEMENT_ASSERTIONS
        )
        assertions = set(case["assertions"])
        if tag == "CDXML":
            if assertions - {
                "exact_wrapper_type",
                "root_creation",
                "root_mutation",
                "element_round_trip",
            }:
                raise CoverageError("CDXML root evidence cannot claim child creation or removal")
        elif {"root_creation", "root_mutation"} & assertions:
            raise CoverageError("nonroot element evidence cannot claim CDXML root operations")
        elements[tag] = case
    return elements


def _attributes(
    nodes: TestNodes,
    rows: list[object],
    pairs: set[tuple[str, str]],
) -> dict[tuple[str, str], Case]:
    attributes: dict[tuple[str, str], Case] = {}
    for index, raw in enumerate(rows):
        location = f"cases[{index}]"
        item = mapping(raw, location)
        owner = string(item.get("owner_tag"), f"{location}.owner_tag")
        name = string(item.get("xml_attribute"), f"{location}.xml_attribute")
        key = (owner, name)
        if key not in pairs:
            raise CoverageError(f"feature-case catalog names non-DTD owner-attribute pair {key!r}")
        if key in attributes:
            raise CoverageError(f"feature-case catalog repeats owner-attribute pair {key!r}")
        attributes[key] = _case(
            nodes,
            item,
            location,
            ("attribute", owner, name),
            f"feature:{owner}@{name}",
            _ATTRIBUTE_ASSERTIONS,
        )
    return attributes


def _characters(
    nodes: TestNodes,
    rows: list[object],
    tags: set[str],
) -> dict[str, Case]:
    characters: dict[str, Case] = {}
    for index, raw in enumerate(rows):
        location = f"character_data_cases[{index}]"
        item = mapping(raw, location)
        tag = string(item.get("xml_name"), f"{location}.xml_name")
        if tag not in {"s", "spectrum"} or tag not in tags:
            raise CoverageError(f"character-data case names non-PCDATA feature {tag!r}")
        if tag in characters:
            raise CoverageError(f"feature-case catalog repeats character-data element {tag!r}")
        characters[tag] = _case(
            nodes,
            item,
            location,
            ("character-data", tag),
            f"feature-character:{tag}",
            _CHARACTER_ASSERTIONS,
        )
    return characters


def load_catalog(root: Path, tags: set[str], pairs: set[tuple[str, str]]) -> FeatureCatalog:
    path = root / CASE_CATALOG_RELATIVE_PATH
    catalog = read_json(path, "feature-case catalog")
    if catalog.get("format") != CASE_FORMAT or catalog.get("version") != CASE_FORMAT_VERSION:
        raise CoverageError("feature-case catalog format or version is unsupported")
    if catalog.get("dtd_sha256") != PINNED_DTD_SHA256:
        raise CoverageError("feature-case catalog is not bound to the pinned DTD digest")
    raw_elements = catalog.get("element_cases", [])
    raw_pairs = catalog.get("cases")
    raw_character_data = catalog.get("character_data_cases", [])
    if (
        not isinstance(raw_elements, list)
        or not isinstance(raw_pairs, list)
        or not isinstance(raw_character_data, list)
    ):
        raise CoverageError(
            "feature-case catalog requires element_cases, cases, and character_data_cases arrays"
        )
    nodes = TestNodes(root)
    elements = _elements(nodes, cast(list[object], raw_elements), tags)
    attributes = _attributes(nodes, cast(list[object], raw_pairs), pairs)
    characters = _characters(nodes, cast(list[object], raw_character_data), tags)
    extensions, sdk_digest = sdk_extension_cases(nodes)
    return FeatureCatalog(
        elements,
        attributes,
        characters,
        extensions,
        tuple(sorted(nodes.owners)),
        sha256(path.read_bytes()),
        sdk_digest,
    )


def load_inputs(root: Path) -> tuple[str, tuple[DTDElementCandidate, ...], FeatureCatalog]:
    digest, elements = pinned_inventory(root)
    tags = {element.xml_name for element in elements}
    pairs = {(element.xml_name, attr.name) for element in elements for attr in element.attributes}
    return digest, elements, load_catalog(root, tags, pairs)
