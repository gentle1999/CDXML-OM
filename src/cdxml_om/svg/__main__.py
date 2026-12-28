"""Render one page from a local CDXML file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.errors import CDXMLError

from . import render_page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="input CDXML file")
    parser.add_argument("-o", "--output", type=Path, help="SVG output (default: stdout)")
    parser.add_argument("--page", type=int, default=1, help="logical page number, starting at 1")
    parser.add_argument("--frame", choices=("auto", "page", "content"), default="auto")
    parser.add_argument("--padding", type=float, default=2.0, help="outer margin in points")
    parser.add_argument(
        "--raster-size",
        type=int,
        nargs=2,
        metavar=("WIDTH", "HEIGHT"),
        help="match automatic framing, pen widths, dashes and dots to a ChemDraw raster export",
    )
    parser.add_argument("--strict", action="store_true", help="fail on rendering diagnostics")
    args = parser.parse_args()
    try:
        source: Path = args.source
        output: Path | None = args.output
        if output and output.exists() and source.samefile(output):
            parser.error("the SVG destination must differ from the CDXML source")
        doc = CDXMLDocument.from_file(source)
        page: int = args.page
        if not 1 <= page <= len(doc.pages):
            parser.error(f"page {page} is unavailable ({len(doc.pages)} pages)")
        result = render_page(
            doc.pages[page - 1],
            padding=args.padding,
            frame=args.frame,
            strict=args.strict,
            raster_size=tuple(args.raster_size) if args.raster_size else None,
        )
        for issue in result.issues:
            print(issue, file=sys.stderr)
        if output is None:
            sys.stdout.buffer.write(result.svg.encode("utf-8"))
        else:
            output.write_text(result.svg, encoding="utf-8")
    except (CDXMLError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
