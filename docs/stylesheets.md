# Draw molecules and reactions with a ChemDraw style sheet

English | [简体中文](zh-CN/stylesheets.md)

Use `Canvas.from_file("journal.cds")` to start an empty canvas with a ChemDraw style sheet.
Add a page and its molecules, reactions, arrows and text inherit `board.stylesheet`.
The base package reads styles without a ChemDraw installation.

| Goal | Entry point |
| --- | --- |
| Use a standalone binary style sheet | `Canvas.from_file("journal.cds")` |
| Copy settings without artwork, page count or paper dimensions | `Canvas.from_stylesheet(path)` accepts a `.cds` or `.cdxml` path |
| Continue working on an existing drawing | `Canvas.from_file("drawing.cdxml")` |
| Reuse or customize a standard | `sheet = StyleSheet.from_file(path)` followed by `Canvas(stylesheet=sheet)` |

| `teal.cdxml` · 18 pt | `StyleSheet()` · 14.4 pt |
| --- | --- |
| ![Larger bonds and teal atom labels](assets/teal.svg) | ![Shorter bonds with all-black labels](assets/compact.svg) |

The [same drawing script](../examples/rdkit_drawing/draw.py) uses two style sheets on an 18 × 9 cm page. Compare the aspirin ring and the oxygen labels.

## Start a blank canvas from a template

Run this example from the repository root. It reads the [sample template](../examples/rdkit_drawing/teal.cdxml).
Change `template` to the path of your own `.cds` file to use that standard.

```python
from dataclasses import replace
from pathlib import Path

from cdxml_om.canvas import Canvas, StyleSheet

template = Path("examples/rdkit_drawing/teal.cdxml")
sheet = StyleSheet.from_file(template)
board = Canvas(stylesheet=sheet)
page = board.add_page(width=18, height=9)

step = sheet.bond_length_in(board.unit)
molecule = page.molecule(at=(2, 2))
a = molecule.atom("C", at=(0, 0))
b = molecule.atom("O", at=(step, 0))
molecule.bond(a, b)
page.text("Methanol", at=(2, 3))
page.line((1, 4), (17, 4))

compact = replace(sheet, bond_length=14.4, caption_size=9)
other = Canvas(stylesheet=compact)
```

A `StyleSheet` is an immutable snapshot. Define one directly with
`StyleSheet(bond_length=18, line_width=0.95)`, pass binary CDS bytes or CDXML content
to `StyleSheet.from_string`, or pass an open `CDXMLDocument` to `StyleSheet.from_document`.
The source retains its artwork, IDs, page count and paper dimensions. The new document
allocates resources by font name and color value. Extraction reports unresolved
font or color references.

Canvas coordinates start at the top left and increase to the right and down.
The default unit is cm. You can choose `mm`, `in` or `pt`. Coordinates within a
group are local to the parent. Style sheet lengths and type sizes are always in
points. The two atoms above are 18 pt apart. Explicit positions determine the length
of a hand-drawn bond. Automatic placement uses the sheet's target bond length.

## Draw a coordination reaction from a style sheet

Copy the project's [journal.cds](../examples/rdkit_drawing/journal.cds) into your working directory
or use the path to your own [ChemDraw style sheet](https://support.revvitysignals.com/hc/en-us/articles/4408239561236-ChemDraw-How-to-create-Style-sheets-in-ChemDraw-for-Windows).
This example uses the optional `cdxml-om[rdkit]` package to create editable
reactants, products and an arrow.

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_file("journal.cds")
page = board.add_page(width=18, height=8)
equation = page.reaction_from_smiles("N.[Cu+2]>>N->[Cu+2]", at=(9, 4))
board.save("coordination.cdxml")
board.save("coordination.svg")
```

![Ammonia and a copper ion with a long reaction arrow and a short nitrogen-to-copper donor arrow](assets/coordination.svg)

This view uses `board.to_svg(frame="content", padding=10)` to remove the page margins.
The long arrow separates the two sides of the reaction. The short arrow in the
product points from the nitrogen donor to the copper ion.

## How defaults apply

| Settings | Effect |
| --- | --- |
| `bond_length`, `bond_spacing`, `bond_spacing_abs` | Double bond spacing is a percentage of the drawn length by default. An absolute value selects spacing in points. |
| `line_width`, `bold_width`, `hash_spacing`, `margin_width` | Normal and bold stroke widths, hashed wedge spacing and label clearance. |
| `label_font`, `label_size`, `label_face`, `label_color` | Atom labels. `FontFace` combines bold, italic, underline and chemical formatting flags. |
| `caption_font`, `caption_size`, `caption_face`, `caption_color` | Free text and captions. Explicit sizes and colors take precedence. |
| `foreground`, `background` | Document foreground and background colors. |
| `show_terminal_carbon_labels`, `show_non_terminal_carbon_labels`, `hide_implicit_hydrogens` | Visibility of carbon labels and implicit hydrogens. |
| `chain_angle` | Preferred angle for an open, unbranched chain of ordinary single bonds during cleanup. Rings and retained poses keep their own geometry. |
| `residue_wrap_count`, `residue_block_count` | Residues per row and per block. Set these on `StyleSheet` or inherit them from a CDXML template. |

When the sheet requests visible carbons, new molecules and reaction participants
include editable carbon labels. Hiding implicit hydrogens preserves `NumHydrogens`.

Revvity documents [the scope of document and object settings](https://support.revvitysignals.com/hc/en-us/articles/4408239581204-ChemDraw-Document-and-Object-Settings-of-a-ChemDraw-Document).
Run the following example independently. A inherits the document size. B has a
15 pt run. Set the document default to 18 pt and add C. A and C now appear at
18 pt. B stays at 15 pt. The new C run stores its resolved size on export.

```python
from math import isclose

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Text

doc = CDXMLDocument.from_string(
    '<CDXML CaptionSize="15" LineWidth="1.2">'
    '<page id="1" BoundingBox="0 0 180 90">'
    '<t id="2" p="10 25"><s>A</s></t>'
    '<t id="3" p="60 25"><s size="15">B</s></t>'
    "</page></CDXML>"
)
with doc.transaction():
    doc.root.caption_size = 18
    doc.root.line_width = 1.6

board = Canvas.from_document(doc, unit="pt")
a, b = board.find(Text)
assert isclose(a.size, 18) and isclose(b.size, 15)
page = board.pages[0]
page.text("C", at=(110, 25))
page.line((10, 50), (150, 50))
svg = board.to_svg()
cdxml = board.to_cdxml()
```

The binary `.cds` reader extracts these document settings from [CDX records](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/IntroCDX.htm).
Bond spacing percentages and chain angles accept fractions. Specify fixed spacing
as a positive distance in points. The exporter writes ChemDraw's negative sign for this mode.
The reader keeps explicit label and caption colors in the style records. ChemDraw 25.5
omitted both overrides when saving our custom two-color test sheet as CDXML.
Both CDXML and SVG carry [program credits](compatibility.md#program-credits-on-export).
Printer preferences, writing `.cds` files and
bulk restyling of existing selections are outside this API.

## Create an object from a specific input

Choose a [molecule or reaction constructor](chemistry.md) for a SMILES string, MOL or RXN block, InChI, or RDKit object.
The same input can use different styles. Run [the two-style example](../examples/rdkit_drawing/draw.py)
and compare `teal.svg` with `compact.svg`.

### Isotopes and atom mapping

A style controls the appearance of a label. [Mass numbers and atom pairs](chemistry.md#isotopes-and-atom-mapping)
belong to the molecular graph. Use `flatten_reactions=True` for a page-level copy to open and resave in ChemDraw.

### Stereochemistry after a ChemDraw save

[Recover a configuration](stereochemistry.md) from a saved file and check which details require annotations.

## Automatic and manual cleanup

New structures use the sheet's bond length. Use [an explicit cleanup command](cleanup.md) to
rearrange an existing structure, reaction or contracted sequence.

### Comparison with native ChemDraw cleanup

The [36-drawing comparison](cleanup.md#comparison-with-native-chemdraw-cleanup)
reports layout differences separately from what changes on save.
