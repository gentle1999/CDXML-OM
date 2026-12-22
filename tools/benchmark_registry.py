"""Measure registry and document operations on deterministic synthetic graphs.

Each requested size is the exact number of document-scoped objects: one Page,
one Fragment, and a near-even split of Nodes and Bonds. Fixture construction is
excluded from operation timings. Sampling is capped at 50 ``get`` calls, 25
two-endpoint reference resolutions, and one ``references_to`` call per size so
the pre-index quadratic path remains practical at 50,000 objects. Once explicit
reindexing exists, the report also measures resolving every Bond endpoint.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from cdxml_om import CDXMLDocument
from cdxml_om._generated.models import Bond, Node


def _graph_xml(node_count: int, bond_count: int) -> str:
    if node_count < 2 or bond_count < 1 or bond_count > node_count:
        raise ValueError("benchmark requires at least two nodes and 1..N bonds")
    chunks = ['<CDXML><page id="1"><fragment id="2">']
    for offset in range(node_count):
        node_id = offset + 3
        chunks.append(f'<n id="{node_id}" Element="6" p="{offset} 0"/>')
    first_bond_id = node_count + 3
    for offset in range(bond_count):
        begin_id = offset + 3
        end_id = (offset + 1) % node_count + 3
        chunks.append(f'<b id="{first_bond_id + offset}" B="{begin_id}" E="{end_id}" Order="1"/>')
    chunks.append("</fragment></page></CDXML>")
    return "".join(chunks)


def _measure(operation: Callable[[], object], *, repeats: int = 1) -> float:
    samples: list[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        operation()
        samples.append(time.perf_counter() - start)
    return statistics.median(samples)


def _time_import() -> float:
    command = [sys.executable, "-c", "import cdxml_om"]
    start = time.perf_counter()
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return time.perf_counter() - start


def benchmark_size(size: int) -> dict[str, Any]:
    if size < 6:
        raise ValueError("benchmark sizes must be at least 6 document-scoped objects")
    remaining = size - 2  # Page and Fragment
    node_count = (remaining + 1) // 2
    bond_count = remaining - node_count
    source = _graph_xml(node_count, bond_count)
    load_seconds = _measure(lambda: CDXMLDocument.from_string(source))
    document = CDXMLDocument.from_string(source)
    nodes = document.find(Node)
    bonds = document.find(Bond)
    get_sample = min(50, node_count)
    reference_sample = min(25, bond_count)

    def resolve_ids() -> None:
        for index in range(get_sample):
            result = document.get(Node, index + 3)
            if result is None:
                raise RuntimeError("benchmark fixture lookup unexpectedly failed")

    def resolve_references(sample: int) -> None:
        for index, bond in enumerate(bonds[:sample]):
            if bond.begin is not nodes[index] or bond.end is not nodes[(index + 1) % node_count]:
                raise RuntimeError("benchmark fixture reference resolved to the wrong wrapper")

    def reverse_references() -> None:
        document.objects.references_to(nodes[0])

    has_reindex = hasattr(document, "reindex")
    result: dict[str, Any] = {
        "document_scoped_objects": node_count + bond_count + 2,
        "nodes": node_count,
        "bonds": bond_count,
        "load_seconds": load_seconds,
        "index_build_seconds": _measure(document.reindex) if has_reindex else None,
        "get_id_seconds": _measure(resolve_ids),
        "get_id_calls": get_sample,
        "reference_resolution_seconds": _measure(lambda: resolve_references(reference_sample)),
        "reference_resolution_bonds": reference_sample,
        "full_reference_resolution_seconds": (
            _measure(lambda: resolve_references(bond_count)) if has_reindex else None
        ),
        "full_reference_resolution_bonds": bond_count if has_reindex else 0,
        "references_to_seconds": _measure(reverse_references),
        "references_to_calls": 1,
        "validation_seconds": _measure(document.validate),
        "serialization_seconds": _measure(document.to_string),
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1_000, 10_000, 50_000])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "revision": subprocess.run(
                ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
            ).stdout.strip(),
        },
        "method": {
            "fixture": (
                "exactly size document-scoped objects: Page + Fragment + a near-even "
                "split of Nodes and Bonds"
            ),
            "construction_excluded_from_timings": True,
            "repeats": 1,
            "get_id_calls": "min(50, node_count)",
            "reference_resolution_bonds": "min(25, bond_count), two endpoint accesses each",
            "references_to_calls": 1,
            "import_timing": "fresh Python subprocess; includes interpreter startup",
            "index_build": (
                "document.reindex() when available; null means the implementation "
                "has no explicit persistent index build operation"
            ),
        },
        "import_cdxml_om_seconds": _time_import(),
        "sizes": {str(size): benchmark_size(size) for size in args.sizes},
    }
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output is None:
        print(encoded, end="")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
        print(f"wrote {args.output}")
        print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
