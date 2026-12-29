"""Run the daily pytest selection for a Git diff, from the repository root."""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from tests.paths import ROOT

DOC_TESTS = (
    "tests/unit/tooling/test_documentation.py",
    "tests/unit/tooling/test_readme_badges.py",
    "tests/unit/rdkit/test_drawing_guides.py",
)
# Add short, focused suites to the same editing loop used by bare pytest.
FOCUS = {
    "src/cdxml_om/core/": ("tests/unit/runtime", "tests/unit/editing"),
    "src/cdxml_om/io/": ("tests/unit/runtime", "tests/unit/canvas/test_cds.py"),
    "src/cdxml_om/validation/": ("tests/unit/runtime",),
    "src/cdxml_om/canvas/": (
        "tests/unit/canvas/test_canvas_transactions.py",
        "tests/unit/canvas/test_component_adapters.py",
        "tests/unit/rdkit/test_reaction_scheme.py",
    ),
    "src/cdxml_om/geometry/": (
        "tests/unit/geometry/test_coordinates.py",
        "tests/unit/editing/test_geometry_consistency.py",
        "tests/roundtrip/test_layout_edits.py",
    ),
    "src/cdxml_om/layout/": ("tests/unit/layout", "tests/roundtrip/test_layout_edits.py"),
    "src/cdxml_om/svg/": ("tests/unit/svg", "tests/roundtrip/test_sample_native.py"),
    "src/cdxml_om/_generated/": ("tests/coverage",),
    ("schema/", "tools/schema_", "tests/coverage/", "tests/schema/"): (
        "tests/schema",
        "tests/coverage",
    ),
    "tools/chemdraw_corpus/": (
        "tests/roundtrip/test_chemdraw_corpus.py",
        "tests/roundtrip/test_sample_native.py",
    ),
    "tests/roundtrip/": (
        "tests/roundtrip/test_chemdraw_corpus.py",
        "tests/roundtrip/test_layout_edits.py",
    ),
    (
        ".github/workflows/",
        "tools/check_package.py",
        "tools/release.py",
        "tests/ci.py",
        "tests/conftest.py",
        "pyproject.toml",
        "uv.lock",
    ): ("tests/unit/distribution",),
}


def changed_files(base: str) -> list[str]:
    if not base or not base.strip("0"):
        return []
    command = ["git", "diff", "--no-renames", "--name-only", "-z", "--end-of-options"]
    diff = subprocess.run([*command, base, "HEAD", "--"], capture_output=True)
    if diff.returncode:
        print("Base revision unavailable. Running the core checks.")
        return []
    return [os.fsdecode(name) for name in diff.stdout.split(b"\0") if name]


def is_documentation(path: str) -> bool:
    return (
        path in {"README.md", "README.zh-CN.md", "CHANGELOG.md"}
        or path.startswith("examples/documentation/")
        or (path.startswith("docs/") and path.endswith(".md"))
        or (path.startswith("docs/assets/") and path.endswith(".svg"))
    )


def select(files: list[str]) -> tuple[str, list[str]]:
    docs = [path for path in files if is_documentation(path)]
    if docs and len(docs) == len(files):
        return "docs", list(DOC_TESTS)
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    targets = set(config["tool"]["pytest"]["ini_options"]["testpaths"])
    targets.add(
        "tests/roundtrip/test_chemdraw_samples.py::test_blank_canvas_creates_every_sample_component_and_reopens"
    )
    if docs:
        targets.update(DOC_TESTS)
    for path in files:
        for prefix, suites in FOCUS.items():
            if path.startswith(prefix):
                targets.update(suites)
        if (
            path.startswith("tests/unit/")
            and Path(path).match("test_*.py")
            and (ROOT / path).is_file()
        ):
            targets.add(path)
    # A directory already includes its changed files and any overlapping core tests.
    directories = tuple(path + "/" for path in targets if (ROOT / path).is_dir())
    return "quick", sorted(path for path in targets if not path.startswith(directories))


if __name__ == "__main__":
    mode, selected = select(changed_files(sys.argv[1] if len(sys.argv) > 1 else "HEAD^"))
    print(f"Running {mode} tests", *selected, sep="\n", flush=True)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as stream:
            print(f"mode={mode}", file=stream)
    raise SystemExit(pytest.main(["--durations=5", *selected]))
