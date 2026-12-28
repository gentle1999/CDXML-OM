# Group and transform objects

English | [简体中文](zh-CN/geometry.md)

With CDXML-OM installed, run these Python examples in order. They group a
molecule and an arrow, write `grouped.cdxml` and `grouped.svg`, and check
that the drawing survives a reload.

## 1. Move several objects at once

`obj.geometry` returns an editor you can keep using. A temporary selection
created with `doc.geometry(*items)` leaves the objects with their original
parents. Distances are in points. X increases to the right and Y downwards.
Supply either an `(x, y)` pair or a `Point2D`.

```python
from pathlib import Path
from cdxml_om import CDXMLDocument, Point2D

doc = CDXMLDocument.new()
page = doc.pages.create()
fragment = page.fragments.create()
a = fragment.nodes.create(position=(10, 20))
b = fragment.nodes.create(position=(40, 20))
bond = fragment.bonds.create(begin=a, end=b)
arrow = page.arrows.create(head_3d=(100, 20, 0), tail_3d=(70, 20, 0))

doc.geometry(fragment, arrow).translate(5, 10)
assert a.geometry.position == Point2D(15, 30)
assert fragment.parent is arrow.parent is page
```

An atom selected along with its fragment moves once. Moving a bond moves
its two atoms. This also applies to a group containing just a hydrogen bond
whose two endpoints belong to separate fragments.
Moving a colored molecular area or its group moves the vertices that define
it. A vertex can belong to a different fragment. Shared vertices move once,
and other neighbors stay in place.

Use `doc.geometry(group, include_external_vertices=False)` to leave vertices
outside that group where they are. This is how a logical canvas moves a group
that contains a cross-fragment bond. The bond continues to refer to its original
atoms. Directly selecting the bond or colored area still selects its vertices.

## 2. Save a group and rotate it around an atom

`doc.group(*items)` groups eligible siblings under the same `Page` or `Group`.
The group takes the first member's place in the tree. Members retain their
document order, coordinates, IDs and references. Selecting nonadjacent
siblings brings them together in the tree.

```python
group = doc.group(fragment, arrow)
pivot = a.geometry.position
assert pivot is not None
group.geometry.rotate(90, origin=pivot)
group.geometry.scale(1.5, origin=pivot)
revision = doc.geometry_version
assert doc.layout_pending
assert bond.geometry.tail == Point2D(15, 30)
assert not doc.layout_pending
assert doc.geometry_version == revision
assert bond.geometry.head == Point2D(15, 75)
assert group.bounding_box == group.geometry.bounds
```

Positive angles rotate clockwise. Scaling uses the same positive factor on
both axes. Omit `origin` to use the component's pivot, such as an atom anchor,
a text baseline, an arrow midpoint or a group center. For a selection of
atoms or bonds, the pivot is the center of the atoms' coordinate range.
Page transforms move the contents while preserving paper and print settings.

The two edits stay in order until the first dependent read. Here, reading
`bond.geometry.tail` resolves both. You can also call `doc.to_svg()` or
`doc.to_file()` first. With no explicit origin, scaling uses the center
**after** rotation. An asymmetric group's center can change as it turns. Save the pivot once to keep it fixed. You can also pass a point such
as `origin=(120, 80)` directly. An editor returned by `in_space(space)`
interprets that point in the chosen space. To turn about the space's own
origin, pass `origin=(0, 0)`.

To apply the two steps in one gesture, use
`group.geometry.transform(degrees=90, factor=1.5, origin=pivot)`.
Add `offset=(3, -2)` to translate after turning and scaling about the pivot.
The offset follows the direction and scale of the editing space. Captions and
frames follow the final placement once.

## 3. Position the arrow relative to an atom

`local_space` captures the origin at the time you read it. Place the tip
150 points below atom `a`. Both editors refer to the live arrow, so the
original editor immediately sees the new position.

```python
reference = a.geometry.local_space
relative = arrow.geometry.in_space(reference)
assert relative.head == Point2D(0, 135)
relative.head = (0, 150)
assert arrow.geometry.head == Point2D(15, 180)
assert arrow.geometry.tail == Point2D(15, 120)
assert arrow.geometry.position_in(reference) == Point2D(0, 120)
```

| Task | Interface |
| --- | --- |
| Position in a page or cell | Read or set `obj.geometry.position`. Groups and fragments use their sheet's coordinates. |
| Position on the outer page | Read or set `absolute_position`, or use `in_space(page_space.absolute)` to edit all controls. |
| Position relative to a parent | Read or set `relative_position`. A selection uses the closest common positioned parent, falling back to the sheet. |
| Keep an origin fixed | Pass a saved `local_space` or `parent_space` to `in_space(space)`. Use `set_position_in(space, point)` for a single edit. |
| Edit endpoints or curves | Read or set `head`, `tail` or `points`. Each Bézier triple contains a handle, an anchor and a handle. Existing Z coordinates are preserved. |
| Check extents and inputs | `bounds` uses the editor's frame and `absolute_bounds` uses the outer page. `coordinates` is a read-only snapshot of the current projected fields. |

`relative_position` uses the parent axes at that step in the edit sequence.
An atom supplies a point of reference with page-aligned axes. A group or
fragment inherits the rotation and scale of its ancestors. A saved space
keeps its origin, direction and scale even when the parent moves.

## 4. Export and check the result

```python
doc.to_file("grouped.cdxml")
svg = doc.to_svg(strict=True)
Path("grouped.svg").write_text(svg, encoding="utf-8")
restored = CDXMLDocument.from_file("grouped.cdxml")
assert restored.to_svg(strict=True) == svg
assert restored.groups[0].arrows[0].geometry.head == Point2D(15, 180)

assert doc.ungroup(group) == (fragment, arrow)
assert bond.begin is a and bond.end is b
assert arrow.geometry.head == Point2D(15, 180)
```

Ungrouping removes the group and its attributes and promotes the members
to its parent. If other objects still refer to the group, update those
references first. References between members stay intact. After raw XML
changes to IDs or references, call `doc.reindex()` before ungrouping.
The saved file in this example still contains the group because the
export came first.

CDXML stores the resulting positions and group membership. An ordinary group
has no native field for the earlier pivot or the margins of a frame before it
expanded. When a [canvas group](canvas.md#groups-local-origins-and-pivots)
has recorded its local axes, both editors read the same origin, rotation and
scale. The axes convert local gestures to page coordinates. Applying the
transform again to the stored page points would move the drawing twice.

## Keep a local origin as the contents change

With automatic layout enabled, `doc.group()` sets the origin when it creates
the group. For an imported group or fragment without recorded axes, reading
`local_space`, `parent_space` or `relative_position` leaves the origin
undecided. The returned value describes the drawing at the time of the read.
Use a saved space with `in_space()` or `set_position_in()` to reuse that frame.

Assigning `relative_position` for the first time fixes the parent origin at
its current anchor, even if the value is unchanged. Rotating or scaling the
parent establishes its axes before the transform. To choose the origin before
moving any members, call `parent.geometry.set_local_origin()` explicitly.
Later edits to the contents can move the measured center independently.

```python
drawing = (
    '<CDXML><page><group id="1">'
    '<graphic id="2" GraphicType="Line" BoundingBox="0 0 40 0"/>'
    "</group></page></CDXML>"
)
example = CDXMLDocument.from_string(drawing)
parent, child = example.get(1), example.get(2)
child.geometry.relative_position = (15, 4)
assert child.geometry.relative_position == Point2D(15, 4)
assert child.geometry.position == Point2D(35, 4)
assert parent.geometry.local_space.origin == Point2D(20, 0)

parent.geometry.rotate(90)
assert child.geometry.position == Point2D(35, 4)
assert child.geometry.relative_position == Point2D(15, 4)
assert parent.geometry.local_space.origin == Point2D(39, -11)
```

The first assignment places the line 15 points right and 4 points below
the original center. With no `origin` argument, the rotation uses the new
center at `(35, 4)`. The group axes turn around that center. To turn around
the local origin instead, use `parent.geometry.in_space(parent.geometry.local_space).rotate(90, origin=(0, 0))`.

### Choose a new origin without moving the drawing

With automatic layout active, call `set_local_origin(point)` on one group
or fragment. The point is a `Point2D` or an `(x, y)` pair in the editor's
current space. Omit it to use the current anchor. The method returns the new
`CoordinateSpace`. It keeps the orientation and scale, so moving 10 points
along the local x axis now moves the line down the page.

```python
before = example.to_string()
axes = parent.geometry.set_local_origin((35, 4))
assert axes.degrees == 90
assert child.geometry.relative_position == Point2D(0, 0)
assert example.to_string() == before

child.geometry.relative_position = (10, 0)
assert child.geometry.position == Point2D(35, 14)
assert parent.geometry.set_local_origin().origin == Point2D(35, 14)
```

`set_local_origin()` sets a reference for this editing session. Clearing the
geometry cache keeps it. A document copy or file round trip starts with the
stored drawing. To retain a chosen origin across saves, use a
[canvas group](canvas.md#groups-local-origins-and-pivots).

Get a fresh space after changing the origin. Previously captured spaces
stay fixed. Accessing writable XML ends the logical session. Call
`doc.reindex()` after direct XML edits before setting a new origin.

## Edit in a rotated group

Here the line starts 20 points to either side of its center. Its endpoints
keep their local coordinates when the parent rotates and scales. Read
`parent_space` again after a parent edit to capture the new axes.

```python
sample = CDXMLDocument.from_string(drawing)
host, line = sample.get(1), sample.get(2)
fixed = host.geometry.local_space
host.geometry.rotate(90, origin=(20, 0))
host.geometry.scale(1.5, origin=(20, 0))

axes = line.geometry.parent_space
assert (axes.degrees, axes.factor) == (90, 1.5)
assert line.geometry.head == Point2D(20, -30)
assert line.geometry.in_space(fixed).head == Point2D(0, -30)
local = line.geometry.in_space(axes)
assert local.head == Point2D(-20, 0)
local.translate(2, 3)
assert local.head == Point2D(-18, 3)
assert line.geometry.head == Point2D(15.5, -27)

xml = sample.to_string()
sample.clear_geometry_cache()
assert local.head == Point2D(-18, 3)
assert sample.to_string() == xml
```

The local displacement `(2, 3)` moves the line by `(-4.5, 3)` on the page.
Assignments in page coordinates use the inverse transform to update the
local point. An explicit `origin` in the local editor also uses those axes.
Native tracking offsets remain vectors in the host sheet's axes.

## Absolute coordinates in table cells

This cell starts at `(100, 50)` on the outer page. Assigning `(118, 77)`
as an absolute position places the atom at `(18, 27)` in the cell.
Translating the table changes only the cell's placement on its parent page.

```python
sheet = CDXMLDocument.from_string(
    '<CDXML><page><table><page BoundsInParent="100 50 180 110">'
    '<fragment><n p="5 10"/></fragment></page></table></page></CDXML>'
)
table = sheet.pages[0].tables[0]
atom = table.pages[0].fragments[0].nodes[0]
atom.geometry.absolute_position = (118, 77)
assert atom.geometry.position == Point2D(18, 27)
table.geometry.translate(10, -5)
assert atom.geometry.position == Point2D(18, 27)
assert atom.geometry.absolute_position == Point2D(128, 72)
```

Nested tables add the origins of successive cells. A temporary selection
can span cells on the same outer page and uses their nearest common sheet.
Edit different top-level pages or private abbreviation definitions separately.

## Handle constrained edits

- In N45, `geometry.translate()` moves the polymer bracket and its repeat
  label `n` together. With automatic layout enabled, shifting both ends
  of `bounding_box` by the same amount gives the same result.
- Check `obj.geometry.controlled_by` for derived placements. For example,
  change a spot's `rf` to move its automatic Rf caption. Tracking offsets
  transform as vectors. Absolute annotations stay put when their parent moves.
- Setting `position` on a group, fragment, page or joint selection targets
  its final measured anchor. The same rule applies to `absolute_position`
  and `relative_position`.
  A fixed label at one edge may require the other members to move farther.
  Use `translate(dx, dy)` to specify the displacement of the movable members.
  If the target is unreachable, the dependent read raises `MutationError`
  and the solver undoes the dependent changes. Use a [document transaction](layout.md#native-document-transactions)
  to roll back independent edits together.
- Rotate tables in multiples of 90°. Spectra and plasmid maps support
  translation and uniform scaling. An unsupported rotation raises
  `MutationError` and leaves the entire selection unchanged. Chemical labels stay upright.
- Native `geometry.scale()` and `geometry.transform()` scale stroke widths by
  default for groups and fragments with valid local axes markers. Pass
  `scale_strokes=True` to scale widths on bonds, arrows and graphics throughout
  a selection, or `False` to keep them fixed. See the [single-object tests](../tests/unit/canvas/test_native_pose_roundtrip.py)
  for a comparison with canvas gestures.
- `doc.auto_layout` defaults to `True`. When disabled, edits write only the
  required control fields. Existing frames and attached labels may need
  manual adjustment. The [component tests](../tests/unit/editing/test_component_geometry.py)
  and [page transforms](../tests/roundtrip/test_geometry_transforms.py) check
  CDXML reloads and SVG output. The new transforms have no separate native
  ChemDraw comparisons.
- For atom configuration use `node.node_geometry` or the creation keyword
  `node_geometry=`. The XML attribute remains `Geometry`. See the
  [field names](api-naming.md#fields-and-enums).
