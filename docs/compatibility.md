# Compatibility and preservation

English | [简体中文](zh-CN/compatibility.md)

Choose the check that matches your output. A file can preserve unknown XML
while a strict SVG export reports an unsupported object.

| Goal | Check |
| --- | --- |
| Preserve an existing document | [XML fidelity](xml-fidelity.md) and `CDXMLDocument.from_file`. Use [Canvas](canvas.md) to edit recognized objects while retaining the underlying drawing. |
| Move a grouped reaction to ChemDraw | Keep the grouped working file. Make a [flat exchange copy](chemistry.md#isotopes-and-atom-mapping) for the resave. |
| Read back a metal center | See [coordination recovery](stereochemistry.md). Some arrangements need annotations or explicit H for an unambiguous result. |
| Compare what is visible | Use the [SVG matrix](svg-coverage.md) and [cleanup records](cleanup.md). Compare the drawing separately from source IDs. Verify that references still resolve to the intended objects. |

## Document parsing and editing

The parser accepts local files, Unicode strings, and XML byte strings whose
declared encoding is handled by libxml2. It disables external entity
resolution, DTD loading, and network access. Internal DTD declarations and
unexpanded entity references remain in the retained tree. Malformed XML and a
root other than exactly `CDXML` raise `ParseError`; malformed known field
values and unresolved references are deferred until typed access or explicit
validation.

Known XML tags are matched exactly, including namespaces. The generated
runtime covers all 53 declarations in the pinned DTD, including a typed
`CDXMLRoot`; the handwritten `CDXMLDocument` remains the document-level facade.
Parent-scoped collections are live and support typed creation/removal.
Document-level `.groups`, `.texts`, `.graphics`, `.arrows`, and
`.reaction_schemes` collections are navigational; creation requires a valid
parent collection.
Twenty documented SDK XML attributes not declared in the DTD and three
case-variant Curve spellings are handled as a separate extension set. Unknown
tags and attributes remain navigable through generic `CDXMLElement` wrappers.

Object-ID lookup includes only generated `document`-scoped objects. Duplicate
document IDs fail lookup and reference resolution rather than choosing a
target. `document.get(id)` and `document.references_to(obj)` use persistent
indexes; typed ID/reference changes and typed child creation/removal synchronize
them. Font IDs are `local` to each FontTable and are not returned by
`document.get(Font, id)`; color rows and text runs have `none` ID scope. Root
FontTable/ColorTable IDs, font IDs, and unknown-tag `id` attributes are not
treated as lookup targets. The [document registry](architecture.md#numbering-and-references)
reserves opaque object numbers and unresolved references as well as known
document IDs. Font IDs have a separate scope per table. A typed edit uses the
indexes to allocate IDs. After writable XML has been exposed the registry can
also scan the tree for new numbers and incoming references. A lookup does
not reserve a number. Call `document.reindex()` after making raw changes,
before further editing.

Font and color links have generated resolved sibling properties while keeping
their raw integer/index fields available. For example, `TextRun.font_id` stays
an integer and `TextRun.font_resource` resolves it against the unique root
FontTable using FontTable-local IDs. A missing, duplicate, or ambiguous table
entry raises `ResourceResolutionError`, a subclass of `ReferenceResolutionError`.
Catch the more specific exception first to examine `reason`, `property_id` and
`resource_value`. Document object lookup excludes font IDs. Color resource properties such as `TextRun.color_resource` resolve
indexes 0 and 1 to `BuiltinColor.BLACK` and `BuiltinColor.WHITE`, then map
indexes from 2 to rows in the unique root ColorTable. Without a table, indexes
2 and 3 resolve to the sourced default white and black values. Multiple root
tables make non-reserved links ambiguous.

`document.fonts` and `document.colors` expose the rows from a unique root table.
`get_or_create_font()` and `get_or_create_color()` reuse exact plain resource
rows and retain rows with unknown attributes or nested content as distinct.
When a color helper creates the first ColorTable, it first writes white and
black rows at indexes 2 and 3 so pre-existing default-index links keep their
meaning. Assigning a resolved resource updates the raw integer/index field;
assigning `None` clears it. These helpers do not normalize or discard vendor
resource data.

Document-scoped IDs are read-only through normal field assignment. Use
`document.rename_id(obj, new_id)` to prevalidate and atomically update the ID
and every indexed inbound reference; `update_references=False` is an explicit
escape hatch that leaves those references dangling. `document.delete(obj)`
refuses removal when references from outside the removed subtree still target
it, and raises `ObjectDeletionError` with the target ID and structured
references. References wholly inside the deleted subtree disappear with it.
`document.delete()` accepts document-scoped objects only.

Table rows have separate [editing methods](user-guide.md#fonts-and-colors).
`rename_font_id()` rejects reserved IDs and IDs that would capture a dangling
font link. `move_color()` takes an absolute CDXML index starting at 2.
`delete_resource()` refuses to remove a referenced font or color, the last row
or an entire table. Color moves and deletions update the affected indexes.
The library checks explicit resource attributes declared in the schema before
writing and leaves unknown attributes untouched. Direct `font.id` assignment
updates the same links as `rename_font_id()`. Low-level collection removal
and raw XML edits bypass link updates. A modeled descendant inside a row
also prevents safe removal when an external object references it.

Automatic font allocation skips IDs named by dangling links. Inserting a
color that would capture a dangling positional link raises `MutationError`.
If a document without a table uses index 2 or 3, direct table creation also
materializes the default white and black rows. See [batch creation](user-guide.md#create-a-batch)
for ordering and rollback across multiple rows.

ReactionStep `reactants`, `products`, and `arrows` use whitespace-separated
document-ID arrays. Their typed values are tuples of modeled `CDXMLElement`
wrappers; references may target any modeled document object, including legacy
arrows represented as `<graphic>`. Raw IDs remain available when a target is
dangling or ambiguous. Reassigning a list validates all references before
changing XML. `document.rename_id` updates references explicitly, while
`document.delete` refuses external references; low-level collection removal
does not cascade reference edits.

Several XML values retain source-specific lexical forms. The historical
`Represent.attribute_id` field reads symbolic property names such as `Charge`
as strings and numeric legacy values as integers; symbolic names are not
normalized. Line heights, rectangle and oval styles, and enhanced stereo groups
accept integers and [named members](#python-types-for-drawing-fields). `AngularSize` retains integer
readings and accepts finite fractional degrees. The legacy graphic and its
replacement arrow can have different angles.
[Experiment 03](zh-CN/experiment-03.md) documents two extensions to the pinned
DTD. A `plasmidmarker` may contain an `arrow`. A `group` may contain a `b`
linking two fragments. The water control maps `Display2="DottedHydrogen"`
to `BondDisplay.DOTTED_HYDROGEN`. This display style leaves the bond order unchanged.

For `Node.bond_ordering` and `Bond.bond_circular_ordering`, each nonzero slot
resolves to a `Bond` and each zero slot resolves to `None`; the tuple keeps the
original slot order. Zero is a placeholder only in these two fields.
Ordinary document references can still target object ID `0`, and reverse
reference lookup, rename, deletion, and ID allocation treat those references
normally.

Text `<s>` runs expose character data as `.content` and formatting values as
typed fields. Reads preserve the original run content and CDATA representation
because they do not rewrite the DOM. Replacing content changes that run's
character data; replacement is rejected if the run contains child nodes,
avoiding deletion of opaque mixed content. Unknown attributes and formatting
on other runs remain intact. `Text.plain_text` concatenates descendant run
content for convenience.

`spectrum.data` exposes the raw lexical character data directly owned by the
`spectrum` element: its `.text` plus direct child tails. Text nested inside
`objecttag`, `annotation`, or another child is not treated as spectrum data;
comments, processing-instruction text, and unexpanded entity references are
not interpreted as samples. Setting `.data` changes only those direct
character-data segments while retaining child wrappers and order (and setting
the direct segments clears their previous child tails). Use `spectrum.samples`
to read whitespace-separated finite numbers as a tuple. Create a series with
`data=(400, 0.2, 500, 0.5)` or assign to `samples`. The four numbers in the
[numeric probe](../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml)
give four samples. For other encodings `data` stays readable, while unsupported
`samples` raise `CodecError`. Neither accessor expands or fetches external entities.

Curve's DTD spellings `ArrowheadType`, `ArrowheadHead`, and `ArrowheadTail`
remain canonical. The SDK's case variants `ArrowHeadType`, `ArrowHeadHead`,
and `ArrowHeadTail` are accepted aliases. Reads and edits preserve the spelling
already present; if both spellings for a field occur, typed access and
validation report a conflict instead of silently discarding one.

Serialization uses the complete retained lxml tree, preserving XML structure,
document-level processing instructions/comments, CDATA boundaries, internal
DTD/entity references, and unknown content. It is not byte-identical: lxml may
normalize quoting, declaration details, or other lexical forms. Raw edits
through `raw_element` remain in the serialized tree and are visible to
validation, but bypass typed checks and index synchronization. After raw edits
to tree structure, tags, IDs or reference attributes, call `document.reindex()`
before collection reads, indexed lookups, link resolution or further editing.
Reacquire wrappers whose tags now select a different model. Reindexing retains IDs the allocator observed earlier in the
document lifetime; IDs introduced and removed entirely between reindexes cannot
be tracked.

`document.validate()` reports known field/value errors, required values,
document- and table-scoped duplicate IDs, typed object and resource references,
known parent/child constraints, child cardinality, and full ordered matching of
source-known direct children against each modeled DTD content tree. Findings carry a
`category` (`schema`, `structure`, `references`, `resources`, or `document`)
and a `severity` (`error`, `warning`, or `info`); validation does not repair the
tree. Minimum cardinality is reported by
validation rather than enforced by mutation, so callers can create an
intermediate invalid tree by removing a required child and repair it later. If
a generated element is beneath an unmodeled parent envelope, validation emits a
warning instead of claiming that the source-valid route is illegal. Content
matching ignores undeclared extension elements, namespace extensions, comments,
and processing instructions so opaque content stays preserved; significant
direct text participates as `#PCDATA`. Validation is not complete XML DTD
validation, chemical validation, or an application interoperability guarantee.

The canonical definitions are based on the pinned Revvity DTD and archived
CambridgeSoft SDK documentation. The [59 source files](chemdraw-corpus.md)
include two pinned RDKit samples, 11 contributor exports, 39 documents
created through the native Windows automation interface and 7 Skydive exports.
Of these, 58 passed
zero-edit and controlled-edit save/reopen checks. In `mol1` both runs retained
the atom count but showed crowded labels and a new H query label.

The [style sheet reader](stylesheets.md) reads document defaults from binary
`.cds` files. General `.cdx` drawings and writing `.cds` files are outside its scope.
The optional RDKit extra creates editable molecules and reactions. The core package
has no RDKit dependency.

The reasoning behind the conservative ID, reference, mixed-content, and
resource-linking boundaries is recorded in
[ADR 0001](adr/0001-conservative-reference-and-content-boundaries.md).

## Program credits on export

New documents and canvas drawings record `CDXML-OM` and the installed version in
`CreationProgram` on the CDXML root. A blank canvas started from a `.cds` file or
CDXML template inherits drawing settings only. The template's author and program
stay with the template.

| Operation | Program credit |
| --- | --- |
| Open and export a drawing via `Canvas.from_file`, `from_string` or `from_document` | The private copy fills a missing or blank `CreationProgram`. For a different program or version it keeps the original value and records the current exporter in `ModificationProgram`. |
| Round-trip a native document opened via `CDXMLDocument.from_file` or `from_string` | `to_string()` and `to_file()` preserve the stored metadata. Call `doc.mark_generator()` to record an edit explicitly, optionally on a copy made with `doc.copy()`. |
| Render SVG | The `<metadata>` element carries `dc:creator` and `xmp:CreatorTool`. The renderer adds no visible text and copies no CDXML author details. |

The credit contains no timestamp, account name or local path. Repeated exports of
the same drawing are deterministic. In our save tests ChemDraw 25.5.0.5789 replaced
`CreationProgram` with its own name and version. See the
[CDX document properties](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/Document.htm).

## Python types for drawing fields

`chain_angle` on the document and `bond_spacing` on the document and individual
bonds now read as `float` when present. CDXML stores degrees and percentages
including fractional values. The binary reader handles the CDX integer scales.

The following 22 names now have specific types on 54 formerly string-valued
owner fields. An absent optional attribute still reads as `None`. Existing
CDXML files open directly. In Python use assignments such as
`arrow.arrowhead_width = 250`, `region.region_start = 0` or `image.png = path.read_bytes()`.

| Read type | Python fields |
| --- | --- |
| `float` | `alpha`, `bgalpha`, `fade_percent`, `arrowhead_center_size`, `arrowhead_width`, `arrow_shaft_spacing`, `arrow_equilibrium_ratio`, `neck_width`, `enzyme_receptor_size`, `ring_radius`, `region_offset`, `marker_offset` |
| `int` | `rxn_autonumber_start`, `residue_wrap_count`, `atom_id`, `external_connection_num`, `number_base_pairs`, `region_start`, `region_end` |
| `bool` | `rxn_autonumber_conditions` |
| `bytes` | `png`, `mac_print_info` |

Measurements keep their stored units. For example, 65,536 `ring_radius` units
represent one point. The `atom_id` label is independent of the document `id`.
PNG and Mac print settings use hexadecimal byte pairs in XML, uppercase on
write. The model never decompresses or executes those bytes. The existing
floating-point `TextRun.alpha` interface stays the same.

`Arrow.arrow_source` and `Arrow.arrow_target` now link to objects in the
same document. For example, assign a `Bond` to `arrow.arrow_target`.
The link follows a change to the target ID. `Text.word_wrap_width` and
the three line height fields below also accept fractional measurements
alongside the existing integers and symbolic values.

The fields below accept integer codes or specific `StrEnum` members.
Use `graphic.rectangle_type = RectangleStyle.FILLED` for assignment and
`page.graphics.create(rectangle_type=RectangleStyle.FILLED)` for creation.
The final column shows XML values. Passing those strings directly to either
Python API raises `MutationError`.

| Python field | Symbolic type or member | XML value |
| --- | --- | --- |
| `line_height`, `label_line_height` | `LineHeightMode.AUTO` | `"auto"` |
| `caption_line_height` | `LineHeightMode` | `"auto"`, `"variable"` |
| `enhanced_stereo_type` | `EnhancedStereoGroup` | `"Absolute"`, `"And"`, `"Or"` |
| `rectangle_type` | `RectangleStyle` | `"Plain"`, `"Filled"`, `"RoundEdge"`, `"Dashed"`, `"RoundEdge Dashed"`, `"Shadow Bold"`, `"RoundEdge Shaded"` and other combinations |
| `oval_type` | `OvalStyle` | `""`, `"Circle"`, `"Filled"`, `"Shaded"`, `"Circle Filled"`, `"Circle Shaded"` |

`OvalType=""` reads as `OvalStyle.EMPTY`. An absent oval type reads as `None`.
Both are false in a boolean context, so use `value is None` to test for absence.

`CDXMLRoot.show_prime_labels` comes from ChemDraw files and defaults to `None`.
`PlasmidMarker.positioning_type` and `positioning_offset` use `PositioningType`
and `Point2D`. On `ObjectTag`, `Marker` and `PlasmidMarker`, `TagType` continues
to govern `value`. The read-only `numeric_value` accessor interprets a numeric
string such as `"025"` as 25 while retaining the caption's leading zero.

Use `node.is_explicit(Node.element)` to distinguish a stored 6 from the default.
An empty attribute counts as present. Text requires at least one character.
The check handles aliases without resolving references. Reading a field preserves
its original spelling and unrelated extensions. A malformed attribute stays in
the tree and raises `CodecError` on access. Invalid assignments raise `MutationError`
without replacing the previous value. Open text remains `str`, including encoding
labels such as `"2"` and `"iso-8859-1"` in `font.charset` and captions such as `ChemPropMolWt`.

## Colored molecular areas

ChemDraw writes `ColoredMolecularArea` in [figure S27](chemdraw-corpus.md#large-reaction-diagrams).
The pinned DTD declares `coloredmoleculararea`. Both names select the same
model in `MODEL_REGISTRY` and the same `fragment.colored_molecular_areas`
collection. Other case variants and namespaced tags remain opaque.

Read the ordered `BasisObjects` references through `area.basis_objects` and
the fill color through `area.bgcolor_resource`. Renaming a referenced bond
updates the corresponding list entries. Safe deletion rejects removal of a
bond while an area still refers to it.

**Before opening an older file in ChemDraw**, call
`doc.normalize_chemdraw_tags()` and write a separate copy with
`doc.to_file("for-chemdraw.cdxml")`. The method renames lowercase area tags
in memory and returns the number changed. Reading, editing fields and saving
otherwise preserve the original spelling. New areas use `ColoredMolecularArea`.
Consumers that validate XML against the pinned DTD should account for this
spelling difference.

## Application observations

| ChemDraw PNG · B01 | CDXML-OM SVG |
| --- | --- |
| ![Reference for the solid wedge towards OH](../tests/fixtures/svg/reference/B01.png) | ![Rendering of the solid wedge towards OH](assets/render/B01.svg) |

In B01, check which end of the wedge is wide. To verify the configuration after saving, also read back the [stereochemistry](stereochemistry.md).

The revised nine-point curve (D04) opened at 100% zoom without the earlier
“vector too long” error. D06 showed an empty frame and D07 showed a trace
with ticks. See the [sample guide](../examples/render_samples/README.md).
These observations cover display only. In separate save/reopen tests,
ChemDraw converted two captions into atoms, changed reaction participants,
collapsed multiple XML pages and omitted all ten extension markers. Inspect
the [run evidence](zh-CN/experiment-01.md) before relying on these constructs.
