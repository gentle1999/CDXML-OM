# Clean up a structure, reaction or biopolymer

English | [简体中文](zh-CN/cleanup.md)

## When cleanup runs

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

The [RDKit constructors](chemistry.md) and the [style sheet](stylesheets.md)
determine the initial layout. Use the commands below when working with existing objects.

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

## Draw a contracted sequence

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

## Clean up a copy of an existing document

The sample contains a molecule, a reaction and a peptide. Compare the original
with the reopened copy after all three commands. Both previews come from this
library's SVG renderer.

| Original CDXML | After explicit cleanup |
| --- | --- |
| ![Tilted ring, uneven reaction and unwrapped chain](assets/original.svg) | ![Redrawn ring, aligned reaction and two rows of residues](assets/manual.svg) |

Run `uv run --locked --extra rdkit python examples/rdkit_drawing/cleanup.py` to create
[the comparison](../examples/rdkit_drawing/cleanup.py) in `build/cleanup/`.
`original` keeps the supplied pose and some hand edits. `automatic` uses the
defaults. `manual` opens the original and applies the three commands to a copy.
All three are available as CDXML and SVG.

<details>
<summary>Show the default layout for newly created objects</summary>

![Automatically created structure, equation and residue chain](assets/automatic.svg)

Compare the orientation of the ring with the manually cleaned copy. A fresh layout starts from the input graph. The explicit commands use the current anchors of the reopened objects.

</details>

Once the script has created the input, run this from the repository root.
The selection by order is specific to this example. In your own document,
inspect `page.children` and `page.reactions` before choosing the objects.

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("build/cleanup/original.cdxml", unit="pt")
page = board.pages[0]
structure, chain = (item for item in page.children if isinstance(item, Molecule))
with board.transaction():
    board.clean_up_structure(structure, bond_length=28)
    board.clean_up_reaction(page.reactions[0])
    board.clean_up_biopolymer(chain, residues_per_line=4, residues_per_block=2)

board.save("tidy.cdxml")
board.save("tidy.svg", strict=True)
```

## Comparison with native ChemDraw cleanup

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
uv run --locked --extra dev --extra rdkit python -m pytest -q \
    tests/roundtrip/test_native_cleanup.py \
    tests/roundtrip/test_native_chains.py \
    tests/roundtrip/test_native_reactions.py \
    tests/unit/rdkit/test_native_structure_cleanup.py \
    tests/unit/svg/test_native_cleanup_contacts.py
```

To record a fresh comparison, use PowerShell on a Windows desktop with
English-language ChemDraw 25.5. The script works on copies in a private
ChemDraw process. Choose new source and destination directories for each run.

```powershell
$stage = "paired"
uv run --locked --extra rdkit python -m tools.chemdraw_corpus.prepare_cleanup "build/cleanup-$stage" --stage $stage
.\tools\chemdraw_corpus\record_cleanup.ps1 -Source "build\cleanup-$stage" -Destination "build\cleanup-$stage-out" -Stage $stage
```

`paired` compares the original and the library output. Change `$stage` to run
one of the other stages independently. `repeat` runs the native command on the
saved library output. `reproject` and `reclean` apply library cleanup to the
first and second native results respectively, then remove annotations from
coordination examples. `bare` removes them before cleanup. Each stage starts
from archived files so earlier runs cannot change the next inputs.
