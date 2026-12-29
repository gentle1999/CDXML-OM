# Draw on a canvas

English | [简体中文](zh-CN/canvas.md)

Use `from cdxml_om.canvas import Canvas` to draw in physical units. Set the
position of a level or a group, and let layout compute native coordinates
for its lines, labels and attached objects.

| Start with | What you get |
| --- | --- |
| `Canvas()` | Empty canvas. Call `add_page` before drawing. |
| `Canvas.from_file("drawing.cdxml")` | Editable pages with their existing layout and a retained source document. |
| `Canvas.from_file("journal.cds")` | Empty canvas with the [style sheet](stylesheets.md) applied. |
| `Canvas.from_stylesheet("figure.cdxml")` | The drawing defaults only. No objects or pages are copied. |
| `Canvas.from_document(doc)` | Independent copy of a [typed document](user-guide.md), including pending edits. |

Pass `unit="mm"`, `"in"` or `"pt"` to any of these calls to change the default
from centimeters. New pages and imported pages share the same edit operations.
[Molecule and reaction constructors](chemistry.md) use RDKit. [Cleanup](cleanup.md)
runs on newly created structures, reactions and sequences by default.
To keep extensions when editing an imported drawing, use `layout()` or `save()`.
`rebuild()` starts from a blank document and uses only the recovered logical objects.

## Connect three energy levels

Run the examples on this page in order. This first one draws a 12 cm × 6 cm page.
The transition state carries a label 0.25 cm above its center. Both connectors and
the label follow when you move the transition state.

```python
from cdxml_om.canvas import Canvas

canvas = Canvas()
page = canvas.add_page(width=12, height=6)
profile = page.energy_profile(width=1.2)

start = profile.level(at=(1.5, 4))
ts = profile.level(at=(6, 1.5), color="blue")
end = profile.level(at=(10.5, 4.5))
profile.path(start, ts, end, color="blue")
label = ts.text("22.4", at=(0, -0.25), align="center", bold=True, color="blue")

ts.move_to((6.5, 1.5))
assert label.page_position == (6.5, 1.25)
drawing = canvas.layout()
drawing.save("profile.cdxml")
drawing.save("profile.svg")
```

`profile.path(a, b, c)` joins the local right end of each level to the local left end
of the next. Several paths can share the same starting and ending levels. Later
paths pass over earlier ones at crossings. The position specifies the height on
the page. A caption can display an energy without determining the vertical scale.

## Reopen a drawing

Open the file saved above. `find` looks up logical types, including nested objects
and new additions that have no native ID yet. It runs without requesting layout.

```python
from cdxml_om.canvas import EnergyProfile, Text

reopened = Canvas.from_file("profile.cdxml", unit="mm")
(profile_copy,) = reopened.find(EnergyProfile)
transition = profile_copy.paths[0].levels[1]
(energy,) = transition.children
assert isinstance(energy, Text) and energy.value == "22.4"

transition.translate(5, 0)
energy.value = "22.6"
edited = reopened.layout()
assert reopened.last_layout.pages == (1,)
assert reopened.last_layout.controls == 2
edited.save("edited.cdxml")
edited.save("edited.svg")
```

| First save · x = 65 mm | After reopening · x = 70 mm |
| --- | --- |
| ![Blue connectors meet the level labeled 22.4](assets/guide/peak-65.svg) | ![The peak and both connectors shift to the right and the label reads 22.6](assets/guide/peak-70.svg) |

- `Canvas.from_string(xml)` accepts Unicode text or XML bytes. `Canvas.from_document(doc)`
  branches from the current typed drawing, including edits awaiting projection.
  The source document and canvas can then change independently.
- `canvas.pages[0]` is the first page. `page.find(Text)` and `group.find(Text)` narrow
  the search. Edit `text.value` to retain surrounding styles or use
  `text.set_text("H", sub("2"), "O")` to specify new runs.
- If you know an object's ID, `canvas.get(id)` returns its logical handle.
  Three nodes may point to the same level. `canvas.object_id(item)` returns the
  primary ID or `None` when the item has no assigned ID.
- An independent caption in an imported file stays independent. Use `level.attach(label)`
  to attach a free caption on the same drawing surface. It keeps its page position
  at the time of attachment and follows subsequent transforms of the level.

You can preview a drawing between edits. For example, changing a nitrogen
to carbon in a new molecule produces implicit carbon even after `to_svg()`.
An explicit element label in an imported molecule stays explicit. New marks
stack in drawing order. `level.attach()` keeps the caption's original layer.

When you edit `text.value`, the adapter matches existing runs, including
literal Unicode and Symbol font text. You can change one number while keeping
the fonts and styles around it. Clearing a run with extension attributes
leaves the empty run in place. Layout rejects edits that would overwrite
unknown nested content. Restore that run or edit other spans and try again.

## Create a drawing from reusable parts

`Canvas.part` builds an immutable component with a model kind, children and
Python field names. Pass a font family, a named color or a hex color for a
resource. Point, box and path tuples use the current Canvas unit. Scalar
settings keep their model units, e.g. points for line widths. A `PartKey`
lets one part refer to another anywhere on the same page, even before the
target is created.

```python
from cdxml_om.canvas import Canvas, PartKey

board = Canvas(unit="pt")
a, b = PartKey(), PartKey()
chain = board.part(
    "fragment",
    board.part("bond", begin=a, end=b, color="#155860"),
    board.part("node", key=a, position=(12, 30)),
    board.part("node", key=b, position=(48, 12)),
)
sheet = board.add_page(width=64, height=42, parts=[chain], settings={"header": "A"})
assert sheet.parts == (chain,)
assert board.rebuild().to_svg(strict=True)
```

The same recipe works on a second page with fresh IDs. You can add editable
handles alongside `sheet.parts`. To edit a part with the usual Canvas tools,
reopen the result with `Canvas.from_string(board.to_cdxml())`. See the
[example](../examples/chemdraw_samples/draw.py) for all 30 component kinds
in the [installed samples](chemdraw-corpus.md).

To start an empty drawing with the source paper, print margins, drawing defaults
and precise palette values, call `Canvas.from_template(document, unit="pt")`.
The new board has no pages, handles or source IDs. Use `Canvas.from_stylesheet`
for drawing styles independent of printer settings. The
[installed sample regression](chemdraw-corpus.md) exercises both fresh creation
and reconstruction from imported handles.

## Logical coordinates and lengths

Each page starts at `(0, 0)` in its upper left corner. X increases to the right and
Y downwards. The page has a fixed size. Objects beyond the edge remain in the document
without expanding the SVG viewport.

| Input or reading | Meaning |
| --- | --- |
| `Canvas()` | Defaults to `cm`. Choose `Canvas(unit="mm")`, `"in"` or `"pt"` at creation. |
| Position, dimensions, radius, length, gap and explicit type size | Measured in the selected unit. 1 in = 2.54 cm = 25.4 mm = 72 pt. The caption size comes from the style sheet and defaults to 10 pt. |
| `position`, `move_to()`, `translate()` | Relative to the parent. For a direct child of the page these are page coordinates. |
| `page_position` | The object's origin on the page. Assignment applies the inverse parent transform. |
| `to_page(point)` and `from_page(point)` | Convert between the object's own space and its page. The selected unit applies in both directions. |
| `rotate(degrees)` and `sweep` | Positive angles turn clockwise. `scale(factor)` takes a positive dimensionless factor. |
| `raster_size=(width, height)` | Target pixel grid for SVG output adjustments such as dash spacing. It has no effect on logical positions. |

Changing `canvas.unit` affects input and readings. The example switches to millimetres
and moves the transition state 5 mm. The previous `drawing` keeps the first layout.

```python
from math import isclose

canvas.unit = "mm"
assert page.size == (120, 60)
assert ts.position == (65, 15)
assert isclose(ts.width, 12)
ts.translate(5, 0)
canvas.unit = "cm"
assert ts.position == (7, 1.5)
assert label.page_position == (7, 1.25)
assert drawing.to_cdxml() != canvas.to_cdxml()
```

Canvas lengths are stored in centimetres and converted to points during layout.
Native OM fields and `obj.geometry` use points. An imported sheet starts at the
top left of its valid page box. The adapter adds that offset back on output.
If the box is missing, the canvas uses the page width and height, with defaults
of 21 cm and 29.7 cm for any missing dimension. These defaults leave the file
untouched. A condensed label has a private molecular definition. Moving its
containing molecule leaves the internal coordinates intact.

## Edit dimensions after reopening

```python
from math import isclose
from cdxml_om.canvas import Canvas, Rectangle, Span, Text

sheet = Canvas(unit="mm")
surface = sheet.add_page(width=120, height=60)
frame = surface.rectangle(at=(8, 5), size=(40, 16), radius=2, filled=True)
frame.stroke_width = 0.25
surface.text("H", Span("2", size_ratio=0.7), "O", at=(55, 15), size=4)

copy = Canvas.from_string(sheet.to_cdxml(), unit="mm")
(box,) = copy.find(Rectangle)
(caption,) = copy.find(Text)
assert box.filled and isclose(box.stroke_width, 0.25)
assert isclose(caption.sizes[1], 2.8)
caption.size = 5
assert all(isclose(size, 5) for size in caption.sizes)
```

`stroke_width` is the local thickness of a line, arc, arrow, stage divider or
rectangle. Parent and object scales apply when the canvas projects it. A
rectangle's `filled`, `dashed` and `radius` controls are independent. CDXML
stores corner radius as a whole percentage of the pen width, so an imported
radius can differ by up to half a percentage point of that width before clamping.
A numeric rectangle selector with unknown meaning is preserved. An incompatible
change raises `ValueError` at layout. Restore that input and retry.

`Text.sizes` gives the local height of each span in the selected unit. A span's
`size_ratio` defaults to 1. Replacing characters preserves the sizes of the
retained spans. Setting `Text.size` applies the requested height to the whole
caption, even when it already matches the first span. An imported paragraph
can also carry local defaults in `label_size_cm` and `caption_size_cm`.
Scaling changes the displayed sizes of the spans and keeps these defaults.

To place an upright atom label, supply its baseline offset and height in the
current unit. This example continues with the millimetre canvas above.

```python
graph = surface.molecule(at=(30, 38))
oxygen = graph.atom("O", at=(0, 0), label_offset=(2, 1), label_size=3.5)
graph.rotate(30)
graph.scale(1.2)
assert isclose(oxygen.label_sizes[0], 3.5)
```

The offset scales with the molecule and stays parallel to the page axes.
Both new and imported atoms expose `label_offset` and `label_sizes` in local
units. Automatic placement uses `None` for the offset. Automatic lettering
can have an empty size tuple.

## Groups, local origins and pivots

| Object | Anchor |
| --- | --- |
| `group`, `molecule`, `energy_profile` | The local origin specified by `at`. Changes in content leave the origin in place. |
| `level` and `equilibrium_arrow` | The center for a new level or pair. Imported asymmetric levels preserve their own central anchor. Length is the distance between endpoints. |
| `atom` and `text` | The atom center or the alignment point on the first baseline. `align` accepts `left`, `center` and `right`. |
| `rectangle` | Top left before rotation. `size` gives local width and height. |
| `line`, `arc`, `arrow` and `stage_divider` | Start point. A stage divider extends downwards. |

The transform scales a local point, rotates it clockwise and adds the position
in parent coordinates. Apply the same rule up the chain to reach the page.
Rotation and scaling default to the object's local origin. Supply `origin=(x, y)`
in the **parent** coordinate system to choose a different pivot.
The canvas applies the final scale to local stroke widths. See [group transforms](geometry.md) for a worked example with a fixed pivot.

```python
group = page.group(at=(3, 3))
arrow = group.equilibrium_arrow(at=(1, 0), length=1.6)
arrow.label("25 °C", side="above", gap=0.2)
group.rotate(90)
group.scale(1.5, origin=(3, 3))
assert arrow.position == (1, 0)
assert arrow.page_position == (3, 4.5)

arrow.page_position = (3, 3.75)
x, y = group.from_page((3, 3.75))
assert isclose(x, 0.5) and isclose(y, 0, abs_tol=1e-12)
assert group.to_page(arrow.position) == arrow.page_position
```

By default, `arrow.label()` keeps text horizontal on the selected page side,
`above`, `below`, `left` or `right`. The gap separates measured frames. Labels
on the same side stack outward. To pin a baseline in the arrow's local frame,
use `arrow.label("cat.", at=(0.1, -0.3))`. A pinned label turns with the
arrow and cannot also request a nonzero `gap`. `level.text()` places the
baseline in the level's local frame.

## Preview and commit a group of edits

![Moving the peak from 60 to 65 mm produces a private preview. Commit publishes 65, rollback restores 60.](assets/guide/en/transaction.svg)

This is the [README edit](../README.md) in millimeters, inside a transaction. The example below uses its own units and starting state.

Use `with board.transaction()` when several edits must succeed together.
Move a level with its caption, inspect the preview and adjust the width.
The two changes publish one revision. A second trial move rolls back
without replacing the `level` object.

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=7)
profile = page.energy_profile(width=1)
level = profile.level(at=(3, 4))
level.text("TS", at=(0, -0.4))
before = board.layout()

with board.transaction() as tx:
    level.translate(1, -0.5)
    preview = tx.flush()
    assert preview.to_svg() != before.to_svg()
    assert board.last_layout.revision == before.revision
    level.width = 1.5
    with board.begin_nested() as trial:
        level.width = 2
        assert trial.flush().to_svg() != preview.to_svg()
        trial.rollback()
    assert level.width == 1.5

assert board.last_layout.revision == before.revision + 1
assert level.position == (4, 3.5)

tx = board.begin()
level.translate(2, 0)
tx.flush()
tx.rollback()
assert level.position == (4, 3.5)
```

| Operation | Effect |
| --- | --- |
| `board.transaction()` | Start on entering the `with` block. Commit on normal exit and roll back if an exception leaves the block. |
| `board.begin()` | Start immediately. Call `flush()`, `commit()` and `rollback()` on the handle or the canvas. |
| `board.begin_nested()` | Open a savepoint inside an active transaction. `trial.commit()` keeps its edits in the parent. `trial.rollback()` undoes just this level. |
| `tx.flush()` or `board.layout()` | Solve pending edits and return a stable `Drawing`. Repeated previews leave `last_layout` at the committed revision. |
| `tx.commit()` | Solve any remaining pages and publish the changes together. |
| `tx.rollback()` | Restore the units, objects, parents, references and pending work present at entry. Recreate any new components discarded by the rollback. |

You can read edited positions and text immediately. `flush()` solves a private
preview. Moving a level, inspecting it, then changing its width uses the same
logical position as submitting both edits together. Earlier drawings and
returned previews remain readable after commit or rollback. `save()` writes
immediately. Save after commit if the file must contain an accepted revision.

Repeated exports of the same `Drawing` are stable. If you split the same
edits across different previews, resources can enter their tables in a
different order. Rotating or scaling in steps can also affect the last
decimal places of exported coordinates. To compare two editing sequences,
check logical positions and reference targets, then compare drawings with
the same frame and output size.

One thread and asyncio task own the transaction. Access to the live editor,
its handles and previously bound editing methods from other threads or tasks
raises `RuntimeError`. Pass a `Drawing` to a reader, or use
`Canvas.from_document(board.to_document())` for an independent editor.
Check `board.in_transaction` or `tx.active` for the current state.

A failed flush or commit ends the transaction and restores the state at entry.
If you commit or roll back inside `with`, leave that block before accessing the
live canvas again. A standalone `begin()` allows another edit immediately after
closing the transaction. [Native documents](layout.md#native-document-transactions)
support the same operations.

### When object IDs are available

- `board.object_id(item)` reads the primary ID. It can return `None` until
  projection. The query itself neither requests layout nor allocates an ID.
- Previewing page two before adding an object on page one preserves primary
  IDs already issued in the same transaction. `board.get(number)` can also
  resolve a member such as a level half or molecular bond to its logical owner.
  This requires a surviving member with an unambiguous logical address.
  Keep the object handle to track the same item across edits.
- A rollback releases newly allocated IDs for reuse. Independent rebuilds,
  replacements and separate documents can have different IDs. Interpret SVG
  `data-cdxml-id` values in the revision that produced them.

A ChemDraw save or independent rebuild can change the source IDs while
preserving the drawing. The [comparison helper](../tools/svg_compare/__init__.py)
ignores only `data-cdxml-id` on SVG groups. Check the actual targets of
references separately. `doc.validate()` still reports duplicate IDs and
broken references.

## Layout and export

`canvas.layout()` returns a `Drawing` for the current revision. That result stays
stable when you edit the canvas. Repeated exports reuse the solved OM. If you
set the same endpoint 100 times, layout receives the final value once.
`canvas.last_layout` reports the revision, submitted pages, logical controls and
new bindings for the last publication. An explicit transaction reports the pages
of the surviving steps. On a published drawing, moving an object, previewing
and undoing the move preserves the revision if nothing else has changed.
A further edit of a control can count again. Replaying a
previously counted input does not add to the count. Additions count surviving
bindings. Measure actual solver work separately. One control can change several nodes, labels
and frames. For example, changing a caption size measures the affected
text. Moving a level also updates its endpoints, connectors and attached
labels. The SVG exporter still emits the visible items for the requested
page. The [S31 tests](../tests/roundtrip/test_canvas_feng_s31.py) count the
items that actually need geometry calculations.

| Request | Scope |
| --- | --- |
| `canvas.to_svg(page=2)`, `canvas.save("figure.svg", page=2)` | Solve page two and the specific inputs it needs from other pages. Page numbers start at 1. Unrelated edits can wait. |
| `canvas.layout()`, `canvas.to_cdxml()`, `canvas.save("figure.cdxml")` | Solve all pending pages. Outside a transaction, a failed request preserves the last valid drawing and pending inputs for correction. |
| `canvas.rebuild()` | Build every page from the current logical objects in a fresh OM. Pending edits stay available to `layout()` and the last layout statistics stay unchanged. |
| `canvas.to_document()`, `drawing.to_document()` | Return an independently editable OM. Changing the copy leaves the canvas untouched. |
| `drawing.to_svg()`, `drawing.to_cdxml()` | Export the same solved revision, regardless of later edits to the canvas. |

Use `page.units.changes` to inspect pending inputs. `pending(page)` gives a
snapshot of uncommitted edits to bound objects. `outstanding(page)` shows
changes that still need solving. Both return read-only mappings. Inputs
already solved in a draft are still available for rollback.

Outside an explicit transaction, `layout()` and canvas exports publish the
required layout on success. A failed output request preserves pending edits
and the previous revision, so an invalid path can be corrected and retried.
Two exports can create two revisions. Resource rows, pose markers, IDs
and numeric spellings from the intermediate publication may remain in the
XML. Use a transaction for provisional previews. When comparing editing
sequences check geometry, references and visible output. See
[XML fidelity](xml-fidelity.md) for round trips of untouched input.

SVG defaults to a fixed page frame. To match the native OM defaults use
`frame="auto", padding=2, strict=False`. SVG padding is in points. By default
`strict=True` reports unsupported drawing features as errors. See [SVG export](svg.md).

## What survives a file round trip

Use `layout()` to continue editing the original file under the
[XML fidelity rules](xml-fidelity.md). Use `rebuild()` to check what the logical
drawing can reproduce on its own. Both see the pending translation below.

```python
from cdxml_om import Point2D
from cdxml_om.canvas import Canvas

board = Canvas.from_string(
    '<CDXML><page id="1" BoundingBox="0 0 200 120">'
    '<t id="9" p="12 24" Vendor="keep"><s>TS</s></t>'
    "</page></CDXML>",
    unit="pt",
)
board.get(9).translate(6, 3)
fresh = board.rebuild()
saved = board.layout()

for drawing in (fresh, saved):
    label = drawing.to_document().pages[0].texts[0]
    assert label.position == Point2D(18, 27)
assert 'Vendor="keep"' in saved.to_cdxml()
assert 'Vendor="keep"' not in fresh.to_cdxml()
```

A fresh drawing can have different IDs, resource indices and numeric spelling.
It rebuilds known components and their links, including shared endpoints,
owned text, hidden alternatives and table cells. Opaque extensions, unused
resource rows and document history can be left behind. Keep the source when
you need to diagnose incomplete drawings or preserve third-party data.

Adapters recognize levels, molecules, arrows and captions where shape and
connectivity give enough information. Other positioned objects can expose a
`Component` with a typed description of its parts. Supported transforms depend
on the underlying object. Page settings, unplaced sites and auxiliary parts
can survive reconstruction without an individual edit handle. You can translate
and uniformly scale tables and plasmid maps. Tables allow rotations in multiples
of 90°. Plasmid maps have a fixed base-pair origin and cannot rotate.

For relationships that native fields cannot identify uniquely, the canvas uses
nonprinting `annotation` entries with `cdxml-om.` keywords. These can record
local axes, magnification, the distinction between a molecule and a profile,
path breaks, text styling and caption ownership. A six-carbon chain still
reopens as a molecule even if it resembles two connected levels. Native
fields determine the displayed geometry.

An explicit `level-start` identifies the start of a level after rotation.
When only the fragment is marked as an energy profile, the reader orders
unmarked ends by page position, left to right and then top to bottom for
equal x coordinates. Reordering the XML bonds cannot reverse the route.
The first edit that requires a stable orientation records the missing starts.

The OM's `doc.rename_id()` updates the targets of level captions and
authored follow markers. Automatic assignment skips the IDs of missing
targets of either kind. Simply opening
a file adds no annotations. If another tool removes them, rearranges connections
or renumbers the nodes used by captions, some items may reopen as ordinary
shapes or independent text. Select your preferred input unit when opening a file.

### Attach an illustration to another item on the page

Use `Component.follow(driver)` to keep an imported visual at its current
offset as the driver moves, rotates or scales. Here the oval still follows
the atom after saving and reopening.

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_string(
    '<CDXML><page id="1" BoundingBox="0 0 120 80">'
    '<fragment id="2"><n id="3" p="10 10"/></fragment>'
    '<graphic id="4" GraphicType="Oval" BoundingBox="20 10 30 20"/>'
    "</page></CDXML>",
    unit="pt",
)
with board.transaction():
    board.get(4).follow(board.get(3))
    board.get(3).translate(5, 2)

again = Canvas.from_string(board.to_cdxml(), unit="pt")
again.get(3).translate(1, 1)
x, y = again.get(4).page_position
assert abs(x - 31) < 1e-8 and abs(y - 18) < 1e-8
```

An explicit attachment uses a nonprinting `cdxml-om.follow` marker.
Existing native charge symbols keep their CDXML representation. The
driver must be on the same page. Attempts to form cycles or replace an
existing driver fail. The retained document preserves unresolved metadata.
Reopening skips missing targets, duplicate markers and cyclic attachments.
If another editor removes the marker, the visual survives without the link.

Native gestures use the links in force at submission. When a placement
control changes, linked items follow the displacement of the driver's
anchor. Moving one bond endpoint leaves the opposite endpoint and its
followers in place. See the [native follow tests](../tests/unit/integrity/native/test_follow_geometry.py).

## Full acceptance drawing

![Figure S31 redrawn from a blank page. Three colored paths share the reactant and product levels.](assets/FigS31.svg)

Adapted from [Feng et al., supporting Figure S31](../examples/feng_s31/README.md), © 2026 The Authors. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Redrawn with the canvas API.

The [S31 script](../examples/feng_s31/draw.py) redraws the figure by Feng et al.
on an empty canvas with 11 levels, three selectivity paths, reagents, products,
five complex drawings and captions. It imports only the standard library and the
canvas API. Verification reads the references separately. Published energy values
and page positions are specified independently, with local coordinates for molecules.

```bash
python examples/feng_s31/draw.py
python examples/feng_s31/edit.py
python -m pytest -q tests/unit/canvas/test_editing_contracts.py
python -m pytest -q tests/unit/canvas tests/roundtrip/test_canvas_feng_s31.py tests/roundtrip/test_canvas_import.py
```

Use `draw_on(page)` from the same script to draw on any page with `canvas.unit`
set to `"cm"`. The [multipage example](../examples/feng_s31/README.md) adds
a new sheet to the original S27 and draws S31 there.

The [edit script](../examples/feng_s31/edit.py) moves the intermediate on the blue
path of the original S31 and its “3.2” and “2-Kα” labels 2.54 mm to the right.
Pass `--source build/feng-s31/FigS31.cdxml` to edit the redraw with the same
commands. The `.edited` suffix keeps the output separate from the source.

Run from the repository root. The default output directory is `build/feng-s31/`.
Edit `FigS31.cdxml` with the OM. `FigS31.svg` targets the 5512 × 3484 pixel, 600 dpi crop.
`FigS31.vector.svg` has the same physical dimensions without target pixel adjustments.
See the [acceptance notes](../examples/feng_s31/README.md) for credits, offline comparison
and limits.
