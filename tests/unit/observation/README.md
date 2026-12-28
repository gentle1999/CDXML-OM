# Read, solve and commit regression tests

These cases compare the same edits with different observations in between.
A held drawing keeps its own revision. Repeated reads, clearing measurement
caches and retrying after rollback must preserve geometry, ownership and
references. A fresh rebuild may assign different IDs from a retained document.

| Cases | Tests | What the assertions cover |
| ---: | --- | --- |
| 52 | [Imported controls](sources/) | Member addresses, local captions, 2D and 3D anchors, nested transforms and continued edits |
| 187 | [Component rules](components/) | Old and new inputs, inherited color, labels, glyphs, text frames, opposing axes, draw order and resources |
| 90 | [Canvas requests](canvas/) | Per-page requests, shared dependencies, repeated previews, invalidation and actual projection work |
| 125 | [Native requests](native/) | Cache consistency, replacement writes, intersection queries, local origins and pending work |
| 286 | [Transactions](transactions/) | Ownership, cancellation, retained handles, old previews and IDs of primary objects, bonds, labels and members |
| 44 | [Numbering](numbering/) | Pure allocation previews, scopes, explicit requests, interrupted cycles, partial projections, failed reservations and rollback interrupted by cancellation |
| 784 | **Total** | |

Run the suite from the repository root.

```bash
uv run pytest -q tests/unit/observation
```

To reverse the order and change hash iteration order on a POSIX system, run

```bash
uv run pytest -q --collect-only tests/unit/observation \
  | grep '^tests/unit/observation/.*::' | tac > /tmp/cdxml-observation-reverse.txt
PYTHONHASHSEED=20261226 uv run pytest -q @/tmp/cdxml-observation-reverse.txt
```

[Architecture](../../../docs/architecture.md#transactions-and-retained-drawings)
describes the contract. The [native geometry cases](../authority/README.md)
and [cross-layer cases](../unification/README.md) remain separate suites.
