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
import gc
import json
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from cdxml_om import Bond, CDXMLDocument, Node, TextRun

if TYPE_CHECKING:
    from cdxml_om.creation import NodeValues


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


def _index_nodes(count: int) -> float:
    """Measure repeated descriptor access from a fresh, unmaterialized collection."""
    source = (
        '<CDXML><page id="1"><fragment id="2">'
        + "".join(f'<n id="{i + 3}" p="0 0"/>' for i in range(count))
        + "</fragment></page></CDXML>"
    )
    document = CDXMLDocument.from_string(source)
    fragment = document.pages[0].fragments[0]
    gc.collect()
    start = time.perf_counter()
    nodes = [fragment.nodes[i] for i in range(len(fragment.nodes))]
    elapsed = time.perf_counter() - start
    if (
        len(nodes) != count
        or nodes[0] is not document.get(3)
        or nodes[-1] is not document.get(count + 2)
    ):
        raise RuntimeError("indexed reads did not preserve node identity and order")
    return elapsed


def _create_nodes(count: int, *, batch: bool) -> float:
    """Time creation only, then verify all IDs, wrapper identity and validation."""
    document = CDXMLDocument.from_string('<CDXML><page id="1"><fragment id="2"/></page></CDXML>')
    nodes = document.pages[0].fragments[0].nodes
    records: list[NodeValues] = [{"element": 6} for _ in range(count)]
    gc.collect()
    start = time.perf_counter()
    if batch:
        created = nodes.create_many(records)
    else:
        created = [nodes.create(element=6) for _ in range(count)]
    elapsed = time.perf_counter() - start
    if created != nodes.all() or not document.validate().is_valid:
        raise RuntimeError("creation did not produce the requested valid collection")
    if len(created) != count or any(
        node is not document.get(Node, index) for index, node in enumerate(created, start=3)
    ):
        raise RuntimeError("creation did not preserve node order and identity")
    return elapsed


def _font_reads(rows: int, repeats: int) -> float:
    """Resolve 1,000 links while varying the number of distinct table-local IDs."""
    fonts = "".join(f'<font id="{i + 1}" name="F{i}"/>' for i in range(rows))
    content = "".join(f'<s font="{i % rows + 1}">x</s>' for i in range(1_000))
    document = CDXMLDocument.from_string(
        f'<CDXML><fonttable>{fonts}</fonttable><page id="1"><t id="2">{content}</t></page></CDXML>'
    )
    runs = document.find(TextRun)
    expected = document.fonts
    elapsed = _measure(lambda: [run.font_resource for run in runs], repeats=repeats)
    if any(run.font_resource is not expected[i % rows] for i, run in enumerate(runs)):
        raise RuntimeError("a table-local font link resolved to the wrong row")
    return elapsed


def _validate_resource_links(runs: int, rows: int, repeats: int) -> float:
    fonts = "".join(f'<font id="{i + 1}" name="test-{i}"/>' for i in range(rows))
    colors = "".join(f'<color r="{i / rows}" g="0" b="0"/>' for i in range(rows))
    content = "".join(f'<s font="{i % rows + 1}" color="{i % rows + 2}">x</s>' for i in range(runs))
    document = CDXMLDocument.from_string(
        f"<CDXML><colortable>{colors}</colortable><fonttable>{fonts}</fonttable>"
        f'<page id="1"><t id="2">{content}</t></page></CDXML>'
    )

    def validate() -> None:
        if not document.validate().is_valid:
            raise RuntimeError("invalid synthetic resource fixture")

    return _measure(validate, repeats=repeats)


def benchmark_runtime() -> dict[str, Any]:
    """Median of three samples, excluding parsing and fixture creation."""
    repeats = 3
    rows = 128
    return {
        "repeats": repeats,
        "statistic": "median",
        "indexed_node_reads_seconds": {
            str(count): statistics.median(_index_nodes(count) for _ in range(repeats))
            for count in (500, 1_000, 2_000)
        },
        "create_node_seconds": {
            str(count): statistics.median(_create_nodes(count, batch=False) for _ in range(repeats))
            for count in (400, 800, 1_600)
        },
        "create_many_nodes_seconds": {
            str(count): statistics.median(_create_nodes(count, batch=True) for _ in range(repeats))
            for count in (400, 800, 1_600)
        },
        "read_1000_font_links_seconds_by_rows": {
            str(count): _font_reads(count, repeats) for count in (1, 16, 128, 256)
        },
        "font_rows": rows,
        "color_rows": rows,
        "validation_seconds_by_text_runs": {
            str(count): _validate_resource_links(count, rows, repeats) for count in (1_000, 4_000)
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1_000, 10_000, 50_000])
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--include-runtime",
        action="store_true",
        help="Also measure child reads, single and batch creation, font reads and validation.",
    )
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
    if args.include_runtime:
        report["runtime"] = benchmark_runtime()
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
