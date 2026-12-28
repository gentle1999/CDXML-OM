"""Check a returned task directory against a known plan, never supplied paths."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from cdxml_om.core.errors import CDXMLError
from tools.skydive.compare import inspect_output
from tools.skydive.pack import FIELDS
from tools.skydive.plan import CREATE, READ_ONLY, Plan, Task, digest, make_followup_plan, make_plan


@dataclass
class Review:
    task: Task
    status: str
    observation: str
    environment: dict[str, str]
    input_sha256: str = ""
    output_sha256: str = ""
    xml: dict[str, Any] = field(default_factory=dict[str, Any])
    errors: list[str] = field(default_factory=list[str])
    warnings: list[str] = field(default_factory=list[str])

    @property
    def state(self) -> str:
        if self.errors:
            return "invalid"
        if self.status in ("failed", "blocked", "pending"):
            return self.status
        return "review" if self.warnings else "recorded"


def _read(folder: Path, name: str) -> bytes | None:
    # Paths are derived from the in-repository plan, never the returned manifest.
    path = folder / name
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"symbolic link in task package: {name}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"expected a regular file: {name}")
    return path.read_bytes()


def _observations(folder: Path, tasks: list[Task]) -> list[Review]:
    path = f"observations/{tasks[0].batch:02}-results.txt"
    data = _read(folder, path)
    if data is None:
        raise ValueError(f"missing {path}")
    env: dict[str, str] = {}
    lines: dict[str, tuple[str, str]] = {}
    for i, row in enumerate(data.decode("utf-8-sig").splitlines(), 1):
        row = row.strip()
        if not row or row.startswith("#"):
            continue
        if "|" not in row:
            key, sep, value = row.partition("=")
            key = key.strip()
            if not sep or key in env:
                raise ValueError(f"{path}:{i}: invalid or duplicate header")
            env[key] = value.strip()
        else:
            parts = [part.strip() for part in row.split("|")]
            if len(parts) != 3 or parts[0] in lines:
                raise ValueError(f"{path}:{i}: invalid or duplicate task row")
            lines[parts[0]] = (parts[1], parts[2])
    headers: set[str] = set(FIELDS)
    if tasks[0].scenario == CREATE:
        headers.update(("creator", "rights", "rights_basis"))
    if set(env) != headers or set(lines) != {t.id for t in tasks}:
        raise ValueError(f"{path}: missing or unexpected headers or task IDs")
    return [Review(task, *lines[task.id], env) for task in tasks]


def _check_observation(row: Review) -> None:
    env = row.environment
    if row.status == "pending":
        if row.observation:
            row.errors.append("observation_without_status")
        return
    if not row.observation:
        row.errors.append("missing_observation")
    if row.status in {"failed", "blocked"}:
        return  # A blocking dialog can precede even the application version check.
    target = "opened" if row.task.scenario == READ_ONLY else "reopened"
    if row.status != target:
        row.errors.append("invalid_status")
    if not all(env[key].strip() for key in FIELDS) or env["application"].casefold() not in {
        "chemdraw",
        "chemdraw professional",
    }:
        row.errors.append("missing_or_invalid_environment")
    try:
        if date.fromisoformat(env["date"]).isoformat() != env["date"]:
            row.errors.append("invalid_date")
    except ValueError:
        row.errors.append("invalid_date")
    if row.task.scenario == CREATE:
        if env["creator"] in ("", "null"):
            row.warnings.append("creator_unconfirmed")
        if env["rights"] == "unknown" or not env["rights_basis"]:
            row.warnings.append("rights_unconfirmed")


def _review_files(folder: Path, plan: Plan, row: Review) -> None:
    task = row.task
    source = plan.files.get(task.input)
    if task.input:
        data = _read(folder, task.input)
        row.input_sha256 = digest(data) if data is not None else ""
        if data != source:
            row.errors.append("input_changed_or_missing")
    sidecar = task.candidate_manifest
    if sidecar and _read(folder, sidecar) != plan.files[sidecar]:
        row.errors.append("candidate_manifest_changed_or_missing")
    if not task.output:
        return
    output = _read(folder, task.output)
    if output is None:
        if row.status == "reopened":
            row.errors.append("missing_output")
        return
    if row.status == "pending":
        row.errors.append("output_without_observation")
    elif row.status == "blocked":
        # An earlier file can be present when Save As was cancelled.
        row.warnings.append("blocked_with_output")
    row.output_sha256 = digest(output)
    if row.output_sha256 == task.input_sha256:
        row.warnings.append("byte_identical_to_input")
    try:
        row.xml = inspect_output(task, source, output, row.warnings)
    except (CDXMLError, ValueError, OverflowError) as exc:
        row.errors.append(f"invalid_cdxml: {exc}")
        return
    # CreationProgram can be inherited. A mismatch is a prompt for investigation.
    embedded = re.fullmatch(r"ChemDraw (\d+(?:\.\d+){3})", row.xml["creation_program"] or "")
    version = re.match(r"(\d+\.\d+\.\d+(?:\.\d+)?)", row.environment["version"])
    build = re.match(r"\d+", row.environment["build"])
    if embedded and version:
        reported = version[1]
        if reported.count(".") == 2 and build:
            reported += "." + build[0]
        if reported.count(".") == 3 and reported != embedded[1]:
            row.warnings.append("creation_program_version_differs")


def check(folder: Path, *, batch: int | None = None) -> dict[str, Any]:
    """Read only; a recorded observation is never application verification."""
    manifest = _read(folder, "manifest.json")
    for factory in (make_followup_plan, make_plan):
        plan = factory()
        if manifest == plan.files["manifest.json"]:
            break
    else:
        raise ValueError("missing or modified manifest.json; use the matching task pack version")
    batches = plan.batches()
    if batch is not None and batch not in batches:
        raise ValueError(f"unknown batch {batch}")
    rows: list[Review] = []
    for n, tasks in batches.items():
        if batch is not None and n != batch:
            continue
        for row in _observations(folder, tasks):
            _check_observation(row)
            _review_files(folder, plan, row)
            rows.append(row)

    inputs = {t.input_sha256: t.id for t in plan.tasks if t.input}
    outputs = Counter(r.output_sha256 for r in rows if r.output_sha256)
    for row in rows:
        if row.output_sha256 in inputs and inputs[row.output_sha256] != row.task.id:
            row.warnings.append("identical_to_other_input:" + inputs[row.output_sha256])
        if outputs[row.output_sha256] > 1:
            row.warnings.append("duplicate_output")

    unexpected: list[str] = []
    names = {t.output for t in plan.tasks if t.output}
    for subdir in ("saved", "collected"):
        directory = folder / subdir
        # Some archivers drop unused, empty directories from a returned follow-up pack.
        if (
            not any(p.startswith(subdir + "/") for p in names)
            and not directory.is_symlink()
            and not directory.exists()
        ):
            continue
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"missing or unsafe output directory: {subdir}")
        for path in directory.iterdir():
            relative = path.relative_to(folder).as_posix()
            if relative not in names:
                unexpected.append(relative)
    return {
        "schema_version": 1,
        "application_evidence": False,
        "summary": dict(Counter(row.state for row in rows)),
        "unexpected_files": sorted(unexpected),
        "tasks": [dict(asdict(row), state=row.state) for row in rows],
    }
