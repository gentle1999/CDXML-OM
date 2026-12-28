"""Acquire pinned SDK snapshots and emit a factual CDXML evidence catalog.

This is an explicit development tool. It is not imported by runtime code and
does not fetch sources unless invoked. The output contains extracted facts,
locators, and source digests; archived SDK HTML is not copied into the repo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.schema_importer.common import write_text_output
from tools.schema_importer.errors import ImporterError
from tools.spec_evidence.archive import load_pins
from tools.spec_evidence.focused import build_focused_evidence
from tools.spec_evidence.inventory import build_evidence
from tools.spec_evidence.records import EvidenceAcquisitionError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="explicitly fetch primary SDK snapshots from Internet Archive",
    )
    parser.add_argument(
        "--output",
        default="-",
        help="write the extracted factual catalog here, or - for stdout (default: -)",
    )
    parser.add_argument(
        "--pins",
        type=Path,
        help="reacquire exact Memento URLs and verify SHA-256 values from an evidence catalog",
    )
    parser.add_argument(
        "--focused-only",
        action="store_true",
        help="acquire the focused detailed property/datatype evidence catalog",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace an existing output file when explicitly requested",
    )
    arguments = parser.parse_args(argv)
    if not arguments.fetch:
        parser.error("source acquisition requires the explicit --fetch flag")
    try:
        pins = load_pins(arguments.pins)
        evidence = build_focused_evidence(pins) if arguments.focused_only else build_evidence(pins)
    except EvidenceAcquisitionError as exc:
        print(f"spec evidence acquisition failed: {exc}", file=sys.stderr)
        return 2
    content = json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        if not write_text_output(arguments.output, content, force=arguments.force):
            sys.stdout.write(content)
    except ImporterError as exc:
        print(f"spec evidence output failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
