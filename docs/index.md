# CDXML-OM documentation

English | [简体中文](zh-CN/index.md) · [Install and draw your first page](../README.md) · [Examples](examples.md) · [Project status](roadmap.md)

Start with `Canvas` to position objects, connect them and export a drawing.
Use `CDXMLDocument` when you need the exact CDXML fields, ID references or
validation report. Both APIs can read existing CDXML and export SVG.

| [Build a free-energy diagram](canvas.md) | [Draw a reaction from SMILES](chemistry.md) |
| --- | --- |
| ![A and B connected through a transition state](assets/profile.svg) | ![An acid and an alcohol give an ester and water](assets/reaction.svg) |

## Choose a starting point

| What you have | First operation | Next step |
| --- | --- | --- |
| A blank page | `board = Canvas()` then `board.add_page(width=12, height=5)` | [Draw and edit an energy profile](canvas.md) |
| A ChemDraw style sheet | `Canvas.from_file("journal.cds")` | [Inherit or override fonts, colors and lengths](stylesheets.md) |
| A CDXML drawing | `Canvas.from_file("drawing.cdxml", unit="mm")` | [Move, rotate or scale objects and groups](geometry.md) |
| A CDXML file to use only as a template | `Canvas.from_stylesheet("drawing.cdxml")` | [Reuse the defaults on a blank canvas](stylesheets.md) |
| SMILES, InChI, MOL, RXN or an RDKit object | `page.molecule_from_smiles("CCO", at=(3, 2))` | [Draw molecules and reactions, inspect isotopes and maps](chemistry.md) |
| A document to inspect or repair | `CDXMLDocument.from_file("drawing.cdxml")` | [Read fields, resolve references and validate](user-guide.md) |

Import `Canvas` from `cdxml_om.canvas` and `CDXMLDocument` from `cdxml_om`.
The drawing examples use centimeters by default, with the origin at the upper left.
The [example collection](examples.md) includes a complete redraw of Figure S31,
a molecule and reaction gallery, and three executable notebooks.

## Edit and export

- [Canvas](canvas.md) covers editing an existing drawing, transactions, savepoints and snapshots.
- [Coordinate spaces and groups](geometry.md) explains where to put a pivot and how parent transforms affect children.
- [Layout after edits](layout.md) shows how a change updates dependent geometry and when fields are solved.
- [Cleanup](cleanup.md) redraws a selected structure, arranges a reaction or wraps a sequence of residues. Opening a file preserves the existing layout.
- [Stereochemistry](stereochemistry.md) covers wedges, E/Z, axial chirality, coordination views and recovery after a ChemDraw save.
- [SVG export](svg.md) covers the CLI, page selection, diagnostics and visual comparisons.

## Check compatibility

| Question | Evidence |
| --- | --- |
| What changes on a save? | [XML structure and encoding](xml-fidelity.md), [program credits, identity and validation](compatibility.md) |
| Which CDXML fields can I edit? | [Typed model inventory](feature-support.md), [Python naming conventions](api-naming.md) |
| How close is the rendering? | [SVG feature matrix](svg-coverage.md) with 85 features and 107 native references |
| What did ChemDraw reopen? | [59 file-level comparisons](chemdraw-corpus.md) and [36 cleanup cases](cleanup.md#comparison-with-native-chemdraw-cleanup) |
| How do Canvas drawings compare with the originals? | [Native exports and SVG comparisons for 36 bundled samples](chemdraw-corpus.md#installed-chemdraw-26-samples) |
| Which tests support these claims? | [Coverage methodology](coverage.md), [field-to-test index](feature-tests.md), [RDKit differential checks](rdkit-differential.md) |

## Developer guides

- [Developer guide](developer-guide.md) maps a change to its implementation and tests.
  [Architecture](architecture.md) follows the four representations, incremental layout and publication.
  [Performance](performance.md) measures indexed operations.
- [Schema compiler](schema.md), [maintenance](schema-maintenance.md),
  [offline ingestion](ingestion.md) and the [specification baseline](specification-baseline.md)
  cover generated models and their sources.
- [Development milestones](roadmap.md) define acceptance tests for editing, composition,
  automatic layout and plotting from data.
- The [release process](releasing.md), [artifact audit](release-audit.md)
  and [changelog](../CHANGELOG.md) track release readiness and breaking changes.

## Architecture decisions

- [ADR 0001 on references, IDs and mixed content](adr/0001-conservative-reference-and-content-boundaries.md)
- [ADR 0002 on static metadata](adr/0002-semantic-static-metadata.md)

**Author** Miao-jiong Tang · [mj_t@zju.edu.cn](mailto:mj_t@zju.edu.cn) · [MIT license](../LICENSE)
