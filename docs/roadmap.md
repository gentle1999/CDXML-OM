# CDXML-OM roadmap

English | [简体中文](zh-CN/roadmap.md) · [Documentation](index.md) · [Changelog](../CHANGELOG.md) · [GitHub milestones](https://github.com/gentle1999/CDXML-OM/milestones)

**Start with data or an existing drawing and end with an editable chemical figure.**
Users should be able to supply data and let the library choose presets and arrange
the page, or build individual objects, specify constraints and refine the result.
Both approaches should operate on the same logical objects.

![M2 logical editing, M3 reusable components, M4 automatic layout, M5 plotting from data.](assets/guide/en/milestones.svg)

## Development milestones

Improving the [Canvas](canvas.md) editing experience comes first. Today users
can create and find objects, transform groups, attach labels, roll back changes
and [clean up selected chemical structures](cleanup.md). The following milestones
describe planned capabilities. Each requires tests across different kinds of drawings.

### M2 · Edit logical objects consistently

Use the same selection and editing operations on newly drawn and imported objects.
Start with the [36 installed samples](chemdraw-corpus.md#installed-chemdraw-26-samples).
For each logical object, record whether users can create, select, modify, group and
reopen it. Identify objects that require manual bindings or support only field
preservation. One reaction step may span many XML elements, so measure editing
support by the operations users can perform.

- Select by type, name, role and containment. Support batch edits and local style overrides. Keep stable keys separate from captions and CDXML IDs. Allow explicit bindings when imported relationships are ambiguous.
- Provide consistent creation, copying, insertion, replacement and removal. Preserve topology, references, stacking order and ownership of annotations. Identify affected relationships and roll back the entire batch on failure.
- **Acceptance** — Replace a reaction participant, restyle several captions and move a connected shape in both new and imported drawings. Check dependent changes, unaffected objects, rollback and further edits after reopening.

### M3 · Compose reusable components

Give a composite its own structure and behavior. Users can place, copy and connect
it as a unit while retaining access to individual members.

- Build on [`Part`, `PartKey`](canvas.md#create-a-drawing-from-reusable-parts) and [groups](geometry.md). Separate reusable definitions from editable instances. Expose named members, replaceable content, connection points, bounds and inherited styles.
- Combine primitives, chemical objects and other presets through the same operations. Remap internal references on copy. Let callers specify external links explicitly. Preserve valid connections and local adjustments when replacing members.
- **Acceptance** — Build a molecule card with a caption, a reaction step with conditions and a pathway node with connectors. Create and nest multiple instances. Editing one must leave others intact. Check whole-group and individual edits after reopening.

### M4 · Arrange objects and pages automatically

Compute coordinates from content, relationships and space constraints. Users can
still specify positions and lock parts of the layout.

- Measure text and structure bounds within components to align, connect, space and separate members. Arrange rows, columns, grids, wrapped content and panels on the page. Let reaction schemes and networks use layout strategies suited to their topology.
- Reflow the affected region when data, text or page dimensions change. Respect fixed objects and manual offsets. Report conflicting objects and required space when constraints cannot be met. Preserve imported layouts by default.
- **Acceptance** — Lay out molecule grids, branching reaction schemes and mixed text and graphics on wide and narrow pages. Test long labels, dense connections, overflow, unintended overlap and insufficient space. Repeated layout with identical inputs must produce stable coordinates.

### M5 · Plot and update from data

Offer two entry points that users can mix in the same drawing. Both return
objects that support further editing, styling and export.

| Entry point | User supplies | What the user can do next |
| --- | --- | --- |
| Plotting functions in the style of seaborn | Records or tables, field mappings and optional grouping, color and target panel | Plot without coordinates, then retrieve and edit individual objects by data key. |
| An object interface in the style of Matplotlib | A figure, panels, presets and layout constraints | Mix plot types on a page, override layout or styling and access the underlying Canvas members. |

- Bind data keys to component instances. Updating, adding, removing or reordering records must preserve unaffected objects and manual adjustments. Label position and color changes leave source data intact. Report invalid records and fields.
- Document how data, bindings and manual adjustments persist. If an external application removes bindings, retain editable geometry and report lost information. Never infer original data from positions.
- **Acceptance** — Draw a molecule gallery from structures and properties, a reaction scheme from step records and a pathway from nodes and edges. Both interfaces should produce equivalent editable objects. Check incremental changes, manual adjustments and both export formats after replacing data.

## Regression checks for every milestone

Use the [existing layout and export pipeline](architecture.md). Arrange new content
or an explicitly selected region. Opening existing CDXML should preserve the layout
and [supported extensions](xml-fidelity.md). Export CDXML and SVG from the same
layout snapshot. Each milestone needs a runnable example, local edits, a reopen
test and a visual comparison.

These results describe [`c054dee`](https://github.com/gentle1999/CDXML-OM/commit/c054dee065efa5f21d4825588fc24a4c02f46fbd).
Each row uses its own inputs and criteria.

| Check | Verified scope | Limits |
| --- | --- | --- |
| [Field round trips](coverage.md) | 53 elements, 762 owner-attribute pairs and two character-data features in the pinned DTD, plus 23 SDK extension pairs. | Full grammar validation, private extensions in other versions and per-field application checks require separate evidence. |
| [Installed ChemDraw 26 samples](chemdraw-corpus.md#installed-chemdraw-26-samples) | 36 originals cover 30 tag types. ChemDraw reopened all 72 files created from blank pages or rebuilt from handles. Each native PNG matched the corresponding original's native PNG byte for byte. | Only ChemDraw exports of the originals serve as SVG references. All 36 passed whole-page and regional thresholds. 28 rendered in strict mode. The remaining eight contain short curve point lists or coincident bond endpoints. |
| [SVG features](svg-coverage.md) and [layout edits](layout.md) | 85 features, 107 native references and 78 replays of 39 edits. | Comparisons use documented tolerances. Another 496 outward movements and 3,381 independent edits check clipping and coordinates. Pixel differences can remain. |

[M1, the engineering baseline](https://github.com/gentle1999/CDXML-OM/milestone/1), has merged.
Application verification and corpus expansion continue as regression work.
Of [59 save/reopen fixtures](chemdraw-corpus.md), 58 passed both paths.
Both label issues for `mol1` remain on record. [Cleanup](cleanup.md#comparison-with-native-chemdraw-cleanup)
and [stereochemistry](stereochemistry.md#chemdraw-save-results) have separate results.

## Public prerelease

Release preparation can proceed alongside feature work.
For now, [install from a checkout](../README.md#install-from-a-checkout).

1. Resolve the [distribution review](release-audit.md) for the vendor DTD in the repository and source archives. The wheel and sdist already exclude it.
2. Follow the [release process](releasing.md) for branch and tag rules, the publishing environment, PyPI Trusted Publishing, version, lockfile and changelog.
3. Generate field evidence, run [CI checks](developer-guide.md) and test both packages in isolation on the same candidate. After publication, verify the GitHub and PyPI files and checksums, then rerun the README examples.
