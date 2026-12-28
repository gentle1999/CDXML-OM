# Native PNG references for SVG tests

[Layout measurements](layout.json) reuse the 39 C PNGs for two live OM edits
per pair and their controls. The [layout guide](../../../docs/layout.md)
describes the inputs, comparison criteria and offline checks. The archived
single-field inputs and native exports remain unchanged.

[Movements](movements.json) cover 496 outward atom moves. The
[edit sweep](sweep.json) checks 107 unmodified originals and 3,381 independent
edits. Both measure foreground outside the automatic viewport on an expanded
SVG with identical marks. Each digest binds the case ID, source bytes,
emitted CDXML and both SVGs. These records add no ChemDraw PNGs.
See the [replay and measurement commands](../../../docs/layout.md#3381-independent-edits)
before proposing changes to the records.

ChemDraw 25.5.0.5789 on Windows x64 exported 37 B/C pairs, A12, A13 and H02 on
2026-12-23. The two multi-sheet pairs and the remaining project PNGs were
exported on 2026-12-24 (UTC+08).
The [reference folder](reference/) contains unmodified PNG bytes for project-created
drawings distributed with the project under the [MIT license](../../../LICENSE).
Experiment PNGs use their application record codes. Manual molecules use
the source filename stem. SDK denotes a project probe from the examples
folder. The input digests match the corresponding records or, for SDK,
the example inventory.

| Names | Source CDXML | Application records | Reference scope |
| --- | --- | --- | --- |
| `mol-*`, 11 files | [Manual molecules](../chemdraw/manual/molecules/) | [Corpus manifest](../chemdraw/manifest.json) | Molecular geometry, charge marks, atom labels, queries and abbreviations |
| B01–B44, C01–C44, 39 pairs | [Experiment 02](../chemdraw/experiments/02/saved/) | [Observations](../chemdraw/experiments/02/observations/) | Zero-edit and controlled-edit versions with matching PNGs |
| N21, N45 | [Experiment 03 originals](../chemdraw/experiments/03/collected/) | [Reopen records](../chemdraw/experiments/03/reopen/) | Six aromatic bonds and an SRU bracket pair |
| A12, A13, H02 | [Experiment 03 controls](../chemdraw/experiments/03/controls/saved/) | [Observations](../chemdraw/experiments/03/controls/observations/) | Two aromatic display combinations and one inter-fragment display |
| N25 | [bond-three-center.cdxml](../chemdraw/experiments/03/collected/bond-three-center.cdxml) | [Reopen record](../chemdraw/experiments/03/reopen/N25.json) | B–B bond 39 at the end of bond 48 |
| E82 | [Experiment 02 input](../chemdraw/experiments/02/probes/inputs/E82.cdxml) | [Probe records](../chemdraw/experiments/02/probes/observations.json) | Solid `ionic` bond between charged labels |
| D82 | [Experiment 03 input](../chemdraw/experiments/03/controls/inputs/D82.cdxml) | [Control record](../chemdraw/experiments/03/controls/observations/D82.json) | Same `ionic` bond with `Display="Dash"` |
| E83 | [Experiment 02 input](../chemdraw/experiments/02/probes/inputs/E83.cdxml) | [Probe records](../chemdraw/experiments/02/probes/observations.json) | Solid stroke for `Order="hydrogen"` without a display override |
| N37, N46, N48, N49 | [Experiment 03 originals](../chemdraw/experiments/03/collected/) | [Reopen records](../chemdraw/experiments/03/reopen/) | Table, TLC plate, two pathway outlines and circular plasmid map |
| SDK | [Numeric spectrum probe](../../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml) | [Example inventory](../../../examples/render_samples/README.md) | Four evenly spaced samples, horizontal ticks and caption |
| E84 | [Experiment 02 input](../chemdraw/experiments/02/probes/inputs/E84.cdxml) | [Probe records](../chemdraw/experiments/02/probes/observations.json) | Two solid `threecenter` bonds |
| D84 | [Experiment 03 input](../chemdraw/experiments/03/controls/inputs/D84.cdxml) | [Control record](../chemdraw/experiments/03/controls/observations/D84.json) | Same endpoints with `Display="Dash"` |

Two separate ChemDraw sessions exported identical [N25 PNGs](reference/N25.png)
from byte copies of the collected drawing before any resave. The original
4 × 4 print layout was retained. The 193 × 340 PNG shows the drawing on
one logical page. The reopen record identifies the source of this later export.

E84 and D84 use `input_sha256` from their application records. Open byte copies
of the inputs and export the PNGs before saving any CDXML. ChemDraw already
reports order 1 on import and drops `Order` when saving. Two independent
sessions produced identical bytes for each 590 × 312 reference, [E84](reference/E84.png)
and [D84](reference/D84.png). For each display, replacing `threecenter` with
`1` or omitting the order also reproduced the same PNG. The original input
files retain both explicit orders.

E82 and D82 also use `input_sha256`. Each direct export measures 691 × 114.
Setting `Order="1"` or omitting `Order` reproduced the same PNG for each
display. Switching the display exchanges the two SVGs, retaining the ionic
order in their metadata. The [tests](../../unit/svg/test_ionic.py) compare
stroke endpoints with the exported EPS outlines.

Two independent sessions opened byte copies of E82, D82, N37, N46, N48,
N49 and SDK and exported PNGs before resaving. Both PNGs matched byte for
byte in each pair except N46. Six pixels at text edges differed, with
identical foreground masks. The first export is retained. N37, N46, N48
and N49 retain the original page layout. SDK captures a numeric drawing
probe and does not supply the missing manual N47 file.

Two independent sessions opened byte copies of the 11 manual molecules,
B08/C08, B44/C44, N21, N45 and E83. Both sessions exported PNG and EPS
before saving any CDXML. PNGs matched byte for byte for all 18 inputs.
B08/C08 span three print sheets (9524 × 414 pixels) and B44/C44 span two
(4799 × 605 pixels). Each export retains the full logical page. The acquisition
numbers are sparse. See the [matrix](../../../docs/svg-coverage.md) for the
file list and [measurements.json](measurements.json) for PNG digests.

E83 uses `input_sha256`. ChemDraw already reports order 1 when opening it.
The 929 × 124 export shows a solid stroke between H and OH₂. On the
[D83 input](../chemdraw/experiments/03/controls/inputs/D83.cdxml), the
explicit dash display produces six dashes. Replacing the order with 1 or
omitting it reproduced the PNG bytes for each display. The E83 negative
control changes only the display and yields the same SVG as D83.
The [endpoint tests](../../unit/svg/test_hydrogen.py) use EPS coordinates.

The literature comparisons use the two PNGs beside the CDXML files in
[Feng et al. (2026)](../literature/feng-2026/README.md). Those drawings
and previews are © 2026 The Authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Keep their attribution and conversion details when redistributing comparisons.

## Measurement record

The capture identifies the Chromium version and both JavaScript sources.
Each page records SHA-256 for the source bytes, native PNG and unannotated
SVG string encoded as UTF-8. To reproduce the SVG digest, pass the original
PNG width and height as `raster_size=(width, height)` to `document.to_svg()`.
Each [negative control](../../../tools/svg_coverage/controls/) runs on a fresh
CDXML copy. It uses `frame=result.bounds, padding=0` before rendering the
altered drawing. This preserves `width`, `height`, `viewBox` and the grid for
unaffected strokes and captions, even when the altered object sets a crop edge.
Only the dimensions from the
PNG header reach the renderer. They determine the pixel scale for automatic
graphic margins, pen widths and fixed stroke intervals. Region coordinates are in PNG
pixels, with exclusive right and bottom bounds. A control has its own SVG digest.
The 85 regions share 81 distinct altered drawings. The four S31 frame edges
share one edit, and the two half heads in B29 share another. Each region has
its own pixel counts, including the two RGB comparisons. Use
`python -m tools.svg_coverage compare --controls B22 FigS31 -o build/inspect.html`
to view examples. The optional HTML descriptions carry attribution and are
added after measuring and hashing the unannotated SVG.

The new regions use the existing native PNGs. Additional ChemDraw 25.5 EPS
exports supplied point coordinates for [dative heads](../../unit/svg/test_dative.py),
[wedge bars](../../unit/svg/test_hashes.py), [arc joins](../../unit/svg/test_arcs.py)
and [cut faces](../../unit/svg/test_crossings.py). To check a caption offset
independently, export a page with a horizontal rule at the text origin and
place flat-bottomed Arial capitals beside it. Measure the bottom edge against
the center of the rule at 600 dpi. The [caption tests](../../unit/svg/test_labels.py)
also cover mixed sizes, scripts and rotation. These measurements do not replace
any reference image.

N37 and N46 set `on_white` to exclude the white cell and plate backgrounds
from foreground counts on the reference, SVG and negative controls.
The four straight sections of S31 frame 63929 have separate crops. Each one
excludes the corners and uses the same altered dash spacing as its control.
The B29 crop of equilibrium arrow 14638 uses increased shaft spacing.
Separate lower left and upper right crops use narrower heads to test
both ends independently of the long shafts. C29 changes the upper arrow's color.
The B08 control removes the oval on the last print sheet. The C44 control
recolors the six blue bonds on sheet 2 while preserving both captions.
The N21 control changes the dash spacing of bond 63. The N45 control
reverses the right bracket. Its crop isolates the top arm and corner.
The [manual molecule tests](../../unit/svg/test_manual_molecules.py) check
the radical and isotope contacts, ring spacing and circled charges.
The N25 region from (70, 263) to (89, 280) isolates both tips of bond 39.
Hiding this bond removes all foreground in the region. The separate
[geometry tests](../../unit/svg/test_crossings.py) use the filled outlines
from ChemDraw EPS exports of N25, B25 and C25, converted to document points.
The E84 and D84 crop from (70, 90) to (516, 279) includes both B–H strokes
and excludes all three labels. The controls hide the right bond in E84
and make both strokes solid in D84. The [endpoint tests](../../unit/svg/test_three_center.py)
use the centers of the end faces measured in ChemDraw EPS exports.

`ref` and `svg` count foreground pixels. `shared` is the exact intersection.
`missed` and `extra` are unmatched pixels beyond two pixels in either axis.
Only regions record `changed`, the number of shared pixels differing by more
than 15 in any RGB channel. All F1 scores are computed from these counts.
The report pools page counts in `page_summary`. Each reference contributes
once, including S27 and S31. The [regression tests](../../unit/tooling/test_svg_coverage.py)
check missed and extra counts directly on all 107 pages and 85 regions.
Individual checks against independent EPS coordinates cover oblique
[label contacts](../../unit/svg/test_contacts.py), [end faces](../../unit/svg/test_energy_diagrams.py)
and [wavy bonds](../../unit/svg/test_chemistry.py). The [frame tests](../../unit/svg/test_raster_frame.py)
also exercise the 600 and 800 dpi rectangle grids.

The [reproduction guide](../../../docs/svg-coverage.md) explains the
difference between checking a retained record and recapturing pixels.
