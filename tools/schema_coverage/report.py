"""Report source-relative schema coverage using the pinned DTD and test evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from tools.schema_compiler.generate import compare_outputs, compile_outputs
from tools.schema_compiler.ir import Schema
from tools.schema_coverage.catalog import load_inputs
from tools.schema_coverage.rows import Row, feature_rows
from tools.schema_coverage.runner import fingerprints, run_outcomes
from tools.schema_coverage.sources import DTD_RELATIVE_PATH, CoverageError

REPORT_FORMAT = "cdxml-om-coverage-report"
REPORT_FORMAT_VERSION = 2

_MAPPING_LEVEL = {
    "elements": "canonical_object_known",
    "owner_attribute_pairs": "canonical_property_known",
    "character_data": "canonical_text_storage_known",
    "sdk_extension_pairs": "canonical_property_known",
}
_STAGES = (
    "implemented",
    "typed",
    "test_case_declared",
    "tested",
    "round_trip_verified",
    "chemdraw_verified",
)


def _summary(group: str, rows: list[Row]) -> dict[str, int]:
    # Denominators are verified at load time against the pinned DTD and SDK inventory.
    levels = ["known", _MAPPING_LEVEL[group], *_STAGES]
    if group == "sdk_extension_pairs":
        levels.append("raw_preservation_tested")
    return {"total": len(rows), **{key: sum(bool(row[key]) for row in rows) for key in levels}}


def _gaps(groups: dict[str, list[Row]]) -> dict[str, dict[str, list[object]]]:
    gaps: dict[str, dict[str, list[object]]] = {}
    for stage in (*_STAGES, "canonical_schema_mapping"):
        gaps[stage] = {}
        for group, rows in groups.items():
            key = _MAPPING_LEVEL[group] if stage == "canonical_schema_mapping" else stage
            gaps[stage][group] = [
                {"owner_xml_name": row["owner_xml_name"], "xml_name": row["xml_name"]}
                if "owner_xml_name" in row
                else row["xml_name"]
                for row in rows
                if not row[key]
            ]
    return gaps


def build_coverage_report(
    root: Path,
    schema: Schema,
    *,
    test_run_path: Path | None = None,
) -> dict[str, object]:
    """Build a deterministic report using the pinned DTD and checked-in feature cases."""
    differences = compare_outputs(compile_outputs(schema, root), root)
    if differences:
        raise CoverageError("generated schema outputs are stale; run the schema compiler build")
    dtd_digest, elements, catalog = load_inputs(root)
    identity = fingerprints(root, catalog)
    outcomes, run_metadata = run_outcomes(catalog, identity, test_run_path)
    groups = feature_rows(elements, catalog, outcomes)
    tags = {item.xml_name for item in elements}
    unresolved_children = [
        {"owner_xml_name": item.xml_name, "child_xml_name": child}
        for item in elements
        for child in item.children
        if child not in tags
    ]
    return {
        "format": REPORT_FORMAT,
        "format_version": REPORT_FORMAT_VERSION,
        "baseline": {
            "dtd_path": DTD_RELATIVE_PATH,
            "dtd_sha256": dtd_digest,
            "element_count": len(elements),
            "nonroot_element_count": len(tags - {"CDXML"}),
            "owner_attribute_pair_count": sum(len(element.attributes) for element in elements),
        },
        "structure": {
            "unresolved_dtd_child_symbols": unresolved_children,
            "strict_grammar_validation_claimed": False,
        },
        "fingerprints": identity,
        "test_execution": run_metadata,
        "summary": {group: _summary(group, rows) for group, rows in groups.items()},
        **groups,
        "gaps": _gaps(groups),
    }


def report_json(report: dict[str, object]) -> str:
    """Serialize reports with stable key ordering and no source-machine paths."""
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def report_text(report: dict[str, object]) -> str:
    """Render a compact human-readable summary plus exact gaps by stage."""
    summary = cast(dict[str, dict[str, int]], report["summary"])
    execution = cast(dict[str, object], report["test_execution"])
    element_total = summary["elements"]["total"]
    pair_total = summary["owner_attribute_pairs"]["total"]
    sdk_total = summary["sdk_extension_pairs"]["total"]
    lines = [
        "CDXML DTD coverage",
        f"DTD: {cast(dict[str, object], report['baseline'])['dtd_sha256']}",
        (
            f"Elements: {summary['elements']['known']}/{element_total} DTD-known, "
            f"{summary['elements']['implemented']}/{element_total} implemented, "
            f"{summary['elements']['typed']}/{element_total} typed, "
            f"{summary['elements']['test_case_declared']}/{element_total} test cases declared, "
            f"{summary['elements']['tested']}/{element_total} tested, "
            f"{summary['elements']['round_trip_verified']}/{element_total} round-trip verified, "
            f"{summary['elements']['chemdraw_verified']}/{element_total} ChemDraw verified"
        ),
        (
            f"Owner-attribute pairs: {summary['owner_attribute_pairs']['known']}/{pair_total} "
            f"DTD-known, "
            f"{summary['owner_attribute_pairs']['implemented']}/{pair_total} implemented, "
            f"{summary['owner_attribute_pairs']['typed']}/{pair_total} typed, "
            f"{summary['owner_attribute_pairs']['test_case_declared']}/{pair_total} "
            "test cases declared, "
            f"{summary['owner_attribute_pairs']['tested']}/{pair_total} tested, "
            f"{summary['owner_attribute_pairs']['round_trip_verified']}/"
            f"{pair_total} round-trip verified, "
            f"{summary['owner_attribute_pairs']['chemdraw_verified']}/{pair_total} "
            "ChemDraw verified"
        ),
        (
            f"Character data: {summary['character_data']['implemented']}/"
            f"{summary['character_data']['total']} implemented, "
            f"{summary['character_data']['typed']}/{summary['character_data']['total']} typed, "
            f"{summary['character_data']['test_case_declared']}/"
            f"{summary['character_data']['total']} test cases declared, "
            f"{summary['character_data']['tested']}/{summary['character_data']['total']} tested, "
            f"{summary['character_data']['round_trip_verified']}/"
            f"{summary['character_data']['total']} round-trip verified"
        ),
        (
            "SDK extension pairs: "
            f"{summary['sdk_extension_pairs']['typed']}/{sdk_total} typed, "
            f"{summary['sdk_extension_pairs']['test_case_declared']}/{sdk_total} "
            "typed test cases declared, "
            f"{summary['sdk_extension_pairs']['tested']}/{sdk_total} typed tested, "
            f"{summary['sdk_extension_pairs']['round_trip_verified']}/{sdk_total} "
            "typed round-trip verified, "
            f"{summary['sdk_extension_pairs']['raw_preservation_tested']}/{sdk_total} "
            "raw-preservation tested"
        ),
        f"Feature test run: {execution['status']}",
    ]
    gaps = cast(dict[str, dict[str, list[object]]], report["gaps"])
    for stage, entries in gaps.items():
        lines.append(
            f"Gaps at {stage}: {len(entries['elements'])} elements, "
            f"{len(entries['owner_attribute_pairs'])} owner-attribute pairs, "
            f"{len(entries['character_data'])} character-data features, "
            f"{len(entries['sdk_extension_pairs'])} SDK extension pairs"
        )
    return "\n".join(lines) + "\n"
