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

## Create an object from a specific input

With `cdxml-om[rdkit]` installed, these methods are available on both `Page` and `Group`.
Run `uv run --extra rdkit python examples/rdkit_drawing/draw.py` from the repository
root. The [complete example](../examples/rdkit_drawing/draw.py) writes the same
molecules and reaction in two styles, each as CDXML and SVG under `build/rdkit-drawing/`.
Append `--stylesheet examples/rdkit_drawing/journal.cds` to write `custom.cdxml` and `custom.svg` using the sample style.

| Input | Method | Result |
| --- | --- | --- |
| RDKit `Mol` with an optional 2D conformer ID | `molecule_from_rdkit(mol, at=…, conformer=…)` | `Molecule` |
| One molecular SMILES | `molecule_from_smiles(text, at=…)` | `Molecule` |
| One V2000 or V3000 MOL block | `molecule_from_molblock(text, at=…)` | `Molecule` |
| One InChI, with an InChI-enabled RDKit build | `molecule_from_inchi(text, at=…)` | `Molecule` |
| RDKit `ChemicalReaction` | `reaction_from_rdkit(reaction, at=…)` | `Reaction` |
| Reaction SMILES with optional agents | `reaction_from_smiles(text, at=…)` | `Reaction` |
| One V2000 or V3000 RXN block | `reaction_from_rxnblock(text, at=…)` | `Reaction` |

Continue the first example. Each text method accepts one complete record in the
specified format. Open a whole CDXML document with `Canvas.from_string(text)`.

```python
from rdkit import Chem
from rdkit.Chem import rdChemReactions

source = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
rxn = rdChemReactions.ReactionFromSmarts("[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]", useSmiles=True)
with board.transaction():
    aspirin = page.molecule_from_rdkit(source, at=(8, 2))
    ethanol = page.molecule_from_smiles("CCO", at=(12, 2))
    block = Chem.MolToMolBlock(Chem.MolFromSmiles("COC"))
    ether = page.molecule_from_molblock(block, at=(15, 2))
    equation = page.reaction_from_rdkit(rxn, at=(9, 6))
    equation.group.translate(0, 0.25)

carbon = equation.reactants[0].atoms[0]
assert (carbon.symbol, carbon.isotope, carbon.atom_map) == ("C", 13, 47)
assert [(a.atom_map, b.atom_map) for a, b in equation.atom_map] == [(8, 8), (47, 47)]
drawing = board.flush()
cdxml = drawing.to_cdxml()
exchange = drawing.to_cdxml(flatten_reactions=True)
svg = drawing.to_svg()
```

All seven constructors [clean up new drawings](#automatic-and-manual-cleanup)
by default. Opening a CDXML document preserves the existing layout.

For a **molecule**, `at` centers the bounding box of the atom positions. The
importer computes a new 2D layout on a copy, converts the vertical axis and
scales the median bond length to the sheet's target.
All seven methods accept a local `bond_length=…` override in canvas units.
`Molecule.atoms` follows the source atom order. You can edit the resulting atoms
and bonds independently of the original RDKit object.
The importer may retry generated layouts with compressed ring chords or crowded coordination centres.
Specify `clean_up=False` or select a 2D `conformer` by ID to preserve its orientation and proportions.

For a **reaction**, `at` sets the horizontal center and baseline of the first row.
Long steps wrap within the page width. Reactants precede the arrow, followed by products. Agents sit
below the arrow. Translate, rotate or scale `equation.group`. Edit `reactants`,
`products`, `agents`, `arrow` and `pluses` individually. `atom_map` lists matched
pairs of atoms. The CDXML reaction step references participants, arrows and
corresponding atoms by object identity. After opening a CDXML file, use
`page.reactions` to find editable steps or `group.reaction` for a grouped step.
The reader recognizes a single straight-arrow step on a page or in a group,
including when ChemDraw moved the `scheme` onto the page and left the drawing
in a group. `above` and `below` retain molecules and text on either side of
the arrow. Use the [typed OM](user-guide.md) for multiple steps, multiple
arrows or ambiguous participant references.

### How RDKit features map to ChemDraw

| RDKit input | Handling |
| --- | --- |
| Single, double and triple bonds | Write the corresponding order. Wedges and dashes are separate display properties. |
| `DATIVE` | Use `BondKind.DATIVE` and native [`Order="dative"`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Order.htm). `B` identifies the donor and `E` the acceptor. |
| Aromatic systems | Kekulize a copy of the molecule to draw alternating single and double bonds. |
| Chemistry the adapter cannot preserve | Reject unsupported orders such as `DATIVEONE` and `ZERO` and complex SMARTS queries. Leave the drawing unchanged. |

Both `N->[Cu+2]` and `[Cu+2]<-N` point from nitrogen to copper. Use
`molecule.bond(donor, acceptor, order="dative")` when drawing by hand.
New captions are literal text. In particular, the `+` between reactants carries
`InterpretChemically="no"` to prevent ChemDraw from treating it as a formula and
dropping charges or radical states on other atoms.

Creation uses the same [canvas transactions](canvas.md) as manual drawing.
`flush()` returns a draft snapshot. Use `begin_nested()` inside a transaction to
try a change and roll it back. Invalid or unsupported inputs raise an exception.
Examples include multiple MOL records, duplicate atom maps on one side of a
reaction, complex SMARTS queries, multiple radical electrons without a spin assignment and unsupported bond types.

### Stereochemistry after a ChemDraw save

Pass a tagged RDKit molecule or SMILES directly to preserve the ligand permutation
at a metal center. `Molecule.to_rdkit()` builds a fresh RDKit molecule from the
current logical graph and its 2D positions. It works for individual reaction
participants and does not commit a canvas transaction.

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas()
page = board.add_page(width=12, height=7)
page.molecule_from_smiles("N->[Pt@SP1+2](<-N)(<-[Cl-])<-[Cl-]", at=(6, 3))
board.save("platinum.cdxml")

# The path may also point to a copy saved by ChemDraw.
opened = Canvas.from_file("platinum.cdxml")
(drawing,) = opened.pages[0].find(Molecule)
pt = next(atom for atom in drawing.atoms if atom.symbol == "Pt")
assert pt.stereo_center.tag == "@SP1"
assert [a.symbol for a in pt.coordination_sites] == ["N", "N", "Cl", "Cl"]
mol = drawing.to_rdkit()
smiles = drawing.to_smiles()
```

| Configuration | Drawing and readback |
| --- | --- |
| Square planar `@SP1–3`, trigonal bipyramidal `@TB1–20`, octahedral `@OH1–30` | Automatic layout places the first coordination sphere. Available single bonds show depth with solid and hashed wedges. Dative arrows keep the donor-to-acceptor direction. `atom.stereo_center.ligand_order` lists the local bond index at each site, with `None` for a vacancy or implicit H. |
| Atropisomeric single bonds | Set `STEREOATROPCW` or `STEREOATROPCCW` in RDKit. A flanking bond carries the wedge. Inspect `bond.GetStereo()` on readback. Changing the reference atoms can change the CW/CCW notation. |
| Allenes and longer even cumulenes | The terminal substituent wedge distinguishes `@AL1` from `@AL2`. Each carbon joining two double bonds has a visible `C`. Check `atom.stereo_center.tag` because RDKit's plain SMILES writer may omit this information. |
| Tetrahedra and alkenes | Tetrahedral centers use directed wedges and native bond ordering. Substituent positions express E/Z. Crossed double bonds indicate unassigned alkene geometry. A wavy neighbor that contradicts a specified E/Z configuration raises an error. |

#### Comparing coordination geometries

`atom.coordination_sites` returns the actual ligand atoms. Square-planar sites
follow the perimeter, with opposite sites two entries apart. In a trigonal
bipyramid or octahedron, the first and last sites are axial. The remaining
sites run counterclockwise as viewed from the first. Vacancies and bracket H
have no separate atom handle and appear as `None`. An explicit `[H]` has a handle.
`atom.coordination_hydrogen_sites` lists the zero-based positions occupied by
bracket H. For example, both `F[Pt@SP1H]Cl` and `F[Pt@SP2H]Cl` have F and Cl
followed by two `None` entries. H occupies position 3 in the first and 2 in the
second.

The default preserves the input graph. If the recipient may discard annotations,
set `explicit_metal_hydrogens=True` to draw each counted metal H with its own
atom and single bond. The platinum below has one H and one vacancy. Only the
vacancy remains `None`.

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=8)
drawing = page.molecule_from_smiles("F[Pt@SP1H]Cl", at=(6, 4), explicit_metal_hydrogens=True)
pt = drawing.atoms[1]
assert [a.symbol if a else None for a in pt.coordination_sites] == ["F", "Cl", None, "H"]
assert drawing.to_rdkit().GetNumAtoms() == 4
board.save("hydride.cdxml")
```

All seven molecule and reaction methods accept this option. It applies to
reactants, agents and products. Only bracket H on metal centers with a specified
SP, TB or OH permutation expands. Ligand hydrogens, existing `[H]`, deuterium
and atom maps stay intact. The new atoms follow the original atoms, have no
map numbers and remain in `to_rdkit()` and `to_smiles()`. If you request a specific
conformer or keep an existing 2D pose with `clean_up=False`, the importer fits
the missing directions between the existing ligands. It raises `ValueError` if
the angles do not match a supported view.

[RDKit permutation numbers](https://www.rdkit.org/docs/RDKit_Book.html#support-for-non-tetrahedral-atomic-stereochemistry)
depend on ligand order. `molecule_from_smiles` and `reaction_from_smiles` record
ring bonds where the digits occur, then move bracket H and vacancies to the
end of the graph order and recompute the permutation. When both occur, CDXML-OM
places bracket H before vacancies. Equivalent vacancies can exchange places,
as can identical bracket H atoms. H and a vacancy stay distinct.

| SMILES input | Tag in graph order | Why the number changes |
| --- | --- | --- |
| `O[Mn@OH28](Cl)(C)(N)F` | `@OH10` | The vacancy moves from just after O to the end. |
| `F[Pt@SP2]1(Cl)NCCN1` | `@SP3` | The ring closure is the last bond in the graph. |

Match ligand identities or map numbers before comparing two drawings.
`molecule_from_rdkit` uses the supplied graph's current bond order and tags.
If an older parser misinterpreted a ring or vacancy, pass the original SMILES
directly. A processed Mol alone cannot establish the original spelling.

`drawing.to_smiles()` recomputes coordination tags in the order of atoms and
ring labels in RDKit's output and restores `@AL1` or `@AL2`. Use
`drawing.to_smiles(canonical=False)` to disable canonical ordering. Either
spelling may change the permutation number. Plain SMILES cannot encode an
atropisomeric bond, so this method raises `ValueError` for those bonds.
Inspect `GetStereo()` on the bond returned via `to_rdkit()` instead.

#### What survives a save

ChemDraw 25.5 can remove non-tetrahedral metal `Geometry` and `BondOrdering`
on save. It can also write `Geometry="Tetrahedral"` and four bond references
for a trigonal bipyramid or octahedron with vacancies. A rebuild preserves
those references. The [four tetrahedral entries](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_Geometry.htm)
cannot supply the full TB or OH permutation.
Keep the nonprinting `cdxml-om.stereo-center`, `cdxml-om.stereo-order`
and `cdxml-om.atropisomer` annotations for metal permutations, local order and
restricted single bonds. Calling `Chem.MolsFromCDXML` directly can lose metal
and allene tags.

Specified allenes use native `Geometry="Tetrahedral"` and `BondOrdering`. The
four entries reference the terminal substituent bonds, with `0` for implicit H.
The central carbon still has two double bonds. Reading these allenes requires
no project annotations. A picture or a 2D molfile that dropped the original
tags may prevent recovery. RDKit enhanced stereo groups are currently unsupported.

Run the [paired examples](../examples/rdkit_drawing/stereochemistry.py) and read
the [reference saved by ChemDraw 25.5](../tests/fixtures/rdkit/stereochemistry.cdxml),
[coordination examples with rings and vacancies](../tests/fixtures/rdkit/Coord-check-33.cdxml)
and [centers with both H and vacancies](../tests/fixtures/rdkit/Assay-Stage-Sites01.cdxml).

```bash
python -m examples.rdkit_drawing.stereochemistry
python -m examples.rdkit_drawing.stereochemistry --read tests/fixtures/rdkit/stereochemistry.cdxml
```

#### Reading coordination without project annotations

After `Canvas.from_file()`, inspect `atom.stereo_center`. An explicit
configuration takes precedence. Otherwise the logical graph tests the current
first coordination sphere and returns a configuration only for a unique match.
Moving a ligand changes the next result. Reading or rebuilding the document
does not turn an inference into an annotation.

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("complex.cdxml")
for drawing in board.pages[0].find(Molecule):
    for atom in drawing.atoms:
        if candidates := atom.coordination_candidates:
            print(atom.symbol, [c.tag for c in candidates])
            if atom.stereo_center is not None:
                print(atom.coordination_sites, atom.coordination_hydrogen_sites)
```

Recognition covers the square-planar, trigonal-bipyramidal and octahedral
projections used by this library and equivalent views. It uses the element,
hydrogen count, bond connectivity and order, relative angles and wedges narrow
at the metal. Fixed-angle templates use a 1° tolerance. Automatic layout tilts
partial squares, uses opposite axial wedges for T-shaped bipyramids and turns
some octahedra about the axial pair to distinguish otherwise identical views.
A surviving native `Geometry` can constrain the coordination class.
Arbitrary hand drawings may use other conventions.

#### Choosing a view for an all-dative complex

Automatic layout selects a viewpoint for a single specified trigonal bipyramidal
or octahedral center when every site has an explicit donor pointing at the metal.
This applies to individual molecules and reaction participants. Selecting a
conformer or passing `clean_up=False` bypasses the view search. The optional `bond_length` sets the median length in
canvas units and defaults to the style sheet.

```python
from cdxml_om.canvas import Canvas

board = Canvas(unit="pt")
page = board.add_page(width=360, height=220)
complex_drawing = page.molecule_from_smiles(
    "[Co@OH4+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N",
    at=(180, 110),
    bond_length=26,
)
board.save("chelate.cdxml")
```

The search projects the ideal polyhedron from several directions and favors
views that keep the donors of a chelate adjacent. It fits the ligands to those
sites, then adjusts the roll on paper to reduce crossings, label collisions
and bond distortion. Both chelates above are cis. Replacing `@OH4` with `@OH1`
in this ring-closure spelling places the second pair trans. The two donors
and the metal are collinear in space. They remain on opposite sides of the
metal in every nondegenerate projection, so the connecting chain can run
around the outside. The search examines a finite set of candidates. Short
bonds, large labels or several trans bridges can still cause overlap.

A [dative arrow](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Order.htm)
points from donor `B` to acceptor `E`. Other single bonds in the molecule can
carry wedges. On a dative bond ChemDraw 25.5.0.5789 displays the arrow and
drops a competing wedge when saving. [`Display2`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Display2.htm)
describes the second line of a double bond. A new logical bond requesting
both a wedge and a dative arrow raises `ValueError`. Imported files retain
the raw fields while connectivity and SVG follow the arrow.

**Recovery from two dimensions.** CDXML-OM projects equal spatial radii onto
the plane through the metal with the eye eight radii away. It infers the
inclination from the bond angles and checks the face against all projected
lengths. The inferred scales must agree within 1%. This convention can
distinguish the faces without `xyz`. Equalizing the lengths or moving an
individual donor may remove that evidence. Native
[`xyz` positions](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/3DPosition.htm)
still supply depth for older equal-length views and partial squares. Those
depths scale with the molecule or group and describe only the first shell.
For communicating known absolute octahedral chirality, [IUPAC ST-2.11](https://iupac.qmul.ac.uk/drawing/stereo.html)
calls for solid and hashed wedges. Keep the project annotations for exchange.
Other readers may disregard relative lengths.

Multiple shapes, mirror images or exchanges of H and a vacancy can fit the same
drawing. In these cases `atom.stereo_center` is `None` and both `to_rdkit()`
and `to_smiles()` leave coordination unspecified. The candidate tuple is empty
if no projection fits or missing hydrogen counts leave site occupancy unknown.

#### ChemDraw save results

The 490 molecules contain 491 metal centers. One input has only `@SP`, with
no specified permutation. Each count below is a unique match to the original
configuration after stripping all project annotations and saving in ChemDraw
25.5.0.5789.

| Drawing | Square planar | Trigonal bipyramidal | Octahedral | Total |
| --- | ---: | ---: | ---: | ---: |
| [Original controls](../tests/fixtures/rdkit/native-coordination.zip) | 28 | 135 | 209 | 372 |
| [Earlier equal-length views](../tests/fixtures/rdkit/coordination-views.zip), original graph, no `xyz` | 46 | 141 | 216 | 403 |
| Earlier views, explicit metal H, no `xyz` | 48 | 161 | 277 | 486 |
| [Perspective views](../tests/fixtures/rdkit/dative-perspective.zip), original graph, no `xyz` | 46 | 143 | 218 | 407 |
| Perspective views, explicit metal H, no `xyz` | 48 | 163 | 279 | 490 |

The perspective inputs omit `xyz`, `Geometry`, `BondOrdering` and project annotations
before ChemDraw opens them. The default leaves 83 ambiguous centers. In 58 cases,
the placement of counted H and vacancies is ambiguous. In 25 more, the drawing
also permits multiple geometries. With `explicit_metal_hydrogens=True`, all 490 specified
permutations are recoverable. These counts track individual atoms. Exchanging
identical ligands can leave the chemical identity unchanged. Compare
`neighbors` and `sites` in the [reference table](../tests/fixtures/rdkit/native-coordination.tsv)
by zero-based atom index. `H` denotes a counted hydrogen in the input and `-` a
vacancy. RDKit's 3D perception also verified [50 additional all-dative arrangements](../tests/fixtures/rdkit/dative-coordination.zip).
The same archive contains 12 more partial squares. The default resolves 8 of
them and explicit metal H resolves 11. The perspective archive also covers 50
all-dative permutations, 30 permutations of a bis-chelate and 104 further
all-cis drawings. Of the 30 bis-chelate permutations, 28 have no crossings.
The two with interleaved trans pairs have one crossing each. All these extra
controls are excluded from the table.

These results use native `NumHydrogens`. When this property is absent,
[CDXML delegates hydrogen counts to valence perception](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_NumHydrogens.htm).
Removing it leaves 101 unique matches in the original controls and 213 with
explicit metal H and `xyz`. An undrawn site could still hold a hydrogen.

### Isotopes and atom mapping

The example reverses the product atom order. The original map numbers still
pair oxygen with oxygen and carbon with carbon.

| RDKit input | Logical value | CDXML representation |
| --- | --- | --- |
| `GetIsotope()` | `atom.isotope` gives the mass number or `None` for natural abundance. | `Element` holds the atomic number. [`Isotope`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_Isotope.htm) holds the absolute mass number. `[2H]` and `[3H]` are hydrogen atoms displayed as `D` and `T`. |
| `GetAtomMapNum()` | `atom.atom_map` gives the original positive integer or `None` for zero or missing values. | Creation writes `AtomID` and a nonprinting `cdxml-om.atom-map` annotation. ChemDraw can reassign `AtomID`, so only the annotation supplies the original map number on import. |
| Shared reactant and product map numbers | `equation.atom_map` lists reactant and product atom pairs in ascending map number order. | [`ReactionStepAtomMap`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/ReactionStep.htm) and `ReactionStepAtomMapManual` reference pairs of node `id` values. The registry updates these links when an ID changes. |

One-sided numbers and agent numbers stay on their atoms without forming pairs.
The importer follows explicit mappings even when elements or masses differ.
SVG omits map numbers. Changing an isotope's element clears the mass number.
Reverting the substitution restores the original mass.

**For further editing**, keep the default grouped `cdxml`. **For a ChemDraw resave**,
use `board.save("exchange.cdxml", flatten_reactions=True)`. ChemDraw 25.5 can drop
atom pairs on resaving a grouped reaction and may disable Clean Up Reaction
for a selection containing a group. The exchange option promotes participant
fragments and schemes to the page on a separate copy. Use this mode for RDKit
2024.03.1 as well, since its `Chem.MolsFromCDXML` skips grouped molecules.
Export fails if an enclosing group also contains unrelated
objects or if ungrouping would discard custom properties.

Read `reaction_steps` on each scheme in `doc.reaction_schemes`. In our ChemDraw
25.5 save tests, mapped reactions gained an empty `step` with just an `id` directly
under the page. Counting every `step` in the tree would count this extra node.

The [RDKit CDXML reader](https://github.com/rdkit/rdkit/blob/master/Code/GraphMol/FileParsers/CDXMLParser.cpp)
can renumber 8 and 47 to 1 and 2 in pair order or ignore a standalone `AtomID`.
Use `Canvas.from_string(cdxml)` to recover source numbers. Use `forceV3000=True`
at the source for map numbers over 999. V2000 has only three map columns.
The importer rejects overflowing fields, negative maps and mass numbers outside
0 through 32767. When given a `Mol` it can only inspect the values still present
in that object. Older RDKit versions may also reject dative bonds.

The [InChI isotope layer](https://www.inchi-trust.org/technical-faq/) encodes a
mass shift. In `InChI=1S/CH4/h1H4/i1+0`, `+0` explicitly labels carbon-12.
Omitting `/i` gives natural abundance. Some RDKit versions drop a zero shift
or keep only one hydrogen isotope at a site. `molecule_from_inchi` checks the
complete identifier on write-back and recovers the mass labels when possible.
For example, `InChI=1S/H2O/h1H2/i1+2/hTD` yields D, ¹⁸O and T. If the identifier
cannot be reproduced, import fails before the page changes. InChI does not
store atom maps. Use mapped SMILES, MOL or RXN records to carry the numbers.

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

## Automatic and manual cleanup

Use `molecule_from_*`, `reaction_from_*` or `biopolymer_from_sequence` on a
page or group to create an object with `clean_up=True` by default. This applies
even on a page opened from CDXML. Only the new object is laid out. Loading a
document through `Canvas.from_file`, `from_string` or `from_document`, inspecting
it, running `layout()` and exporting it leave the original arrangement intact.

| Selection | Default on creation | Explicit command for an existing drawing |
| --- | --- | --- |
| Molecule | Redraw from the molecular graph and fit the bond length. | `canvas.clean_up_structure(mol, bond_length=…)` keeps the center of the atom bounds, identities and chemical graph. It needs RDKit. |
| Reaction | Draw each participant once. Arrange the equation and wrap long steps. | `canvas.clean_up_reaction(step, max_width=…)` aligns a single straight-arrow step on a page or in a group, places conditions, adds missing separators and preserves each participant's internal drawing. |
| Contracted biopolymer | Space residues in blocks and wrap the backbone. | `canvas.clean_up_biopolymer(chain, residues_per_line=…, residues_per_block=…)` keeps termini, cross-links and any nested definitions. |

Lengths supplied to these commands use canvas units. The sheet supplies the
default bond length. The page width limits reaction rows, but an indivisible
participant or arrow with conditions can extend past the limit. The last two
commands work without RDKit. Each command is atomic. Inside an existing canvas
transaction, a failed command rolls back to its own savepoint.

Cleanup anchors a page-level reaction at the existing arrow midpoint. A grouped
reaction uses its local origin for the center of the first row. Spacing takes
account of labels, bonds and text. New steps use plus signs between reactants
and between products. Agents under the arrow are separated by whitespace.
ChemDraw can drop `ReactionStepPlusses` and leave the text in place. The reader
looks for an unambiguous plus sign between adjacent participants. Check
`step.missing_pluses` before cleanup. Only explicit cleanup adds the missing
signs. The original scheme stays accessible through the OM if several signs
could fill a slot.

`clean_up=False` reuses a supplied 2D pose, subject to placement and uniform
scaling. A specific `conformer=…` also takes precedence over automatic layout.
Inputs such as SMILES still require coordinates. With cleanup disabled,
reactions occupy one row and new residue labels form a single uninterrupted line.
Cleanup preserves counted metal hydrogens unless you request
`explicit_metal_hydrogens=True` when creating the drawing. If several
coordination configurations remain possible, manual cleanup scales the existing
projection to preserve the candidate set. It aborts if the stereo evidence
would change. For an unspecified center with a single acceptor and terminal
donors, cleanup can turn the flat drawing to reduce crowding without assigning
a configuration.

For example, `page.biopolymer_from_sequence("GlyAlaSer", kind="Peptide3", at=(4, 2))`
creates three connected labels. Use `DNA`, `RNA` or `Peptide1` for single letters.
Pass a list of label strings for custom `Peptide` or `Biopolymer` residues.
These diagrams carry no inferred atom-level definitions. The default counts
come from `ResidueWrapCount` and `ResidueBlockCount`, falling back to 40 and 10.
Unless you pass `residues_per_line`, rows may wrap earlier to fit the page
width at the current group scale. All rows read left to right. Long connections
return through the gap between rows. Manual cleanup fixes the first residue or
cap of an open chain. Known residues have separate display labels and ChemDraw
dictionary names, such as `C` and `dC` in DNA. If ChemDraw removes `SequenceType`,
the reader can recognize the chain from its residues and directed bonds and
retain their nested definitions. Cycles use regular polygons. Cleanup rejects
backbones expanded to individual atoms and ambiguous branches.

Run `uv run --extra rdkit python examples/rdkit_drawing/cleanup.py` to create
[the comparison](../examples/rdkit_drawing/cleanup.py) in `build/cleanup/`.
`original` keeps the supplied pose and some hand edits. `automatic` uses the
defaults. `manual` opens the original and applies the three commands to a copy.
All three are available as CDXML and SVG.

### Comparison with native ChemDraw cleanup

We tested 36 drawings in ChemDraw 25.5.0.5789. For each drawing we saved the
original, a copy cleaned by ChemDraw, and a copy cleaned by this library. We
then ran the native command again on the saved library output, for 72 native
commands in total. We reopened and saved every result a second time. The
largest shift for atoms, residues, arrow endpoints and reaction text anchors
on the first save of library output was 0.0068 pt. Across 206 pairs of saves,
including extra coordination and label controls, atom and residue positions
and arrow endpoints stayed fixed on the second save. Some text baselines
and bounding boxes rounded by 0.01 pt per coordinate. The table compares the
two layout algorithms separately and ignores ID renumbering.

| Native command | Cases | Observations |
| --- | ---: | --- |
| Clean Up Structure | 19 | With annotations retained, the molecular graph, isotopes, atom maps and assigned stereo survived. ChemDraw can rotate molecules or change bond lengths. Library cleanup uses the sheet's bond length. |
| Clean Up Reaction | 10 | After translating the arrow midpoints into alignment, participants, conditions and arrow endpoints differed by less than 0.13 pt. Visible centers of plus signs differed by less than 0.02 pt. |
| Clean Up Biopolymer | 7 | Residue centers in five regular sequences were within 0.021 pt of the first native result. In two cases the final row held one residue. ChemDraw moved it far below the grid. Library cleanup keeps the row spacing uniform. |

**Preserve stereo evidence before removing annotations.** After native cleanup,
removing annotations immediately left just one of nine metal configurations
uniquely identifiable from the 2D drawing. Three had two candidates each and
five were indeterminate. When the assignment is still known, run
`clean_up_structure` first to generate a new projection. After removing
annotations and saving twice in ChemDraw, all nine assignments could be read
from the 2D drawings in both rounds. Layout preserves ambiguity if evidence
has already been lost. In some native results two labels fully obscure a
dative arrow. Strict SVG export reports the lack of space. Explicit cleanup
restores clearance. Opening the file preserves its layout.

The generic residue sequence moved about 1.01 pt on the second native cleanup.
`Rpluses` had two chemical interpretation warnings before cleanup. The first
native command added warnings on two plus signs. Only the original warnings
remained after saving library output and running the second native command.
For grouped reactions, export a page-level copy with
`board.save("exchange.cdxml", flatten_reactions=True)` before continuing in ChemDraw.

The tests use [recorded inputs, native saves and menu logs](../tests/fixtures/rdkit/native-cleanup.zip).
Run them from the repository root without installing ChemDraw.

```sh
uv run --extra dev --extra rdkit python -m pytest -q tests/roundtrip/test_native_cleanup.py tests/roundtrip/test_native_chains.py tests/roundtrip/test_native_reactions.py tests/unit/rdkit/test_native_structure_cleanup.py tests/unit/svg/test_native_cleanup_contacts.py
```

To record a fresh comparison, use PowerShell on a Windows desktop with
English-language ChemDraw 25.5. The script works on copies in a private
ChemDraw process. Choose new source and destination directories for each run.

```powershell
$stage = "paired"
uv run --extra rdkit python -m tools.chemdraw_corpus.prepare_cleanup "build/cleanup-$stage" --stage $stage
.\tools\chemdraw_corpus\record_cleanup.ps1 -Source "build\cleanup-$stage" -Destination "build\cleanup-$stage-out" -Stage $stage
```

`paired` compares the original and the library output. Change `$stage` to run
one of the other stages independently. `repeat` runs the native command on the
saved library output. `reproject` and `reclean` apply library cleanup to the
first and second native results respectively, then remove annotations from
coordination examples. `bare` removes them before cleanup. Each stage starts
from archived files so earlier runs cannot change the next inputs.
