# How layout resolves an edit

English | [简体中文](zh-CN/layout.md)

[Canvas](canvas.md) records edits in the object's local coordinates. Layout
maps the changed controls to typed OM fields and updates dependent placements.
SVG requests solve the requested page and its dependencies. CDXML output
includes all pending pages. Inside a [transaction](canvas.md#preview-and-commit-a-group-of-edits)
a preview stays private until commit. `canvas.last_layout` describes the last
published revision. An export still has to write all requested drawing elements.

Use [cleanup](cleanup.md) when you want a different molecular projection, a
rearranged reaction or a new residue wrap. Changing a label or moving an
endpoint does not request this kind of redraw.

For direct edits to the native OM, `doc.auto_layout` defaults to `True`. Moving an atom records an edit in the
object model (OM). Read `text.position` or `fragment.bounding_box` to see
what moved with it. You can export [SVG](svg.md) or save CDXML first and
get the same result. An untouched document keeps its original layout.

See [group transforms](geometry.md) for an example with a fixed pivot.
The following tables explain how the typed document tracks the resulting changes.

![Moving the peak updates connected labels and lines before the snapshot goes to CDXML and SVG.](assets/guide/en/layout.svg)

## When layout runs

| Action | Effect |
| --- | --- |
| Assign a position, move a group or change a pen width | The document records typed inputs in order. `doc.layout_pending` indicates outstanding work. |
| Look up IDs, follow references or inspect an assigned pen width | These reads can use the inputs directly. |
| Read a control such as an atom position | Layout follows the selected objects, their containers and references. A separate fragment on the same page can still have pending work. |
| Call `resolve_page()` or export one page as SVG | Layout resolves the sheet, its table cells and any linked sheets. Unrelated pages can remain pending. |
| Change a bond color | The new color takes effect without resolving pending movements. Text color changes can refresh the cached glyphs for the owning label. |
| Save CDXML or validate the document | The reader resolves all pending edits. |
| Change group membership, references, indexed resources or synchronized chemical text | The editor resolves preceding geometry before comparing the old and new relationships in one transaction. |
| Call `doc.clear_geometry_cache()` | Discard measured coordinates, page plans, snapshots and projected XML. Both committed edits and pending operations survive. |

`doc.geometry_version` tracks logical edits and changes to session references.
A relative position assignment can fix an imported group's origin. Setting a different origin or discarding
the axes also changes the version. Reading local or page coordinates, exporting
and clearing the cache leave it unchanged.

Layout removes duplicate selections before it looks up the writers of a
control. Reading the drawing position of an atom can leave an independent
3D assignment pending. A motion that changes both points joins their histories.
Reading one explicit arrow endpoint can leave the opposite endpoint pending
even with a shared frame. The projected value is reused when dependent
measurements run in order. An implicit endpoint may instead depend on
the directed corners of a native box. Check `doc.layout_pending` to see
whether more work remains.

A joint center depends on the current bounds of its members. After a font
size change, `selection.position = selection.position` reads the updated
glyphs and text bounds, leaving the selection in place. Changing `GraphicType`
from a line to a rectangle immediately makes `item.geometry.head` return
`None`, even when the retained XML still has the former endpoint attributes.

On a warm page, a caption edit in a table cell can reuse measurements from
the other cells. A changed atom label can also affect how incident bonds
are trimmed. Cold reads, global resource changes and topology changes may
require a wider rebuild. A full SVG export visits all visible items on the
requested page and reuses unchanged geometry.

Failed layout restores the last valid state of the rejected operation.
If independent work has survived, it receives a new version so an earlier
`Layout` cannot reuse stale coordinates. See [the control read tests](../tests/unit/geometry/test_demand.py)
and [read order and rollback tests](../tests/unit/geometry/test_publication.py).

A closed group can inherit a translation, rotation or uniform scale. For
example, rotating a group of plain carbon bonds around a specified point
can project a single atom without visiting its siblings. Finding an implicit
pivot, changing an upright label or fitting a shared frame can require
additional measurements. A first measurement may need the page's molecular
graph. Layout checks unusual coordinate ranges before it commits an edit.

The solver can combine consecutive translations of a self-contained group
in the same direction. It preserves intermediate steps when pivots, rotated
axes or label placement can change the result. A relative position uses the
parent axes at its step in the sequence.

A nonpositive scale or unsupported table rotation fails at the call site.
Outside an explicit transaction, a failed solve rolls back the operations
that depend on one another. Independent requests keep their original order
even when a page read selected them together. Open a transaction to make
edits on independent objects succeed or fail as a unit.

Each [coordinate binding](../src/cdxml_om/geometry/coordinates/bindings.py)
declares which operations can change a field. A component can narrow this
set for a particular owner. An assignment-only field can use its latest
queued input. A point may also need an endpoint edit or an inherited
transform. A derived frame can require layout. For example, an uncropped
outer sheet can change width independently. A table cell still depends on
the surrounding table. See the [sheet tests](../tests/unit/integrity/native/test_sheet_reads.py).

A group can mix stored local frames with origins inferred from its bounds.
If edits share an inferred origin, the solver publishes the affected
markers in edit order. Changing the membership of the group preserves the
established origins of surviving children. An independent branch can
measure its initial frame locally. The [mixed frame tests](../tests/unit/integrity/origins/test_mixed_frames.py)
cover interleaved reads, membership changes, rollback and links across groups.

### Native document transactions

Preview a move and an ID change in `with doc.transaction()`. The first block
rolls both changes back while preserving the atom's identity. The second
block commits the move on normal exit. Native coordinates use points.

```python
from cdxml_om import CDXMLDocument, Node, Point2D

doc = CDXMLDocument.from_string(
    '<CDXML><page><fragment><n id="7" p="10 20"/></fragment></page></CDXML>'
)
atom = doc.get(Node, 7)
assert atom is not None
original = doc.to_string()

with doc.transaction() as tx:
    atom.geometry.translate(5, 2)
    doc.rename_id(atom, 9)
    tx.flush()
    assert doc.get(9) is atom
    assert atom.position == Point2D(15, 22)
    tx.rollback()

assert doc.get(7) is atom and doc.get(9) is None
assert doc.to_string() == original

with doc.transaction():
    atom.geometry.translate(5, 2)
assert not doc.layout_pending
assert atom.position == Point2D(15, 22)
```

`doc.begin()` starts immediately. Both the returned handle and the document
provide `flush()`, `commit()` and `rollback()`. Check `doc.in_transaction` or
`tx.active` to see if the transaction is open. `doc.flush()` solves all pending
requests and returns `None`. Read individual coordinates on demand or inspect
the result with `doc.to_string()`, `doc.to_svg()` or `doc.copy()`.
`doc.geometry_version` tracks cache validity. It can change within a
transaction and returns to its earlier value on rollback.

Use `with doc.begin_nested() as trial:` inside an active transaction for a savepoint.
`trial.nested` and `doc.in_nested_transaction` identify a child level. Only the innermost
level can finish. Normal exit keeps its edits in the parent without forcing a solve.
An exception leaving the child or `trial.rollback()` restores the state at its entry.
If the owner of a manual transaction has exited, `doc.rollback()` discards the abandoned draft.

The outer commit drains outstanding work, including edits queued before entry. Reading a
coordinate can solve just the relevant dependencies. For example, after moving
two independent nodes, inspecting one endpoint can leave the other move
pending. A read may change `layout_pending` while preserving the logical
inputs, parent frames and crossing relationships used by subsequent edits.

An exception leaving the block or a failed explicit flush rolls back the
transaction. If a read or export triggers a failed solve and you catch the
error, roll back. An attempted commit raises the error again and rolls back.
Requests pending before entry return to the queue. Files already written
and independent copies keep their contents.

The thread and asyncio task opening the transaction own the live document.
Other writers and readers cannot use previously captured objects, collections
or allocators to inspect that transaction. After an early commit or rollback,
leave the `with` block before continuing. Use `doc.copy()` for independent
edits. Within a transaction you cannot request writable XML,
call `reindex()` or change `auto_layout`. Finish any raw XML changes and call
`doc.reindex()` before opening a transaction on the typed document.
[Canvas transactions](canvas.md#preview-and-commit-a-group-of-edits) also
manage logical handles, pages and drawing revisions.

### How much work a change triggers

The canvas counts submitted inputs in `last_layout`. A solve can involve several
native objects. For example, changing one level's width moves two endpoints,
updates their incident bonds and leaves unrelated levels alone. A read of a
different page can leave this edit pending. A cross-page caption can depend on
another sheet's endpoints. The relevant position inputs participate in the
solve while an independent color edit on the same atom can wait.

The [contact tests](../tests/unit/observation/native/test_native_pending_work.py)
measure predictions shared by intersection queries, including invalidation of
a previously negative result after an edit. The
[interleaved assignment tests](../tests/unit/observation/native/test_independent_overwrites.py)
check that alternating writes to two independent endpoints can still coalesce.

For an independent, unframed caption, repeated writes to the same size or
baseline can share one solve. Repeated assignments to `atom.geometry.position`
can also share a solve when a single independent 2D anchor controls the edit.
The [position tests](../tests/unit/geometry/test_position_replacements.py) check
100 writes against one solve and a sequence split by an intermediate read
against two solves. A 3D coordinate, a dependent label or frame, or different
floating-point rounding can require ordered evaluation. Reading a stored
point can use the import basis directly. A first outline measurement may need
the molecular graph. With a warm graph, adding a freestanding
line measures the new mark. Adding an unused palette entry leaves earlier
geometry intact. The SVG writer still emits the entire selected page, and a
new XML snapshot may require a tree copy. The
[work checks](../tests/unit/canvas/test_projection_costs.py) count the actual
solver publications and measurements separately.

The [input tests](../tests/unit/geometry/test_input_authority.py) distinguish
import from measurement. A page query follows the pending operations and
references needed by the requested controls. A shared pivot, a label or
a connected endpoint can extend that work. Changing only the paint leaves
positional measurements reusable. Writing XML for the entire document
resolves all outstanding values.

For supported molecular drawings, layout updates crossing references when the
four endpoints change relative to one another. A common group transform keeps
the existing direction, repeated references and explicit empty lists. Undo
can restore the original entries even if a bond was renumbered in the meantime.
The [crossing tests](../tests/unit/geometry/test_crossing_hints.py) exercise
these cases, including interruptions during publication.

## Move a double-bond endpoint

Move the left carbon of a double bond 1 pt to the right. The bond gets shorter,
so the distance between the two strokes shrinks by 18% of 1 pt. The top and
bottom edges each move in by 0.09 pt. The canvas keeps the page size fixed.
Use `measure_fragment` on each solved document to check the extent of the ink.

```python
from cdxml_om import BoundingBox
from cdxml_om.canvas import Canvas, StyleSheet
from cdxml_om.geometry import Role, coordinates_of
from cdxml_om.layout import measure_fragment

board = Canvas(unit="pt", stylesheet=StyleSheet(line_width=1.3, bond_spacing=18))
canvas_page = board.add_page(width=200, height=180)
molecule = canvas_page.molecule(at=(110, 120))
left = molecule.atom("C", at=(0, 0))
right = molecule.atom("C", at=(20, 0))
molecule.bond(left, right, order=2)

initial = board.to_document().pages[0].fragments[0]
assert measure_fragment(initial) == BoundingBox(110, 117.55, 130, 122.45)

left.translate(1, 0)
drawing = board.layout()
drawing.save("edited.cdxml")
page = drawing.to_document().pages[0]
fragment = page.fragments[0]
a, b = fragment.nodes
assert measure_fragment(fragment) == BoundingBox(111, 117.64, 130, 122.36)

coords = {c.name: c for c in coordinates_of(a)}
assert coords["position"].role is Role.ANCHOR
assert coords["position"].value == a.position
assert coords["xyz"].value is None
assert Canvas.from_file("edited.cdxml").to_svg() == drawing.to_svg()
```

`measure_fragment(fragment)` measures the positioned fragment. `measure_text(text)`
estimates a text frame at its baseline. Both read the model and return
a `BoundingBox`, or `None` if there is too little geometry to measure.

## Inspect a component's coordinates

`coordinates_of(obj)` returns a snapshot. Each entry has a Python field `name`,
its `role` on this object and a typed `value`. Absent coordinates also appear.
Set `node.geometry.position = (111, 120)` to move the drawing control.
Assign directly to `node.position` to target the underlying `p` field.
Both forms honor `auto_layout` for dependent placements.

Setting a bond's `geometry.head` moves its end atom. Setting `geometry.tail`
moves its begin atom. Both use the same projection as
`atom.geometry.position`. If an atom has only `xyz`, queries, bond contacts,
selection pivots and SVG use its X and Y coordinates. Reading or rendering
leaves `p` absent. A 2D geometry edit supplies `p`, updates X and Y and
preserves Z.
With both fields present, the existing displacement between their projections
is preserved. Direct assignment to `atom.position` leaves `xyz` alone.

| Purpose | Examples | Treatment |
| --- | --- | --- |
| Position and control | Atom anchors, arrow endpoints, curve controls, axes, plate corners | Use the points to compute visible extents. Projection preserves stored Z coordinates. |
| Relative placement | Text baselines, tracking offsets, table cell `bounds_in_parent` | Move attached labels. Keep coordinates inside the cell local to its page. |
| Derived bounds | Fragment, group, document and some drawing frames | Update existing frames from the inside out. |
| Handles and placement boxes | Legacy arrows, brackets, ovals, images, spectra | Preserve direction and placement. An oval can store its major endpoint and center as a pair. |
| Paper and settings | `Page.bounding_box`, window position, print margins | Leave these values fixed. |

The [coordinate definitions](../src/cdxml_om/geometry/coordinates/) distinguish
these cases by owner and available controls. For instance, a TLC plate with four
corners can derive its frame from them and its labels. With only a placement box,
the diagram needs that box to locate the plate.

### Transforms and constraints

On the canvas, use [local and page coordinates](geometry.md). For an imported
object the adapter respects the constraints of its native representation.

- An atom at (18, 27) in a cell with origin (100, 50) is at (118, 77) on
  the outer page. Moving the table by (10, −5) moves the atom to (128, 72)
  while leaving the cell coordinates intact. Nested cell origins accumulate.
- Tables rotate by multiples of 90°. Spectra and plasmid maps support
  translation and uniform scaling. Unsupported rotations raise `MutationError`.
- A tracked Rf label follows its TLC spot. An absolute label can stay in
  place. For edits that must succeed together, use a [transaction](canvas.md).
- In a native document, a selection made with `doc.geometry(*items)` moves
  shared vertices once. Select `include_external_vertices=False` to leave
  external vertices in place when moving a group. Native scaling supports
  `scale_strokes=True` to scale stroke widths explicitly. See the
  [component tests](../tests/unit/editing/test_component_geometry.py) and
  [transform tests](../tests/roundtrip/test_geometry_transforms.py).

## Inspect the resolved drawing

Continue with the double bond above. Call `resolve_page(page)` to inspect
connectivity and effective coordinates before exporting.

```python
from cdxml_om.geometry import resolve_page

view = resolve_page(page)
bond = fragment.bonds[0]
assert view.connections[bond] == (a, b)
assert view[bond].container is fragment
assert view[a].anchor == a.position
assert view.bounds == measure_fragment(fragment)
assert not view.issues
```

`view.items` uses OM objects as keys, including labels without IDs. Distances
are in local page points. `view.bounds` combines the extents used by layout,
including saved child frames and margins. For the paper size, read
`page.bounding_box`. For the export viewport, read `render_page(page).bounds`.
Use `view.cells[cell]` for a table cell in its own coordinate system.

- `view[obj].container` identifies the immediate scope that counts the object
  towards its bounds. `frame` gives the computed extent. Some labels and bonds
  also report `ink` for contact calculations. Nodes and labels have an
  `anchor`. Arrows can have a `head` and a `tail`.
- `controlled_by` identifies the object that controls placement. `text_source`
  and `tail_source` identify the sources of the displayed text and tail position.
  Assigning the `position` field of plasmid N49 moves its circle and central text
  while preserving their fallback coordinates. The M1 caption uses an offset
  from the center, so layout also moves its saved baseline and the displayed
  leader follows at both ends. After setting a spot's `rf` to 0.75 in
  N46, `view[text].text` reads `Rf = 0.75` and `text.plain_text` still reads
  `Rf = 0.59`.
- A bond can appear in `connections` even if its labels leave no room for a
  visible stroke. Inspect the `source` and `message` of each issue in
  `view.issues`. Use strict rendering when diagnostics should prevent export.

The snapshot holds read-only values and mappings. The source objects still
refer to the live OM. Resolve again after an edit to see updated values.
Repeated calls reuse the snapshot while its sheet is unchanged. After a
local movement or pen change, layout can reuse the unaffected parts of the
molecular graph. A change inside a table cell also invalidates its outer
sheet. Inspecting an invisible object keeps its diagnostics separate from
those of the visible page. See the [page tests](../tests/unit/geometry/test_page.py)
and [incremental tests](../tests/unit/geometry/test_incremental.py).

## What moves with an edit

| Typed edit | Dependent changes |
| --- | --- |
| Move `Node.position` | Translate attached labels, place bond tags relative to the midpoint and direction, and update the fragment outline. Automatic stereo tags follow the angle between adjacent bonds. |
| Change endpoints, bond order, widths or spacing | Recompute the affected fragment extent using stroke ends, parallel tracks and joins. |
| Change `TextRun` content, size, face or font reference | Measure runs together with inherited styles, existing breaks, scripts, alignment and rotation. |
| Change default text size, line width, bond spacing or a font table name | Update bounds that depend on the changed values and preserve explicit style overrides. |
| Move a caption or change a tracking offset | Move the baseline and saved frame together. Editing the baseline also updates an active offset. |
| Rotate text or an embedded image | Measure the rotated envelope for the surrounding frames. The image keeps its unrotated placement and embedded data. |
| Edit an arrow endpoint, shape axis or curve control | Measure tips, curve extrema and stroke widths. Update existing derived bounds. |
| Edit a table, TLC plate, plasmid map, biological shape or spectrum | Account for cell borders, spots, the ring, the outline or plot labels in enclosing frames. |
| Add or remove atoms, bonds, text runs and boxed drawings | Propagate changes through existing fragment, group and document frames, taking stationary siblings into account. |
| Change only a color | Keep the coordinates. |

In [the edit comparisons](../tests/unit/editing/test_geometry_consistency.py),
moving a bracket in N45 carries its repeat label. Moving a marker caption in
N49 updates the offset from the ring center. An offset takes effect when
`PositioningType="offset"` and tracking is enabled. When you first enable it,
the first saved baseline moves to the anchor. Later movements preserve
the spacing of sibling lines. Absolute and untracked captions stay in place
as their parent moves.

When a selection includes a drawing and its group's tracking caption,
layout measures the moved drawing and computes the final offset once.
For a fixed caption, setting the container's `geometry.position` accounts
for the stationary edge. Layout checks the final anchor to within 0.005 pt
on each axis. Use `geometry.translate()` to move the drawing by a specified
distance even if the center of the combined frame moves less.

On TLC plate N46, half the pen width contributes to each spot radius. Changing
the default width moves automatic Rf labels on plates that inherit it. Plates
with an explicit width retain their positions. Switching to absolute placement
includes the saved label position in the enclosing frames.

A fitted frame can differ slightly from its measured extent due to rounding
or the outer half of a stroke. Layout applies each edge's displacement to the
saved value, preserving that difference. Larger manual margins can accommodate
new strokes. When the drawing grows past them, the frame expands. Moving
the group carries the original frame with it. Returning a displaced member
can then recover the margin at its new location. Assigning a frame,
disabling layout, calling `reindex()` or reopening the file establishes a new
starting point. All distances are in points, independent of PNG resolution.

Drawings without a saved outer frame can be rendered directly or given explicit
bounds as in the example.

A single-letter chemical label marked `NeedsClean` may be recentered within the
same reaction step. The engine expects existing 2D coordinates. Generating coordinates
from connectivity, rearranging reaction schemes to avoid collisions, and exact
metrics for arbitrary fonts or custom labels remain outside this scope. If a
required coordinate or link is invalid, the edit can repair the original field
while dependent layout may be skipped.

## Change an element and its hydrogen count together

`doc.update_atom(node, element=7, num_hydrogens=2)` commits both fields together.
Pass `None` to clear the hydrogen count. For atom 14637 in B01 this changes OH
to NH₂ in both the saved label and SVG. Assignments to `node.element` and
`node.num_hydrogens` also attempt to synchronize the label, one edit at a time.

- Without explicit text, measurement and drawing both generate the atom label
  while preserving the existing CDXML structure.
- For an ordinary element with `NeedsClean="yes"`, automatic replacement requires
  one visible chemical run matching the previous element, hydrogen count and
  displayed charge. Custom text, mixed styles, isotopes and opaque extensions
  can prevent a safe replacement.
- With layout enabled, `update_atom` raises `MutationError` for an ambiguous
  explicit label and leaves the atom unchanged. Direct assignment preserves
  that text. With layout disabled, `update_atom` changes only the two fields.

## Patch a single field

Setting `doc.auto_layout = False` first applies pending edits to the retained
tree. Subsequent assignments patch just the specified fields. Re-enabling
layout affects future edits. A gesture can still require more than one
control, for example, the two atoms at the ends of a bond.

For a read-only attribute snapshot, use `item.raw_attributes`. Requesting a
[writable XML handle](xml-fidelity.md) synchronizes the tree. Direct XML
edits bypass layout. Call `doc.reindex()` after making them.

## Check the editing rules

The [109 regression cases](../tests/unit/geometry/test_geometry_contract.py)
compare equivalent edits with and without an intermediate read. They cover
joint positions, rollback on the same page, hidden and empty frames, and
the saved margins on S27 and S31. The
[control tests](../tests/unit/geometry/test_control_dependencies.py) count
the commands and projections used to answer a query. These complement the
[39 selection and frame checks](../tests/unit/geometry/test_selection_constraints.py).
The [17 editing contracts](../tests/unit/canvas/test_editing_contracts.py)
cover joint centers, graphic type changes, preview order, molecule identity,
level references and local frames in S27 and S31. Tests for
[control reads](../tests/unit/geometry/test_dependency_reads.py),
[operation order](../tests/unit/geometry/test_dependency_publication.py),
[nodes and bonds](../tests/unit/geometry/test_reuse_controls.py) and
[nested tables](../tests/unit/geometry/test_reuse_cells.py) check both
the values and the scope of recalculation.
The separate ChemDraw comparisons below use controlled reference drawings.

## 39 controlled edits

| B12 · Before editing | C12 · Color edit |
| --- | --- |
| ![Blue bond beside the word Red](../tests/fixtures/svg/reference/B12.png) | ![The bond turns red](../tests/fixtures/svg/reference/C12.png) |

This pair checks color. Both ChemDraw PNGs occupy the same area. The foreground mask alone would miss the change from blue to red.

[Experiment 02](../tests/fixtures/chemdraw/experiments/02/) includes 31 atom
moves, two appended characters, one font change, four recolorings and one image
move. Each operation runs on the original input and the B file saved and reopened
in ChemDraw without the edit. The C file records the corresponding edit after a
ChemDraw save and reopen. Layout reads only the OM being edited. Comparisons
use the C PNG dimensions for rendering and the foreground metric from the
[SVG feature matrix](svg-coverage.md).

| Starting point | Passed with layout off | Passed with layout on | Out-of-tolerance pixels, off → on | Exact F1 with layout on |
| --- | ---: | ---: | ---: | ---: |
| Original | 14/39 | 39/39 | 66,667 → 0 | 97.04% |
| Reopened B | 15/39 | 39/39 | 56,026 → 0 | 97.12% |

A pass requires zero missed and extra foreground pixels beyond two pixels on each
axis. Color edits also require all shared foreground pixels to agree within 15
per RGB channel. Exact F1 pools the foreground pixels of all drawings for each
starting point. It reflects remaining differences at glyph and stroke edges.
The [file tests](../tests/roundtrip/test_layout_edits.py) require identical SVG
after writing and reopening the edited CDXML. Only then do they check existing
text positions and boxes, fragment boxes, group boxes and document bounds against
C, allowing 0.02 pt per coordinate. The results cover these operations. The new
exports have yet to be reopened individually in ChemDraw.

Run the following from the checkout. `check` replays edits and verifies hashes
and counts in the [measurement records](../tests/fixtures/svg/layout.json).
The comparison page works offline. Omit the C codes to include all 78 replays.

```bash
python -m pytest -q tests/roundtrip/test_layout_edits.py tests/unit/layout tests/unit/tooling/test_layout_coverage.py
python -m tools.svg_coverage check
python -m tools.svg_coverage compare --layout --controls C06 C10 C42 -o build/layout-examples.html
```

To remeasure pixels, install Playwright and Chromium as described in the
[matrix guide](svg-coverage.md). Write a fresh candidate and review the differences.

```bash
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --layout -o build/layout-candidate.json
git diff --no-index tests/fixtures/svg/layout.json build/layout-candidate.json
```

## 496 outward movements

The [movement tests](../tests/roundtrip/test_layout_movements.py) select the
outermost visible atom on each side of 31 B files. Ties use document order.
Each move of 1, 10, 20 or 40 pt starts from the original B file. Every case
checks the atom, labels, fragment and document frames after serialization and
reload, along with the default and content SVG exports.
Each test moves the atom back in both the original and the reopened document.
All typed coordinates and the complete SVG must match the unedited drawing.
A second check moves the atom to the midpoint after the outward edit. All 496
cases produce identical coordinates and SVG across three paths. They continue
the edit directly, reopen first, or turn layout off and back on first.

In B03, B16, B17 and B18, stereo tags turn with adjacent bonds.
[Tag placement](../src/cdxml_om/layout/followers/anchors.py) uses the sector bisector and
the label size. It rounds the old and new reference positions separately to
0.01 pt and applies their difference to the saved position. This preserves a
manual offset without remembering the initial bond directions.

Chromium draws the content view at 4 pixels per point. The check maps foreground
pixel centers back to document coordinates and counts those more than 0.5 pt
outside the default view. Before the fix, 14 edits exceeded this allowance.
In B43 the atom center remained inside while CH₃ was clipped. All 496 moves now
pass. The views share the same drawing, so a mark missing from both can escape
detection. This sweep has no additional ChemDraw reference images.

`check` replays the moves and verifies the [records](../tests/fixtures/svg/movements.json).
The standard suite replays 1 and 40 pt on every side, plus 10 and 20 pt on the
four stereo-tag drawings and B43. Use `--exhaustive` for all 496 movements.

```bash
python -m pytest -q --exhaustive tests/roundtrip/test_layout_movements.py tests/roundtrip/test_edited_geometry.py
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --movements -o build/movements-candidate.json
git diff --no-index tests/fixtures/svg/movements.json build/movements-candidate.json
```

## 3381 independent edits

The [edit sweep](../tests/roundtrip/test_layout_sweep.py) checks both entry
points for 1,770 operations. For 1,754 of them the geometry gesture runs on a
separate copy and must reproduce the coordinates and SVG of the typed edit.
The remaining 16 captions are positioned by atoms, TLC spots or a plasmid map.
An independent move must fail and leave the document intact.

The tests fix the target objects, fields and new values across 107 drawings. Every edit starts with a
fresh document. S27 contributes 964 cases and S31 contributes 789.

| Operation | Count |
| --- | ---: |
| Move a node | 1,070 |
| Change one bond's line width | 983 |
| Move text or resize its first run | 510 each |
| Change the document line width | 107 |
| Move an arrowhead or tail | 80 each |
| Move a graphic, change its major axis or move a curve | 26, 11, 4 |

Every edit must pass validation and strict rendering. The edited field and
SVG must survive serialization and reload. Assigning the previous value in
both the live and reopened documents must restore all coordinate roles, values
and the full SVG. These checks cover specific inverse assignments. General
undo would require retaining the previous document state.

The [measurements](../tests/fixtures/svg/sweep.json) cover the 107 originals
and 3,381 edits. The content view has 16 pt of padding. With the same 4 pixels
per point and 0.5 pt allowance as above, all views have foreground and zero
pixels outside the allowance. This compares two viewports on the same drawing.
The 39 controlled edits above use independent ChemDraw images.

`check` verifies the case list, measurement environment and record format.
The standard suite keeps the first and last target of each operation per
drawing, all controlled captions and all graphic and curve edits. The exhaustive
run checks the combined digest of the source, edited CDXML and both SVGs for
every edit. Use `-k FigS31` to select only S31.

```bash
python -m tools.svg_coverage check
python -m pytest -q --exhaustive tests/roundtrip/test_layout_sweep.py
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --sweep -o build/sweep-candidate.json
git diff --no-index tests/fixtures/svg/sweep.json build/sweep-candidate.json
```
