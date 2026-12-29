"""Check or regenerate the SVG matrix and compare its native references."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from lxml import etree

from cdxml_om import CDXMLError
from tools.chemdraw_corpus.records import read_json
from tools.svg_compare.report import write_report

from .browser import capture
from .layout import LAYOUT_BASELINE, capture_layout, check_layout, summary
from .matrix import Status, evaluate
from .movements import MOVEMENT_BASELINE, capture_movements, check_movements
from .report import compare_layout, comparisons, report, update_docs
from .samples import BASELINE
from .sweep import SWEEP_BASELINE, capture_sweep, viewport_cases
from .viewports import checked_digests


def _json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.svg_coverage", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify inputs, SVGs, controls and documentation offline")
    commands.add_parser("docs", help="regenerate both Markdown tables from verified evidence")
    export = commands.add_parser(
        "report", help="write the verified feature matrix as JSON to stdout"
    )
    export.add_argument("--measurements", type=Path, default=BASELINE)
    measure = commands.add_parser("measure", help="use Playwright to write candidate pixel counts")
    mode = measure.add_mutually_exclusive_group()
    mode.add_argument("--layout", action="store_true", help="replay controlled OM edits")
    mode.add_argument(
        "--movements", action="store_true", help="measure default crops for outward atom edits"
    )
    mode.add_argument(
        "--sweep", action="store_true", help="check the crops of all ten edit operations"
    )
    measure.add_argument("-o", "--output", type=Path, required=True)
    compare = commands.add_parser("compare", help="bundle an attributed offline HTML comparison")
    compare.add_argument("--layout", action="store_true", help="show live edits for C references")
    compare.add_argument("names", nargs="*", help="sample names such as B01 C01 FigS27")
    compare.add_argument(
        "--controls", action="store_true", help="include each region's deliberate defect"
    )
    compare.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        if args.command in ("measure", "compare"):
            output: Path = args.output
            if output.exists():
                raise ValueError(f"choose a new output path: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            if args.command == "compare" and args.layout:
                compare_layout(args.names, output, controls=args.controls)
            elif args.command == "compare":
                write_report(comparisons(args.names, controls=args.controls), output)
            else:
                if args.sweep:
                    candidate = capture_sweep()
                    records = checked_digests(candidate, viewport_cases())
                    print(f"{len(records)} original and edited drawings with no clipped foreground")
                elif args.movements:
                    candidate = capture_movements()
                    print(check_movements(candidate))
                elif args.layout:
                    candidate = capture_layout()
                    print(summary(check_layout(candidate)))
                else:
                    candidate = capture()
                    evaluate(candidate)
                output.write_text(_json(candidate) + "\n", encoding="utf-8")
            print(output)
            return 0
        matrix = evaluate(read_json(getattr(args, "measurements", BASELINE)))
        if args.command == "report":
            print(_json(report(matrix)))
        else:
            update_docs(matrix, check=args.command == "check")
            totals = Counter(row.status for row in matrix.rows)
            print(f"{len(matrix.rows)} SVG features, {len(matrix.measurements.pages)} references")
            print(" ".join(f"{status}={totals[status]}" for status in Status))
            pixels = matrix.measurements.page_totals
            print(f"Whole page pixels beyond 2 px  missed={pixels.missed} extra={pixels.extra}")
            if args.command == "check":
                print(summary(check_layout(read_json(LAYOUT_BASELINE))))
                print(check_movements(read_json(MOVEMENT_BASELINE)))
                # The exhaustive round-trip suite verifies every live digest
                # as part of its independent edits, including both viewports.
                records = checked_digests(read_json(SWEEP_BASELINE), viewport_cases())
                print(f"Edit sweep {len(records)} viewport records, no clipped foreground")
        return 0
    except (OSError, ValueError, etree.Error, CDXMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
