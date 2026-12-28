"""Format an isolated copy of the generated Python package in two Ruff passes."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.schema_compiler.errors import GenerationError


def format_modules(modules: Mapping[str, str], root: Path) -> dict[str, str]:
    """Run Ruff on all modules together, without touching the working tree."""
    with TemporaryDirectory(prefix="cdxml-codegen-") as temp:
        package = Path(temp) / "cdxml_om" / "_generated"
        for name, source in modules.items():
            relative = Path(name)
            if relative.anchor or ".." in relative.parts or relative.suffix != ".py":
                raise GenerationError(f"invalid generated module path: {name!r}")
            path = package / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8", newline="\n")

        for args in (("check", "--select", "I,F401", "--fix"), ("format",)):
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    *args,
                    "--no-cache",
                    "--no-respect-gitignore",
                    "--config",
                    "pyproject.toml",
                    str(package),
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                details = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part)
                raise GenerationError(f"Ruff {args[0]} failed for generated Python:\n{details}")

        return {name: (package / name).read_text(encoding="utf-8") for name in modules}
