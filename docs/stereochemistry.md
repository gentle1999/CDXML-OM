# Stereochemistry and metal coordination

English | [简体中文](zh-CN/stereochemistry.md)

Use the [RDKit extra](chemistry.md) to draw a structure and read its configuration back.
For a file saved in ChemDraw, check the **ligand arrangement** before comparing numeric
permutation tags. The last section reports [what was recovered with and without annotations](#chemdraw-save-results).

## Stereochemistry after a ChemDraw save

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

![Eight pairs of stereoisomers, from metal coordination to axial, tetrahedral and alkene configurations](assets/stereochemistry.svg)

The [comparison sheet](../examples/rdkit_drawing/stereochemistry.py) uses the same ligand order across each pair. Compare the arrows in the platinum pair with the depth wedges in the iron pair.

### Comparing coordination geometries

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

![Counted hydrogen in the Pt label and an independent H atom on a hashed wedge](assets/hydrogens.svg)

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

### What survives a save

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
uv run --locked --extra rdkit python -m examples.rdkit_drawing.stereochemistry
uv run --locked --extra rdkit python -m examples.rdkit_drawing.stereochemistry --read tests/fixtures/rdkit/stereochemistry.cdxml
```

### Reading coordination without project annotations

After `Canvas.from_file()`, inspect `atom.stereo_center`. An explicit
configuration takes precedence. Otherwise the logical graph tests the current
first coordination sphere and returns a configuration only for a unique match.
Moving a ligand changes the next result. Reading or rebuilding the document
does not turn an inference into an annotation.

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("platinum.cdxml")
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

### Choosing a view for an all-dative complex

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

![Same chelate connectivity, projected for OH4 and OH1. All arrows point to cobalt.](assets/chelates.svg)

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

### ChemDraw save results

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
