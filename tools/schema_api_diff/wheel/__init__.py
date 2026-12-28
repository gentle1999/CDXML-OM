"""Compare actual declarations from two built cdxml-om wheels, offline."""

from __future__ import annotations

from pathlib import Path
from zipfile import BadZipFile, ZipFile

from ..report import Changes, SchemaApiDiffError, WheelApiDiff
from .source import WheelSource
from .surface import Member, surface


def _read(path: Path) -> tuple[str, dict[str, Member]]:
    try:
        with ZipFile(path) as archive:
            source = WheelSource(archive)
            return source.version(), surface(source)
    except (OSError, BadZipFile, SyntaxError, ValueError, ImportError, RuntimeError) as exc:
        raise SchemaApiDiffError(f"cannot inspect {path}: {exc}") from exc


def compare_wheels(before: Path, after: Path) -> WheelApiDiff:
    """Conservatively flag removals, changes and new mandatory creation keys."""
    old_version, old = _read(before)
    new_version, new = _read(after)
    changes = Changes()
    for path in old.keys() | new.keys():
        if path not in old:
            added = new[path]
            changes.record(
                f"{added.kind}-added",
                path,
                None,
                added.declaration,
                breaking=added.required and path.rpartition(".")[0] in old,
            )
        elif path not in new:
            removed = old[path]
            changes.record(f"{removed.kind}-removed", path, removed.declaration, None)
        elif old[path] != new[path]:
            left, right = old[path], new[path]
            changes.record(f"{right.kind}-changed", path, left.declaration, right.declaration)
    return WheelApiDiff(old_version, new_version, changes.ordered())
