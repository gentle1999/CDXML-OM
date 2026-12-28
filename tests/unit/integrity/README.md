# Geometry, identity and publication tests

These cases exercise the same public edit with different observations, orders
and interruption points. Each directory owns the assertions for one boundary.

| Cases | Tests | Invariants |
| ---: | --- | --- |
| 425 | [Components](components/) | Enforce declared inputs, owners and object lifetimes. Follow links, compound parts, local axes and labels survive edits and saves. |
| 253 | [IDs](ids/) | One registry owns the document's bindings, references and reservations. Resource numbers keep their own scopes. Plans and rollbacks cannot redirect links. |
| 313 | [Native inputs](native/) | Check 98 combinations of owner and typed binding. Field edits, gestures, linked controls, sheet placement and crossing queries agree after cache eviction and rollback. |
| 42 | [Local origins](origins/) | Reading coordinates leaves the next edit unchanged. Nested spaces keep stable origins across sibling edits, activation and rollback. |
| 441 | [Sessions](session/) | Compare revisions, preview orders, export failures, repeated drags and linked sheets. Count actual solver submissions and the controls they touch. |
| 207 | [Transactions](transactions/) | Exercise thread and task ownership, reentrancy, interruption, retained handles and cancellation at read and publication boundaries. |
| 1,681 | **Total** | |

The [drawing comparison](../../../tools/svg_compare/__init__.py) for independently
numbered copies ignores only `data-cdxml-id` on SVG groups. Tests check reference
targets separately. An issued drawing must still export the same bytes after a
later edit or rollback. The [ChemDraw save cases](../tooling/test_svg_compare.py)
exercise both a renumbered arrow and a moved node.

Run from the repository root.

```bash
uv run pytest -q tests/unit/integrity
uv run pytest -q --collect-only tests/unit/integrity \
  | grep '^tests/unit/integrity/.*::' | tac > /tmp/cdxml-integrity-reverse.txt
PYTHONHASHSEED=20261227 uv run pytest -q @/tmp/cdxml-integrity-reverse.txt
```

The [architecture](../../../docs/architecture.md#transactions-and-retained-drawings)
describes publication and conservative replay. The [observation tests](../observation/README.md)
cover related public read and commit paths.
