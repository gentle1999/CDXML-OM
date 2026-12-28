# Group and move objects on a canvas

English | [简体中文](zh-CN/geometry.md)

Place two atoms and an arrow in a group. Move them together, rotate and scale
around the first atom, then extend only the arrow. Run the blocks in order
with the [core package](../README.md#install-from-a-checkout).

![The pivot stays at (15, 30). The bond turns 90 degrees and grows by a factor of 1.5. The arrow then extends another 15 pt.](assets/guide/en/geometry.svg)

The three panels use the same scale. The green square marks the pivot.
The example uses points (`pt`) to make the coordinates easy to compare.
The [canvas](canvas.md) defaults to centimeters.

## 1. Move the group

```python
from math import dist
from cdxml_om.canvas import Canvas, Group, Stroke

board = Canvas(unit="pt")
page = board.add_page(width=130, height=200)
group = page.group(at=(5, 10))
molecule = group.molecule(at=(5, 10))
a = molecule.atom("C", at=(0, 0))
b = molecule.atom("C", at=(30, 0))
molecule.bond(a, b)
arrow = group.arrow((65, 10), (95, 10))

group.translate(5, 10)
assert dist(a.position, (0, 0)) < 1e-8
assert dist(a.page_position, (15, 30)) < 1e-8
assert dist(arrow.page_position, (75, 30)) < 1e-8
```

`a.position` is relative to the molecule. `a.page_position` includes the
molecule's offset and the group transform. The atom starts at (10, 20) on the
page. Moving the group 5 pt right and 10 pt down puts it at (15, 30).
The atom stays at the molecule's origin. `dist` allows small rounding errors
when converting between units.

## 2. Rotate and scale around the first atom

```python
pivot = a.page_position
group.rotate(90, origin=pivot)
group.scale(1.5, origin=pivot)

assert dist(a.page_position, pivot) < 1e-8
assert dist(b.page_position, (15, 75)) < 1e-8
assert dist(group.to_page(arrow.end), (15, 165)) < 1e-8
```

Positive angles turn clockwise. With no `origin` argument, the pivot is
the object's local origin. An explicit `origin` belongs to the **parent's**
coordinate system. The group here belongs to the page, so `a.page_position`
works directly. For a group inside another group named `outer`, pass
`outer.from_page(a.page_position)` instead.

The distance between the atoms grows from 30 pt to 45 pt. The molecule's
local coordinates stay unchanged. Stroke widths scale with the group.

## 3. Set a new tip in page coordinates

```python
arrow.end = group.from_page((15, 180))
assert dist(arrow.end, (105, 10)) < 1e-8
assert dist(group.to_page(arrow.end), (15, 180)) < 1e-8
assert dist(arrow.page_position, (15, 120)) < 1e-8
```

`arrow.end` is a point in the group. The tip moves 10 pt along the group's
x axis. On the page this is 15 pt down, because of the 90° rotation and
1.5× scale. The tail stays at (15, 120).

| Goal | Operation |
| --- | --- |
| Move relative to a parent | Set `obj.position` or call `obj.translate(dx, dy)`. |
| Place an anchor on the page | Set `obj.page_position`. The canvas converts it to the parent frame. |
| Find a child's endpoint on the page | Pass the local endpoint to `group.to_page(point)`. |
| Work backwards from a page coordinate | Use `group.from_page(point)` before assigning a local endpoint. |

## 4. Save and reopen the group

```python
drawing = board.layout()
drawing.save("grouped.cdxml")
drawing.save("grouped.svg")

restored = Canvas.from_file("grouped.cdxml", unit="pt")
(saved_group,) = restored.find(Group)
(saved_arrow,) = restored.find(Stroke)
assert dist(saved_group.to_page(saved_arrow.end), (15, 180)) < 1e-8
assert dist(saved_arrow.end, (105, 10)) < 1e-8
```

Open `grouped.svg` to check the drawing. Use `grouped.cdxml` to continue
editing. CDXML-OM records the group's axes so that local edits still use the
same origin and angle after reopening. The points in the file already include
the page transform. See [what survives a save](canvas.md) for imported groups
and [layout](layout.md) for constraints on specialist objects.
