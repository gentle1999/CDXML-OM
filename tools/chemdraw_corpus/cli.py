"""Validate and exercise the source-grounded ChemDraw fixture corpus.

The manifest distinguishes XML-authored application metadata from actual
ChemDraw application evidence. This module checks provenance and file hashes;
it cannot establish that a file was opened or saved by ChemDraw.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .candidates import EDIT_MODES, prepare_candidates
from .catalog import load_corpus, update_indexes
from .evidence import validate_evidence
from .records import DEFAULT_EVIDENCE, DEFAULT_MANIFEST, CorpusError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate", help="validate manifest, hashes, indexes, and evidence"
    )
    validate_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    validate_parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)

    index_parser = subparsers.add_parser("index", help="regenerate version and feature indexes")
    index_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    index_parser.add_argument(
        "--check", action="store_true", help="check generated indexes without writing"
    )

    evidence_parser = subparsers.add_parser(
        "validate-evidence", help="validate application evidence and hashes"
    )
    evidence_parser.add_argument("--file", type=Path, default=DEFAULT_EVIDENCE)
    evidence_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)

    prepare_parser = subparsers.add_parser(
        "prepare-candidates", help="prepare zero-edit and controlled-edit ChemDraw candidates"
    )
    prepare_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    prepare_parser.add_argument("--fixture", required=True)
    prepare_parser.add_argument("--output-dir", type=Path, required=True)
    prepare_parser.add_argument("--edit", choices=EDIT_MODES, default="auto")
    prepare_parser.add_argument(
        "--force", action="store_true", help="replace candidate files with matching names"
    )
    samples = subparsers.add_parser(
        "samples", help="rebuild all bundled ChemDraw 26 examples from logical Canvas components"
    )
    samples.add_argument(
        "--samples-dir",
        type=Path,
        help="defaults to CHEMDRAW_SAMPLES or the macOS application bundle",
    )
    samples.add_argument("--output-dir", type=Path, default=Path("build/chemdraw-samples"))
    mode = samples.add_mutually_exclusive_group()
    mode.add_argument(
        "--export-native",
        action="store_true",
        help="open temporary copies of all originals and both sets of generated files in "
        "ChemDraw on macOS, export PNGs, then compare (default: verify existing exports)",
    )
    mode.add_argument(
        "--structure-only",
        action="store_true",
        help="only check Canvas construction and internal SVG consistency, no native comparison",
    )
    samples.add_argument(
        "--native-dir", type=Path, help="ChemDraw export directory (default: OUTPUT/native)"
    )
    samples.add_argument(
        "--raster-width",
        type=int,
        metavar="PIXELS",
        help="rasterize the source and both Canvas SVGs with resvg-py and compare the PNGs",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "samples":
            from .samples import installed, run

            return run(
                args.samples_dir or installed(),
                args.output_dir,
                raster_width=args.raster_width,
                native_dir=args.native_dir,
                export_native=args.export_native,
                structure_only=args.structure_only,
            )
        if args.command in {"validate", "validate-evidence"}:
            corpus = load_corpus(args.manifest, validate_application_evidence=False)
            evidence_path = args.evidence if args.command == "validate" else args.file
            count = validate_evidence(evidence_path, corpus=corpus)
            print(f"Valid application evidence records: {count}")
            print("The validator checks metadata and hashes; it cannot observe ChemDraw execution.")
            if args.command == "validate-evidence":
                return 0
            update_indexes(corpus, check_only=True)
            print(f"Valid corpus fixtures: {len(corpus.fixtures)}")
            if count == 0:
                print("No ChemDraw application verification evidence is registered.")
            return 0

        corpus = load_corpus(args.manifest)
        if args.command == "index":
            update_indexes(corpus, check_only=args.check)
            verb = "checked" if args.check else "updated"
            print(f"{verb} indexes for {len(corpus.fixtures)} corpus fixtures")
            return 0
        if args.command == "prepare-candidates":
            paths = prepare_candidates(
                corpus, args.fixture, args.output_dir, overwrite=args.force, edit=args.edit
            )
            print("Prepared candidate files (not application evidence):")
            for path in paths:
                print(path)
            return 0
        raise CorpusError(f"unsupported command: {args.command}")
    except (CorpusError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
