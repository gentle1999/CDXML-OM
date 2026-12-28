# Project status and milestones

English | [简体中文](zh-CN/roadmap.md) · [Documentation](index.md) · [Changelog](../CHANGELOG.md)

This page describes the code and evidence in `main` through
[5e30963](https://github.com/gentle1999/CDXML-OM/commit/5e3096331bed9f11e6b4aeda12970b1bce65696e).
Use the [GitHub milestones](https://github.com/gentle1999/CDXML-OM/milestones) for issue tracking.
Install from a [checkout](../README.md#install-from-a-checkout) while the public prerelease is pending.

## What you can use today

| Area | Implemented | How to check it |
| --- | --- | --- |
| Drawing and editing | [Canvas](canvas.md) uses physical units, local transforms, linked objects and transactions on new and imported pages. | [Redraw S31](../examples/feng_s31/README.md) and apply the same edit to the original and the redraw. |
| Layout | [Adapters and layout](architecture.md) project changes into typed fields. | [Layout regression](layout.md) covers 39 controlled edits on two sources each, 496 outward movements and 3,381 independent edits. Only the controlled pairs have independent after-edit ChemDraw images. |
| Rendering | [SVG](svg.md) draws the resolved page. | [85 features and 107 references](svg-coverage.md) include regional checks. Font substitutions can change text placement. |
| Chemical input | [Style sheets](stylesheets.md), [molecules and reactions](chemistry.md) and [contracted sequences](cleanup.md) produce editable objects. | [Native cleanup comparisons](cleanup.md#comparison-with-native-chemdraw-cleanup) cover 36 drawings. A matching save does not imply identical layouts. |
| Coordination | [Stereochemistry](stereochemistry.md) includes projection selection and candidate recovery after resaving. | [The 490 specified centers](stereochemistry.md#chemdraw-save-results) yield 407 unique assignments with the original graph and 490 when counted metal H is drawn explicitly, under the documented test conditions. |

The [typed OM](user-guide.md) remains available for exact fields and references.
The [coverage report](coverage.md) measures mappings and round trips under the
pinned schema. Application checks and visual checks have their own denominators.

## Milestones and evidence

![M1 merged, M2 initial six checks passed, M3 collected 57 exports, M4 pending a DTD source review](assets/guide/en/milestones.svg)

| Milestone | Status in this checkout | Evidence and limits |
| --- | --- | --- |
| [M1 Engineering baseline and API migration](https://github.com/gentle1999/CDXML-OM/milestone/1) | Merged in [3849a3d](https://github.com/gentle1999/CDXML-OM/commit/3849a3d3213fac36a4d33f1659458972c1568d39) | [API naming](api-naming.md), [schema maintenance](schema-maintenance.md) and [breaking changes](../CHANGELOG.md) |
| [M2 ChemDraw verification](https://github.com/gentle1999/CDXML-OM/milestone/2) | All six initial checks passed. The revised curve reopened. | [Experiment 01](zh-CN/experiment-01.md) retains both failures for `mol1` in the wider set. |
| [M3 Application corpus](https://github.com/gentle1999/CDXML-OM/milestone/3) | 57 project and contributor exports are in the repository. All 40 checks for the initial 20 topics passed. | [Experiment 02](zh-CN/experiment-02.md) and [experiment 03](zh-CN/experiment-03.md) record partial examples. Several sheets on one XML page do not establish preservation of multiple independent pages. |
| [M4 First public prerelease](https://github.com/gentle1999/CDXML-OM/milestone/4) | Pending | The [release audit](release-audit.md) records the outstanding vendor DTD source review. |

The [manifest](../tests/fixtures/chemdraw/manifest.json) includes 11 contributor files,
39 automation exports and seven more project files. The original acquisition list
has three missing originals, N23, N24 and N47. Counting the two older RDKit samples
separately brings the total to 59. The [application records](chemdraw-corpus.md)
show 116 passes in 118 save/reopen runs. Both failures involve `mol1`. The
[large S27 and S31 examples](../tests/fixtures/literature/feng-2026/) and
[cleanup archive](../tests/fixtures/rdkit/native-cleanup.zip) are separate sets.

## Before the first prerelease

1. Resolve the [source distribution question](release-audit.md) for the vendor DTD in repository archives. The wheel and sdist already exclude it.
2. Follow the [release process](releasing.md) for branch and tag rules, the publishing environment, version, lockfile and change notes.
3. Generate fresh [feature evidence](coverage.md) for the candidate. Run [CI checks](developer-guide.md) and verify both built archives in isolated environments.
4. After publishing, compare the GitHub and PyPI artifacts and checksums, then run the README examples in a clean environment.
