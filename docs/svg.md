# SVG export and comparison

English | [简体中文](zh-CN/svg.md)

Render one logical page directly to a standalone SVG. The renderer uses the
coordinates in the document and requires only Python and `lxml`. You can keep
editing the original document after export.

Every SVG includes the application name and version in a
[`metadata` element](https://www.w3.org/TR/SVG11/metadata.html). The `dc:creator`
and `xmp:CreatorTool` attributes on `rdf:Description` carry the
[program credit](compatibility.md#program-credits-on-export) outside the drawing layers.

See the [SVG feature matrix](svg-coverage.md) for native reference files,
known differences and reproducible checks for individual features.

## Match the page across APIs

Both entry points draw the resolved OM. A different frame can make the same
objects look shifted or scaled. The page number starts at 1 in both APIs.

| Call | Frame | Padding | Diagnostics |
| --- | --- | --- | --- |
| `canvas.to_svg()` or `drawing.to_svg()` | `"page"` | 0 pt | `strict=True` |
| `doc.to_svg()` on a `CDXMLDocument` | `"auto"` | 2 pt | `strict=False` |

For the same page, use `doc.to_svg(frame="page", padding=0, strict=True)`
to match the canvas defaults. If comparing a reference raster, pass the
same `raster_size=(width, height)` on both sides. The [typed editing example](user-guide.md#continue-the-edit-on-a-canvas)
exports one snapshot both ways. See [cleanup](cleanup.md) to change a layout
explicitly. Rendering itself does not redraw the molecular graph.

## Update the SVG as you edit

Draw a carbonyl group, then move the oxygen 16 pt down. Both strokes of the
double bond follow the atom. The renderer reads the solved model in memory,
so the first preview needs no intermediate CDXML file.

```python
from cdxml_om.canvas import Canvas, StyleSheet

board = Canvas(unit="pt", stylesheet=StyleSheet(line_width=1.3, bond_spacing=18))
page = board.add_page(width=96, height=56)
molecule = page.molecule(at=(20, 20))
carbon = molecule.atom("C", at=(0, 0))
oxygen = molecule.atom("O", at=(40, 0))
molecule.bond(carbon, oxygen, order=2)
first = board.to_svg()

oxygen.page_position = (60, 36)
drawing = board.layout()
second = drawing.to_svg()
assert first != second
drawing.save("carbonyl.cdxml")
drawing.save("carbonyl.svg")
```

| Oxygen at (60, 20) | Oxygen at (60, 36) |
| --- | --- |
| ![Horizontal double bond to oxygen](assets/carbonyl.svg) | ![Double bond slopes down to the moved oxygen](assets/carbonyl-moved.svg) |

`drawing.to_svg()` and `drawing.save("carbonyl.cdxml")` use the same layout.
To inspect it, call `drawing.to_document()` and follow `Bond.begin` and `Bond.end`
to the two nodes.

The object model keeps the original XML tree. Typed fields decode on access and
write back on edit. Untouched spellings and unknown extensions survive. Both
entry points read the model and build a separate SVG tree. See
[Python types for drawing fields](compatibility.md#python-types-for-drawing-fields).

[Automatic layout](layout.md) resolves pending labels and frames before
drawing. SVG uses the same geometry as a position query or CDXML export.
Changing the raster size leaves the resolved page and its OM controls intact.
Set `doc.auto_layout = False` before an edit to hold other placements fixed.
Layout and rendering share [page geometry and connectivity](architecture.md#how-layout-and-svg-share-coordinates).
Changing `head_3d` on a standalone arrow can expand its existing frame.
On a plasmid diagram, a marker and caption can control a leader's endpoints.
Use [`resolve_page(page)`](layout.md#inspect-the-resolved-drawing) to inspect
their sources. An implicit oxygen label contributes to the measured fragment
without adding a text object. For an automatic TLC tag, the spot's current Rf
determines the displayed value and position. Set `tracking=False` or use absolute
positioning to keep its supplied baseline.

## Export a page

From the checkout, run the following command and open `reaction.svg`.

```bash
python -m cdxml_om.svg examples/render_samples/02_reaction_and_resources.cdxml -o reaction.svg
```

![Reaction with black and red type, single and double bonds and a resource caption](assets/render/02_reaction_and_resources.svg)

Content frame of the [reaction sample](../examples/render_samples/02_reaction_and_resources.cdxml).

Omit `-o` to send UTF-8 SVG to stdout. Diagnostics go to stderr.
`--page 2` selects the second `<page>`. One logical page can span multiple
printed sheets. `WidthPages` and `HeightPages` do not split the output.
With `--strict`, rendering diagnostics cause a nonzero exit and leave an
existing output file untouched.

```python
from pathlib import Path

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

doc = CDXMLDocument.from_file("examples/render_samples/02_reaction_and_resources.cdxml")
svg = doc.to_svg(page=1, padding=2, strict=True)
Path("reaction.svg").write_text(svg, encoding="utf-8")

result = render_page(doc.pages[0])
assert result.svg == svg
print(result.bounds)
for issue in result.issues:
    print(issue.tag, issue.object_id, issue.message)
```

`doc.to_svg()` numbers pages from 1. The Python collection starts at
`doc.pages[0]`. Each call reads the current drawing. `render_page` returns
an `SVGResult` with the SVG string, its `bounds` and a tuple of `issues`.
With `strict=True`, inspect `SVGRenderError.issues` for rendering diagnostics.
Parsing and field errors can still raise `CDXMLError`. Use `doc.validate()`
separately to check XML constraints and references.

Coordinates and padding are in points. The x axis runs right and the y axis
runs down. `padding` must be finite and nonnegative and defaults to 2 points
on each side. Both Python and the CLI option `--frame` support these names.

| Value | Frame selection |
| --- | --- |
| `auto` | Prefer the root `BoundingBox` for a single-page document. Without it, use `page` unless the requested raster size matches only the content bounds. |
| `page` | Use the page bounds or dimensions, falling back to estimated content bounds. |
| `content` | Estimate the extents of drawn objects. Useful after moving objects outside the page. |

Python also accepts a `BoundingBox` with finite, positive width and height. To compare
edits, save `result = render_page(doc.pages[0], raster_size=size)` with the original
pixel dimensions. After editing, call `doc.to_svg(frame=result.bounds, padding=0, raster_size=size)`.
The bounds already include padding. Removing an outer mark keeps other objects in place.
Graphic pens snap to the original grid when both spans fit the same whole DPI exactly.

To match a transparent ChemDraw PNG, pass `transparent_background=True`
to `render_page` or `to_svg`. This omits the page background while preserving
paper-coloured fills inside objects. Set `source_color_space="mac-generic-rgb"`
to convert Mac Generic RGB paints to sRGB after mixing tints. By default
(`"srgb"`), the RGB values pass through unchanged. Embedded bitmaps keep
their own colours. On a fixed 300 dpi frame, unrotated bitmaps cover whole
pixel columns and start on the first row below their top edge. This only
adjusts placement. The embedded PNG or JPEG bytes stay unchanged.
The [installed sample comparison](chemdraw-corpus.md)
uses both options with fixed 300 dpi frames and the original ChemDraw exports.

## Fills, outlines and shading

ChemDraw can store a solid shape and its outline as separate objects with
different colours and stacking orders. Solid rectangles, circles, oblique
ellipses and solid curves without arrowheads paint up to their boundary.
An axis-aligned filled ellipse retains its pen. A saved `LineWidth` can
still set the corner radius of a filled rectangle. Changing `raster_size`
preserves fill-only silhouettes and scales hairline outlines to one pixel.

On a fixed 300 dpi frame, the renderer uses the centre and axis ends for a
rectangle's front face and shadow if its saved corners were rounded separately.
On curved membranes, consecutive equal pixel steps can share a chord and its
normal. The centres of the circular heads stay in page coordinates. These
adjustments leave the editable document and the ordinary vector output intact.

Shaded panels use nested rounded rectangles. Shaded curves reuse the
original Bézier path at 32 levels and clip the highlight to its outline.
Ellipses use a radial gradient in local coordinates so the light follows
the page when the axes turn. Opposite orbital lobes use their full projected
width to keep the same light direction. Highlight positions are approximate,
especially for concave outlines. The Mac colour option also applies
ChemDraw's channel rounding for graphic pens and faded interiors.

## Subscripts, superscripts and chemical formulas

The `face` attribute on an `<s>` run is a bit field. After resolving the run
style, use `face & 0x60` to read the script mode independently of bold or italic.

| Masked value (decimal) | Typesetting |
| --- | --- |
| 0 | Normal size and baseline |
| 32 | Subscript the entire run, as in `<s face="32">2</s>` |
| 64 | Superscript the entire run, as in `<s face="64">+</s>` |
| 96 | Automatic chemical formatting for counts, charges and ordinary text |

For example, `Alkenes.cdxml` stores `1. OsO4` in a single run with `face="96"`.
The step number 1 stays on the baseline and the oxygen count 4 moves down.
Only automatic formatting needs surrounding text to make this choice. A formula
can span changes of colour or font. Explicit script settings take priority.
A run with an explicit `font` and no `face` uses the plain face. Omitting both
inherits the relevant label or caption style. The source text and styles stay intact.

`Nucleophilic Substitution Sn2.cdxml` also uses automatic formatting for
`PR'3 ( NR"3)`. Both quote marks denote primes on substituents. Each 3 is
a subscript, and its baseline rotates with the caption. On an atom label
with a saved horizontal `LabelAlignment`, an explicit left or right
`LabelDisplay` on the node takes precedence. The amino group in
`Solid-phase Peptide Synthesis.cdxml` therefore reads `NH₂`.

Script position also affects bond clearance. In `Creatine Synthesis.cdxml`,
a hashed wedge approaches the N of `NH₂` from below. The 2 sits to the right,
so the wedge clears the N and retains all eight bars seen in ChemDraw.
An explicit `<s face="32">2</s>` gives the same eight bars. When N and H
are stacked, each row has its own contact bounds. For a rotated single-line
atom label, the contact edges turn with the letters. In a centred Arial
label such as `PAThr`, kerning also moves the endpoint of the connecting bond.

## Drawing support

- Molecular drawings use stored 2D positions and resolved endpoints. Common
  single, double, triple, wedge, hashed, dashed, wavy, crossed double and dative
  bonds are supported. Neighboring bonds and conjugated cycles help determine
  double bond placement. For relative spacing, multiple bond tracks stay
  at least 2.5 line widths apart. `BondSpacingAbs` sets an absolute gap.
  Parallel strokes stop on the same plane at an atom label. For boxed Arial
  CH₃ and NH₃ labels, the contact estimate accounts for the lowered 3.
  For common boxed Arial labels, the renderer estimates the visible edge
  along the bond and leaves the requested `MarginWidth`. A diagonal stroke
  can approach the curve of an O or clear the mass number in ¹³CH₂.
  Other labels use a bounding box estimate.
- A short solid or dashed single bond may use less than the inherited
  document margin. Explicit bond and node margins still apply. Overdraw
  at a join does not count toward the exposed length. If the labels leave
  no space, both `resolve_page(page).issues` and `render_page(page).issues`
  identify the affected bond. Strict mode rejects the export.
- Each track of a centered double bond can meet the branch on its side.
  Adjacent strokes determine the end faces of bold bonds and solid wedges.
  A wavy bond uses cubic quarter ellipses with an amplitude of half the
  `BoldWidth`. The last quarter can end at a crest.
- `DoublePosition` depends on the order of the endpoints `B` and `E`. In
  the acetaldehyde in `Alcohol Metabolism`, the bond points up from C to O
  and `Right` puts the second stroke at the smaller x coordinate. A single
  capital still anchored to the atom follows the midpoint of both strokes.
  A manually offset label retains its position.
- Bond order and display are independent. `Order="1.5"` with an omitted
  `Display2` or with `Display2="Solid"` draws one stroke. `Display2="Dash"`
  requests a second dashed stroke. `Order="2.5"` draws a double bond.
  The CDXML retains its chemical order.
- A dative head takes at most ten line widths or two thirds of the visible
  distance between the labels, whichever is smaller. Hashed wedges use
  trapezoidal bars and leave one `HashSpacing` at each unlabeled junction.
- An `Order="ionic"` bond draws one stroke and retains `data-cdxml-order="ionic"`.
  Bond 7 is solid in [E82](svg-coverage.md) and has seven dashes in D82.
  Without saved text bounds, the neighboring atom determines which side
  of an explicit ion label carries its charge.
- `Order="hydrogen"` retains `data-cdxml-order="hydrogen"`. Bond 10 is
  solid in [E83](svg-coverage.md) with no display override. In D83,
  `Display="Dash"` produces six dashes. H02 adds `Display2="DottedHydrogen"`
  for a row of rounded dots.
- Each `Order="threecenter"` bond uses its own `B` and `E` endpoints and
  display settings. In [E84 and D84](svg-coverage.md), two B atoms connect
  to the same H. E84 has solid strokes and D84 specifies `Display="Dash"`.
  The renderer keeps the source order intact, marks the SVG group with
  `data-cdxml-order="threecenter"` and adds no inferred bonds or attachment points.
- At a `CrossingBonds` intersection, the upper stroke's width, ends and margin
  clip the outline of a solid or bold single bond. Oblique cuts run parallel to
  the upper stroke. One SVG `path` can contain several closed outlines.
  In [N25](svg-coverage.md) two triangles remain visible between the boron
  labels. The renderer estimates the rounded corners of a single upright B
  from its label width. Hiding bond 48
  keeps attachment 40 connected. Deleting that bond exposes the six-arm asterisk
  of an unbonded `MultiAttachment` point.
- Abbreviations display their labels. Their internal fragments stay in the
  CDXML. A `ColoredMolecularArea` can fill a single closed perimeter.
  A visible replacement suppresses its legacy graphic.
- A sequence terminus and its connecting bonds follow `ShowSequenceTermini`
  on the node, falling back to the document setting. When a biopolymer
  fragment uses `NumberResidueBlocks`, repeated automatic numbers across
  its chains print once at their first visible occurrence. Separate fragments
  and manual annotations remain independent. A stereo tag without
  its own `Z` follows the layer of its owner. `ShowPerspective` uses depth
  from the 3D coordinates to fade colours independently of layer order.
- SVG `text` and `tspan` retain selectable characters, styled runs, subscripts,
  superscripts, line breaks and rotations. For a node without a saved label,
  the renderer can use its element, isotope, explicit hydrogen count and charge.
  An unrotated, single-letter element symbol without saved text bounds is centered
  on the atom. For regular Arial B and H, estimates of glyph width set the frame
  while estimates of visible ink set the bond endpoints.
  Unboxed terminal OH and OH₂ labels follow the neighboring bond.
  Chemical formatting raises radical dots (`•`). Plain bullets and hydrate
  separators (`·`) keep their original placement.
- Common straight and curved arrows, cubic curves, rectangles, ellipses,
  brackets and chemical symbols are supported. Embedded PNGs and JPEGs are
  carried as data URIs. The renderer never runs OLE objects or retrieves
  images or fonts from external locations.
  An elliptical arrow uses the chord from the shaft join to the tip to
  orient each head independently. For arcs under 90° with both axes saved,
  the tangents at both ends determine the cubic handles. Longer arcs can
  span several quarter turns after the heads are trimmed. Ellipses with
  oblique handles retain their shear, as in the red oval on the two Hotkeys
  Cheat Sheets. Cubic bounds follow the extrema on the
  path, including its closing segment.
  Square bracket arms scale with the shaft length and follow its endpoint
  order. The three segments have separate ends at each corner.
- Straight equilibrium arrows with two solid `HalfLeft` or two solid
  `HalfRight` heads use `ArrowShaftSpacing` to separate their shafts.
  With equal lengths, each tip projects half the separation beyond its
  handle and follows the inner edge of the shaft. `ArrowEquilibriumRatio`
  can shorten one shaft. Legacy `ArrowType="Equilibrium"` graphics use
  the same geometry.
- In a browser inspector, use `[data-cdxml-id="3112"]` to find a double bond
  in [S27](../tests/fixtures/literature/feng-2026/README.md).
  `data-cdxml-tag` identifies the source element. Objects without source IDs
  omit the ID attribute.

### Tables and specialist objects

| Example | Drawing behavior |
| --- | --- |
| N37 table | Each cell is a page positioned by `BoundsInParent`, falling back to its `BoundingBox`. Cell contents use local coordinates and clip to the cell. Identical shared edges are drawn once. |
| N46 TLC plate | The corners, origin and solvent front locate the lanes. Changing `Rf` moves the spot and updates its two-decimal label. Filled, outlined and tailed spots and side ticks are supported. Embedded spot images produce diagnostics. |
| SDK spectrum | Draw equally spaced samples, ticks and an optional horizontal title using the plot bounds, `XLow` and `XSpacing`. |
| N48 pathway | The major axis orients `1SubstrateEnzyme` and `Receptor`. `EnzymeReceptorSize` sets the opening and `NeckWidth` controls the stem. |
| [ChemDraw 26 samples](chemdraw-corpus.md) | The sample renderer draws gel lanes and bands, orbitals, shadows and shading. Membranes, helices and organelles use approximate vector outlines. The bundle checks compare the original with both Canvas creations in page and content frames. |
| N49 plasmid map | The center, radius and total length locate the ring, origin tick, marker leaders and region arcs with arrowheads. Map text and separate page captions remain visible. |

In the [SDK probe](../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml),
`400 0.2 500 0.5` supplies four heights at x = 0, 1, 2 and 3. The trace scales
to the observed range without rewriting `Spectrum.data`. The tested input uses
at least two finite numbers separated by whitespace. Other encodings,
instrument-specific axes and full spectrum import remain unverified.
Missing bounds, origin or nonzero spacing produce a diagnostic.
The bottom of the native probe PNG cuts across the tick labels. Matching the
PNG dimensions retains that crop. Use `doc.to_svg(frame="content")` to
include the full digits.

Font availability, label spacing, double bond orientation, crossing gaps and
arrow geometry can affect visual fidelity. The renderer does not generate
missing molecular layouts or establish chemical validity. Unsupported page objects produce diagnostics.
Individual styling attributes may be ignored. An empty diagnostic list only
means that no known problem was detected. [Field coverage](feature-support.md)
is measured separately.

## Dashes and dots at different sizes

| ChemDraw PNG · D84 | CDXML-OM SVG |
| --- | --- |
| ![Reference for two dashed B–H strokes](../tests/fixtures/svg/reference/D84.png) | ![Rendering of two dashed B–H strokes](assets/render/D84.svg) |

| ChemDraw PNG · H02 | CDXML-OM SVG |
| --- | --- |
| ![Reference for dots ending at the water label](../tests/fixtures/svg/reference/H02.png) | ![Rendering of dots ending at the water label](assets/render/H02.svg) |

A dashed bond starts and ends with ink. Its visible length after label trimming
determines the dash count. A shorter inner ring stroke can have fewer dashes
than the outer stroke. A crossing hides part of the pattern without restarting it.

By default, spacing is in document points. Zooming an existing SVG scales the
strokes and gaps together. When ChemDraw exports a new PNG, it rounds the steps
for graphic dashes and hydrogen dots to pixels. Even a fraction of a pixel
per step can shift the pattern along a long edge.

To match a specific PNG, pass `raster_size=(width, height)` to `doc.to_svg()`
or `render_page()`. For example, the [S31 preview](../tests/fixtures/literature/feng-2026/README.md)
is 5512 by 3484 pixels.

```bash
python -m cdxml_om.svg tests/fixtures/literature/feng-2026/FigS31.cdxml --raster-size 5512 3484 -o s31.svg
```

Both dimensions must be positive integers. The renderer fits the padded
`viewBox` into that viewport using the smaller scale and matches fixed
intervals to its pixel grid. SVG coordinates remain in points. The visible
length of a bond can change where it meets a label. For example, S31 bond
82517 has three dashes in vector output and two at the reference size.
Check the framing if a reference has been
cropped or padded. The comparison tools read the PNG dimensions automatically.

With `raster_size`, `frame="auto"` also checks each edge of a single-page
document's `BoundingBox`. For axis-aligned solid-headed arrows, rectangles,
ellipses and headless cubic paths that set an outer edge, a saved margin of about
0.5 pt beyond its outline becomes one output pixel. The renderer adds
`padding` separately in points. The [frame tests](../tests/unit/svg/test_raster_frame.py)
and [curve tests](../tests/unit/svg/test_curves.py) also cover smaller margins
where a rounded rectangle or multiple cubic paths set all four edges.
When all four margins measure 1 pt, the same conversion requires a unique
pixel density.

When a single whole-number DPI fits both rounded dimensions, the renderer
uses that grid for the crop origin and rounds the stroke widths of rectangles,
ellipses, headless cubic paths and ordinary solid-headed arrows to pixels.
At 600 and 800 dpi, axis-aligned plain rectangles use the side lengths and
endpoint positions to complete their corners.
In S31 arrow 87241 sets the left edge. At the
inferred 600 dpi the padded left edge changes from 172.24 to 172.56 pt,
aligning both sides of the rounded frame. An ambiguous density keeps
the proportional fit and original stroke widths. In that case, a thumbnail
with less than one pixel in the half-point margin retains the saved bounds.
Omitting `raster_size`
or choosing `frame="page"` or `frame="content"` preserves the usual bounds.

For a single-page input without a root `BoundingBox`, the automatic frame
can recognize a crop when only the content fits the requested dimensions
after rounding. If both page and content fit, the page takes precedence.
The following command reproduces E84 at the native PNG size of 590 × 312.
Use `--frame content` for a compact vector drawing without a target grid.

```bash
python -m cdxml_om.svg tests/fixtures/chemdraw/experiments/02/probes/inputs/E84.cdxml --raster-size 590 312 --strict -o e84.svg
```

When all four saved edges match measured outlines, their positions can
distinguish two adjacent candidate densities. For [B29](svg-coverage.md),
601 dpi would require at least 777 columns. The 776-column export fits at
600 dpi. On this grid, equilibrium shafts retain their original width.
The renderer adds a one-pixel outline to equilibrium tips and to solid
reaction heads with curved backs. Dative heads use fill alone.

On a fixed 300 dpi frame, solid reaction heads use fill alone. A horizontal
tip includes the top row of pixels and a vertical tip includes the left
column. A tail ornament reverses this convention. A solid shaft overlaps
the notch to avoid a seam. The flat side of a half head meets the edge of
the shaft. For a slanted, solid rule or arrow shaft, ChemDraw rounds the
two components of the pen width separately. The SVG uses a filled
quadrilateral with those same offsets. Hollow and open heads keep their
outlines.

For an automatic or fixed single-page frame at 300 dpi, the renderer uses
the ChemDraw 26 export grid for text placement, script baselines, spacing
in selected fonts, table borders and biological outline widths. Where a
kerning pair straddles a change of point size, the renderer positions the
two runs separately and keeps the text selectable. A rounded
rectangle starts its dash pattern at the tangent between its straight edge
and the rounded corner. The renderer subdivides each corner into short
cubic curves to keep the dashes aligned around the frame. Standalone
SVG uses point coordinates when no
target pixel size is provided.

On a single page with an automatic or fixed frame consistent with a 600 dpi export,
some horizontal captions, atom labels and scripts use baseline offsets measured
in ChemDraw 25.5. Rotated text keeps its original baseline. The SVG preserves
selectable text and embeds no fonts. Greek characters in legacy Symbol runs
use Unicode. Fonts and viewers can still affect glyph shapes and placement.

These measurements come from one ChemDraw 25.5.0.5789 test drawing on a 200 by
478 pt sheet with 2 pt padding, `LineWidth="0.6"` and `HashSpacing="2.49"`.
A frame period spans one dash and its following gap. The [stroke tests](../tests/unit/svg/test_strokes.py)
also cover a second width and spacing.

| PNG size | Frame period | Hydrogen dot pitch | Dashes on an 80 pt bond |
| --- | --- | --- | --- |
| 851 × 2010 | 20 px | 10 px | 13 |
| 1135 × 2679 | 28 px | 14 px | 13 |
| 1701 × 4018 | 42 px | 20 px | 13 |

Doubling the first PNG would give a 40 px frame period. Exporting the third PNG
at nearly twice the size gives 42 px. Use the actual export dimensions for comparisons.

## Compare against a ChemDraw PNG

| ChemDraw PNG · B29 | CDXML-OM SVG |
| --- | --- |
| ![Reference for a normal arrow and two opposing half heads](../tests/fixtures/svg/reference/B29.png) | ![Rendering of a normal arrow and two opposing half heads](assets/render/B29.svg) |

The lower arrow has separate shafts. Compare the half heads at the left and right tips at the same zoom.

To compare S27 and S31, use the [matrix references](svg-coverage.md) directly.
The generated HTML includes attribution for both drawings.

```bash
python -m tools.svg_coverage compare FigS27 FigS31 -o build/energy.html
```

For your own drawings, prepare a local CDXML and a matching PNG. Keep the
original resolution and match the page extent, margins and fonts where
possible. From the repository root run the [comparison tool](../tools/svg_compare/)
and open `compare.html` offline. Repeat `--pair` to include multiple drawings.
Use `--credit` to add attribution that applies to every pair in the command.

```bash
python -m tools.svg_compare --pair drawing.cdxml reference.png -o compare.html
```

Use the side-by-side, swipe and difference views. Zoom and drag to pan both
images. Orange marks foreground unique to the reference and blue marks
foreground unique to the SVG. The report contains the source PNGs and the
generated SVGs. Check redistribution permissions before sharing. For
[Feng et al. S27 and S31](../tests/fixtures/literature/feng-2026/README.md),
keep the attribution, source, CC BY 4.0 notice and conversion details.

The browser draws both images at the reference pixel dimensions, preserving
the SVG aspect ratio. For a PNG with a transparent top-left pixel, an alpha
of at least 128 counts as foreground. Otherwise, the darkest channel must be
at most 127 after compositing on white. For opaque white panels within a transparent
image, pass `--on-white` to `python -m tools.svg_compare` to measure the visible
marks on the panels. The matrix uses this option for N37 and N46.
Foreground F1 is the harmonic mean
of the two directional match rates. Exact matches share a pixel position.
The tolerant score searches within two pixels along each axis. Empty
background cannot increase the score. Check colors and chemical meaning
separately. Only the comparison uses a browser and a reference image.
