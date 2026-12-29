from __future__ import annotations

import re
from pathlib import Path
from typing import cast

import yaml
from tests.ci import DOC_TESTS, FOCUS, select
from tests.paths import ROOT
from tools.check_package import supported_python_versions

WORKFLOW_PATH = ROOT / ".github" / "workflows" / "release.yml"
PINNED_ACTION = re.compile(r"[^@\s]+@[0-9a-f]{40}\Z")


def _workflow(path: Path = WORKFLOW_PATH) -> dict[str, object]:
    parsed: object = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert isinstance(parsed, dict)
    return cast(dict[str, object], parsed)


def _mapping(value: object) -> dict[str, object]:
    assert isinstance(value, dict)
    return cast(dict[str, object], value)


def _list(value: object) -> list[object]:
    assert isinstance(value, list)
    return cast(list[object], value)


def _job(workflow: dict[str, object], name: str) -> dict[str, object]:
    jobs = _mapping(workflow["jobs"])
    return _mapping(jobs[name])


def _steps(job: dict[str, object]) -> list[dict[str, object]]:
    return [_mapping(step) for step in _list(job["steps"])]


def _run_scripts(job: dict[str, object]) -> list[str]:
    return [step["run"] for step in _steps(job) if isinstance(step.get("run"), str)]


def _action_steps(job: dict[str, object], action_prefix: str) -> list[dict[str, object]]:
    return [
        step
        for step in _steps(job)
        if isinstance(step.get("uses"), str) and cast(str, step["uses"]).startswith(action_prefix)
    ]


def _permissions(job: dict[str, object]) -> dict[str, object]:
    return _mapping(job.get("permissions", {}))


def _needs(job: dict[str, object]) -> set[str]:
    raw_needs = job["needs"]
    if isinstance(raw_needs, str):
        return {raw_needs}
    return {str(value) for value in _list(raw_needs)}


def _find_values(node: object, key_name: str) -> list[object]:
    if isinstance(node, dict):
        mapping = cast(dict[object, object], node)
        return [
            value
            for key, child in mapping.items()
            for value in ([child] if key == key_name else []) + _find_values(child, key_name)
        ]
    if isinstance(node, list):
        return [value for child in node for value in _find_values(child, key_name)]
    return []


def test_release_workflow_is_tag_only_and_preserves_the_on_key() -> None:
    workflow = _workflow()
    triggers = _mapping(workflow["on"])

    assert triggers == {"push": {"tags": ["v*"]}}
    assert "pull_request_target" not in WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "workflow_dispatch" not in triggers


def test_every_github_action_is_pinned_to_a_full_commit_sha() -> None:
    workflow = _workflow()
    jobs = _mapping(workflow["jobs"])
    references: list[str] = []
    for job_value in jobs.values():
        for step in _steps(_mapping(job_value)):
            action = step.get("uses")
            if isinstance(action, str):
                references.append(action)

    assert references
    assert all(PINNED_ACTION.fullmatch(reference) for reference in references)


def test_build_job_runs_all_quality_and_package_gates_against_its_built_artifacts() -> None:
    workflow = _workflow()
    build = _job(workflow, "build")
    scripts = _run_scripts(build)
    command_text = "\n".join(scripts).lower()

    for required in (
        "ruff check",
        "ruff format --check",
        "pyright",
        "mypy",
        "pytest tests --exhaustive --ignore=tests/coverage",
        "schema_compiler test-features",
        "-- tests/coverage",
        "tools.run_notebooks --check",
        "tools.chemdraw_corpus validate",
        "schema_compiler check",
        "schema_compiler build",
        "tools/check_package.py",
    ):
        assert required in command_text

    package_check = next(line for line in command_text.splitlines() if "check_package.py" in line)
    assert "--dist-dir" in package_check
    assert "--all-python-versions" in package_check
    assert "packages" in package_check
    assert "uv build" in command_text
    assert "--no-create-gitignore" in command_text
    assert "python -m tools.release" in command_text
    assert "--packages-dir" in command_text
    assert "--bundle-dir" in command_text
    assert '--tag "$release_tag"' in command_text
    assert '--github-output "$github_output"' in command_text
    assert 'git merge-base --is-ancestor "$release_sha" fetch_head' in command_text
    release_step = next(
        step
        for step in _steps(build)
        if isinstance(step.get("run"), str) and "python -m tools.release" in step["run"]
    )
    assert _mapping(release_step["env"]).get("RELEASE_TAG") == "${{ github.ref_name }}"


def test_ci_runs_each_supported_python_on_every_event() -> None:
    ci = _workflow(WORKFLOW_PATH.with_name("ci.yml"))
    triggers = _mapping(ci["on"])
    assert set(triggers) == {"push", "pull_request", "workflow_dispatch"}
    assert _mapping(triggers["push"]) == {"branches": ["main"]}
    assert _mapping(ci["permissions"]) == {"contents": "read"}
    checks = _job(ci, "checks")
    assert all(PINNED_ACTION.fullmatch(str(s["uses"])) for s in _steps(checks) if "uses" in s)
    strategy = _mapping(checks["strategy"])
    assert strategy["matrix"] == {"python-version": supported_python_versions()}
    assert strategy["fail-fast"] == "false"
    (setup,) = _action_steps(checks, "actions/setup-python@")
    assert _mapping(setup["with"])["python-version"] == "${{ matrix.python-version }}"
    (selected,) = (step for step in _steps(checks) if step.get("id") == "scope")
    assert selected["if"] == "github.event_name != 'workflow_dispatch'"
    (full,) = (step for step in _steps(checks) if "pytest tests" in str(step.get("run")))
    assert full["if"] == "github.event_name == 'workflow_dispatch'"

    command_text = "\n".join(_run_scripts(checks)).lower()
    for required in (
        "ruff check",
        "ruff format --check",
        "pyright",
        "mypy",
        'python -m tests.ci "$base_sha"',
        "--extra rdkit",
        "tools.run_notebooks --check",
        "tools.chemdraw_corpus validate",
        "tools.svg_coverage check",
        "schema_compiler check",
        "schema_compiler build",
        "git diff --exit-code",
        "tools/check_package.py",
    ):
        assert required in command_text


def test_ci_selects_docs_only_for_an_exclusively_documentation_diff() -> None:
    docs = [
        "README.md",
        "docs/zh-CN/index.md",
        "docs/assets/en/x.svg",
        "examples/documentation/diagrams.py",
    ]
    assert select(docs) == ("docs", list(DOC_TESTS))
    mode, core = select([])
    assert mode == "quick" and "tests/roundtrip/test_canvas_parts.py" in core
    mode, mixed = select([*docs, "src/cdxml_om/svg/_page.py"])
    assert mode == "quick"
    assert set(DOC_TESTS) | {"tests/unit/svg", "tests/roundtrip/test_canvas_parts.py"} <= set(mixed)
    assert "tests/unit/svg/test_document.py" not in mixed
    assert "tests/coverage" not in mixed
    assert "tests/coverage" in select(["schema/canonical/objects.yaml"])[1]


def test_ci_focused_suites_exist_and_include_changed_unit_tests() -> None:
    test = "tests/unit/geometry/test_page.py"
    deleted = "tests/unit/geometry/test_removed.py"
    _, targets = select([test, deleted])
    assert test in targets and deleted not in targets
    for path in [*targets, *DOC_TESTS, *(p for group in FOCUS.values() for p in group)]:
        assert (ROOT / path.split("::")[0]).exists(), path


def test_privileged_jobs_only_receive_scoped_permissions_after_upstream_success() -> None:
    workflow = _workflow()
    assert _mapping(workflow["permissions"]) == {"contents": "read"}
    jobs = _mapping(workflow["jobs"])
    pypi = _job(workflow, "publish-pypi")
    github_release = _job(workflow, "github-release")

    assert _permissions(pypi) == {"id-token": "write"}
    assert _permissions(github_release) == {"contents": "write"}
    environment = pypi["environment"]
    environment_name = (
        environment if isinstance(environment, str) else _mapping(environment).get("name")
    )
    assert environment_name == "pypi"
    assert _needs(pypi) == {"build"}
    assert _needs(github_release) >= {"build", "publish-pypi"}
    assert {
        name for name, value in jobs.items() if "write" in _permissions(_mapping(value)).values()
    } == {"publish-pypi", "github-release"}
    assert "PYPI_TOKEN" not in WORKFLOW_PATH.read_text(encoding="utf-8")

    release_env = _mapping(github_release["env"])
    assert release_env.get("RELEASE_TAG") == "${{ needs.build.outputs.tag }}"
    assert release_env.get("RELEASE_VERSION") == "${{ needs.build.outputs.version }}"
    assert release_env.get("RELEASE_PRERELEASE") == "${{ needs.build.outputs.prerelease }}"


def test_privileged_jobs_download_and_verify_the_same_bundle_without_checkout_or_build() -> None:
    workflow = _workflow()
    jobs = _mapping(workflow["jobs"])
    for name in ("publish-pypi", "github-release"):
        job = _mapping(jobs[name])
        actions = _action_steps(job, "actions/download-artifact@")
        assert len(actions) == 1
        assert _mapping(actions[0].get("with", {})).get("name") == "release-dist"
        scripts = _run_scripts(job)
        assert any("sha256sum --check --strict" in script for script in scripts)
        assert not any("actions/checkout@" in str(step.get("uses", "")) for step in _steps(job))
        assert not any(
            any(command in script for command in ("uv build", "uv sync", "pip install", "uv pip"))
            for script in scripts
        )
        allowed_actions = (
            "actions/download-artifact@",
            "pypa/gh-action-pypi-publish@",
        )
        assert all(
            any(str(step.get("uses", "")).startswith(prefix) for prefix in allowed_actions)
            for step in _steps(job)
            if step.get("uses") is not None
        )

    pypi_action_steps = _action_steps(
        _mapping(jobs["publish-pypi"]), "pypa/gh-action-pypi-publish@"
    )
    assert len(pypi_action_steps) == 1
    pypi_config = _mapping(pypi_action_steps[0].get("with", {}))
    assert "release-bundle/packages" in str(pypi_config.get("packages-dir", ""))
    assert pypi_config.get("skip-existing") == "false"

    upload_steps = _action_steps(_mapping(jobs["build"]), "actions/upload-artifact@")
    release_uploads = [
        _mapping(step.get("with", {}))
        for step in upload_steps
        if _mapping(step.get("with", {})).get("name") == "release-dist"
    ]
    assert len(release_uploads) == 1
    upload_config = release_uploads[0]
    uploaded_paths = {
        line.strip() for line in str(upload_config.get("path", "")).splitlines() if line.strip()
    }
    assert uploaded_paths == {
        "dist/release-bundle/packages/*.whl",
        "dist/release-bundle/packages/*.tar.gz",
        "dist/release-bundle/SHA256SUMS",
    }
    assert any(
        _mapping(step.get("with", {})).get("name") == "release-feature-evidence"
        for step in upload_steps
    )


def test_shell_commands_use_quoted_tag_environment_not_inline_github_context() -> None:
    workflow = _workflow()
    run_scripts = [
        script
        for job in _mapping(workflow["jobs"]).values()
        for script in _run_scripts(_mapping(job))
    ]
    assert "${{ github.ref_name }}" in _find_values(workflow, "RELEASE_TAG")
    assert all("${{" not in script for script in run_scripts)
    release_job = _job(workflow, "github-release")
    release_text = "\n".join(_run_scripts(release_job)).lower()
    assert "gh release create" in release_text
    assert "--verify-tag" in release_text
    assert '"$release_tag"' in release_text
    assert "release-bundle/packages/*.whl" in release_text
    assert "release-bundle/packages/*.tar.gz" in release_text
    assert "release-bundle/sha256sums" in release_text
    assert 'if [[ "$release_prerelease" == "true" ]]' in release_text
    assert "prerelease_args+=(--prerelease)" in release_text
    assert "--clobber" not in release_text
    assert "--skip-existing" not in "\n".join(_run_scripts(_job(workflow, "publish-pypi"))).lower()
