"""Verify source pins and index DTD attributes and reviewed overrides once."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import cast

from tools.schema_importer.common import CANONICAL_ROOT, PROJECT_ROOT
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.records import (
    DTDSHA256,
    EVIDENCE_PATH,
    OVERRIDES_PATH,
    Pair,
    Row,
    load_mapping,
    pair_key,
    raw_rows,
)
from tools.schema_importer.promotion.sdk import SdkFact, global_sdk_facts


@dataclass(frozen=True, slots=True)
class Inventory:
    elements: list[Row]
    pairs: list[Row]
    keys: set[Pair]
    sdk_only: list[Row]
    extensions: list[Row]
    overrides: Row
    models: dict[str, Row]
    facts: dict[str, SdkFact]
    conflicts: dict[str, Row]
    tag_to_id: dict[str, str]
    by_owner: dict[str, list[Row]]

    def has_document_id(self, tag: str) -> bool:
        return self.models[tag].get("id_scope") == "document" and (tag, "id") in self.keys


def canonical_rows(group: str) -> list[Row]:
    contents = load_mapping(CANONICAL_ROOT / f"{group}.yaml")
    return raw_rows(contents.get(group), f"canonical {group}")


def _pinned_sources() -> tuple[Row, Row]:
    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    if not isinstance(evidence, dict):
        raise ImporterError(
            "FULL_SCHEMA_INPUT", "SDK evidence must be a JSON object", str(EVIDENCE_PATH)
        )
    evidence = cast(Row, evidence)
    baseline = evidence.get("baseline")
    if not isinstance(baseline, dict) or cast(Row, baseline).get("dtd_sha256") != DTDSHA256:
        raise ImporterError(
            "FULL_SCHEMA_DTD", "SDK evidence is not pinned to the approved DTD", str(EVIDENCE_PATH)
        )
    overrides = load_mapping(OVERRIDES_PATH)
    if overrides.get("dtd_sha256") != DTDSHA256:
        raise ImporterError(
            "FULL_SCHEMA_DTD",
            "override file is not pinned to the approved DTD",
            str(OVERRIDES_PATH),
        )

    dtd_bytes = (PROJECT_ROOT / "schema" / "sources" / "revvity-CDXML.dtd").read_bytes()
    actual_dtd_sha = hashlib.sha256(dtd_bytes).hexdigest()
    if actual_dtd_sha != DTDSHA256:
        raise ImporterError(
            "FULL_SCHEMA_DTD", f"unexpected DTD digest {actual_dtd_sha}", str(PROJECT_ROOT)
        )

    return evidence, overrides


def load_inventory() -> Inventory:
    evidence, overrides = _pinned_sources()
    elements = raw_rows(evidence.get("elements"), "elements")
    pairs = raw_rows(evidence.get("owner_attribute_pairs"), "owner_attribute_pairs")
    sdk_only_rows = raw_rows(evidence.get("sdk_only_properties"), "sdk_only_properties")
    sdk_extension_rows = [
        row
        for row in sdk_only_rows
        if row.get("classification") == "sdk_documented_xml_attribute_not_in_pinned_dtd"
    ]
    if len(sdk_extension_rows) != 20:
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            f"expected 20 SDK-only XML attributes, found {len(sdk_extension_rows)}",
            str(EVIDENCE_PATH),
        )
    expected_dtd_pairs = {pair_key(pair) for pair in pairs}
    if len(expected_dtd_pairs) != 762:
        raise ImporterError(
            "FULL_SCHEMA_PAIR_COUNT",
            f"pinned DTD evidence has {len(expected_dtd_pairs)} unique pairs, expected 762",
            str(EVIDENCE_PATH),
        )
    model_overrides = cast(dict[str, Row], overrides.get("object_models", {}))
    if set(model_overrides) != {cast(str, item["xml_name"]) for item in elements}:
        raise ImporterError(
            "FULL_SCHEMA_MODELS",
            "model overrides must cover exactly all DTD tags",
            str(OVERRIDES_PATH),
        )

    tag_to_id = {tag: cast(str, spec["id"]) for tag, spec in model_overrides.items()}
    pairs_by_owner: dict[str, list[Row]] = defaultdict(list)
    for pair in pairs:
        pairs_by_owner[cast(str, pair["owner_xml_name"])].append(pair)
    cdx_conflicts: dict[str, Row] = {}
    for conflict in raw_rows(overrides.get("sdk_property_conflicts", []), "sdk_property_conflicts"):
        raw_pairs = conflict.get("pairs", [])
        if isinstance(raw_pairs, list):
            for key in cast(list[object], raw_pairs):
                if isinstance(key, str):
                    cdx_conflicts[key] = conflict
    return Inventory(
        elements=elements,
        pairs=pairs,
        keys=expected_dtd_pairs,
        sdk_only=sdk_only_rows,
        extensions=sdk_extension_rows,
        overrides=overrides,
        models=model_overrides,
        facts=global_sdk_facts(pairs),
        conflicts=cdx_conflicts,
        tag_to_id=tag_to_id,
        by_owner=dict(pairs_by_owner),
    )
