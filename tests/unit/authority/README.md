# Logical geometry acceptance tests

Run `python -m pytest -q tests/unit/authority` from the repository root.
The six files contain 25 test functions and 70 parameterized cases. They run
with the ordinary suite and use checked-in inputs. They require no local
audit database, ChemDraw installation or browser.

| Test file | Cases | What it checks |
| --- | ---: | --- |
| [Adapter contracts](test_adapter_contracts.py) | 25 | Cross-fragment bonds, symbol replacement, mixed text, arrow curvature and crossing links |
| [Independent targets](test_independent_targets.py) | 14 | Reads, failed edits and explicit local axes |
| [Hidden inspection](test_hidden_inspection.py) | 9 | Local and absolute bounds of hidden labeled nodes, including joint selections |
| [Import contracts](test_import_contracts.py) | 9 | Charge marks, fragment contents, cross-fragment ownership and explicit arrow styles |
| [Projection targets](test_projection_targets.py) | 9 | Alternate shafts, page framing and independent reconstruction |
| [Shared links](test_shared_links.py) | 4 | Crossing semantics for logical and native edits |

For the wider checks, see [source preservation and independent reconstruction](../../roundtrip/test_canvas_import.py),
[interrupted canvas submissions](../canvas/test_canvas_publication.py) and
[native isolation](../geometry/test_native_isolation.py).
