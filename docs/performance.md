# Runtime performance baseline

English | [简体中文](zh-CN/performance.md)

## Geometry after an edit

Run the [geometry workload checks](../tests/unit/geometry/test_sparse_geometry.py)
in the development environment. They check the work done at a read boundary,
independent of CPU speed.

```sh
python -m pytest -q tests/unit/geometry/test_sparse_geometry.py
```

- Translate a group of 1, 100 or 500 two-atom fragments. Reading one point
  requires one parent transform and no per-atom overrides. A saved group
  frame can also update the document crop without visiting the other fragments.
- Queue 1,000 movements on one page and render a second independent page.
  The render leaves those requests queued without scanning them.
- Measure FigS27 and FigS31, move one atom by `(5, 2)` points and read its
  position. The tests forbid a full traversal or copy of the cached graph,
  marks and frame tables. The first measurement and the cost of writing
  the full SVG are separate from this check.

[Automatic layout](layout.md) describes edits that require a wider update.

## Collection and resource benchmarks

Run [the registry benchmark](../tools/benchmark_registry.py) with
`--include-runtime` to measure collection and resource operations. The JSON `runtime` section
reports the median of three runs in seconds, excluding parsing and fixture
creation.

```sh
uv run --no-sync python -m tools.benchmark_registry \
  --sizes 1000 10000 50000 --include-runtime
```

| Measurement | What the benchmark exercises |
| --- | --- |
| `indexed_node_reads_seconds` | Read every `fragment.nodes[i]` from a fresh collection of 500, 1,000 or 2,000 nodes. Confirm the endpoint objects match ID lookup. |
| `create_node_seconds` | Create 400, 800 or 1,600 carbon nodes individually on the same fragment. |
| `create_many_nodes_seconds` | Create the same nodes in a single call with prepared records. Verify XML order, wrapper identity and the validation result after timing. |
| `read_1000_font_links_seconds_by_rows` | Resolve 1,000 text runs against tables with 1, 16, 128 or 256 distinct font IDs. |
| `validation_seconds_by_text_runs` | Validate 1,000 or 4,000 text runs, each with a link to one of 128 fonts and one of 128 color rows. |

The first workload includes the initial membership scan. Repeated indexing
shares that sequence until an edit changes that membership or `reindex()`
clears the cache. Appending to a valid parent can reuse the content model's
accepting state. A batch checks a single insertion gap for all records.
Font reads use the live table-local ID index. Each validation builds its
own view of IDs and resource tables.
[Lifecycle tests](../tests/unit/runtime/test_runtime_lifecycle.py) also check that
length queries create no wrappers and that deleted subtrees can be collected.
[Batch tests](../tests/unit/editing/test_batch_edits.py) count content scans on
consecutive appends and check selective invalidation. These tests have no timing thresholds.

## Original registry baseline

![Historical index measurements. The indexed version loads more slowly but resolves IDs and bonds more quickly.](assets/guide/registry.svg)

Both axes use logarithmic scales. Red circles mark the earlier implementation and teal squares the indexed version. The [plot script](../examples/documentation/benchmark.py) reads the two historical reports linked below. Lower points mean less time.

The registry benchmark measures deterministic synthetic documents with exactly
1,000, 10,000, and 50,000 document-scoped objects. Each contains one Page, one
Fragment, and a near-even split of Nodes and Bonds; every Bond references two
adjacent Nodes. Fixture construction is excluded. The benchmark runs one sample
per operation with no pass/fail thresholds. `get(id)` is sampled for 50 Nodes,
reference resolution for 25 Bonds (50 endpoint accesses), and
`references_to()` once per document. The pre-index path would take too long to
resolve every reference at 50,000 objects, so the full endpoint pass is reported
only after indexing. The post-index index-build number times `document.reindex()`
including reserved-ID refresh. Import timing uses a fresh Python subprocess and
includes interpreter startup.

The before and after runs used Python 3.11.13 on Linux WSL2
(`Linux-6.6.114.1-microsoft-standard-WSL2-x86_64-with-glibc2.35`), based on
checkout revision `5c6671d1fab21ce320051678bb9bc24291735ae2`. Both reports are
checked in as [`registry-before.json`](benchmarks/registry-before.json) and
[`registry-after.json`](benchmarks/registry-after.json). Results are single-run
measurements, useful for scale comparisons rather than machine-independent
promises.

| Document objects | `get(id)`, 50 calls before → after | Resolve 25 Bonds before → after | One `references_to()` before → after | Load before → after | Reindex after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 48.1 ms → 0.025 ms | 50.1 ms → 0.223 ms | 1.20 ms → 0.016 ms | 2.14 ms → 7.85 ms | 6.61 ms |
| 10,000 | 487 ms → 0.020 ms | 501 ms → 0.098 ms | 11.9 ms → 0.021 ms | 20.7 ms → 74.8 ms | 73.7 ms |
| 50,000 | 2.57 s → 0.023 ms | 2.45 s → 0.103 ms | 58.4 ms → 0.023 ms | 115 ms → 404 ms | 372 ms |

At 50,000 objects the new path resolved all 24,999 Bonds (49,998 endpoints) in
81.5 ms. Validation took 1.22 s and serialization 8.21 ms. A fresh-process
`import cdxml_om` took 54.6 ms. The load cost includes persistent ID and
reverse-reference index construction; the registry constructor also indexes
once during load. Normal ID lookup and reverse-reference lookup now use their
indexes rather than rescanning the complete XML tree.

Reproduce the benchmark with:

```sh
uv run --no-sync python -m tools.benchmark_registry \
  --sizes 1000 10000 50000
```
