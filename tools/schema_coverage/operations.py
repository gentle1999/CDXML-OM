"""Translate declared assertions and pytest outcomes into evidence per operation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, cast

from .cases import Case

Operations = dict[str, tuple[str, ...]]
PropertyKind = Literal["attribute", "character", "sdk"]

TEST_OPERATIONS = frozenset({"read", "write", "mutation", "round_trip"})
ELEMENT_OPERATIONS = frozenset({"dispatch", "mutation", "round_trip"})


def element_operations(tag: str, case: Mapping[str, object]) -> Operations:
    assertions = set(cast(tuple[str, ...], case["assertions"]))
    node_id = case["pytest_nodeid"]
    if not isinstance(node_id, str):
        return {operation: () for operation in ELEMENT_OPERATIONS}
    if tag == "CDXML":
        return {
            "dispatch": (node_id,) if {"root_creation", "exact_wrapper_type"} <= assertions else (),
            "mutation": (node_id,) if {"root_creation", "root_mutation"} <= assertions else (),
            "round_trip": (node_id,) if "element_round_trip" in assertions else (),
        }
    return {
        "dispatch": (node_id,) if "exact_wrapper_type" in assertions else (),
        "mutation": (node_id,) if {"element_creation", "element_removal"} <= assertions else (),
        "round_trip": (node_id,) if "element_round_trip" in assertions else (),
    }


def property_operations(case: Case, kind: PropertyKind) -> Operations:
    node_id = case["pytest_nodeid"]
    if node_id is None:
        return {operation: () for operation in TEST_OPERATIONS}
    assertions = set(case["assertions"])
    read = {"typed_read_value_and_python_type"}
    if kind == "attribute":
        read.add("source_lexical_value")
    elif kind == "character":
        read.add("storage_lexical_value")
    reload = (
        "serialization_reload_typed_readback" if kind == "sdk" else "serialization_reload_readback"
    )
    return {
        "read": (node_id,) if read <= assertions else (),
        "write": (node_id,) if "mutation_lexical_value" in assertions else (),
        "mutation": (node_id,) if "typed_mutation" in assertions else (),
        "round_trip": (node_id,) if reload in assertions else (),
    }


def outcome_state(nodes: tuple[str, ...], outcomes: dict[str, str]) -> dict[str, object]:
    """A missing run or an uncollected test never counts as a pass."""
    return {
        "passed": bool(nodes) and all(outcomes.get(node) == "passed" for node in nodes),
        "failed": [node for node in nodes if outcomes.get(node) == "failed"],
        "skipped": [node for node in nodes if outcomes.get(node) == "skipped"],
        "not_run": [node for node in nodes if outcomes.get(node, "not_run") == "not_run"],
    }


def assess_case(
    case: Case,
    operations: Operations,
    outcomes: dict[str, str],
    *,
    required: tuple[str, ...] = ("read", "write", "mutation"),
) -> dict[str, object]:
    """Keep mutation credit, round-trip credit and ChemDraw observations independent."""
    states = {
        operation: {
            "declared": bool(nodes),
            **outcome_state(nodes, outcomes),
            "test_ids": list(nodes),
        }
        for operation, nodes in operations.items()
    }
    return {
        "feature_case_id": case["case_id"],
        "pytest_nodeid": case["pytest_nodeid"],
        "test_case_declared": case["pytest_nodeid"] is not None,
        "tested": all(name in states and states[name]["passed"] for name in required),
        "round_trip_verified": states["round_trip"]["passed"],
        "chemdraw_verified": bool(case["chemdraw_evidence"]),
        "tests": states,
    }
