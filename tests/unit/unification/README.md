# Geometry and transaction acceptance tests

Run `python -m pytest -q tests/unit/unification` from the repository root.
These seven files preserve the 31 independent tests and all 63 parameterized
cases from the architecture review. They run with the normal test suite using
the repository fixtures.

| Cases | Subject | Checks |
| ---: | --- | --- |
| 16 | [Logical inputs](test_logical_sources.py) | Isotopes, implicit hydrogens, label overrides, attached graphics and page cropping |
| 2 | [Signed angles](test_source_angles.py) | Distinguish a straight line and both directions of a curved shaft |
| 15 | [Component adapters](test_component_readback.py) | Text defaults, automatic captions, instance ownership and dependency order |
| 17 | [Native reads](test_native_boundaries.py) | Visibility, crossing links, per-control work, page indexes and rollback of independent requests |
| 1 | [S31 visibility](test_s31_visibility.py) | Compare the final drawing after different orders of reading a hidden bond |
| 10 | [Canvas publication](test_canvas_boundaries.py) | Cancellation, private identifiers, page previews, retained drawings and level captions |
| 2 | [First layout](test_first_canvas_retry.py) | Repeat the initial projection after cancelling publication |

[The interruption helper](publication.py) locates the publication steps by
statement and verifies that each test actually reaches its selected step. If
the publication boundary moves, update those locations and keep the assertions.

Additional tests cover [explicit canvas transactions](../canvas/test_canvas_transactions.py),
[transaction interruptions](../canvas/test_transaction_interruptions.py),
[resource reuse](../canvas/test_transaction_resources.py),
[paper and crop boundaries](../canvas/test_paper_extent.py),
[native transactions](../geometry/test_document_transactions.py),
[interrupted scheduling](../geometry/test_schedule_interruptions.py),
[commit and rollback](../geometry/test_transaction_handoff.py),
[repeated position changes](../geometry/test_position_replacements.py),
[retained revisions](../canvas/test_drawing_revisions.py) and the
[previous 70 acceptance cases](../authority/README.md).
