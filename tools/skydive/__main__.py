"""Build or check a ChemDraw desktop task package."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cdxml_om.core.errors import CDXMLError
from tools.build_visual_samples import VisualSampleError
from tools.skydive.pack import build
from tools.skydive.plan import REMAINING, json_bytes
from tools.skydive.review import check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("build", help="create a fresh folder and ZIP")
    create.add_argument("--output", type=Path, help="new package directory")
    create.add_argument(
        "--remaining", action="store_true", help="only the 10 open acquisitions after experiment 02"
    )
    review = commands.add_parser("check", help="inspect a returned folder without changing it")
    review.add_argument("folder", type=Path)
    review.add_argument("--batch", type=int, help="only inspect this batch's results")
    review.add_argument(
        "--report", type=Path, help="write a new JSON file with hashes and XML diffs"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            name = "CDXML-OM-experiment-03" if args.remaining else "CDXML-Skydive-155"
            folder = args.output or Path("build") / name
            archive = build(folder, remaining=args.remaining)
            count = len(REMAINING) if args.remaining else 155
            print(f"{count} 项待执行，目录 {folder}，压缩包 {archive}")
            return 0
        result = check(args.folder, batch=args.batch)
        if args.report:
            data = json_bytes(result)
            with args.report.open("xb") as stream:
                stream.write(data)
        print("  ".join(f"{key}={value}" for key, value in result["summary"].items()))
        for row in result["tasks"]:
            if row["state"] not in ("recorded", "pending"):
                print(row["task"]["id"], row["state"], *row["errors"], *row["warnings"])
        for path in result["unexpected_files"]:
            print("unexpected", path)
        print("仅核对文件与观察记录，未登记任何 ChemDraw 应用证据。")
        return int(
            bool(result["unexpected_files"])
            or any(state not in ("pending", "recorded") for state in result["summary"])
        )
    except (OSError, ValueError, CDXMLError, VisualSampleError) as exc:
        print(f"skydive: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
