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

The 59 sources comprise two unchanged RDKit samples, 11 contributor exports,
39 [native automation exports](zh-CN/experiment-02.md) and seven
[Skydive exports](zh-CN/experiment-03.md). The latter three groups total
57 of the 60 acquisition topics. Some exports illustrate partial results.
For example, N25 contains a multi-attachment point without an explicit
three-center bond. The two older files identify ChemDraw 6.0.1 in metadata only.
The contributor and project owner authorized MIT redistribution of their
respective sets. For the original eleven, the export date is unknown and
`exported_on` remains `null`.

[Experiment 01](zh-CN/experiment-01.md) recorded 26 checks on 13 fixtures.
Experiment 02 added 78 on 39 fixtures and experiment 03 added 14 on seven.
The [118 application records](../tests/fixtures/chemdraw/application-evidence.json)
include 116 passes. Both `mol1` runs failed because the CH and charge labels
overlapped and a query label appeared. Its status remains `partial`. Both
scenarios passed for each of the other 58 files. File-level results are
independent of the source-bound feature catalog.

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

## Installed ChemDraw 26 samples

The macOS 26.1.0.6801 bundle contains **36 CDXML files** in
`/Applications/ChemDraw.app/Contents/Resources/SpecialPurpose/Samples`.
Their 37,240 page elements span 30 XML tags, including 36 sheets and 51
table cell pages. No single file contains more than 15 tags. A minimum
set covering all 30 consists of `Constitutional Isomerism`, `Human Insulin`,
`JAK STAT Pathway`, `Shortcuts Cheat Sheet`, `Vasopressin Peptides`,
`b-Cypermethrin (stereochemistry)` and `pBI Plasmid`.

The only visual reference is **the original file opened and exported in ChemDraw**.
Run the first command on a Mac with the development environment installed.
The second command verifies an existing set of exports and reruns the comparisons.

```bash
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m tools.chemdraw_corpus samples --export-native --raster-width 1600
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m tools.chemdraw_corpus samples --raster-width 1600
```

The [input inventory](../tests/roundtrip/chemdraw_samples.json) and
[native reference data](../tests/roundtrip/chemdraw_samples_native.json)
pin the inputs, ChemDraw version, original PNG hashes, image dimensions, crop
origins and per-image regression limits. The drawings and images stay local.
Set `CHEMDRAW_SAMPLES` or `--samples-dir` to use another copy of the samples.
Use `--output-dir` to change the output location and `--native-dir` to specify
the capture directory. Changed CDXML requires a fresh export. Without the
complete set of matching exports, only `--structure-only` skips the visual
checks. That mode reports no native results.

1. Recreate each sample twice. [Canvas parts](canvas.md) populate an empty
   `Canvas.from_template` with typed values. `Canvas.from_string(...).rebuild()`
   constructs the second drawing from editable handles. Both allocate fresh
   identities. Compare hierarchy, paint order, text, style, coordinates and
   25,892 reference slots. Eight originals reuse IDs. All new files must
   reopen without validation errors.
2. With `--export-native`, [AppleScript](../tools/chemdraw_corpus/export.applescript)
   opens 108 temporary copies in `/Applications/ChemDraw.app`, saves a PNG for
   each and closes only the verified temporary document. `native/` holds the
   original exports. `native/created/` and `native/rebuilt/` hold the independent
   exports of both sets of project CDXML. Each manifest binds the raw PNG to
   the exact input bytes. Both project exports must match the original PNG
   byte for byte.
3. Render both saved CDXML files on the same fixed 300 dpi crop as ChemDraw.
   Compare the [SVG](svg.md) with the original PNG on white. Count pixels
   with a difference above 32 in any RGB channel, globally and in each of
   8 × 8 tiles. Also check mean absolute channel error. Exceeding a limit
   fails the command. The initial limits allow for known differences in
   fonts, shading and approximate biological outlines. The margins above
   measured errors are 0.01% of total area, 0.2% of mean tile area per tile,
   and 0.015 in mean absolute channel error. Subsequent runs hold the
   crop origins and limits fixed. The `native` section of `report.json`
   lists both measurements and limits for each drawing.
4. Use Mac Generic RGB for all sample SVGs so switching frames preserves the
   colours of lines and fills. Check that the in-memory and reopened SVG drawings preserve
   page and content artwork across the two construction paths. `--raster-width`
   adds a page raster consistency check using resvg and local fonts. Strict
   SVG rendering succeeds on 28 drawings. The other eight contain 18 curves
   with too few control points and three bonds with coincident projected endpoints.

Open `build/chemdraw-samples/index.html` offline. The slider fixes the original
ChemDraw export on the left. Choose a construction path on the right, then
either the project SVG or its CDXML reopened in ChemDraw. Double-click an edge
or choose **1:1 像素** to inspect it at the native pixel size. The viewer
keeps the same region in view when switching between aligned views of a drawing.
**实时差异** shows live browser differences, with black for equal pixels.
**回归标记** shows the exact pixels counted in the report in red over a grey
copy of the original. Choose **定位差异** to zoom to the tile with the most
changed pixels in the 8 × 8 grid. The transparent overlays in `differences/`
use the same 300 dpi pixel grid and threshold as the measurements.
`compare.html` opens with both native renders selected.
`single/` contains smaller standalone viewers with the generated CDXML. `all-files.html`
also embeds the generated CDXML and optional page PNGs. The directory includes
`report.json`, rebuilt files at the top level, blank-canvas files under `created/`,
full-content SVGs under `content/` and the registered SVGs under `aligned/`
and `created/aligned/`.

The optional browser test moves a standalone HTML file away from its assets and
checks image decoding, the slider, the two creation routes and the overlay offline.
It uses a small fixture for the interface only. Native comparisons still use the
original ChemDraw exports.

```bash
uv run --no-sync --with playwright==1.61.0 python -m playwright install --only-shell chromium
uv run --no-sync --with playwright==1.61.0 python -m pytest -q tests/roundtrip/test_sample_native.py -k standalone_viewer_offline
```

An [independent example](../examples/chemdraw_samples/draw.py) creates all
30 tags from scratch and saves `components.cdxml` and `components.svg`.
The example and its regression run without ChemDraw. Pytest skips the bundle
cases only when the default directory is absent and no override was supplied.
The CLI always requires the complete, matching sample set.

```bash
uv run --no-sync python -m examples.chemdraw_samples.draw
uv run --no-sync pytest -q tests/roundtrip/test_chemdraw_samples.py tests/unit/svg/test_sample_components.py
```

For a separate native comparison of the 30-tag drawing, run the following
command. This gives the first generated CDXML and its two reconstructions
their own [reference](../tests/roundtrip/chemdraw_components_native.json) and
viewer at `build/chemdraw-samples/example/compare.html`. The three exports in
`native/example/` are separate from the 36 installed drawings. To replay this
comparison offline, use `--compare-native` in place of `--export-native`.

```bash
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m examples.chemdraw_samples.draw --export-native
```

## Large reaction diagrams

| S27 · ChemDraw | S31 · ChemDraw |
| --- | --- |
| ![S27 free-energy diagram](../tests/fixtures/literature/feng-2026/FigS27.png) | ![S31 free-energy diagram](../tests/fixtures/literature/feng-2026/FigS31.png) |

Reference PNGs exported in ChemDraw. [Feng et al., Figures S27 and S31](../tests/fixtures/literature/feng-2026/README.md), © 2026 The Authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The [S27 and S31 fixtures](../tests/fixtures/literature/feng-2026/README.md)
come from the supporting information of Feng et al. They retain their
CC BY 4.0 attribution and sit outside the 59-source application manifest.
Run the [regression tests](../tests/roundtrip/test_feng_energy_diagrams.py)
offline without ChemDraw.

```bash
uv run --no-sync pytest -q tests/roundtrip/test_feng_energy_diagrams.py
```

The tests compare the complete XML after two round trips and after targeted
edits. They check 939 bonds, 18 energy labels and the links from reaction steps
through legacy graphics to arrows. In S27 the suite resolves both
`ColoredMolecularArea` objects and checks all 16 bond links in both directions.
It also checks ID changes, deletion protection and a fill color edit.

On Windows x64, ChemDraw 25.5.0.5789 saved both areas when their tags read
`ColoredMolecularArea`. It saved only one area in a mixed-spelling copy and
neither in an all-lowercase copy. After [converting the tags](compatibility.md#colored-molecular-areas),
both copies retained the two areas, their colors and all 16 bond links.
ChemDraw can reassign area IDs and reorder `BasisObjects` when saving.
Compare each area's parent fragment, color and set of bonds across native saves.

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
  distinct from independent ChemDraw verification. For an `automated-export`,
  also supply a `reopen_record` linked to the native export by file name,
  SHA-256, application version and timezone-aware acquisition timestamp.
  This first reopen covers acquisition only.
- `user-authored` records the creator, authorship and acquisition dates, source
  description, and any known rights holder and rights basis. An unknown
  authorship date may be `null`.

Keep unknown values null, and do not infer the generating application from an
XML attribute alone. Existing files remain at their original paths; register
them by path instead of copying them into version or feature folders. The
`versions/index.json` and `features/index.json` files are generated indexes,
not additional fixture copies.

The [60-case checklist](zh-CN/chemdraw-manual-checklist.md) includes these cases.

| Area | Cases | Examples or remaining work |
| --- | ---: | --- |
| Molecules | 13/13 | Charges, isotopes, query bond, fused ring, nickname and fragments |
| Stereo | 9/9 | Solid and hashed wedges, R/S, E/Z, enhanced groups and unspecified centers |
| Bonds | 4/8 | Single/double/triple, dative, wavy and crossed. Aromatic, ionic, hydrogen and three-center are pending. |
| Reactions | 10/10 | Multiple participants, plus symbols, role references, mappings, branches and conditions |
| Documents | 14/15 | Sheet layouts, nested groups, runs, resources, curves, annotations, tags, crossing bonds and embedded PNG. A readable table remains pending. |
| Advanced | 0/5 | Polymer brackets, TLC, spectrum, bio shapes and plasmid map |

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

The default `--edit auto` moves the first positioned node one unit along +x.
If none exists, it tries a page or group caption, an embedded image and
finally an existing color resource. Choose `node-x`, `text`, `font`, `image-x`
or `color` explicitly to require a particular edit. A font change needs a
second family. A color change uses an existing non-gray entry.
The command writes both candidate files and a JSON
sidecar containing the source and candidate hashes. The sidecar marks the
files as candidates, not application evidence. It refuses to replace existing
outputs unless `--force` is given.

Open each candidate in ChemDraw, save it to a separate output file, close it,
and reopen the saved output. For the controlled case, check that the intended
coordinate, text or resource change remains and that the document opens normally. Keep the exact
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

The original logs name build 5709. All 86 outputs identify ChemDraw
25.5.0.5789, matching the installed executables. Evidence uses the writer
version and retains the reported discrepancy. The [checksums](../tests/fixtures/chemdraw/experiments/01/checksums.json)
cover the original logs and the 106 tasks. Replaying checks locally requires
only the fixture files. Repeating the application run requires ChemDraw.
