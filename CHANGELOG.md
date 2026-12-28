# Changelog

## Unreleased

### API cleanup

- **Breaking changes.** Use `document.reaction_schemes` for navigation and
  `page.reaction_schemes` for editing. The `document.schemes` alias has been
  removed. Use enum members such as `RectangleStyle.FILLED` instead of raw
  strings for the [symbolic drawing fields](docs/compatibility.md#python-types-for-drawing-fields).
  Native CDXML spellings and numeric codes still round-trip.
- A single document ID registry owns lookup, reservations and batch creation.
  Remove the extra identity and scope interfaces and duplicate generated
  registries. Import public models and enums directly from `cdxml_om`.
- Use `owners` lists for all canonical properties in schema format 2.
  The comparison tool reads format 1 snapshots without editing them.
- Preserve native text runs when a grouping hint conflicts with their bold
  faces. Valid hints still distinguish paragraph and span styles.

### Transactions and layout

- Use `begin_nested()` inside a canvas or document transaction to create a
  savepoint. Releasing it keeps the edits private until the outer commit.
  Rolling it back restores pending fields, object identities and drawing plans.
- Solve independent placements and component fields together. Preserve
  authored margins when a preview temporarily expands a nested frame and
  retain cached results on unrelated pages and siblings.
- Infer a missing level start from endpoint positions. Swapping the XML
  order of a level's two bold bonds no longer reverses its route.
- Check the departing group ID and incoming references on ungrouping.
  References to promoted members stay valid. Raw changes to IDs and
  incoming links require `reindex()` before removing the target.

- Keep logical edits independent of private previews. Recompute from the
  first conflicting projection, preserve earlier drawings and request only
  the cross-page inputs needed for the selected drawing.
- Isolate an open transaction by thread and asyncio task, including captured
  handles and service views. Publish pending native geometry at commit and
  restore pending edits on rollback.
- Allocate document IDs, table-local IDs and draft reservations through one
  document registry.
  Keep level captions, bonds and addressable members bound through changes
  in page order. See the [read and commit regression suite](tests/unit/observation/README.md).
- Group canvas or document edits with `transaction()` or `begin()`.
  `flush()` solves the pending edits for inspection. `commit()` publishes
  the result and `rollback()` restores the original handles and pending edits.
- Keep earlier `Drawing` results readable across edits and rollbacks.
  Local gestures can now retain previous revisions without copying the XML
  tree, recreating the native indexes or expanding passive descendants.
- Preserve independent requests when another implicit edit fails. Update
  crossing references after hiding, showing or reconnecting a bond. Reuse
  unaffected dependency indexes after local ID changes.
- Recover signed shaft angles, page and crop settings, attached labels,
  isotope edits and modified abbreviation definitions in fresh drawings.
  Apply component dependencies to specific targets and order reads of
  fields, members and relationships. Add [63 acceptance cases](tests/unit/unification/README.md).

### Canvas drawing

- New molecules, reactions and contracted sequences use automatic cleanup.
  Pass `clean_up=False` to keep an input pose. Opening CDXML preserves the
  supplied layout until an explicit cleanup command changes it.
- Restore editable reaction steps after ChemDraw moves their scheme or
  omits plus-sign references. Preserve residue order and dictionary names
  when ChemDraw expands contracted DNA, RNA and peptide labels.
- Preserve stereo and coordination evidence during projection. Keep ambiguous
  assignments unresolved, allow explicit metal hydrogens on request and
  leave space for dative arrows and stacked atom labels.
- Compare all three [native cleanup commands](docs/stylesheets.md#comparison-with-native-chemdraw-cleanup)
  on 36 drawings in ChemDraw 25.5. Check repeated saves independently of ID
  renumbering and distinguish text rounding from changes to atom positions.
- Record the CDXML-OM version in CDXML and SVG [program credits](docs/compatibility.md#program-credits-on-export).
  Preserve an existing creating program on canvas import. Native documents can
  opt in to the same edit with `doc.mark_generator()`.
- Start a drawing with [`Canvas.from_file("journal.cds")`](docs/stylesheets.md).
  Read an immutable `StyleSheet` from binary ChemDraw stationery or CDXML and
  reuse it with `Canvas(stylesheet=sheet)`. Support fractional bond spacing and
  chain angles and write fixed spacing with the ChemDraw sign convention.
- Keep newly drawn captions literal so reaction separators preserve atomic charges
  and radical states when opened in ChemDraw.
- Draw terminal hydrogens and ionic charges on the side away from the bond,
  including reversed coordination arrows. Retain the source formula and charge.
- Preserve isotope masses and original RDKit map numbers through native ID
  changes. Read them through `atom.isotope` and `atom.atom_map`. Use
  [`flatten_reactions=True`](docs/stylesheets.md#isotopes-and-atom-mapping)
  for a CDXML copy that ChemDraw can resave with page-level reaction steps.
- Verify isotopic InChI records on write-back. Preserve explicit zero mass
  shifts and mixed hydrogen isotopes when the complete identifier can be
  recovered. Reject ambiguous conversions before modifying the canvas.
- Install the optional `rdkit` extra to create editable molecules and reactions
  from RDKit objects, SMILES, MOL blocks, InChI and RXN blocks. Export grouped
  reaction steps with participant references and atom maps. The
  [drawing example](examples/rdkit_drawing/draw.py) runs with two styles.
- Draw crossed double bonds for unspecified stereochemistry. Use the actual
  stroke paths when clipping a third bond underneath them.
- Recover local stroke widths, ellipse axes, label offsets and per-span
  sizes from imported documents. Place atom labels with `label_offset` and
  `label_size`, edit `stroke_width` and `filled`, or pin an equilibrium label
  with `at=`. Preserve asymmetric levels, shared
  bond endpoints and manual styling on the next edit.
- Solve related target fields together. A rectangle resize, both ends of a
  level and all visible runs of a resized caption each take one component
  solve. New independent marks and palette entries reuse unaffected geometry.
- Add 31 regressions for [continuation](tests/unit/canvas/test_native_continuation.py),
  [projection boundaries](tests/unit/canvas/test_projection_boundaries.py) and
  [independent reads](tests/unit/geometry/test_read_isolation.py). Protect
  references to the contents of a chemical abbreviation on substitution.
- Declare recognition, creation, control dependencies and ownership together
  for each [logical component](docs/architecture.md#mapping-logical-items-to-components).
  New and imported pages now share the same commit and rollback path.
- Preserve authored molecule identity, drawing order, local frames and
  explicit level attachments across previews and file round trips.
  Atom substitutions use the same chemical fields as initial placement.
  Mixed Unicode and Symbol runs retain neighboring styles and extensions.
- Add [17 editing contracts](tests/unit/canvas/test_editing_contracts.py)
  and compare the S31 redraw before and after intermediate previews.
- Open CDXML with `Canvas.from_file()`, `from_string()` or `from_document()`.
  Use `find()` and `Level.attach()` to edit an [existing figure](examples/feng_s31/edit.py).
  `last_layout` reports the work submitted by the latest request.
- Draw on blank pages with [`cdxml_om.canvas`](docs/canvas.md). Positions start
  in the upper left and default to centimetres. Changing units preserves physical size.
  A single layout serves CDXML and SVG, and `to_document()` returns an editable OM.
- [Rebuild Feng et al. Figure S31](examples/feng_s31/README.md) using only the
  drawing API. Verify connectivity and check the result against the ChemDraw PNG.

### Geometry editing

- Apply rotation, scaling and translation in one `geometry.transform()` gesture.
  Retain fractional angles on captions and full precision on rectangle
  corners across previews and reloads.
- Limit group gestures to the group's vertices with
  `doc.geometry(group, include_external_vertices=False)`. Preserve the
  default behaviour for direct selections of bonds and colored areas.
- Separate cross-page reference validation from geometry dependencies and
  preserve precise operation order when merging would change a coordinate.

- Refresh joint selection bounds after text changes and select the correct
  handles after graphic type changes. Reuse unaffected drawing plans,
  including nested table cells, and combine independent control writes
  when the result and failure behavior are unchanged.
- Synchronize live XML obtained from the registry before handing it out.
  Follow level caption references through ID changes and protect their
  missing targets from automatic ID allocation.
- Resolve independent control reads through their own writer history and reuse
  the values when laying out shared labels or bounds. Track potential bond
  crossings in the shared molecular network.
- Isolate trial measurements from late cache writes. Check target positions
  against final projected bounds and prevent reuse of a stale layout version
  after rollback of an earlier edit.
- [Group and transform components](docs/geometry.md) through `obj.geometry` or
  `doc.geometry(*items)`. Set positions, endpoints and curve points in a
  shared coordinate system, including across cells of the same table.
  The document retains ordered gestures until a dependent geometry read,
  validation or export. `doc.layout_pending` and `doc.geometry_version` expose
  that state. Queries, SVG and CDXML use the same solved values.
- Groups and fragments retain local coordinates and parent transforms.
  `local_space` and `parent_space` capture rotation and scale as well as the
  origin. CDXML exports expand the result into the format's native fields.
- With automatic layout, a new group establishes its origin at creation.
  Imported groups and fragments establish their axes on the first local
  read, local write, rotation or scale. Moving a child preserves that origin.
  Rotation and scaling still use the current anchor by default.
  Use `set_local_origin()` to move the reference without moving the drawing.
  Choosing an origin or handing established axes off to writable XML now
  changes `geometry_version`.
- Save a group with `doc.group(*items)` and promote its members with
  `doc.ungroup(group)`. Members keep their identities, IDs and references.
- **Python API change.** Use `node.node_geometry` and the creation argument
  `node_geometry=` for the atom's configuration. `node.geometry` now returns
  `GeometryEditor`. The CDXML attribute remains `Geometry`.

### Automatic layout

- Layout internals now live in four [subpackages](docs/architecture.md#layout-modules).
  The public imports from `cdxml_om.layout` are unchanged. Code importing
  implementation modules directly may need to update those paths.
- [Selection and frame regressions](tests/unit/geometry/test_selection_constraints.py)
  cover a tracked caption moving twice, loss of manual margins after a whole
  group movement and incorrect positioning with stationary captions.
  A position that cannot be reached now raises `MutationError` at resolution
  and rolls back dependent edits.
- [109 regression checks](tests/unit/geometry/test_geometry_contract.py)
  cover read order, multi-selection positions, rollback and saved margins on
  S27 and S31. Hidden and empty containers keep their original corners through
  repeated turns. Unreachable positions roll back the dependent commands.
- A point query can follow only its writers, even within one connected
  molecule. Independent groups can project a single child through a parent
  translation, rotation or uniform scale. A local edit can reuse the chemical topology and update only
  the affected marks and frame edges. Changing a bond color leaves pending
  geometry edits alone.
- Layout follows connected edits, so reading an unrelated page can leave
  `doc.layout_pending` true. Local movements and pen changes can reuse
  unaffected parts of a page's molecular graph. `doc.clear_geometry_cache()`
  discards calculated placements and output copies while retaining edits.
- [Regression checks](tests/unit/geometry/test_edit_invariants.py) cover
  diagnostics for hidden and replaced objects, rotated tracking offsets,
  shared vertices of colored molecular areas and plasmid region line types
  that change the automatic crop.
- The document caches page geometry and molecular graphs for repeated reads.
  Writable XML handles synchronize pending placements and suspend deferred
  layout until `doc.reindex()`. See [XML fidelity](docs/xml-fidelity.md).
- Curve heads, atom margins and molecular area references update enclosing
  frames. Relative captions follow group, fragment, text and TLC spot anchors.
  Spatial-only atoms use X and Y for drawing. Moving them supplies a 2D
  position and preserves depth.
- Rotated embedded images update the automatic viewport. Tracking captions follow endpoint,
  bracket and table edits, and moving a caption updates its active offset.
- Setting either end of a bond uses the same position mapping as its atom,
  including atoms that initially have only three-dimensional coordinates.
  See [the layout guide](docs/layout.md) for the distinction between a
  placement through `geometry` and a direct assignment to `position`.

- **Editing behavior change.** Typed edits now update dependent placements
  in the same transaction. Set `doc.auto_layout = False` before a patch that
  must change only the supplied fields. Reading and exporting stay read-only.
- Measure positioned fragments and text with `cdxml_om.layout`. The
  [layout guide](docs/layout.md) covers the supported edits and 78 direct
  replays of 39 controlled operations against ChemDraw references.
- Inspect saved coordinates with `cdxml_om.geometry.coordinates_of(obj)` and
  use `cdxml_om.geometry.resolve_page(page)` for effective positions, sources,
  connections and diagnostics. Layout and SVG share visibility, inherited
  styles and a molecular graph per page or table cell. Group-owned bonds
  contribute to the group even when they connect different fragments.
- Preserve small frame offsets when resizing. Follow labels through a save,
  reload and subsequent edit. The [496 movements](tests/roundtrip/test_layout_movements.py)
  and [3,381 independent edits](tests/roundtrip/test_layout_sweep.py) check
  persistence, inverse assignments and viewport clipping separately from
  native PNG comparisons.
- Reflow attached captions and box-positioned text. Respect visible image
  replacements and fit short single bonds within inherited label margins.
  A bond with no drawable length still produces a diagnostic.
- **Low-level layout API change.** `Layout.graph(fragment)` now includes
  the entire logical sheet. Use `measure_fragment(fragment)` to measure
  just that fragment. `Layout` and `Reflow.__call__` no longer take the
  session-specific `tag_origin` callback. `TagOrigin.matches` was removed.
- Edit an element and its hydrogen count with `doc.update_atom()` in one
  transaction. With layout enabled, a matching automatic label follows the
  edit. An ambiguous explicit label makes the combined operation fail safely.

### Typed drawing fields

- Start an in-memory drawing with `CDXMLDocument.new()` and `doc.pages.create()`.
  Render live object references and edits directly. Check field presence with
  `node.is_explicit(Node.element)` before applying defaults.
- **Python API change.** Supply numbers, booleans and bytes for 22 attribute
  names previously exposed as strings. This affects 54 owner fields.
  See the [field migration table](docs/compatibility.md#python-types-for-drawing-fields).
  Unedited CDXML attributes retain their original spelling.
- Read symbolic values as `LineHeightMode`, `EnhancedStereoGroup`,
  `RectangleStyle` and `OvalStyle`. Numeric codes remain integers.
- Read and write numeric `Spectrum.samples` alongside the original `Spectrum.data`.
  Read numeric tags with `tag.numeric_value`. Expose `CDXMLRoot.show_prime_labels`
  and typed positioning fields on `PlasmidMarker`.

### SVG rendering

- Export one CDXML page with `document.to_svg()` or `python -m cdxml_om.svg`.
  Use `cdxml_om.svg.render_page` for bounds and diagnostics. See the
  [SVG guide](docs/svg.md) for supported drawing features and the offline
  comparison tool.
- Check the [SVG feature matrix](docs/svg-coverage.md) with
  `python -m tools.svg_coverage check`. The repository includes native PNGs,
  page and region measurements, and negative controls for all 85 listed features.
- Complete native comparisons for all 107 matrix inputs. The 18 new PNGs
  cover the 11 manual molecules, both multi-sheet pairs, N21, N45 and E83.
  All 16 newly compared features have local negative controls.
- Add the remaining 35 local controls. Reuse a previous render's pixel grid
  with `frame=result.bounds, padding=0` and the same `raster_size` in Python.
  Use `python -m tools.svg_coverage compare --controls B22 FigS31 -o build/controls.html`
  to toggle deliberate defects in the offline gallery.
- Correct bond junctions, label clearances, mixed-width crossing gaps, wavy
  bonds, short arcs and frame corners. The same 107 native references now
  have zero foreground pixels beyond the two-pixel tolerance, down from 8,498.
  The matrix reports exact F1 alongside the tolerant score and counts each
  reference once in `page_summary`.
- Fit dative and curved reaction heads to the available stroke. Draw tapered
  wedge bars, cut oblique crossings parallel to the upper stroke and align
  parallel bonds at labels. Use cubic extrema for the frame and adjust selected
  Arial caption runs on the 600 dpi export grid.
- Honor the display of `Order="hydrogen"` independently of the stored order.
  Align terminal OH and OH₂ labels, raise chemical radical dots and keep
  bonds clear of scripts. Correct spacing on short multiple bonds, the
  size of circled charges and the arms of square brackets.
- Fit dashed bonds to clipped endpoints, keep their phase across crossings,
  and honor ChemDraw's secondary `DottedHydrogen` display. Pass `raster_size`
  or `--raster-size WIDTH HEIGHT` to match fixed dash and dot spacing to a
  target pixel grid. The comparison tools use each PNG's dimensions.
- Match exposed graphic margins and stroke widths to the output grid when
  using `raster_size` and the automatic frame. This aligns both sides of
  the S31 rounded rectangle. The matrix checks all four straight edges.
- Align the tips, inner edges and curved bases of straight equilibrium
  arrows with ChemDraw. Handle unequal shaft lengths and dashed shafts.
  The matrix checks the B29 pair and each half head separately.
- Keep visible parts of solid and bold single bonds at the ends of crossing
  strokes. The N25 regression checks both triangles of bond 39 between the
  boron labels at a `MultiAttachment` point.
- Render explicit `Order="threecenter"` bonds using their endpoints and
  display settings. Preserve the order on the SVG group. The E84 and D84
  regressions check the solid and dashed B–H strokes independently.
- Center unboxed, single-letter element labels on their atoms. For single-page
  inputs without document bounds, the automatic frame can recognize a native
  content crop from the requested pixel dimensions.
- Render explicit ionic bonds and ion labels, clipped table pages, TLC plates,
  numeric spectrum traces, two pathway shapes and circular plasmid maps.
  The [matrix](docs/svg-coverage.md) checks ten regions against seven additional
  native exports. Use `--on-white` with `tools.svg_compare` to exclude opaque
  white panels from foreground scores.

### Document editing and validation

- Snapshot each batch row at yield time, including reused coordinate and
  reference lists. Restore XML, ID reservations and indexes after interrupted
  edits. Keep mixed text and CDATA intact during removal and rollback.
- Reject wrappers from other documents. Reuse table-local font ID reservations
  across typed edits. Check legacy encodings before opening the output file.
- Check assignment types separately from read types. Coordinates and reference
  sequences now retain the correct read type after assignment.

- [Create a batch](docs/user-guide.md#create-a-batch) with `create_many()` on
  a child collection. Field writes, ID changes, resource updates and subtree
  edits now share rollback handling. Repeated appends reuse content-model state.
- Filter `find()` by tag before wrapping generated objects. Invalidate affected
  collections selectively. Index font IDs, color positions and resource users.
- Use `cdxml_om.creation` records to type inputs. Static checks now flag writes
  to document IDs, creation through global navigation views and invalid creation
  arguments. Reacquire objects and child collections after retagging raw XML.
- Preserve `xml-stylesheet` processing instructions on Unicode input.

- Separate field access, tree edits, object references and table resources behind
  `CDXMLDocument`. The registry holds weak references to model instances.
  Indexed collection access wraps only the requested members.
- After raw structural edits, call `reindex()` before reading collections or
  continuing to edit. Validation scans the current XML with its own indexes.
- [Move colors, renumber fonts and delete unused rows](docs/user-guide.md#fonts-and-colors)
  with `move_color()`, `rename_font_id()` and `delete_resource()`. These operations
  maintain explicit resource links declared in the schema. Direct `font.id`
  assignment also updates links. Low-level collection removal skips protection.
- Prevent new resources from capturing dangling links. Preserve default colors
  when creating the first table and protect modeled descendants on row deletion.
- Ambiguous root tables consistently raise `ResourceResolutionError`, which
  now derives from `ReferenceResolutionError`.

### Schema compiler

- Check codec support, ID storage and reference targets before generation.
  Generate models and creation records in matching domain modules. Keep public
  imports through `cdxml_om` and `cdxml_om.creation`.
- [Compare wheel declarations](docs/schema-maintenance.md#compare-two-wheels)
  offline to review API changes introduced by the generator or runtime.

- Generate creation signatures and check reserved model names and shared
  resource selectors. Report creation type changes in the schema API diff.
- Split validation rules and feature evidence processing into separate modules.
  Parse each test source once per catalog load.

- Run Ruff twice per build across the whole package. Unchanged files keep
  their timestamps, and the compiler checks all cleanup candidates before
  writing. Model generation and API comparison now share field type resolution.
- Show source IDs and locators directly in generated metadata with
  `cite(source_id, locator)`. This replaces the private per-source modules
  and their hashed constants. The `.provenance` records are unchanged.

### M3 · Native ChemDraw corpus

- Recognize both `ColoredMolecularArea` and the DTD's `coloredmoleculararea`.
  Index `BasisObjects` for ID updates and deletion protection. New areas use
  the mixed-case spelling because ChemDraw 25.5 drops lowercase areas on save.
  Existing tags keep their spelling unless you call
  [`doc.normalize_chemdraw_tags()`](docs/compatibility.md#colored-molecular-areas).
- Test two large [published reaction diagrams](tests/fixtures/literature/feng-2026/README.md)
  offline. Cover nested fragments, reference updates and edits to energy
  labels and curved arrows. These CC BY 4.0 fixtures are separate from
  the paired ChemDraw records.
- Add 39 machine-authored ChemDraw exports and 78 separate save/reopen
  records. [Experiment 03](docs/zh-CN/experiment-03.md) adds 7 more exports and
  14 paired records. The 59 sources include two pinned RDKit specimens.
  The first 20 checklist cases passed both scenarios.
- Support fractional `AngularSize` values while preserving integer readings.
  ChemDraw can store different angles on an arrow and its legacy graphic.
- Expose `Group.bonds` and `BondDisplay.DOTTED_HYDROGEN`. A water dimer
  control verifies the display token and CDX value 19 separately from bond order.
- Support filled, rounded and dashed rectangle styles, including
  `RectangleType="RoundEdge Dashed"`, `OvalType="Circle"` and `PlasmidMarker.arrows` as observed in
  ChemDraw. The acquisition review flags atom labels inside tables, existing
  output for blocked tasks and multi-attachment representations.
- `Node.bond_ordering` now resolves to `tuple[Bond | None, ...]`. Preserve
  zero slots when writing. `EnhancedStereoGroup` represents the XML
  values `"Absolute"`, `"And"` and `"Or"` without assigning new numeric meanings.
- Extend the candidate tool to cover nested nodes, captions, font and color
  references and embedded images. See [the results](docs/zh-CN/experiment-02.md).
- Replay [60 probes and 23 variants](docs/zh-CN/experiment-02-probes.md)
  separately from corpus verification. Flag lost bond orders and display
  styles even if the application emits no chemical warning.

### M2 · ChemDraw 25.5 save and reopen

- Add [paired evidence](docs/chemdraw-corpus.md) for 13 fixtures, including
  two failed runs for `mol1`. Cover all 86 saved documents in regression tests.
- Preserve `CaptionLineHeight="variable"` on text and root elements,
  `RectangleType="Plain"` and `OvalType=""` on graphics. Check for integers
  before arithmetic and use `is None` for absence.

### M1 · Migration from the prototype at `5c6671d`

- **Breaking API changes.** Update 30 collection names, six fields and
  `BioShapeType.IMMUNOGLOBIN`. See the [current names](docs/api-naming.md)
  or [中文命名指南](docs/zh-CN/api-naming.md). XML spellings are unchanged.
- Replace direct document ID assignment with `document.rename_id(obj, new_id)`.
  Use `document.delete(obj)` for reference checks and `document.reindex()`
  after raw XML edits to structure, IDs or references.
- Handle `"auto"` line heights, symbolic `Represent.attribute_id` values and
  nullable `Bond` slots in `Bond.bond_circular_ordering`. Numeric line heights
  and legacy integer property codes remain supported.
- Child insertion and validation use all 53 recursive content models.
  Check known child order, alternatives and significant text. Validation issues
  now include categories and support informational findings.
- Added 62 resolved font and color properties alongside the numeric fields,
  resource helpers, persistent ID and inbound reference indexes, and a
  [13-file corpus](docs/chemdraw-corpus.md) with structural round-trip tests.
- Locked dependencies to public PyPI with the same versions and file hashes.
  CI and release builds check the corpus and tutorial outputs. Distribution
  archives exclude the DTD, fixtures and development tools.

### Initial prototype

- Established a pinned-source static model for all 53 declarations, 762 DTD
  owner/attribute pairs, two PCDATA features, and a separately measured set of
  23 SDK extension pairs. Source-bound feature evidence covers typed reads,
  writes, mutations, and serialize/reload behavior; see the feature-support
  guide for exact denominators and limits.
- Added the immutable canonical schema IR, deterministic semantic code
  generation, generated metadata modules, and source/schema hash lock.
- Added a secure retained-`lxml` runtime with lazy typed fields, stable wrapper
  identity, scoped IDs, references, live child collections, atomic typed
  mutation, structured schema validation, and unknown-content preservation.
- Added source-reviewed value codecs for coordinates, geometry, enums, lists,
  references, mixed text, and context-dependent object tags. These mappings do
  not imply complete DTD content-model validation or chemical interpretation.
- Added offline DTD/SDK candidate ingestion, source provenance, compatibility
  guidance, bilingual documentation, and executable notebooks.
- Added strict Ruff, Pyright, and mypy checks; package verification; CI checks;
  and a tag-based release workflow. These are repository configurations, not
  evidence that a remote release has run.
- User-reported manual observations: six current sample files opened and
  rendered normally in Windows ChemDraw Professional 25.5.0.5789; an earlier
  curve payload produced “vector too long”. The replacement curve is pending
  retest. No screenshots or independent application-verification artifact
  were supplied; see the [manual sample log](examples/render_samples/README.md).
