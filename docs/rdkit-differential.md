# Optional RDKit differential checks

English | [简体中文](zh-CN/rdkit-differential.md)

This is a development-only cross-check of a small molecular graph subset. It
does not add RDKit to CDXML-OM's runtime dependencies and does not convert or
replace CDXML objects with RDKit objects. The checker imports RDKit only when
run.

Install RDKit ephemerally and compare the registered corpus:

```bash
uv run --with 'rdkit>=2024.3' python -m tools.rdkit_differential
```

Select fixtures or save the JSON report:

```bash
uv run --with 'rdkit>=2024.3' python -m tools.rdkit_differential \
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

The [corpus](chemdraw-corpus.md) includes 11 contributor exports alongside
two RDKit fixtures, `atom-query` and `mol1`. The first RDKit fixture
contains an element-list query atom and is reported as inconclusive for this
ordinary-element subset. The `mol1` comparison is a useful small charged graph
case. Neither fixture is independently ChemDraw-verified. The hand-authored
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
