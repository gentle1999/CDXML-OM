# ChemDraw corpus and application evidence

English | [简体中文](zh-CN/chemdraw-corpus.md)

The real-application corpus is registered in
[`tests/fixtures/chemdraw/manifest.json`](../tests/fixtures/chemdraw/manifest.json).
The manifest points to files at their existing paths under `tests/fixtures/`;
it does not keep duplicate copies. Paths are repository-relative, and the
corpus tool checks each SHA-256 value, provenance record, redistribution
notice, application metadata, and generated index.

For the human collection task list and proposed ChemDraw directory layout, see
the Chinese [manual creation checklist](zh-CN/chemdraw-manual-checklist.md).
The received files are described in the
[manual intake review](../tests/fixtures/chemdraw/manual/intake-review.md).

The corpus contains 13 registered files: two pinned RDKit source files and 11
contributor-reported ChemDraw exports under
`tests/fixtures/chemdraw/manual/molecules/`. The RDKit files declare
`CreationProgram="ChemDraw 6.0.1"`; the new files declare
`CreationProgram="ChemDraw 25.5.0.5789"` and were reported as created on
Windows. The manifest links to each original file without copying it.

The contributor confirmed that the 11 new files were self-created and may be
distributed with the project's MIT license. Their original save dates are
unknown, so the manifest records `exported_on: null` and the actual intake date
as `acquired_on`. Embedded `CreationProgram` values remain source metadata,
not independent application verification. No ChemDraw application evidence
records exist yet; all 13 fixtures remain `not-verified`.

The version and feature indexes are derived from the manifest. Regenerate them
after editing the manifest, then check the full corpus:

```bash
uv run --no-sync python -m tools.chemdraw_corpus index
uv run --no-sync python -m tools.chemdraw_corpus validate
```

`validate` checks hashes, provenance fields, application claims against the
XML `CreationProgram` value, redistribution notice paths, both derived
indexes, and registered application evidence. Feature labels describe
XML structures present in each file; they do not assert that each feature is
typed or chemically interpreted by CDXML-OM. The validator checks labels for
the small set of built-in structural probes. New labels remain possible when
`feature_evidence` records a matching XML tag or attribute and describes the
source observation; registration is not limited to the current probe list.

## Adding source files

Add only a file with traceable provenance. Record its SHA-256, application,
version, platform (or `null` when unknown), feature labels, source path or
contributor, acquisition date, and redistribution status. Use one of the
provenance forms supported by the manifest validator:

- `upstream-repository` requires a pinned commit, source path and URL, retrieval
  date, and source license notice when redistribution is allowed.
- `chemdraw-export` records the contributor, export and acquisition dates, and
  a source description. An unknown contributor-reported export date is recorded
  as `null`; acquisition date remains required. A contributor report remains
  distinct from independent ChemDraw verification.
- `user-authored` records the creator, authorship and acquisition dates, source
  description, and any known rights holder and rights basis. An unknown
  authorship date may be `null`.

Keep unknown values null, and do not infer the generating application from an
XML attribute alone. Existing files remain at their original paths; register
them by path instead of copying them into version or feature folders. The
`versions/index.json` and `features/index.json` files are generated indexes,
not additional fixture copies.

The manifest currently has 13 files, including 11 contributor-reported
ChemDraw exports. This remains below the V0.2 target of at least 50 genuine
ChemDraw-generated documents, and the remaining application checks require
external ChemDraw execution.

The manifest's structural feature labels show the present evidence boundary:

| Area | Present in source fixtures | Not represented in this corpus yet |
| --- | --- | --- |
| Molecules | Single and branched graphs, nonzero `Charge`, one `Isotope`, one `Radical` value, nickname node, element-list query, `GenericNickname` values, multiple page-level fragment elements, explicit hydrogen elements | Query-bond semantics, additional query forms, broader charge/isotope/radical and hydrogen combinations |
| Stereo | None identified | Wedge/hash, R/S, E/Z, crossed bonds, ABS/AND/OR, undefined stereo |
| Bonds | Bonds with omitted `Order` and `Order="2"` attributes | Triple, aromatic, dative, ionic, hydrogen, three-center, wavy, crossed, query bonds |
| Reactions | None | Reaction steps, arrows, pluses, atom maps, multi-step and multi-component cases |
| Documents | Single page, rich text, font/color tables, graphics, annotation/represent objects in selected files | Multiple pages, groups, curves, tables, object tags, embedded objects |
| Advanced | None | Polymers, TLC, spectra, bio and plasmid objects |

These are fixture observations, not typed-support or compatibility claims.
Fragment counts in the feature index refer to `fragment` XML elements directly
under a page; nested nickname-expansion fragments are not counted as separate
page fragments or asserted to be independent molecules.
The file named `mol-query-atom-wildcard.cdxml` stores `NodeType="GenericNickname"`
and `GenericNickname` values including `X`; the manifest records those raw
attributes without asserting wildcard-query semantics. Likewise, `NumHydrogens`
attributes do not by themselves establish implicit-hydrogen behavior.

## Preparing ChemDraw candidates

Prepare a zero-edit serialization and a controlled typed edit for a fixture:

```bash
uv run --no-sync python -m tools.chemdraw_corpus prepare-candidates \
  --fixture mol1 --output-dir /tmp/cdxml-om-mol1-candidates
```

The controlled candidate moves the first node by 1.0 CDXML coordinate unit in
the positive x direction. The command writes both candidate files and a JSON
sidecar containing the source and candidate hashes. The sidecar marks the
files as candidates, not application evidence. It refuses to replace existing
outputs unless `--force` is given.

Open each candidate in ChemDraw, save it to a separate output file, close it,
and reopen the saved output. For the controlled case, check that the intended
node movement remains and that the document opens normally. Keep the exact
candidate input, ChemDraw-saved output, sidecar, and any optional screenshot or
export artifact together under repository-relative paths before registering
evidence. The validator permits the candidate input hash to differ from the
source fixture hash; it checks the source link, sidecar candidate entry, input
hash, and saved-output hash separately.

An evidence record in
[`application-evidence.json`](../tests/fixtures/chemdraw/application-evidence.json)
must state the fixture ID, scenario, tested application/version/platform,
date, outcome (`passed` or `failed`), source hash, prepared candidate sidecar and input hash, ChemDraw-saved
output path/hash, operation, and observation. A screenshot or other artifact
is optional but, when included, is hash-checked. Validate records with:

```bash
uv run --no-sync python -m tools.chemdraw_corpus validate-evidence
```

The validator checks provenance links, hashes, and that both input and output
parse as CDXML. It does not observe ChemDraw execution or establish that a
written observation is true. Set a fixture's manifest status to
`chemdraw-verified` only after passing records exist for both `zero-edit-save-reopen`
and `controlled-edit-save-reopen`; the evidence IDs must match. Failed runs can
be recorded under `partial`, but cannot establish verification. Until both
scenarios pass, keep the status `not-verified` or `partial`. The separate user-reported visual
observations in the sample guide lack this corpus's paired save/reopen records
and are not counted here.

No ChemDraw application execution environment is available in this repository
workspace. The evidence format and checks are ready, but actual application
verification requires an external ChemDraw run.
