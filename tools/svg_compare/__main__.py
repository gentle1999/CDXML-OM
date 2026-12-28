"""Compare one or more CDXML files with local PNG exports in a single offline HTML file."""

from __future__ import annotations

import argparse
from pathlib import Path

from cdxml_om.core.errors import CDXMLError

from .report import Pair, write_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pair", nargs=2, action="append", type=Path, metavar=("CDXML", "PNG"), required=True
    )
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument(
        "--on-white", action="store_true", help="compare ink on white, ignoring white panels"
    )
    parser.add_argument("--credit", default="", help="attribution included with every drawing")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    pairs: list[tuple[Path, Path]] = args.pair
    try:
        write_report(
            [Pair(src, png, args.credit, args.page, on_white=args.on_white) for src, png in pairs],
            args.output,
        )
    except (CDXMLError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
