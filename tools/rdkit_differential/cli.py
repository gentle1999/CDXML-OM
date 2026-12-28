"""Optional graph-level comparisons between CDXML-OM and RDKit.

This development tool imports RDKit lazily. It is not part of the runtime API
and a reported difference is evidence for investigation, not proof of a CDXML-OM
defect or of RDKit correctness.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import cast

from tools.chemdraw_corpus import CorpusError, load_corpus

from .comparison import DEFAULT_COORDINATE_TOLERANCE
from .rdkit import RDKitUnavailable
from .report import run_differential


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, help="corpus manifest path")
    parser.add_argument("--fixture", action="append", default=[], help="fixture ID to compare")
    parser.add_argument("--coordinate-tolerance", type=float, default=DEFAULT_COORDINATE_TOLERANCE)
    parser.add_argument("--output", type=Path, help="write JSON report to this path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        corpus = load_corpus(args.manifest) if args.manifest is not None else load_corpus()
        report = run_differential(
            corpus,
            fixture_ids=tuple(args.fixture),
            coordinate_tolerance=args.coordinate_tolerance,
        )
    except (CorpusError, OSError, ValueError, RDKitUnavailable) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output is None:
        sys.stdout.write(encoded)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
        outcomes = Counter(
            str(item["outcome"]) for item in cast(list[dict[str, object]], report["fixtures"])
        )
        print(
            f"Wrote RDKit differential report: {args.output} "
            f"({dict(sorted(outcomes.items()))}); differences are investigation evidence."
        )
    return 0
