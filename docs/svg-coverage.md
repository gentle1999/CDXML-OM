# SVG rendering feature matrix

English | [简体中文](zh-CN/svg-coverage.md)

Each row describes a behavior that can be checked in a drawing. Start with the regional results to
locate differences, then use the feature ID to find the input and reference. A large drawing can
exercise several features. Counts refer only to the behaviors listed here. [Field coverage](coverage.md)
and [ChemDraw save and reopen evidence](chemdraw-corpus.md) are tracked separately.

The [layout regression](layout.md) replays 39 edits from both the original
and the reopened B files. All 78 live OM results pass the 2 px check against
their C references. These replays reuse the PNGs counted below.

The [496 outward movements](layout.md#496-outward-movements) and
[3,381 independent edits](layout.md#3381-independent-edits) check clipping
and coordinate recovery. All automatic viewports contain the measured
foreground within 0.5 pt. These tests compare two views of one edited drawing.
They add no native references or feature rows to the matrix.

## Reading the results

| Status | Evidence | Next step |
| --- | --- | --- |
| Unsupported | The renderer reports a skipped object or a single-stroke approximation. The check verifies the tag and object ID. | Implement the mark and replace the diagnostic assertion. |
| Implemented | The CDXML and SVG checks pass. A matching native PNG is still missing. | Capture the same drawing in ChemDraw. |
| Compared | The SVG passes its checks and has a full-page pixel comparison. | Select a region and check whether a deliberate defect is detectable. |
| Deviation | The selected region falls below the threshold or a known source object has no SVG mark. | Reproduce the difference and inspect geometry, style, fonts and framing. |
| Regression passed | The region meets its criterion and the negative control detects the specified defect. | Remeasure the same region after changes. |

Exact F1 compares foreground at identical coordinates. The 2 px score allows two pixels of
displacement along each axis. Stroke edges, glyphs and colors may still differ at 100% within
tolerance. The whole-page summary also counts missed and extra pixels beyond that range. A dash means
the measurement is unavailable. B is the zero-edit version and C the controlled edit. Both were saved
and reopened in ChemDraw. Scores follow the file order. Each local verdict applies only to the named
version and region. For example, B01 checks a filled wedge in one orientation at one endpoint.

Expand the ChemDraw images under each feature group to inspect the originals. In the paired rows, both columns are native exports. To compare one with the SVG, follow the [comparison instructions](#check-and-update).

<!-- svg-coverage:start -->

85 features, 107 inputs, 107 native references.

| Unsupported | Implemented | Compared | Deviation | Regression passed |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 85 |

## Whole pages

All foreground pixels fall within two pixels on 107/107 pages. The foreground masks match exactly on 0/107 pages. The table pools pixel counts across distinct references before calculating F1.

| Original | SVG | Shared | Missed beyond 2 px | Extra beyond 2 px | Exact F1 | 2 px F1 |
| --- | --- | --- | --- | --- | --- | --- |
| 4,026,950 | 4,008,633 | 3,883,383 | 0 | 0 | 96.65% | 100.00% |

## Regional comparisons

Of 85 regions, 7 have identical foreground masks and 85 reach 100% F1 at two pixels. Negative controls test shape in 83 regions and color in 2.

Chromium `149.0.7827.55`

| Sample | Check | Exact F1 | 2 px F1 | Negative control | Result |
| --- | --- | --- | --- | --- | --- |
| mol-basic-linear | Single bond ending at OH | 94.69% | 100.00% | omit H | 68.01% |
| mol-basic-branched | Branched skeleton, 20 strokes | 100.00% | 100.00% | hide the lower branch | 16.12% |
| mol-salt-multi-fragment | Na and Cl with separate + and − | 96.90% | 100.00% | hide the separate + | 0.00% |
| mol-formal-charge-zwitterion | Circled + and − on a zwitterion | 92.58% | 100.00% | hide the circled + | 0.00% |
| mol-isotope-13c | Raised 13 and lowered 2 in ¹³CH₂ | 86.15% | 100.00% | put 13 on the baseline | 26.54% |
| mol-hydrogen-modes | Explicit H labels in the second ring | 95.92% | 100.00% | hide the lower right H | 15.19% |
| mol-nickname-ethyl | Et with its inner fragment suppressed | 87.76% | 100.00% | Et to Me | 53.01% |
| mol-organic-multi-fragment | Three fragments, three double bonds | 99.73% | 100.00% | remove the inner stroke | 68.33% |
| mol-radical-methyl | Methyl radical dot | 93.79% | 100.00% | put the dot on the baseline | 0.00% |
| mol-query-atom-element-list | Element list and exclusion list | 87.91% | 100.00% | omit NOT | 41.81% |
| mol-query-atom-wildcard | X, M, CYC and A labels | 91.99% | 100.00% | CYC to X | 20.88% |
| B13 | S/D query label | 85.15% | 100.00% | S/D to S | 60.08% |
| B14 | Fused ring skeleton, 11 bonds | 95.24% | 100.00% | omit the shared ring edge | 0.00% |
| B01 | Filled wedge | 99.46% | 100.00% | plain single bond | 83.79% |
| B02 | Hashed wedge | 98.70% | 100.00% | plain single bond | 68.44% |
| B03 | Stored (R) and (S) labels | 92.50% | 100.00% | omit the stored stereo labels | 82.17% |
| B04 | Stored (E) and (Z) labels | 94.15% | 100.00% | omit the stored stereo labels | 88.47% |
| B15 | Crossed double bond, opposite sides | 99.18% | 100.00% | parallel strokes | 41.02% |
| B16 | Absolute stereo label | 94.65% | 100.00% | omit abs | 58.85% |
| B17 | Two &1 group labels | 94.60% | 100.00% | replace both &1 labels with or1 | 81.01% |
| B18 | Two or1 group labels | 94.51% | 100.00% | replace both or1 labels with &1 | 80.94% |
| B19 | Unspecified center without wedges | 100.00% | 100.00% | add a solid wedge | 83.78% |
| B20 | One, two and three strokes | 93.54% | 100.00% | draw the double and triple bonds as singles | 28.53% |
| N21 | Six aromatic bonds, both strokes dashed | 98.83% | 100.00% | reduce hash spacing to 1.5 pt | 26.46% |
| A12 | Aromatic ring, inner dashes at bottom | 92.82% | 100.00% | one extra dash per dashed stroke | 57.01% |
| A13 | Aromatic ring, both strokes at bottom | 92.70% | 100.00% | one extra dash per dashed stroke | 50.23% |
| B22 | Dative bond with arrowhead | 96.61% | 100.00% | draw a single bond instead of the dative arrow | 75.68% |
| E82 | Explicit ionic order, solid line between ion labels | 99.63% | 100.00% | use dashes | 74.83% |
| D82 | Explicit ionic order with Dash, seven dashes | 95.00% | 100.00% | use a solid line | 75.32% |
| E83 | Hydrogen order with no display override, solid stroke | 99.74% | 100.00% | use dashes as in D83 | 75.44% |
| H02 | DottedHydrogen display between fragments | 97.50% | 100.00% | ordinary dashes | 62.32% |
| E84 | Explicit threecenter, two solid B–H strokes | 98.26% | 100.00% | hide right bond 10 | 67.06% |
| D84 | Explicit threecenter with Dash, four dashes per B–H stroke | 97.67% | 100.00% | make both bonds solid | 78.44% |
| N25 | Multi-attachment, both visible parts of B–B bond 39 | 88.46% | 100.00% | hide bond 39 | 0.00% |
| B26 | Wavy single bond | 98.91% | 100.00% | plain single bond | 69.82% |
| B27 | Crossed double bond, same side | 99.49% | 100.00% | parallel strokes | 56.02% |
| B05 | One arrow between two fragments | 99.14% | 100.00% | reverse the reaction arrow | 60.46% |
| B28 | Two reaction arrows | 99.06% | 100.00% | reverse only the second arrow | 57.80% |
| B06 | Two centered plus signs | 97.13% | 100.00% | omit the product plus | 0.00% |
| B29 | Single and equilibrium arrows, lower pair | 99.90% | 100.00% | increase shaft spacing to 4.5 line widths | 53.39% |
| B29 | Equilibrium arrow 14638, lower left half head | 99.62% | 100.00% | reduce ArrowheadWidth to 150 | 75.81% |
| B29 | Equilibrium arrow 14638, upper right half head | 99.86% | 100.00% | reduce ArrowheadWidth to 150 | 75.77% |
| B30 | A above and B below the arrow | 94.67% | 100.00% | swap A and B across the arrow | 67.50% |
| B31 | Mapped reaction without added map numbers | 99.70% | 100.00% | print the two reactant map numbers | 87.09% |
| B07 | One centered plus and one arrow | 97.08% | 100.00% | omit the reactant plus | 0.00% |
| B32 | Arrows diverging above and below | 95.45% | 100.00% | reverse the lower branch | 66.22% |
| B33 | Solid and hashed wedges across the arrow | 97.48% | 100.00% | repeat the solid wedge on the product | 81.19% |
| B34 | Plus, two arrows and condition labels | 95.46% | 100.00% | omit B and H2 around the second arrow | 45.41% |
| B08 | One logical page spanning three sheets | 97.41% | 100.00% | hide the oval on sheet 3 | 0.00% |
| B09 | Nested group and upper frame edge | 95.65% | 100.00% | hide rectangle | 0.00% |
| B10 | Subscript and bold italic run | 95.59% | 100.00% | drop subscript, bold and italic | 63.67% |
| C11 | Arial to Times New Roman | 86.83% | 100.00% | restore Arial for Alpha | 62.24% |
| C12 | Blue bond changed to red | 94.24% | 100.00% | restore blue | RGB 0 → 1022/1022 |
| B35 | Rectangle beside an ellipse | 99.97% | 100.00% | hide rectangle | 0.00% |
| B36 | Two multi-segment cubic paths | 98.65% | 100.00% | straighten the first segment of curve 14629 | 61.99% |
| N37 | 2×2 table with local A–D labels, checking D | 96.27% | 100.00% | shift D right by 19 pt | 0.00% |
| N37 | Shared table edges at the central junction | 94.47% | 100.00% | reduce rule width to 0.25 pt | 72.02% |
| B38 | Ring without printing annotation metadata | 100.00% | 100.00% | print Ring A inside the ring | 71.25% |
| B39 | Rings without printing string tags | 100.00% | 100.00% | print the ring6 string tag | 75.82% |
| C40 | Embedded PNG moved by 1 pt | 99.96% | 100.00% | move only the image 1 pt left | 81.29% |
| B41 | 30° text beside horizontal text | 90.49% | 100.00% | set Tilt to 0° | 15.63% |
| B42 | Gap in lower bond at crossing | 97.66% | 100.00% | join bond 14633 under 14638 | 83.93% |
| B43 | Reaction and upper frame edge | 100.00% | 100.00% | hide rectangle | 0.00% |
| C44 | Red labels and blue bonds across two sheets | 98.53% | 100.00% | turn the blue hexagon red | RGB 0 → 10704/10704 |
| N45 | SRU bracket pair and n | 100.00% | 100.00% | reverse the right bracket | 69.00% |
| N46 | Two TLC lanes, spot heights and Rf labels | 98.72% | 100.00% | swap spot heights | 0.71% |
| SDK | Four equally spaced samples in the SDK spectrum probe | 98.71% | 100.00% | swap middle samples | 44.19% |
| N48 | Single-substrate enzyme beside a pathway arrow | 99.33% | 100.00% | hide enzyme | 0.00% |
| N48 | Receptor at the tip of the pathway arrow | 98.42% | 100.00% | hide receptor | 0.00% |
| N49 | Plasmid ring with a 54° hollow region arrow | 98.91% | 100.00% | shorten region to 18° | 63.39% |
| N49 | M1 marker and leader at the top of the ring | 97.10% | 100.00% | remove M1 and leader | 44.35% |
| FigS27 | ColoredMolecularArea fill mask 104198 | 99.56% | 100.00% | omit fill | 28.48% |
| FigS27 | Transition-state ‡ 81927 | 93.70% | 100.00% | hide ‡ | 0.00% |
| FigS27 | Arc direction of arrow 104219 | 88.18% | 100.00% | reverse the arc sweep | 43.92% |
| FigS27 | Arrow 104212 replaces graphic 104137 | 96.15% | 100.00% | omit the head of replacement 104212 | 76.37% |
| FigS27 | Inner double-bond stroke 3112, 2.43 pt offset | 94.97% | 100.00% | reduce double-bond spacing to 1.5 pt | 58.94% |
| FigS27 | Three dashes on bond 81807 ending at Li | 88.67% | 100.00% | four dashes | 60.50% |
| FigS31 | Blue path 82027 breaks under red 82173 | 96.26% | 100.00% | join blue 82027 below red 82173 | 86.51% |
| FigS31 | Dashed bond 85948 under bold double bond 85952 | 95.35% | 100.00% | join dash 85948 below 85952 | 78.01% |
| FigS31 | Conjugated ring, inner stroke 86797 | 98.14% | 100.00% | move the second stroke outside the ring | 84.77% |
| FigS31 | Dashed rounded frame 63929, lower edge | 96.14% | 100.00% | increase frame spacing to 2.7 pt | 54.62% |
| FigS31 | Dashed rounded frame 63929, left edge | 97.86% | 100.00% | increase frame spacing to 2.7 pt | 61.78% |
| FigS31 | Dashed rounded frame 63929, right edge | 100.00% | 100.00% | increase frame spacing to 2.7 pt | 35.33% |
| FigS31 | Dashed rounded frame 63929, upper edge | 90.83% | 100.00% | increase frame spacing to 2.7 pt | 70.38% |
| FigS31 | ΔG, kcal/mol and Greek labels | 91.91% | 100.00% | render Symbol D as Latin D | 53.29% |

## Molecules and labels

<details>
<summary>View 15 ChemDraw reference PNGs</summary>

| B · No edit | C · Edited |
| --- | --- |
| `B13`<br>![B13 · S/D query label](../tests/fixtures/svg/reference/B13.png) | `C13`<br>![C13 · S/D query label](../tests/fixtures/svg/reference/C13.png) |
| `B14`<br>![B14 · Fused ring skeleton, 11 bonds](../tests/fixtures/svg/reference/B14.png) | `C14`<br>![C14 · Fused ring skeleton, 11 bonds](../tests/fixtures/svg/reference/C14.png) |

| `mol-basic-linear` | `mol-basic-branched` | `mol-salt-multi-fragment` |
| --- | --- | --- |
| ![mol-basic-linear · Single bond ending at OH](../tests/fixtures/svg/reference/mol-basic-linear.png) | ![mol-basic-branched · Branched skeleton, 20 strokes](../tests/fixtures/svg/reference/mol-basic-branched.png) | ![mol-salt-multi-fragment · Na and Cl with separate + and −](../tests/fixtures/svg/reference/mol-salt-multi-fragment.png) |

| `mol-formal-charge-zwitterion` | `mol-isotope-13c` | `mol-hydrogen-modes` |
| --- | --- | --- |
| ![mol-formal-charge-zwitterion · Circled + and − on a zwitterion](../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | ![mol-isotope-13c · Raised 13 and lowered 2 in ¹³CH₂](../tests/fixtures/svg/reference/mol-isotope-13c.png) | ![mol-hydrogen-modes · Explicit H labels in the second ring](../tests/fixtures/svg/reference/mol-hydrogen-modes.png) |

| `mol-nickname-ethyl` | `mol-organic-multi-fragment` | `mol-radical-methyl` |
| --- | --- | --- |
| ![mol-nickname-ethyl · Et with its inner fragment suppressed](../tests/fixtures/svg/reference/mol-nickname-ethyl.png) | ![mol-organic-multi-fragment · Three fragments, three double bonds](../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) | ![mol-radical-methyl · Methyl radical dot](../tests/fixtures/svg/reference/mol-radical-methyl.png) |

| `mol-query-atom-element-list` | `mol-query-atom-wildcard` |
| --- | --- |
| ![mol-query-atom-element-list · Element list and exclusion list](../tests/fixtures/svg/reference/mol-query-atom-element-list.png) | ![mol-query-atom-wildcard · X, M, CYC and A labels](../tests/fixtures/svg/reference/mol-query-atom-wildcard.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| Single bond ending at OH<br>`mol-basic-linear` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-basic-linear.cdxml) [PNG](../tests/fixtures/svg/reference/mol-basic-linear.png) | Regression passed | 95.53% | 100.00% | mol-basic-linear 100.00% |
| Branched skeleton, 20 strokes<br>`mol-basic-branched` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-basic-branched.cdxml) [PNG](../tests/fixtures/svg/reference/mol-basic-branched.png) | Regression passed | 99.18% | 100.00% | mol-basic-branched 100.00% |
| Na and Cl with separate + and −<br>`mol-salt-multi-fragment` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-salt-multi-fragment.cdxml) [PNG](../tests/fixtures/svg/reference/mol-salt-multi-fragment.png) | Regression passed | 97.50% | 100.00% | mol-salt-multi-fragment 100.00% |
| Circled + and − on a zwitterion<br>`mol-formal-charge-zwitterion` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-formal-charge-zwitterion.cdxml) [PNG](../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | Regression passed | 93.99% | 100.00% | mol-formal-charge-zwitterion 100.00% |
| Raised 13 and lowered 2 in ¹³CH₂<br>`mol-isotope-13c` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-isotope-13c.cdxml) [PNG](../tests/fixtures/svg/reference/mol-isotope-13c.png) | Regression passed | 94.14% | 100.00% | mol-isotope-13c 100.00% |
| Explicit H labels in the second ring<br>`mol-hydrogen-modes` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-hydrogen-modes.cdxml) [PNG](../tests/fixtures/svg/reference/mol-hydrogen-modes.png) | Regression passed | 96.87% | 100.00% | mol-hydrogen-modes 100.00% |
| Et with its inner fragment suppressed<br>`mol-nickname-ethyl` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-nickname-ethyl.cdxml) [PNG](../tests/fixtures/svg/reference/mol-nickname-ethyl.png) | Regression passed | 95.42% | 100.00% | mol-nickname-ethyl 100.00% |
| Three fragments, three double bonds<br>`mol-organic-multi-fragment` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-organic-multi-fragment.cdxml) [PNG](../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) | Regression passed | 96.73% | 100.00% | mol-organic-multi-fragment 100.00% |
| Methyl radical dot<br>`mol-radical-methyl` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-radical-methyl.cdxml) [PNG](../tests/fixtures/svg/reference/mol-radical-methyl.png) | Regression passed | 93.34% | 100.00% | mol-radical-methyl 100.00% |
| Element list and exclusion list<br>`mol-query-atom-element-list` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-query-atom-element-list.cdxml) [PNG](../tests/fixtures/svg/reference/mol-query-atom-element-list.png) | Regression passed | 93.41% | 100.00% | mol-query-atom-element-list 100.00% |
| X, M, CYC and A labels<br>`mol-query-atom-wildcard` | [CDXML](../tests/fixtures/chemdraw/manual/molecules/mol-query-atom-wildcard.cdxml) [PNG](../tests/fixtures/svg/reference/mol-query-atom-wildcard.png) | Regression passed | 96.36% | 100.00% | mol-query-atom-wildcard 100.00% |
| S/D query label<br>`mol-query-bond-order` | [B13](../tests/fixtures/chemdraw/experiments/02/saved/B13.cdxml) [PNG](../tests/fixtures/svg/reference/B13.png) · [C13](../tests/fixtures/chemdraw/experiments/02/saved/C13.cdxml) [PNG](../tests/fixtures/svg/reference/C13.png) | Regression passed | 95.00% / 95.60% | 100.00% / 100.00% | B13 100.00% |
| Fused ring skeleton, 11 bonds<br>`mol-coordinate-ring-system` | [B14](../tests/fixtures/chemdraw/experiments/02/saved/B14.cdxml) [PNG](../tests/fixtures/svg/reference/B14.png) · [C14](../tests/fixtures/chemdraw/experiments/02/saved/C14.cdxml) [PNG](../tests/fixtures/svg/reference/C14.png) | Regression passed | 97.96% / 98.29% | 100.00% / 100.00% | B14 100.00% |

## Stereochemistry

<details>
<summary>View 18 ChemDraw reference PNGs</summary>

| B · No edit | C · Edited |
| --- | --- |
| `B01`<br>![B01 · Filled wedge](../tests/fixtures/svg/reference/B01.png) | `C01`<br>![C01 · Filled wedge](../tests/fixtures/svg/reference/C01.png) |
| `B02`<br>![B02 · Hashed wedge](../tests/fixtures/svg/reference/B02.png) | `C02`<br>![C02 · Hashed wedge](../tests/fixtures/svg/reference/C02.png) |
| `B03`<br>![B03 · Stored (R) and (S) labels](../tests/fixtures/svg/reference/B03.png) | `C03`<br>![C03 · Stored (R) and (S) labels](../tests/fixtures/svg/reference/C03.png) |
| `B04`<br>![B04 · Stored (E) and (Z) labels](../tests/fixtures/svg/reference/B04.png) | `C04`<br>![C04 · Stored (E) and (Z) labels](../tests/fixtures/svg/reference/C04.png) |
| `B15`<br>![B15 · Crossed double bond, opposite sides](../tests/fixtures/svg/reference/B15.png) | `C15`<br>![C15 · Crossed double bond, opposite sides](../tests/fixtures/svg/reference/C15.png) |
| `B16`<br>![B16 · Absolute stereo label](../tests/fixtures/svg/reference/B16.png) | `C16`<br>![C16 · Absolute stereo label](../tests/fixtures/svg/reference/C16.png) |
| `B17`<br>![B17 · Two &1 group labels](../tests/fixtures/svg/reference/B17.png) | `C17`<br>![C17 · Two &1 group labels](../tests/fixtures/svg/reference/C17.png) |
| `B18`<br>![B18 · Two or1 group labels](../tests/fixtures/svg/reference/B18.png) | `C18`<br>![C18 · Two or1 group labels](../tests/fixtures/svg/reference/C18.png) |
| `B19`<br>![B19 · Unspecified center without wedges](../tests/fixtures/svg/reference/B19.png) | `C19`<br>![C19 · Unspecified center without wedges](../tests/fixtures/svg/reference/C19.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| Filled wedge<br>`stereo-wedge-bond` | [B01](../tests/fixtures/chemdraw/experiments/02/saved/B01.cdxml) [PNG](../tests/fixtures/svg/reference/B01.png) · [C01](../tests/fixtures/chemdraw/experiments/02/saved/C01.cdxml) [PNG](../tests/fixtures/svg/reference/C01.png) | Regression passed | 97.16% / 97.22% | 100.00% / 100.00% | B01 100.00% |
| Hashed wedge<br>`stereo-hash-bond` | [B02](../tests/fixtures/chemdraw/experiments/02/saved/B02.cdxml) [PNG](../tests/fixtures/svg/reference/B02.png) · [C02](../tests/fixtures/chemdraw/experiments/02/saved/C02.cdxml) [PNG](../tests/fixtures/svg/reference/C02.png) | Regression passed | 96.71% / 96.76% | 100.00% / 100.00% | B02 100.00% |
| Stored (R) and (S) labels<br>`stereo-rs-labels` | [B03](../tests/fixtures/chemdraw/experiments/02/saved/B03.cdxml) [PNG](../tests/fixtures/svg/reference/B03.png) · [C03](../tests/fixtures/chemdraw/experiments/02/saved/C03.cdxml) [PNG](../tests/fixtures/svg/reference/C03.png) | Regression passed | 94.83% / 94.67% | 100.00% / 100.00% | B03 100.00% |
| Stored (E) and (Z) labels<br>`stereo-ez-double-bonds` | [B04](../tests/fixtures/chemdraw/experiments/02/saved/B04.cdxml) [PNG](../tests/fixtures/svg/reference/B04.png) · [C04](../tests/fixtures/chemdraw/experiments/02/saved/C04.cdxml) [PNG](../tests/fixtures/svg/reference/C04.png) | Regression passed | 95.28% / 97.02% | 100.00% / 100.00% | B04 100.00% |
| Crossed double bond, opposite sides<br>`stereo-crossed-double-bond` | [B15](../tests/fixtures/chemdraw/experiments/02/saved/B15.cdxml) [PNG](../tests/fixtures/svg/reference/B15.png) · [C15](../tests/fixtures/chemdraw/experiments/02/saved/C15.cdxml) [PNG](../tests/fixtures/svg/reference/C15.png) | Regression passed | 98.38% / 98.57% | 100.00% / 100.00% | B15 100.00% |
| Absolute stereo label<br>`stereo-enhanced-abs` | [B16](../tests/fixtures/chemdraw/experiments/02/saved/B16.cdxml) [PNG](../tests/fixtures/svg/reference/B16.png) · [C16](../tests/fixtures/chemdraw/experiments/02/saved/C16.cdxml) [PNG](../tests/fixtures/svg/reference/C16.png) | Regression passed | 96.57% / 96.49% | 100.00% / 100.00% | B16 100.00% |
| Two &1 group labels<br>`stereo-enhanced-and` | [B17](../tests/fixtures/chemdraw/experiments/02/saved/B17.cdxml) [PNG](../tests/fixtures/svg/reference/B17.png) · [C17](../tests/fixtures/chemdraw/experiments/02/saved/C17.cdxml) [PNG](../tests/fixtures/svg/reference/C17.png) | Regression passed | 96.91% / 97.05% | 100.00% / 100.00% | B17 100.00% |
| Two or1 group labels<br>`stereo-enhanced-or` | [B18](../tests/fixtures/chemdraw/experiments/02/saved/B18.cdxml) [PNG](../tests/fixtures/svg/reference/B18.png) · [C18](../tests/fixtures/chemdraw/experiments/02/saved/C18.cdxml) [PNG](../tests/fixtures/svg/reference/C18.png) | Regression passed | 96.89% / 96.73% | 100.00% / 100.00% | B18 100.00% |
| Unspecified center without wedges<br>`stereo-undefined-center` | [B19](../tests/fixtures/chemdraw/experiments/02/saved/B19.cdxml) [PNG](../tests/fixtures/svg/reference/B19.png) · [C19](../tests/fixtures/chemdraw/experiments/02/saved/C19.cdxml) [PNG](../tests/fixtures/svg/reference/C19.png) | Regression passed | 96.98% / 96.33% | 100.00% / 100.00% | B19 100.00% |

## Bonds and attachment points

<details>
<summary>View 18 ChemDraw reference PNGs</summary>

| B · No edit | C · Edited |
| --- | --- |
| `B20`<br>![B20 · One, two and three strokes](../tests/fixtures/svg/reference/B20.png) | `C20`<br>![C20 · One, two and three strokes](../tests/fixtures/svg/reference/C20.png) |
| `B22`<br>![B22 · Dative bond with arrowhead](../tests/fixtures/svg/reference/B22.png) | `C22`<br>![C22 · Dative bond with arrowhead](../tests/fixtures/svg/reference/C22.png) |
| `B26`<br>![B26 · Wavy single bond](../tests/fixtures/svg/reference/B26.png) | `C26`<br>![C26 · Wavy single bond](../tests/fixtures/svg/reference/C26.png) |
| `B27`<br>![B27 · Crossed double bond, same side](../tests/fixtures/svg/reference/B27.png) | `C27`<br>![C27 · Crossed double bond, same side](../tests/fixtures/svg/reference/C27.png) |

| `N21` | `A12` | `A13` |
| --- | --- | --- |
| ![N21 · Six aromatic bonds, both strokes dashed](../tests/fixtures/svg/reference/N21.png) | ![A12 · Aromatic ring, inner dashes at bottom](../tests/fixtures/svg/reference/A12.png) | ![A13 · Aromatic ring, both strokes at bottom](../tests/fixtures/svg/reference/A13.png) |

| `E82` | `D82` | `E83` |
| --- | --- | --- |
| ![E82 · Explicit ionic order, solid line between ion labels](../tests/fixtures/svg/reference/E82.png) | ![D82 · Explicit ionic order with Dash, seven dashes](../tests/fixtures/svg/reference/D82.png) | ![E83 · Hydrogen order with no display override, solid stroke](../tests/fixtures/svg/reference/E83.png) |

| `H02` | `E84` | `D84` |
| --- | --- | --- |
| ![H02 · DottedHydrogen display between fragments](../tests/fixtures/svg/reference/H02.png) | ![E84 · Explicit threecenter, two solid B–H strokes](../tests/fixtures/svg/reference/E84.png) | ![D84 · Explicit threecenter with Dash, four dashes per B–H stroke](../tests/fixtures/svg/reference/D84.png) |

| `N25` |
| --- |
| ![N25 · Multi-attachment, both visible parts of B–B bond 39](../tests/fixtures/svg/reference/N25.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| One, two and three strokes<br>`bond-single-double-triple` | [B20](../tests/fixtures/chemdraw/experiments/02/saved/B20.cdxml) [PNG](../tests/fixtures/svg/reference/B20.png) · [C20](../tests/fixtures/chemdraw/experiments/02/saved/C20.cdxml) [PNG](../tests/fixtures/svg/reference/C20.png) | Regression passed | 92.94% / 91.02% | 100.00% / 100.00% | B20 100.00% |
| Six aromatic bonds, both strokes dashed<br>`bond-aromatic` | [N21](../tests/fixtures/chemdraw/experiments/03/collected/bond-aromatic.cdxml) [PNG](../tests/fixtures/svg/reference/N21.png) | Regression passed | 96.94% | 100.00% | N21 100.00% |
| Aromatic ring, inner dashes at bottom<br>`bond-aromatic-inner` | [A12](../tests/fixtures/chemdraw/experiments/03/controls/saved/A12.cdxml) [PNG](../tests/fixtures/svg/reference/A12.png) | Regression passed | 94.11% | 100.00% | A12 100.00% |
| Aromatic ring, both strokes at bottom<br>`bond-aromatic-both` | [A13](../tests/fixtures/chemdraw/experiments/03/controls/saved/A13.cdxml) [PNG](../tests/fixtures/svg/reference/A13.png) | Regression passed | 93.69% | 100.00% | A13 100.00% |
| Dative bond with arrowhead<br>`bond-dative` | [B22](../tests/fixtures/chemdraw/experiments/02/saved/B22.cdxml) [PNG](../tests/fixtures/svg/reference/B22.png) · [C22](../tests/fixtures/chemdraw/experiments/02/saved/C22.cdxml) [PNG](../tests/fixtures/svg/reference/C22.png) | Regression passed | 93.94% / 92.99% | 100.00% / 100.00% | B22 100.00% |
| Explicit ionic order, solid line between ion labels<br>`bond-ionic` | [E82](../tests/fixtures/chemdraw/experiments/02/probes/inputs/E82.cdxml) [PNG](../tests/fixtures/svg/reference/E82.png) | Regression passed | 95.54% | 100.00% | E82 100.00% |
| Explicit ionic order with Dash, seven dashes<br>`bond-ionic-dashed` | [D82](../tests/fixtures/chemdraw/experiments/03/controls/inputs/D82.cdxml) [PNG](../tests/fixtures/svg/reference/D82.png) | Regression passed | 92.99% | 100.00% | D82 100.00% |
| Hydrogen order with no display override, solid stroke<br>`bond-hydrogen` | [E83](../tests/fixtures/chemdraw/experiments/02/probes/inputs/E83.cdxml) [PNG](../tests/fixtures/svg/reference/E83.png) | Regression passed | 93.47% | 100.00% | E83 100.00% |
| DottedHydrogen display between fragments<br>`bond-dotted-hydrogen` | [H02](../tests/fixtures/chemdraw/experiments/03/controls/saved/H02.cdxml) [PNG](../tests/fixtures/svg/reference/H02.png) | Regression passed | 95.81% | 100.00% | H02 100.00% |
| Explicit threecenter, two solid B–H strokes<br>`bond-three-center` | [E84](../tests/fixtures/chemdraw/experiments/02/probes/inputs/E84.cdxml) [PNG](../tests/fixtures/svg/reference/E84.png) | Regression passed | 93.39% | 100.00% | E84 100.00% |
| Explicit threecenter with Dash, four dashes per B–H stroke<br>`bond-three-center-dashed` | [D84](../tests/fixtures/chemdraw/experiments/03/controls/inputs/D84.cdxml) [PNG](../tests/fixtures/svg/reference/D84.png) | Regression passed | 91.93% | 100.00% | D84 100.00% |
| Multi-attachment, both visible parts of B–B bond 39<br>`bond-multi-attachment` | [N25](../tests/fixtures/chemdraw/experiments/03/collected/bond-three-center.cdxml) [PNG](../tests/fixtures/svg/reference/N25.png) | Regression passed | 97.71% | 100.00% | N25 100.00% |
| Wavy single bond<br>`bond-wavy` | [B26](../tests/fixtures/chemdraw/experiments/02/saved/B26.cdxml) [PNG](../tests/fixtures/svg/reference/B26.png) · [C26](../tests/fixtures/chemdraw/experiments/02/saved/C26.cdxml) [PNG](../tests/fixtures/svg/reference/C26.png) | Regression passed | 96.96% / 96.97% | 100.00% / 100.00% | B26 100.00% |
| Crossed double bond, same side<br>`bond-crossed` | [B27](../tests/fixtures/chemdraw/experiments/02/saved/B27.cdxml) [PNG](../tests/fixtures/svg/reference/B27.png) · [C27](../tests/fixtures/chemdraw/experiments/02/saved/C27.cdxml) [PNG](../tests/fixtures/svg/reference/C27.png) | Regression passed | 98.86% / 98.42% | 100.00% / 100.00% | B27 100.00% |

## Reactions

<details>
<summary>View 20 ChemDraw reference PNGs</summary>

| B · No edit | C · Edited |
| --- | --- |
| `B05`<br>![B05 · One arrow between two fragments](../tests/fixtures/svg/reference/B05.png) | `C05`<br>![C05 · One arrow between two fragments](../tests/fixtures/svg/reference/C05.png) |
| `B28`<br>![B28 · Two reaction arrows](../tests/fixtures/svg/reference/B28.png) | `C28`<br>![C28 · Two reaction arrows](../tests/fixtures/svg/reference/C28.png) |
| `B06`<br>![B06 · Two centered plus signs](../tests/fixtures/svg/reference/B06.png) | `C06`<br>![C06 · Two centered plus signs](../tests/fixtures/svg/reference/C06.png) |
| `B29`<br>![B29 · Single and equilibrium arrows, lower pair](../tests/fixtures/svg/reference/B29.png) | `C29`<br>![C29 · Single and equilibrium arrows, lower pair](../tests/fixtures/svg/reference/C29.png) |
| `B30`<br>![B30 · A above and B below the arrow](../tests/fixtures/svg/reference/B30.png) | `C30`<br>![C30 · A above and B below the arrow](../tests/fixtures/svg/reference/C30.png) |
| `B31`<br>![B31 · Mapped reaction without added map numbers](../tests/fixtures/svg/reference/B31.png) | `C31`<br>![C31 · Mapped reaction without added map numbers](../tests/fixtures/svg/reference/C31.png) |
| `B07`<br>![B07 · One centered plus and one arrow](../tests/fixtures/svg/reference/B07.png) | `C07`<br>![C07 · One centered plus and one arrow](../tests/fixtures/svg/reference/C07.png) |
| `B32`<br>![B32 · Arrows diverging above and below](../tests/fixtures/svg/reference/B32.png) | `C32`<br>![C32 · Arrows diverging above and below](../tests/fixtures/svg/reference/C32.png) |
| `B33`<br>![B33 · Solid and hashed wedges across the arrow](../tests/fixtures/svg/reference/B33.png) | `C33`<br>![C33 · Solid and hashed wedges across the arrow](../tests/fixtures/svg/reference/C33.png) |
| `B34`<br>![B34 · Plus, two arrows and condition labels](../tests/fixtures/svg/reference/B34.png) | `C34`<br>![C34 · Plus, two arrows and condition labels](../tests/fixtures/svg/reference/C34.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| One arrow between two fragments<br>`reaction-single-step` | [B05](../tests/fixtures/chemdraw/experiments/02/saved/B05.cdxml) [PNG](../tests/fixtures/svg/reference/B05.png) · [C05](../tests/fixtures/chemdraw/experiments/02/saved/C05.cdxml) [PNG](../tests/fixtures/svg/reference/C05.png) | Regression passed | 96.99% / 97.64% | 100.00% / 100.00% | B05 100.00% |
| Two reaction arrows<br>`reaction-multistep` | [B28](../tests/fixtures/chemdraw/experiments/02/saved/B28.cdxml) [PNG](../tests/fixtures/svg/reference/B28.png) · [C28](../tests/fixtures/chemdraw/experiments/02/saved/C28.cdxml) [PNG](../tests/fixtures/svg/reference/C28.png) | Regression passed | 97.00% / 97.33% | 100.00% / 100.00% | B28 100.00% |
| Two centered plus signs<br>`reaction-multiple-reactants-products` | [B06](../tests/fixtures/chemdraw/experiments/02/saved/B06.cdxml) [PNG](../tests/fixtures/svg/reference/B06.png) · [C06](../tests/fixtures/chemdraw/experiments/02/saved/C06.cdxml) [PNG](../tests/fixtures/svg/reference/C06.png) | Regression passed | 97.22% / 96.23% | 100.00% / 100.00% | B06 100.00% |
| Single and equilibrium arrows, lower pair<br>`reaction-arrow-types` | [B29](../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../tests/fixtures/svg/reference/B29.png) · [C29](../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../tests/fixtures/svg/reference/C29.png) | Regression passed | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| Equilibrium arrow 14638, lower left half head<br>`reaction-equilibrium-left` | [B29](../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../tests/fixtures/svg/reference/B29.png) · [C29](../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../tests/fixtures/svg/reference/C29.png) | Regression passed | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| Equilibrium arrow 14638, upper right half head<br>`reaction-equilibrium-right` | [B29](../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../tests/fixtures/svg/reference/B29.png) · [C29](../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../tests/fixtures/svg/reference/C29.png) | Regression passed | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| A above and B below the arrow<br>`reaction-objects-above-below-arrow` | [B30](../tests/fixtures/chemdraw/experiments/02/saved/B30.cdxml) [PNG](../tests/fixtures/svg/reference/B30.png) · [C30](../tests/fixtures/chemdraw/experiments/02/saved/C30.cdxml) [PNG](../tests/fixtures/svg/reference/C30.png) | Regression passed | 94.76% / 96.43% | 100.00% / 100.00% | B30 100.00% |
| Mapped reaction without added map numbers<br>`reaction-atom-mapping` | [B31](../tests/fixtures/chemdraw/experiments/02/saved/B31.cdxml) [PNG](../tests/fixtures/svg/reference/B31.png) · [C31](../tests/fixtures/chemdraw/experiments/02/saved/C31.cdxml) [PNG](../tests/fixtures/svg/reference/C31.png) | Regression passed | 96.93% / 97.42% | 100.00% / 100.00% | B31 100.00% |
| One centered plus and one arrow<br>`reaction-pluses-and-arrows` | [B07](../tests/fixtures/chemdraw/experiments/02/saved/B07.cdxml) [PNG](../tests/fixtures/svg/reference/B07.png) · [C07](../tests/fixtures/chemdraw/experiments/02/saved/C07.cdxml) [PNG](../tests/fixtures/svg/reference/C07.png) | Regression passed | 96.89% / 97.34% | 100.00% / 100.00% | B07 100.00% |
| Arrows diverging above and below<br>`reaction-branched-scheme` | [B32](../tests/fixtures/chemdraw/experiments/02/saved/B32.cdxml) [PNG](../tests/fixtures/svg/reference/B32.png) · [C32](../tests/fixtures/chemdraw/experiments/02/saved/C32.cdxml) [PNG](../tests/fixtures/svg/reference/C32.png) | Regression passed | 96.33% / 96.58% | 100.00% / 100.00% | B32 100.00% |
| Solid and hashed wedges across the arrow<br>`reaction-stereo-change` | [B33](../tests/fixtures/chemdraw/experiments/02/saved/B33.cdxml) [PNG](../tests/fixtures/svg/reference/B33.png) · [C33](../tests/fixtures/chemdraw/experiments/02/saved/C33.cdxml) [PNG](../tests/fixtures/svg/reference/C33.png) | Regression passed | 96.22% / 96.76% | 100.00% / 100.00% | B33 100.00% |
| Plus, two arrows and condition labels<br>`reaction-integrated-document` | [B34](../tests/fixtures/chemdraw/experiments/02/saved/B34.cdxml) [PNG](../tests/fixtures/svg/reference/B34.png) · [C34](../tests/fixtures/chemdraw/experiments/02/saved/C34.cdxml) [PNG](../tests/fixtures/svg/reference/C34.png) | Regression passed | 97.31% / 97.13% | 100.00% / 100.00% | B34 100.00% |

## Layout, graphics and resources

<details>
<summary>View 29 ChemDraw reference PNGs</summary>

| B · No edit | C · Edited |
| --- | --- |
| `B08`<br>![B08 · One logical page spanning three sheets](../tests/fixtures/svg/reference/B08.png) | `C08`<br>![C08 · One logical page spanning three sheets](../tests/fixtures/svg/reference/C08.png) |
| `B09`<br>![B09 · Nested group and upper frame edge](../tests/fixtures/svg/reference/B09.png) | `C09`<br>![C09 · Nested group and upper frame edge](../tests/fixtures/svg/reference/C09.png) |
| `B10`<br>![B10 · Subscript and bold italic run](../tests/fixtures/svg/reference/B10.png) | `C10`<br>![C10 · Subscript and bold italic run](../tests/fixtures/svg/reference/C10.png) |
| `B11`<br>![B11 · Arial to Times New Roman](../tests/fixtures/svg/reference/B11.png) | `C11`<br>![C11 · Arial to Times New Roman](../tests/fixtures/svg/reference/C11.png) |
| `B12`<br>![B12 · Blue bond changed to red](../tests/fixtures/svg/reference/B12.png) | `C12`<br>![C12 · Blue bond changed to red](../tests/fixtures/svg/reference/C12.png) |
| `B35`<br>![B35 · Rectangle beside an ellipse](../tests/fixtures/svg/reference/B35.png) | `C35`<br>![C35 · Rectangle beside an ellipse](../tests/fixtures/svg/reference/C35.png) |
| `B36`<br>![B36 · Two multi-segment cubic paths](../tests/fixtures/svg/reference/B36.png) | `C36`<br>![C36 · Two multi-segment cubic paths](../tests/fixtures/svg/reference/C36.png) |
| `B38`<br>![B38 · Ring without printing annotation metadata](../tests/fixtures/svg/reference/B38.png) | `C38`<br>![C38 · Ring without printing annotation metadata](../tests/fixtures/svg/reference/C38.png) |
| `B39`<br>![B39 · Rings without printing string tags](../tests/fixtures/svg/reference/B39.png) | `C39`<br>![C39 · Rings without printing string tags](../tests/fixtures/svg/reference/C39.png) |
| `B40`<br>![B40 · Embedded PNG moved by 1 pt](../tests/fixtures/svg/reference/B40.png) | `C40`<br>![C40 · Embedded PNG moved by 1 pt](../tests/fixtures/svg/reference/C40.png) |
| `B41`<br>![B41 · 30° text beside horizontal text](../tests/fixtures/svg/reference/B41.png) | `C41`<br>![C41 · 30° text beside horizontal text](../tests/fixtures/svg/reference/C41.png) |
| `B42`<br>![B42 · Gap in lower bond at crossing](../tests/fixtures/svg/reference/B42.png) | `C42`<br>![C42 · Gap in lower bond at crossing](../tests/fixtures/svg/reference/C42.png) |
| `B43`<br>![B43 · Reaction and upper frame edge](../tests/fixtures/svg/reference/B43.png) | `C43`<br>![C43 · Reaction and upper frame edge](../tests/fixtures/svg/reference/C43.png) |
| `B44`<br>![B44 · Red labels and blue bonds across two sheets](../tests/fixtures/svg/reference/B44.png) | `C44`<br>![C44 · Red labels and blue bonds across two sheets](../tests/fixtures/svg/reference/C44.png) |

| `N37` |
| --- |
| ![N37 · 2×2 table with local A–D labels, checking D](../tests/fixtures/svg/reference/N37.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| One logical page spanning three sheets<br>`document-multiple-pages` | [B08](../tests/fixtures/chemdraw/experiments/02/saved/B08.cdxml) [PNG](../tests/fixtures/svg/reference/B08.png) · [C08](../tests/fixtures/chemdraw/experiments/02/saved/C08.cdxml) [PNG](../tests/fixtures/svg/reference/C08.png) | Regression passed | 97.67% / 97.66% | 100.00% / 100.00% | B08 100.00% |
| Nested group and upper frame edge<br>`document-nested-groups` | [B09](../tests/fixtures/chemdraw/experiments/02/saved/B09.cdxml) [PNG](../tests/fixtures/svg/reference/B09.png) · [C09](../tests/fixtures/chemdraw/experiments/02/saved/C09.cdxml) [PNG](../tests/fixtures/svg/reference/C09.png) | Regression passed | 96.62% / 96.63% | 100.00% / 100.00% | B09 100.00% |
| Subscript and bold italic run<br>`document-rich-text-runs` | [B10](../tests/fixtures/chemdraw/experiments/02/saved/B10.cdxml) [PNG](../tests/fixtures/svg/reference/B10.png) · [C10](../tests/fixtures/chemdraw/experiments/02/saved/C10.cdxml) [PNG](../tests/fixtures/svg/reference/C10.png) | Regression passed | 95.59% / 93.75% | 100.00% / 100.00% | B10 100.00% |
| Arial to Times New Roman<br>`document-font-table` | [B11](../tests/fixtures/chemdraw/experiments/02/saved/B11.cdxml) [PNG](../tests/fixtures/svg/reference/B11.png) · [C11](../tests/fixtures/chemdraw/experiments/02/saved/C11.cdxml) [PNG](../tests/fixtures/svg/reference/C11.png) | Regression passed | 91.26% / 87.30% | 100.00% / 100.00% | C11 100.00% |
| Blue bond changed to red<br>`document-color-table` | [B12](../tests/fixtures/chemdraw/experiments/02/saved/B12.cdxml) [PNG](../tests/fixtures/svg/reference/B12.png) · [C12](../tests/fixtures/chemdraw/experiments/02/saved/C12.cdxml) [PNG](../tests/fixtures/svg/reference/C12.png) | Regression passed | 94.37% / 94.37% | 100.00% / 100.00% | C12 100.00% |
| Rectangle beside an ellipse<br>`document-graphics` | [B35](../tests/fixtures/chemdraw/experiments/02/saved/B35.cdxml) [PNG](../tests/fixtures/svg/reference/B35.png) · [C35](../tests/fixtures/chemdraw/experiments/02/saved/C35.cdxml) [PNG](../tests/fixtures/svg/reference/C35.png) | Regression passed | 99.30% / 99.30% | 100.00% / 100.00% | B35 100.00% |
| Two multi-segment cubic paths<br>`document-curves` | [B36](../tests/fixtures/chemdraw/experiments/02/saved/B36.cdxml) [PNG](../tests/fixtures/svg/reference/B36.png) · [C36](../tests/fixtures/chemdraw/experiments/02/saved/C36.cdxml) [PNG](../tests/fixtures/svg/reference/C36.png) | Regression passed | 98.42% / 98.42% | 100.00% / 100.00% | B36 100.00% |
| 2×2 table with local A–D labels, checking D<br>`document-tables` | [N37](../tests/fixtures/chemdraw/experiments/03/collected/document-tables.cdxml) [PNG](../tests/fixtures/svg/reference/N37.png) | Regression passed | 95.32% | 100.00% | N37 100.00% |
| Shared table edges at the central junction<br>`document-table-grid` | [N37](../tests/fixtures/chemdraw/experiments/03/collected/document-tables.cdxml) [PNG](../tests/fixtures/svg/reference/N37.png) | Regression passed | 95.32% | 100.00% | N37 100.00% |
| Ring without printing annotation metadata<br>`document-annotations` | [B38](../tests/fixtures/chemdraw/experiments/02/saved/B38.cdxml) [PNG](../tests/fixtures/svg/reference/B38.png) · [C38](../tests/fixtures/chemdraw/experiments/02/saved/C38.cdxml) [PNG](../tests/fixtures/svg/reference/C38.png) | Regression passed | 97.92% / 97.89% | 100.00% / 100.00% | B38 100.00% |
| Rings without printing string tags<br>`document-object-tags` | [B39](../tests/fixtures/chemdraw/experiments/02/saved/B39.cdxml) [PNG](../tests/fixtures/svg/reference/B39.png) · [C39](../tests/fixtures/chemdraw/experiments/02/saved/C39.cdxml) [PNG](../tests/fixtures/svg/reference/C39.png) | Regression passed | 97.96% / 97.93% | 100.00% / 100.00% | B39 100.00% |
| Embedded PNG moved by 1 pt<br>`document-embedded-image` | [B40](../tests/fixtures/chemdraw/experiments/02/saved/B40.cdxml) [PNG](../tests/fixtures/svg/reference/B40.png) · [C40](../tests/fixtures/chemdraw/experiments/02/saved/C40.cdxml) [PNG](../tests/fixtures/svg/reference/C40.png) | Regression passed | 99.99% / 99.99% | 100.00% / 100.00% | C40 100.00% |
| 30° text beside horizontal text<br>`document-rotated-text` | [B41](../tests/fixtures/chemdraw/experiments/02/saved/B41.cdxml) [PNG](../tests/fixtures/svg/reference/B41.png) · [C41](../tests/fixtures/chemdraw/experiments/02/saved/C41.cdxml) [PNG](../tests/fixtures/svg/reference/C41.png) | Regression passed | 93.41% / 93.87% | 100.00% / 100.00% | B41 100.00% |
| Gap in lower bond at crossing<br>`document-crossing-bonds` | [B42](../tests/fixtures/chemdraw/experiments/02/saved/B42.cdxml) [PNG](../tests/fixtures/svg/reference/B42.png) · [C42](../tests/fixtures/chemdraw/experiments/02/saved/C42.cdxml) [PNG](../tests/fixtures/svg/reference/C42.png) | Regression passed | 95.75% / 95.95% | 100.00% / 100.00% | B42 100.00% |
| Reaction and upper frame edge<br>`document-molecule-reaction-integration` | [B43](../tests/fixtures/chemdraw/experiments/02/saved/B43.cdxml) [PNG](../tests/fixtures/svg/reference/B43.png) · [C43](../tests/fixtures/chemdraw/experiments/02/saved/C43.cdxml) [PNG](../tests/fixtures/svg/reference/C43.png) | Regression passed | 98.94% / 99.14% | 100.00% / 100.00% | B43 100.00% |
| Red labels and blue bonds across two sheets<br>`document-multipage-resource-references` | [B44](../tests/fixtures/chemdraw/experiments/02/saved/B44.cdxml) [PNG](../tests/fixtures/svg/reference/B44.png) · [C44](../tests/fixtures/chemdraw/experiments/02/saved/C44.cdxml) [PNG](../tests/fixtures/svg/reference/C44.png) | Regression passed | 96.30% / 96.26% | 100.00% / 100.00% | C44 100.00% |

## Specialist objects

<details>
<summary>View 5 ChemDraw reference PNGs</summary>

| `N45` | `N46` | `SDK` |
| --- | --- | --- |
| ![N45 · SRU bracket pair and n](../tests/fixtures/svg/reference/N45.png) | ![N46 · Two TLC lanes, spot heights and Rf labels](../tests/fixtures/svg/reference/N46.png) | ![SDK · Four equally spaced samples in the SDK spectrum probe](../tests/fixtures/svg/reference/SDK.png) |

| `N48` | `N49` |
| --- | --- |
| ![N48 · Single-substrate enzyme beside a pathway arrow](../tests/fixtures/svg/reference/N48.png) | ![N49 · Plasmid ring with a 54° hollow region arrow](../tests/fixtures/svg/reference/N49.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| SRU bracket pair and n<br>`advanced-polymer-brackets` | [N45](../tests/fixtures/chemdraw/experiments/03/collected/advanced-polymer-brackets.cdxml) [PNG](../tests/fixtures/svg/reference/N45.png) | Regression passed | 98.32% | 100.00% | N45 100.00% |
| Two TLC lanes, spot heights and Rf labels<br>`advanced-tlc-plate` | [N46](../tests/fixtures/chemdraw/experiments/03/collected/advanced-tlc-plate.cdxml) [PNG](../tests/fixtures/svg/reference/N46.png) | Regression passed | 97.29% | 100.00% | N46 100.00% |
| Four equally spaced samples in the SDK spectrum probe<br>`advanced-spectrum` | [SDK](../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml) [PNG](../tests/fixtures/svg/reference/SDK.png) | Regression passed | 95.52% | 100.00% | SDK 100.00% |
| Single-substrate enzyme beside a pathway arrow<br>`advanced-bio-shape-pathway` | [N48](../tests/fixtures/chemdraw/experiments/03/collected/advanced-bio-shape-pathway.cdxml) [PNG](../tests/fixtures/svg/reference/N48.png) | Regression passed | 97.83% | 100.00% | N48 100.00% |
| Receptor at the tip of the pathway arrow<br>`advanced-bio-receptor` | [N48](../tests/fixtures/chemdraw/experiments/03/collected/advanced-bio-shape-pathway.cdxml) [PNG](../tests/fixtures/svg/reference/N48.png) | Regression passed | 97.83% | 100.00% | N48 100.00% |
| Plasmid ring with a 54° hollow region arrow<br>`advanced-plasmid-map` | [N49](../tests/fixtures/chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml) [PNG](../tests/fixtures/svg/reference/N49.png) | Regression passed | 97.20% | 100.00% | N49 100.00% |
| M1 marker and leader at the top of the ring<br>`advanced-plasmid-marker` | [N49](../tests/fixtures/chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml) [PNG](../tests/fixtures/svg/reference/N49.png) | Regression passed | 97.20% | 100.00% | N49 100.00% |

## Energy diagrams

<details>
<summary>View 2 ChemDraw reference PNGs</summary>

Feng et al. · © 2026 The Authors · [CC BY 4.0 · Source and license](../tests/fixtures/literature/feng-2026/README.md)

| `FigS27` | `FigS31` |
| --- | --- |
| ![FigS27 · ColoredMolecularArea fill mask 104198](../tests/fixtures/literature/feng-2026/FigS27.png) | ![FigS31 · Blue path 82027 breaks under red 82173](../tests/fixtures/literature/feng-2026/FigS31.png) |

</details>

| Feature | Files | Status | Page exact F1 | Page 2 px F1 | Local 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| ColoredMolecularArea fill mask 104198<br>`energy-colored-area` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Transition-state ‡ 81927<br>`energy-double-dagger` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Arc direction of arrow 104219<br>`energy-arc` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Arrow 104212 replaces graphic 104137<br>`energy-superseded` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Inner double-bond stroke 3112, 2.43 pt offset<br>`energy-ring-spacing` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Three dashes on bond 81807 ending at Li<br>`energy-dashed-bond` | [FigS27](../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS27.png) | Regression passed | 95.92% | 100.00% | FigS27 100.00% |
| Blue path 82027 breaks under red 82173<br>`energy-crossing` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Dashed bond 85948 under bold double bond 85952<br>`energy-dashed-crossing` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Conjugated ring, inner stroke 86797<br>`energy-conjugation` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Dashed rounded frame 63929, lower edge<br>`energy-dashed-frame` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Dashed rounded frame 63929, left edge<br>`energy-dashed-frame-side` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Dashed rounded frame 63929, right edge<br>`energy-dashed-frame-right` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| Dashed rounded frame 63929, upper edge<br>`energy-dashed-frame-top` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |
| ΔG, kcal/mol and Greek labels<br>`energy-labels` | [FigS31](../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../tests/fixtures/literature/feng-2026/FigS31.png) | Regression passed | 97.17% | 100.00% | FigS31 100.00% |

<!-- svg-coverage:end -->

## Investigating differences

| ChemDraw PNG · N25 | CDXML-OM SVG |
| --- | --- |
| ![Reference for the two boron labels and their multicenter attachment](../tests/fixtures/svg/reference/N25.png) | ![Rendering of the two boron labels and their multicenter attachment](assets/render/N25.svg) |

In N25, the bond from H crosses the B–B bond. Zoom in between the two B labels to find the two small visible ends of bond 39. The [crossing experiment](zh-CN/experiment-03.md#n25-的渲染复核) tested this by hiding each bond in turn.

Before the fixes, 38 pages had 8,498 pixels outside tolerance, with 3,597 missed and 4,901 extra.
S27 accounted for 4,311 and S31 for 2,692. Remeasurement used the same PNGs, foreground algorithm
and tolerance. The [page and region tests](../tests/unit/tooling/test_svg_coverage.py) check the
individual counts because a page with one displaced pixel can still score 100.00% after rounding.

Inspect the positions and strokes in the comparison view,
then use these implementation and test entry points.

| Sample | First check | Code |
| --- | --- | --- |
| B22, C22 | Moving the nitrogen shortens the dative head. Its tip still clears the boron label and the shaft meets the notch. | [Dative tests](../tests/unit/svg/test_dative.py) |
| B03, B17, B18, B33 | Each hashed wedge has five tapered bars. Inspect the first at the junction and the last beside the terminal label. | [Wedge tests](../tests/unit/svg/test_hashes.py) |
| B26, C26 | Follow the quarter ellipses of the wavy bond from the first tangent to the last crest near OH. | [Wavy bond tests](../tests/unit/svg/test_chemistry.py) |
| B35, C35 | Inspect the upper corners of the rectangle on the 600 and 800 dpi grids. A vector export keeps the original rectangle. | [Rectangle and frame tests](../tests/unit/svg/test_raster_frame.py) |
| B10, B30, B41 | Check the subscript 2 and bold italic Sample, A and B across the arrow, and Level beside the rotated Tilt. | [Baseline tests](../tests/unit/svg/test_labels.py) |
| B36, C36 | Extrema on both paths set the crop. The B36 control straightens the first segment of curve 14629, preserving the top of the second segment and both stroke widths. | [Cubic bounds](../tests/unit/svg/test_curves.py) |
| B42, C42, S31 | At an oblique crossing, both cuts run parallel to the upper stroke. Both tracks of S31 bond 86797 stop together at N. | [Crossings](../tests/unit/svg/test_crossings.py) · [Diagram tests](../tests/unit/svg/test_energy_diagrams.py) |
| S27, S31 | Each arc ends at the notch in its head. Six joins in the two drawings are also checked against ChemDraw EPS coordinates. | [Arc tests](../tests/unit/svg/test_arcs.py) |
| S27, S31 | Follow the bonds approaching N and O. Each bold level 49941 and 82229 in S31 meets two oblique lines. Check the three vertices of each end face. | [Contacts](../tests/unit/svg/test_contacts.py) · [Junctions](../tests/unit/svg/test_junctions.py) |
| S31 | Arrow 87241 sets the left bound. At native size the axis and the left and right sides of frame 63929 have zero-based center columns 30, 104 and 930. The four straight sections have separate crops that exclude the corners. | [Automatic frame](../src/cdxml_om/svg/_frame.py) · [Diagram tests](../tests/unit/svg/test_energy_diagrams.py) |
| S27, S31 | S27 bond 81807 ends at Li after three dashes. The two visible parts of S31 bond 85948 share one pattern across a bold double bond. | [Bonds](../src/cdxml_om/svg/structure/bonds.py) · [Stroke tests](../tests/unit/svg/test_strokes.py) |
| A12, A13 | Bond 10 has four inner dashes. Its outer stroke is solid in A12 and has five dashes in A13. | [Bonds](../src/cdxml_om/svg/structure/bonds.py) · [Dash spacing](../src/cdxml_om/svg/_strokes.py) |
| H02 | Bond 10 combines `Display="Dash"` and `Display2="DottedHydrogen"` in a single row of rounded dots. | [Stroke tests](../tests/unit/svg/test_strokes.py) |
| E83 | Check both ends of the solid stroke to the right of the explicit H between HO and OH₂. Adding only `Display="Dash"` yields the D83 SVG. | [Hydrogen tests](../tests/unit/svg/test_hydrogen.py) |
| Manual molecules | The raised methyl radical dot leaves the right C–H bond visible. The bond below ¹³CH₂ approaches the C. The benzene tracks in the three-fragment drawing are 3.25 pt apart. | [Molecule geometry](../tests/unit/svg/test_manual_molecules.py) |
| N21, N45 | Check both dashed tracks at the left of the N21 ring. The top arm of the right bracket in N45 extends 1.678 pt inward. Reversing the endpoints flips it. | [Experiment 03](zh-CN/experiment-03.md) · [Graphic tests](../tests/unit/svg/test_graphics.py) |
| B08, C44 | Locate the oval on sheet 3 of B08 and the blue hexagon above the red Ring 6 caption on sheet 2 of C44. The color control changes only the six bonds. | [Sheet and color tests](../tests/unit/tooling/test_svg_coverage.py) |
| E82, D82 | Check charge placement and clearance at bond 7. Swapping solid and dashed display reproduces the other SVG in both directions. | [Ionic bonds](../tests/unit/svg/test_ionic.py) |
| N37 | The lower right cell starts at (253.77, 181.79). D has a local baseline at (39, 25.5). A separate crop tests the junction. | [Cell pages](../src/cdxml_om/svg/components/table.py) · [Table tests](../tests/unit/svg/test_tables.py) |
| N46 | Measure `Rf` from the origin toward the solvent front. Swapping the values moves the spots and updates the labels. | [TLC tests](../tests/unit/svg/test_tlc.py) |
| SDK | The four samples leave one bin clear at the right. The control swaps the middle two values. | [Spectrum tests](../tests/unit/svg/test_spectrum.py) |
| N48 | The enzyme and receptor have separate crops that exclude the arrow shaft. | [Outline tests](../tests/unit/svg/test_bioshape.py) |
| N49 | The lower right region runs from 250000 to 400000, 15% of the circumference. Check the M1 label and its leader separately. | [Ring and leader tests](../tests/unit/svg/test_plasmid.py) |
| E84, D84 | Bonds 9 and 10 each run from a B to the same H. E84 has two solid strokes. D84 has four dashes on each side. The space between the two B labels stays empty. | [Bonds](../src/cdxml_om/svg/structure/bonds.py) · [Endpoint and style tests](../tests/unit/svg/test_three_center.py) |
| N25 | Zoom in between the two B labels. Two separate triangles of bond 39 remain visible at the end of bond 48. Attachment 40 has no label. | [Crossing cuts](../src/cdxml_om/geometry/structure/crossings.py) · [Outline tests](../tests/unit/svg/test_crossings.py) |
| B09, B35, B43 | Check the top edge in B09 and B43 and the rectangle to the left of the ellipse in B35. Hiding the rectangle should clear each crop. | [Shapes](../src/cdxml_om/svg/graphics/shapes.py) · [Frame tests](../tests/unit/svg/test_raster_frame.py) |
| B29 | The shafts of equilibrium arrow 14638 are 3.9 pt apart. The lower left and upper right tips project 1.95 pt beyond their handles, to x = 118.05 and 206.95 pt. Zoom in on each head to check the flat inner edge and curved base. | [Equilibrium arrows](../src/cdxml_om/geometry/graphics/equilibrium.py) · [Geometry tests](../tests/unit/svg/test_equilibrium.py) |

## Sample boundaries

- The 60 [collection topics](zh-CN/chemdraw-manual-checklist.md) track the original tasks. Six
  additional rows distinguish bond and attachment representations. Two check the individual
  half heads in B29. Three isolate the N37 junction, N48 receptor and N49 marker. Fourteen describe details of
  [Feng et al. S27 and S31](../tests/fixtures/literature/feng-2026/README.md), including their CC BY 4.0
  previews. See the [fixture notes](../tests/fixtures/svg/README.md) for reference provenance.
- All 39 pairs from [experiment 02](zh-CN/experiment-02.md) have edit checks covering node positions,
  text, fonts, colors and images. B08/C08 span three print sheets and B44/C44 span two on a single
  logical page. Both pairs retain the full print layout, at 9524 × 414 and 4799 × 605 pixels respectively.
- [E84](zh-CN/experiment-02-probes.md) and [D84](zh-CN/experiment-03.md) each contain two explicit
  `Order="threecenter"` bonds. ChemDraw 25.5.0.5789 reports order 1 on import and omits the order
  when saving. The matrix compares the original inputs to PNGs exported before resaving.
  The verdict covers the appearance of these strokes. Chemical interpretation and preservation
  of the order by ChemDraw are separate questions.
- N25 independently tests bond 39 between two boron atoms and bond 48 from hydrogen to
  `MultiAttachment` node 40. E82 and D82 use the original `Order="ionic"` inputs and direct
  PNG exports before resaving. [E83](zh-CN/experiment-02-probes.md) also uses the original
  input. Its `Order="hydrogen"` alone produces a solid line. H02 tests the dotted
  `Display2="DottedHydrogen"` style.
- N23, N24 and N47 still lack manual exports. The spectrum row verifies the numeric series in
  the [SDK probe](../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml).
  N48 covers `1SubstrateEnzyme` and `Receptor`. Zero unsupported rows applies only to the listed behaviors.
- Reaction maps, annotations and object tags check visible content and suppression of metadata.
  Stereo labels come from the source. Chemical inference is outside the scope of these checks.

## Scoring

The [browser comparison](svg.md) and [batch measurement](../tools/svg_coverage/measure.js)
share the [foreground algorithm](../tools/svg_compare/metrics.js). The gallery, batch capture and negative
controls pass only the PNG dimensions to [`raster_size`](svg.md#dashes-and-dots-at-different-sizes).
The renderer derives the automatic frame and dash intervals from the drawing geometry and
target size. The comparison draws the SVG at native resolution, preserving its aspect ratio
without registering it against reference pixels. Each [negative control](../tools/svg_coverage/controls/)
edits an in-memory copy and sets `frame=result.bounds, padding=0` before rendering.
Changing an outer mark preserves the original grid for other objects, including their pen
widths and text baselines. Crop to each [fixed rectangle](../tools/svg_coverage/regions.py)
before matching. Pixel coordinates start at the upper left, including the left and top edges and
excluding the right and bottom edges. Exact F1 counts only coincident foreground. At two pixels,
the score is the harmonic mean of matches in each direction within that tolerance.

N37 and N46 have transparent corners but opaque white panels inside the drawing. Alpha alone
would count the panel as foreground even with every letter and spot removed. These two records
set `on_white` for the reference, SVG and control, measuring visible ink after compositing on
white. Other cases keep the foreground mode inferred from the top-left reference pixel.

The project currently uses a local F1 floor of 97%. A shape control must fall below 97% and lose at
least 10 percentage points. Its result is the altered local F1. The color check counts overlapping
foreground pixels where any RGB channel differs by more than 15. C12 reverts the red bond to blue.
C44 changes the blue hexagon to red. Both require zero differences in the original and a mismatch
at every overlapping pixel after recoloring, with unchanged foreground counts.
The `ColoredMolecularArea` row measures fill geometry and removes just 104198 in S27. These are
project criteria. Page scores, clean diagnostics and results for other regions cannot award a pass.

E84 and D84 use the same crop over both sloping strokes and the gap between the boron atoms.
It excludes all three letters. The E84 control hides bond 10 on the right. Making both D84
strokes solid produces an SVG byte-for-byte identical to E84. The [geometry tests](../tests/unit/svg/test_three_center.py)
also check all four endpoints against ChemDraw vector outlines.

The N25 crop excludes the two boron labels and bond 48. The visible triangles of bond 39
contain 3 and 22 foreground pixels in the reference. Of the 27 SVG foreground pixels,
23 coincide with the reference. Hiding only bond 39 leaves the crop empty in both ChemDraw and SVG. The
[outline tests](../tests/unit/svg/test_crossings.py) also check the vertices against ChemDraw
vector exports. Moving boron 36 one point right in C25 leaves a single triangle.

The original B29 crop covers the lower pair, with increased shaft spacing as its control.
Two smaller crops isolate the lower left and upper right heads, so matching shafts cannot mask
errors at the tips. Their control reduces only `ArrowheadWidth`. C29 changes the color of the
upper, ordinary arrow. Both drawings share the geometry checks. Local scores come from B29.

In S31, bold double bond 85952 hides most of the dashed crossing. The rectangle from
(4158, 2738) to (4178, 2754) isolates the exposed gap at its lower right. Clearing
`CrossingBonds` on 85948 leaves the bold bond intact and adds 31 pixels outside tolerance.
The [stroke tests](../tests/unit/svg/test_strokes.py) check the dash intervals and phase
separately. Another crop checks the oblique cut in blue 82027 beneath red 82173.

The S31 label crop targets the Δ in ΔG. Switching the first run of text 51027 from
Symbol to Arial turns Δ into D. The SVG text check covers `kcal/mol` and α, β, γ.
Those glyphs have no separate pixel measurements.

The legacy graphic 104137 in S27 shares its tip with replacement arrow 104212. The control
retains `SupersededBy` and removes only the replacement's head. The legacy head should stay
hidden. The structural check also verifies both object IDs.

The B31 crop includes the lower track of the double bond and the blank space below it.
The control adds 1 and 2 next to the reactant atoms in mapping order. The B38 and B39 controls
print the hidden `Ring A` and `ring6` strings inside the rings, preserving their strokes.
The C40 crop covers the right edge of the embedded image. Its control moves the image one point
left while keeping its bytes and the C40 frame fixed.

## Check and update

Run from the checkout. `check` regenerates SVGs and verifies the CDXML and SVG conditions, edits,
diagnostics, hashes of files and algorithms in the [measurements](../tests/fixtures/svg/measurements.json),
negative controls and both language versions of the tables. It reads saved pixel counts without a
browser or ChemDraw. A successful check means that the evidence is current. Known deviations stay visible.
SVG artwork hashes exclude only the verified CDXML-OM program credit. The browser
receives the complete SVG and downloads retain the credit.

```bash
python -m tools.svg_coverage check
python -m tools.svg_coverage report > svg-features.json
python -m tools.svg_coverage compare --controls B22 B33 B36 B42 FigS27 FigS31 -o build/svg-controls.html
python -m tools.svg_coverage compare E82 D82 N37 N46 SDK N48 N49 -o build/svg-components.html
python -m tools.svg_coverage compare E83 H02 mol-radical-methyl mol-isotope-13c N21 N45 B08 C08 B44 C44 -o build/svg-labels.html
python -m tools.svg_coverage compare E84 D84 N25 B29 C29 FigS31 A12 A13 H02 FigS27 -o build/svg-review.html
```

Open the HTML for side-by-side, slider and difference views. Omit the names to include every native
reference. Click a feature beside the local F1 label to focus both views on that region. Click again
to restore the full drawing. Region buttons show scores computed in the current browser. The scores
below the images always cover the page. The JSON report includes stable IDs, both XPath conditions,
file paths, diagnostics, page scores and regions. `page_summary` pools counts over distinct pages.
Each entry in `samples` lists raw counts and both scores under `page`. The `s` prefix in output
predicates denotes the SVG namespace.

With `--controls`, focus a region and choose **查看负对照** to see the deliberate defect at
the same location. Choose **恢复正常 SVG** to return. Downloads of altered SVGs have
`-negative-` in the filename and retain attribution in their description.

While changing the renderer, you can use `compare` and run a single structural check even if the
previous measurements are stale. Replace the feature ID in brackets as needed.

```bash
python -m pytest -q 'tests/unit/tooling/test_svg_coverage.py::test_svg_feature[energy-dashed-frame]'
```

For fresh pixel counts, prepare Playwright and Chromium separately. Initial installation may need a
network connection. Capture runs offline. Browser builds, platform and installed fonts can affect
results. Choose new output paths.

```bash
uv run --with playwright==1.61.0 python -m playwright install chromium
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure -o build/svg-candidate.json
python -m tools.svg_coverage report --measurements build/svg-candidate.json > svg-review.json
git diff --no-index tests/fixtures/svg/measurements.json build/svg-candidate.json
```

When adding a feature, specify both conditions in the [catalogue](../tools/svg_coverage/features/)
and register the [sample](../tools/svg_coverage/samples.py). For a regional check, specify a rectangle
and the defect to inject. Review the candidate, visual differences and [tests](../tests/unit/tooling/test_svg_coverage.py)
before replacing `tests/fixtures/svg/measurements.json`. Run `python -m tools.svg_coverage docs` to update
both tables, then `python -m tools.svg_coverage check`.
