"""Offline API comparison or an explicit upstream DTD check."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .report import SchemaApiDiff, SchemaApiDiffError, WheelApiDiff
from .schema import compare_schemas
from .schema.loading import load_schema_snapshot
from .upstream import PROJECT_ROOT, check_upstream_dtd
from .wheel import compare_wheels


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m tools.schema_api_diff")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("compare", "compare two canonical schema snapshots"),
        ("compare-wheels", "inspect the public declarations in two cdxml-om wheels offline"),
    ):
        compare = commands.add_parser(name, help=help_text)
        compare.add_argument("before", type=Path)
        compare.add_argument("after", type=Path)
        compare.add_argument("--format", choices=("text", "json"), default="text")
        compare.add_argument(
            "--fail-on-breaking",
            action="store_true",
            help="return status 2 for potentially breaking changes",
        )
    upstream = commands.add_parser(
        "check-upstream-dtd", help="explicitly fetch and hash-check the pinned upstream DTD"
    )
    upstream.add_argument("--root", type=Path, default=PROJECT_ROOT)
    upstream.add_argument("--timeout", type=float, default=30.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command in {"compare", "compare-wheels"}:
            result: SchemaApiDiff | WheelApiDiff
            if args.command == "compare-wheels":
                result = compare_wheels(args.before, args.after)
            else:
                before = load_schema_snapshot(args.before)
                after = load_schema_snapshot(args.after)
                result = compare_schemas(before, after)
            print(result.to_json() if args.format == "json" else result.to_text(), end="")
            return 2 if args.fail_on_breaking and result.breaking_count else 0
        digest = check_upstream_dtd(args.root, timeout=args.timeout)
        print(f"Upstream CDXML DTD matches pinned SHA-256: {digest}")
        return 0
    except SchemaApiDiffError as exc:
        print(f"schema API tooling failed: {exc}", file=sys.stderr)
        return 1
