# Draw molecules and reactions with RDKit

English | [简体中文](zh-CN/chemistry.md)

Use `Page` or `Group` to put an editable structure on the canvas. Install the
[RDKit extra](../README.md#install-from-a-checkout) first. For existing CDXML,
[open the drawing](canvas.md) to retain its layout. For a sequence of contracted residues,
see [biopolymer cleanup](cleanup.md).

## Create an object from a specific input

Run `uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py` from the repository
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

## Draw a mapped reaction alongside three molecules

Start in the repository root. The [template](stylesheets.md) supplies the defaults.
To add these objects to an existing page, skip the setup block and use your own `board` and `page`.

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_stylesheet("examples/rdkit_drawing/teal.cdxml")
page = board.add_page(width=18, height=9)
```

Run the next block in the same session. Each text method takes a single complete record.
Use `Canvas.from_string(text)` for an entire CDXML document.

```python
from rdkit import Chem
from rdkit.Chem import rdChemReactions

source = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
rxn = rdChemReactions.ReactionFromSmarts("[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]", useSmiles=True)
with board.transaction():
    aspirin = page.molecule_from_rdkit(source, at=(6, 2))
    ethanol = page.molecule_from_smiles("CCO", at=(11, 2))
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

![Three molecules above the mapped reaction. Isotope labels appear on both sides of the arrow.](assets/chemistry.svg)

The lower row shows the isotope masses 13 and 18. The atom maps 47 and 8 are available to the script and stay out of the artwork.

All seven constructors [clean up new drawings](cleanup.md)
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

## How RDKit features map to ChemDraw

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

## Isotopes and atom mapping

| ChemDraw PNG · mol-isotope-13c | CDXML-OM SVG |
| --- | --- |
| ![Reference for the carbon-13 label on a six-membered ring](../tests/fixtures/svg/reference/mol-isotope-13c.png) | ![Rendering of the carbon-13 label on a six-membered ring](assets/render/mol-isotope-13c.svg) |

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

For wedge direction, E/Z, allenes, atropisomers and metal centers, see
[stereochemistry and coordination](stereochemistry.md).
