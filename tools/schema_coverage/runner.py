"""Run pytest, record JUnit outcomes and verify their source fingerprints."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from contextlib import ExitStack
from pathlib import Path
from typing import cast

from tools.schema_compiler.generate import schema_hash
from tools.schema_compiler.ir import Schema

from .catalog import FeatureCatalog, load_inputs
from .sources import (
    LOCK_RELATIVE_PATH,
    PINNED_DTD_SHA256,
    CoverageError,
    json_bytes,
    mapping,
    read_json,
    sha256,
    string,
)

RUN_FORMAT = "cdxml-om-feature-test-run"
RUN_FORMAT_VERSION = 2


def _parse_junit(path: Path) -> tuple[dict[str, str], str]:
    try:
        raw = path.read_bytes()
        root = ElementTree.fromstring(raw)
    except (OSError, ElementTree.ParseError) as exc:
        raise CoverageError(f"cannot read JUnit XML report {path}: {exc}") from exc
    outcomes: dict[str, str] = {}
    for case in root.iter():
        if case.tag.rsplit("}", 1)[-1] != "testcase":
            continue
        classname = case.get("classname")
        name = case.get("name")
        if not classname or not name:
            raise CoverageError("JUnit testcase is missing classname or name")
        module_path = classname.replace(".", "/") + ".py"
        node_id = f"{module_path}::{name}"
        result = "passed"
        for child in case:
            local_name = child.tag.rsplit("}", 1)[-1]
            if local_name in {"failure", "error"}:
                result = "failed"
                break
            if local_name == "skipped":
                result = "skipped"
                break
        if node_id in outcomes:
            raise CoverageError(f"JUnit report repeats testcase {node_id!r}")
        outcomes[node_id] = result
    return outcomes, sha256(raw)


def fingerprints(root: Path, catalog: FeatureCatalog) -> dict[str, object]:
    source_roots = (
        root / "src",
        root / "tools" / "schema_compiler",
        root / "tools" / "schema_coverage",
        root / "tools" / "schema_importer",
        root / "tests",
        root / "schema" / "canonical",
        root / "schema" / "sources",
        root / "schema" / "coverage",
        root / "schema" / "overrides",
    )
    source_paths = [
        path
        for folder in source_roots
        for path in sorted(folder.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and ".pytest_cache" not in path.parts
        and ".ruff_cache" not in path.parts
        and path.suffix != ".pyc"
    ]
    source_paths.extend(
        (root / "pyproject.toml", root / "uv.lock", root / "schema" / "schema.lock.json")
    )
    source_hashes = {
        path.relative_to(root).as_posix(): sha256(path.read_bytes())
        for path in sorted(set(source_paths))
    }
    try:
        lock = json.loads((root / LOCK_RELATIVE_PATH).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CoverageError(f"cannot read schema lock for test-run fingerprints: {exc}") from exc
    lock_hash = sha256(json_bytes(lock))
    identity: dict[str, object] = {
        "dtd_sha256": PINNED_DTD_SHA256,
        "schema_hash": schema_hash(root)[0],
        "schema_lock_sha256": lock_hash,
        "feature_case_catalog_sha256": catalog.sha256,
        "sdk_extension_case_catalog_sha256": catalog.sdk_sha256,
        "files": source_hashes,
    }
    identity["fingerprint_sha256"] = sha256(json_bytes(identity))
    return identity


def _test_run_payload(
    *,
    dtd_digest: str,
    fingerprints: dict[str, object],
    outcomes: dict[str, str],
    node_ids: tuple[str, ...],
    junit_digest: str,
) -> dict[str, object]:
    return {
        "format": RUN_FORMAT,
        "format_version": RUN_FORMAT_VERSION,
        "dtd_sha256": dtd_digest,
        "fingerprints": fingerprints,
        "junit_sha256": junit_digest,
        "cases": [
            {"test_id": node_id, "status": outcomes.get(node_id, "not_run")}
            for node_id in sorted(node_ids)
        ],
    }


def run_feature_tests(
    root: Path,
    schema: Schema,
    *,
    run_output: Path,
    pytest_arguments: list[str],
    junit_output: Path | None = None,
) -> int:
    """Run pytest and bind its JUnit outcomes to fingerprints captured before execution."""
    # Keep the schema argument for tooling callers. The run is bound to the files on disk.
    del schema
    dtd_digest, _, catalog = load_inputs(root)
    if run_output.resolve().is_relative_to(root.resolve()):
        raise CoverageError("test-run evidence output must be outside the fingerprinted repository")
    if run_output.exists():
        raise CoverageError(f"test-run evidence output already exists: {run_output}")
    if junit_output is not None and junit_output.resolve().is_relative_to(root.resolve()):
        raise CoverageError("JUnit output must be outside the fingerprinted repository")
    if junit_output is not None and junit_output.exists():
        raise CoverageError(f"JUnit output already exists: {junit_output}")
    if junit_output is not None and junit_output.resolve() == run_output.resolve():
        raise CoverageError("JUnit output and run evidence must use different paths")
    if any(argument.startswith(("--junitxml", "--junit-xml")) for argument in pytest_arguments):
        raise CoverageError("pass JUnit output using the test-features --junitxml option")

    start = fingerprints(root, catalog)
    with ExitStack() as stack:
        if junit_output is None:
            directory = stack.enter_context(
                tempfile.TemporaryDirectory(prefix="cdxml-om-feature-tests-")
            )
            junit_output = Path(directory) / "junit.xml"
        # Feature evidence must cover the catalog even when bare pytest runs a short suite.
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-o",
            "testpaths=tests/coverage",
            *pytest_arguments,
            f"--junitxml={junit_output}",
        ]
        result = subprocess.run(command, cwd=root, check=False)
        if start != fingerprints(root, catalog):
            raise CoverageError(
                "source files changed while feature tests were running; run evidence discarded"
            )
        outcomes, junit_digest = _parse_junit(junit_output)
    payload = _test_run_payload(
        dtd_digest=dtd_digest,
        fingerprints=start,
        outcomes=outcomes,
        node_ids=catalog.node_ids,
        junit_digest=junit_digest,
    )
    run_output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with run_output.open("xb") as stream:
            stream.write(json_bytes(payload))
    except FileExistsError as exc:
        raise CoverageError(f"test-run evidence output already exists: {run_output}") from exc
    return result.returncode


def run_outcomes(
    catalog: FeatureCatalog,
    expected_fingerprints: dict[str, object],
    test_run_path: Path | None,
) -> tuple[dict[str, str], dict[str, object]]:
    if test_run_path is None:
        return {}, {"provided": False, "identity_matches": False, "status": "not_provided"}
    run = read_json(test_run_path, "feature test-run evidence")
    if run.get("format") != RUN_FORMAT or run.get("format_version") != RUN_FORMAT_VERSION:
        raise CoverageError("feature test-run format or version is unsupported")
    if run.get("dtd_sha256") != PINNED_DTD_SHA256:
        raise CoverageError("feature test-run is bound to a different DTD")
    actual_fingerprints = mapping(run.get("fingerprints"), "test-run fingerprints")
    if actual_fingerprints != expected_fingerprints:
        raise CoverageError(
            "feature test-run is stale: schema, generated/runtime source, tests, or catalog changed"
        )
    raw_cases = run.get("cases")
    if not isinstance(raw_cases, list):
        raise CoverageError("feature test-run cases must be an array")
    outcomes: dict[str, str] = {}
    for index, raw in enumerate(cast(list[object], raw_cases)):
        item = mapping(raw, f"test-run cases[{index}]")
        node_id = string(item.get("test_id"), f"test-run cases[{index}].test_id")
        status = string(item.get("status"), f"test-run cases[{index}].status")
        if status not in {"passed", "failed", "skipped", "not_run"}:
            raise CoverageError(f"invalid status {status!r} for {node_id!r}")
        if node_id in outcomes:
            raise CoverageError(f"feature test-run repeats node ID {node_id!r}")
        outcomes[node_id] = status
    expected_ids = set(catalog.node_ids)
    if set(outcomes) != expected_ids:
        raise CoverageError(
            "feature test-run case IDs do not match the current feature-case catalog"
        )
    passed = {node for node, status in outcomes.items() if status == "passed"}
    failed = {node for node, status in outcomes.items() if status == "failed"}
    skipped = {node for node, status in outcomes.items() if status == "skipped"}
    return outcomes, {
        "provided": True,
        "identity_matches": True,
        "status": "current",
        "junit_sha256": string(run.get("junit_sha256"), "test-run junit_sha256"),
        "passed_case_count": len(passed),
        "failed_case_count": len(failed),
        "skipped_case_count": len(skipped),
        "not_run_case_count": len(expected_ids - passed - failed - skipped),
    }
