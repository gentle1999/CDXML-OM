# Optional RDKit differential checks

English | [简体中文](zh-CN/rdkit-differential.md)

The development tool compares a subset of the molecular graph with RDKit.
It imports RDKit only when run. For creating editable molecules and reactions
on a page, see [RDKit drawing methods](chemistry.md).

| Formal charges | Three separate fragments |
| --- | --- |
| ![A zwitterion with positive nitrogen and negative oxygen](../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | ![Three separate rings of different sizes or bond orders](../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) |

These ChemDraw exports illustrate two checks on parsed graphs. The charge on each atom and the number of connected components must agree across readers. For an image comparison, see the [SVG matrix](svg-coverage.md).

Use the locked extra to check the registered corpus.

```bash
uv run --locked --extra rdkit python -m tools.rdkit_differential
```

Select fixtures or save the JSON report:

```bash
uv run --locked --extra rdkit python -m tools.rdkit_differential \
  --fixture mol1 --output /tmp/mol1-rdkit-differential.json
```

The tool reads each CDXML file through CDXML-OM and RDKit's documented
`MolsFromCDXMLFile` parser with sanitization and hydrogen removal disabled. It
compares atomic numbers, formal charges, isotope values, common single/double/
triple/aromatic bond orders, graph topology, connected components, and 2D
coordinate shape. Coordinate shape uses pairwise distances, so translation,
rotation, reflection, and a uniform scale difference do not count as a mismatch.
The default relative RMS distance tolerance is 1%; set
`--coordinate-tolerance` to change it.

The parsers may return several molecules with the same topology in different
orders. The [pairing algorithm](../tools/rdkit_differential/pairing.py) finds
topological matches and prefers a one-to-one assignment with compatible shapes.
If that fails, it retains a topology-based assignment to report coordinate issues.

Independent fragments on pages and inside ordinary `Group` elements are
included. Fragments inside `AltGroup` alternatives and fragments nested under
atom nodes (such as abbreviation expansions) are not independent molecules;
the tool reports them and marks the comparison inconclusive instead of silently
comparing a subset. Other unsupported fragment nesting is reported the same
way.

Graphs larger than 128 atoms, self-edges, and parallel edges are reported as
unsupported/inconclusive instead of being approximated by a simple-graph
matcher. Isomorphism enumeration is capped to bound work on highly symmetric
graphs; a cap produces an inconclusive warning.

Query/unknown atoms and uncommon bond orders produce structured inconclusive
records rather than guessed chemistry. The report also warns about stereo and
reaction semantics when present; this initial subset does not compare them.
Implicit-hydrogen/valence behavior and document presentation features are also
outside scope. A report outcome of `investigation` records differences for a
human to inspect. The command exits successfully after producing a report even
when differences exist, because a disagreement alone does not identify which
parser is correct.

The [corpus](chemdraw-corpus.md) includes 11 contributor exports, 39 automated exports and
7 [Skydive exports](zh-CN/experiment-03.md) alongside
two RDKit fixtures, `atom-query` and `mol1`. The first RDKit fixture
contains an element-list query atom and is reported as inconclusive for this
ordinary-element subset. The `mol1` comparison is a useful small charged graph
case. In ChemDraw, `atom-query` passed both save/reopen tests and `mol1` had
a label issue. The separate RDKit 2026.03.6 comparison returned 24 matches
and 35 inconclusive cases across the 59 files. The hand-authored
[`synthetic-subset.cdxml`](../tests/differential/fixtures/synthetic-subset.cdxml)
is used only by tests for atom properties, graph mapping, coordinates, and
multiple fragments; it is not part of the ChemDraw corpus.

RDKit builds without its optional ChemDraw parser extension are reported as
unavailable; install a build that provides that parser before running the
comparison.

RDKit documents the CDXML parser as supporting a subset of the format, not the
full CDXML feature set: [RDKit `MolsFromCDXMLFile` reference](https://www.rdkit.org/docs/source/rdkit.Chem.rdmolfiles.html).
Graph comparisons are investigation evidence. They do not redefine the CDXML
schema, establish ChemDraw compatibility, or make RDKit the source of truth.
