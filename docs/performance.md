# Runtime performance baseline

English | [简体中文](zh-CN/performance.md)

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
