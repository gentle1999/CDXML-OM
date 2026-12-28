# Architecture

English | [简体中文](zh-CN/architecture.md)

CDXML-OM keeps each parsed document as an `lxml` tree. Generated Python
classes expose typed fields. The document also owns a logical geometry model
for edits. Geometry queries, SVG rendering and CDXML serialization read the
same resolved state. The retained tree preserves unknown content.

![CDXML, the XML tree, typed fields and canvas controls in both directions. The solved OM also feeds SVG.](assets/guide/en/architecture.svg)

The arrows show data flow. Applications import the public API from
[`cdxml_om`](../src/cdxml_om/__init__.py). The [wheel](../pyproject.toml) packages
handwritten and generated code from `src/cdxml_om/`. The `schema/`, `tools/` and
`tests/` directories stay in the repository. The core runtime uses the standard
library and `lxml`. It loads no YAML, DTD or SDK files. The optional
[molecule and reaction inputs](chemistry.md) load RDKit on demand. They convert
a copy into ordinary canvas atoms, bonds, groups and arrows. The drawing, solver,
transaction snapshots and exporters remain independent of RDKit.

## How a request reaches the drawing

| Request | Owner | Effect |
| --- | --- | --- |
| [Read a style sheet](stylesheets.md) | [CDS reader](../src/cdxml_om/io/cds.py) and [style defaults](../src/cdxml_om/canvas/stylesheet.py) | Seed a blank canvas with resolved lengths, colors and fonts. A CDXML template can supply the same defaults. |
| [Create a molecular graph](chemistry.md) | [Input adapters](../src/cdxml_om/canvas/importers/) | Interpret a copy of the input and produce editable objects. RDKit is optional for ordinary drawing and CDXML import. |
| [Rearrange a selection](cleanup.md) | [Cleanup commands](../src/cdxml_om/canvas/cleanup/) | Explicit editing operations with a rollback boundary. Only the structure command requires RDKit. |
| Solve and export | [Component adapters](../src/cdxml_om/canvas/adapters/), [layout](../src/cdxml_om/layout/) and [geometry](../src/cdxml_om/geometry/) | Resolve dependencies, project native fields and share the resulting page with the SVG renderer. |
| Save a reaction for ChemDraw | [Exchange projection](../src/cdxml_om/canvas/adapters/exchange.py) | `flatten_reactions=True` produces an export copy. The editable reaction stays grouped on the canvas. |

## Four representations and the direction of layout

Start with the [canvas API](canvas.md) or continue with `Canvas.from_file()`,
`from_string()` or `from_document()`. To move an energy level, the application
specifies its center. Layout derives native nodes, connector endpoints and
attached caption positions from those logical inputs. CDXML and SVG use
the same revision of the typed OM.

| Representation | Owns | Boundary |
| --- | --- | --- |
| CDXML file | Input bytes, encoding and serialized output | Open and save. See [XML fidelity](xml-fidelity.md). |
| XML components | Element order, attribute spelling, mixed content, comments and unknown extensions | The document retains one XML tree. |
| Typed OM | Concrete fields, defaults, explicit presence, IDs, references and resources | Wrap existing elements or create native objects. |
| Logical drawing | Physical pages, local controls, parent transforms, molecular topology, paths and attachments | Define, find and edit objects on a `Canvas` in the selected units. |

A blank page starts on the canvas side. When you reopen a file, the adapters bind the logical controls they can recover to the retained OM. Unknown XML can stay in the document without acquiring an editor on the canvas.

On a canvas, the coordinates of a bound OM component are **derived values**.
For example, a rectangle owns a local corner, size and pose. A resize computes
the four coordinates needed by the OM together, including the axis endpoints
and the directed box. A reopened rectangle recovers its logical dimensions from
the axes when present. The adapter keeps the corner order and preserves depth
when writing the new points.

During import the [document index](../src/cdxml_om/core/editing/importer.py)
decodes the declared geometric inputs and layout parameters into a typed
[basis](../src/cdxml_om/geometry/coordinates/inputs.py). It distinguishes an
explicit value from an inherited default. An unreadable declaration stays
available for validation. Opening a file requires no text measurement, molecular
drawing or SVG generation. The XML tree retains spelling and unknown extensions.
The [import inventory](../tests/unit/integrity/native/test_native_geometry_inventory.py)
checks 69 spatial, 24 dimensional and five mode bindings by object type.
A generic component can keep typed fields even when a dedicated gesture or
strict SVG rendering is unavailable. See [feature support](feature-support.md).

`CDXMLDocument.from_file()` exposes the typed fields. With automatic layout
enabled, the [scene](../src/cdxml_om/layout/scene/store.py) combines the basis
with edits and constraints. Clearing a drawing cache preserves those inputs.
`Canvas.from_file()` also recovers logical objects, local axes, pen dimensions
and attachments. With `doc.auto_layout = False` the low-level interface
writes the requested native fields directly.

### Mapping logical items to components

The [logical drawing](../src/cdxml_om/canvas/drawing.py) holds positions, styles,
drawing order and relationships. It can answer position queries before an OM
exists. The [adapter protocol](../src/cdxml_om/canvas/adapters/protocol.py)
connects each logical type to its native identity and the rules for editing it.
A `define` declaration supplies both directions. The session uses the dispatch
indexes built from those declarations.

| Declaration | What it controls |
| --- | --- |
| `sources` and `create` | Recognize a native representation and construct it from logical values. Explicit roles take priority over shape recognition. A generic `Component` carries typed parts that can be built in a fresh document. |
| `primary`, `owner` and `values` | The OM type used for identity, the composite that creates a nested handle, and the input that owns each immutable value. A molecule creates its atoms and bonds. |
| `derive` | Compute typed target fields for creation and revision. A calculation has no write access to its projection. |
| `depends` | Describe the fields, child types and relationships read or written by an action, together with its layout effects. |
| `distribute` | Assign one kind of input across several bound parts. The receiving components specify anchor motion or a shared field effect. |
| `on` and `motion` | Schedule actions such as extending a path, replacing a label or applying colour. A paint-only rule leaves ancestor frames alone. |
| `frame` and `anchor` | Which local axes must survive a save, including an imported group's original centre when an edit changes its bounds. |
| `moves` and `follows` | Which native objects participate in a gesture and which logical children need additional work when their parent turns or scales. |
| `pens` | Which local stroke dimensions to project at the final scale. The nearest scaling gesture applies them together with the positions. |

[Dependency declarations](../src/cdxml_om/canvas/adapters/dependencies.py)
give the [compiled program](../src/cdxml_om/canvas/adapters/program.py)
the inputs needed to order selected actions. A producer precedes a consumer
of its fields, child types or relationships. A rule can separately declare a
read of the previous state. A write must address an allowed instance as well
as a declared field or member type. For example, permission to set the width
of one line does not extend to other lines on that page. A parent can delegate
creation to the child's own declaration. [Binding checks](../src/cdxml_om/canvas/adapters/targets.py)
restrict access to the declared instances. [Rule tests](../tests/unit/observation/components/test_adapter_dependency_reads.py)
cover prior values, relationships and collections. [Native checks](../tests/unit/integrity/components/test_native_input_scope.py)
also apply to objects and collections captured before the rule began. A rule
limited to its own fields cannot run [document-wide operations](../tests/unit/integrity/components/test_document_input_scope.py)
such as renaming all tags.

The [session](../src/cdxml_om/canvas/adapters/session.py) owns the private OM
and its bindings. A new page starts with a header and an insertion at index zero.
The first draw, later additions and imported pages share the same
[submission](../src/cdxml_om/canvas/adapters/edits.py). The
[journal](../src/cdxml_om/canvas/changes.py) coalesces changes by page. Previewing
a later page can create earlier headers while leaving their contents pending.

New drawings take physical dimensions, fonts and colors from a [`StyleSheet`](stylesheets.md).
The [binary reader](../src/cdxml_om/io/cds.py) decodes the root settings and resource tables
of a `.cds` file into a temporary component tree. The same typed resource lookup and
[style adapter](../src/cdxml_om/canvas/adapters/stylesheet.py) extract the settings from
this tree or a CDXML document.
Object IDs, resource indices and page settings remain specific to the original document.
The [chemistry inputs](../src/cdxml_om/canvas/importers/) parse a copy into atoms,
bonds and 2D coordinates in source order. Placement converts bond lengths into
canvas units and builds ordinary molecules, groups and arrows. The solver and
renderer use the same components as manual drawings. The
[reaction adapter](../src/cdxml_om/canvas/adapters/reactions.py) writes participant
references and atom mappings after identity allocation and restores the roles on import.

[Recovery](../src/cdxml_om/canvas/adapters/recovery.py) assigns handles across
the document before resolving references. A logical target can name a whole
component, a specific part such as the second half of a level, or a part inside
a [composite](../src/cdxml_om/canvas/parts.py). During reconstruction the
[assembler](../src/cdxml_om/canvas/adapters/illustrations/assembly.py) allocates
the required targets and then fills optional links. This supports forward and
cyclic references, repeated targets and permitted null slots. Tables keep their
cell planes separate from page placement. The same [part addresses](../src/cdxml_om/canvas/adapters/illustrations/members.py)
identify targets in molecular order lists, connection lists and attachments.
[Crossing rows](../tests/unit/canvas/test_reference_rows.py) keep the authored
direction and order separately from the current intersection calculation.

The [logical solver](../src/cdxml_om/canvas/solve.py) visits affected parents
before children. The [compiled rules](../src/cdxml_om/canvas/adapters/program.py)
select each affected calculation once. A single width change moves both ends of
a level in one molecular solve. A text size change updates the visible runs in
one text solve. An append checks the new bonds, path segments or attachments
against their declared owners. A reference into a retiring abbreviation blocks
the replacement before any invalid document can be saved.

The [source index](../src/cdxml_om/core/editing/sources.py) uses the component
declaration to distinguish nonprinting metadata from a structural child. Adding
a scale marker leaves the existing fragment index intact. The document still
indexes explicit caption links. [Measurement tests](../tests/unit/canvas/test_projection_costs.py)
check that scaling one level with a label visits three atoms, two bonds and
one caption even with 128 other independent levels in the same fragment.

The [joint gesture tests](../tests/unit/incremental/canvas/test_joint_gestures.py)
count actual writes and visits to each bond, endpoint and ancestor frame.
Independent placements and dimensions share a solve. Ordering still matters for
membership, reference changes and rotations with a pivot that depends on a prior measurement.
When a preview is amended, [control history](../src/cdxml_om/core/editing/history.py)
invalidates the affected ancestors' derived bounds and retains their other inputs.
Tight frames track the ink. Manual frames derive current overflow from the
original margins, so a preview cannot turn a temporary expansion into padding.

The session applies parent motion before local corrections. A pose change
combines rotation, scale and translation into [one gesture](../tests/unit/canvas/test_similarity.py).
Free and pinned captions use the same angle conversion. Rectangle corners
follow the transformed axes at full precision. The session records a local
scale even when an opposite parent scale leaves the visible size unchanged.
The order of drawing commands determines the stacking of new objects. A
retained object keeps its native layer when its caption changes owner. Complete
new subtrees can be built in bulk. Insertion follows the original order when a
transform needs rebasing or an ancestor still needs its pivot measured.

The [profile adapter](../src/cdxml_om/canvas/adapters/graph/profile.py) maps a
level to three nodes and two bold strokes. Paths can share the same endpoints.
Attached captions move with the level. Imported text stays independent when
there is no explicit ownership information. [Nonprinting annotations](../src/cdxml_om/canvas/adapters/roles.py)
record information such as local axes, path breaks and label ownership. Recovery
uses current native geometry and connectivity. Unknown extensions stay in the XML.

### Transactions and layout snapshots

![Moving the peak from 60 to 65 mm produces a private preview. Commit publishes 65, rollback restores 60.](assets/guide/en/transaction.svg)

A [shared transaction handle](../src/cdxml_om/core/transactions.py) controls
both [canvas](canvas.md#preview-and-commit-a-group-of-edits) and
[document](layout.md#native-document-transactions) edits. An explicit transaction
retains inverses across flushes. On a canvas, a [checkpoint](../src/cdxml_om/canvas/checkpoint.py)
records the first write to each handle, appended suffix or changed key. The
thread and asyncio task that open the transaction own the live editor.
`begin()` claims the writer immediately. `transaction()` claims it on entry.
Other threads or tasks can read an issued [`Drawing`](../src/cdxml_om/canvas/adapters/revisions.py)
or edit an independent copy. Each live editor has a single writer.

`begin_nested()` opens a savepoint inside an active transaction. Releasing it merges
changes into the parent. Only the outer commit publishes. Rolling it back restores
the inputs, IDs, indexes and previews present on entry. Read-only levels reuse
the current bindings. Once the thread or task owning a manual transaction has
finished, another caller can discard the abandoned draft with the editor's `rollback()`.
[Transaction tests](../tests/unit/incremental/transactions) cover nested edits,
isolation between tasks and interruption recovery.

Outside an explicit transaction the canvas publishes the required layout
after a successful request. Failure during layout, encoding or file output
preserves the previous revision and pending logical inputs. A failed implicit
document solve leaves independent requests in order. Rollback affects
in-memory edits only. Bytes already written to a file stay there.

Explicit transactions separate authored changes, provisional solves and publication.

1. The [journal](../src/cdxml_om/canvas/changes.py) preserves the first value
   of each edited [control](../src/cdxml_om/canvas/controls.py) by page.
   `page.units.changes` provides read-only inspection. A [preview cursor](../src/cdxml_om/canvas/observations.py)
   removes fully solved pages and cancelled edits from the outstanding inputs.
2. [Component rules](../src/cdxml_om/canvas/adapters/program.py) declare the required
   controls, output bindings and dependencies. The [projection](../src/cdxml_om/canvas/adapters/edits.py)
   combines nested gestures, endpoints and attached labels. Relative transforms preserve
   partially specified axes and high-precision inputs. Retracting an input restores
   the [original bindings](../src/cdxml_om/canvas/adapters/history.py) for that input
   while keeping independent solutions. Native operations that need intermediate pivots
   or bounds still run in order.
3. Commit solves the remaining inputs. A complete candidate replaces the
   published revision and acknowledges the accepted edits. Rollback restores
   the old handles, pending requests, bindings, IDs and indexes. Drawings
   already returned to callers remain readable.

`canvas.layout()` returns a [snapshot](../tests/unit/canvas/test_drawing_revisions.py)
of the solved drawing. Export CDXML and SVG from this `Drawing` to use the same
positions in both files. `to_document()` returns an independently editable document.

The [70 logical geometry cases](../tests/unit/authority/README.md) and
[63 cross-layer cases](../tests/unit/unification/README.md) cover native
and canvas edits, independent reconstruction, dependency costs, retries,
mixed selections and interruption during publication.

Reads can populate measurement caches, resolve pending inputs and build indexes. The observation tests compare coordinates,
references, serialized XML, rendered ink, the next allocation and rollback
after the same edits. Reads and `flush()` leave an explicit transaction open.
Outside a transaction, layout and export publish the requested canvas edits.
Requesting [writable XML](xml-fidelity.md#accessing-xml-after-an-edit)
synchronizes the retained tree and ends the current geometry session.

A write owns the editor from the start of argument conversion. Compound
queries hold access until they finish. Scalar reads check whether another
caller acquired the editor in the meantime. Conflicting access and reentrant
commits from conversion callbacks fail. Use an independent document or an
issued drawing to share work across tasks. See the
[read window tests](../tests/unit/integrity/transactions/test_read_windows.py)
and [cancellation tests](../tests/unit/integrity/transactions/test_abort_recovery.py).

### Numbering and references

Every document has one [`IdRegistry`](../src/cdxml_om/core/ids/registry.py) at
`doc.objects.ids`. All pages, molecules, graphics and annotations use it on
import and creation. Independent documents can use the same numbers. The
registry owns reservation history, live bindings and provisional plans.
The [object registry](../src/cdxml_om/core/registry/objects.py) uses these
bindings for lookup and maintains incoming references and resource indexes.
Components supply logical identities and targets to the numbering engine.

| Module | Responsibility |
| --- | --- |
| [Allocator](../src/cdxml_om/core/ids/allocator.py) | Query, plan and reserve numbers in one scope. Explicit requests have priority. Looking up a free number leaves the cursor unchanged. |
| [Binding index](../src/cdxml_om/core/ids/index.py) | Track current document and table-local bindings, retaining ambiguous numbers on import. Font IDs belong to individual tables. Colours use row positions. |
| [Source rules](../src/cdxml_om/core/ids/source.py) | Reserve opaque IDs, parseable references and dangling level targets. Recheck raw numbers and references when writable XML has been exposed. |
| [Batch](../src/cdxml_om/core/ids/batch.py) | Decode ID requests, number detached rows and publish reservations with the XML and indexes under the same savepoint. Failure restores both the reserved set and cursor. |

Document identities, local table numbers and palette positions have distinct
scopes. The `xml_id` attributes of `fonttable` and `colortable` belong to the
tables themselves. Their numbers are reserved, but the tables are ineligible
for `doc.get()`. Duplicates, dangling references and recognizable numbers on
opaque elements also affect allocation. `doc.rename_id()` updates valid
level-caption and follow markers. The [marker tests](../tests/unit/integrity/ids/test_marker_links.py)
cover opaque metadata, deletion protection and rollback.

The [canvas bridge](../src/cdxml_om/canvas/adapters/context.py) provides
primary and named member addresses. The [reference editor](../src/cdxml_om/core/editing/references.py)
updates inbound links on rename. A level caption keeps the target node until
the [relations adapter](../src/cdxml_om/canvas/adapters/roles.py) can encode
its final ID. This preserves surviving objects and addressable members within
one transaction. Reindexing and transaction boundaries invalidate old allocation plans.

An independent rebuild or a ChemDraw save can change object numbers without
affecting the drawing. The [comparison helper](../tools/svg_compare/__init__.py)
removes only `data-cdxml-id` on SVG groups. It retains text, paint order, drawing
attributes, SVG identifiers and references. Input fidelity, same-revision
snapshots and link integrity have separate checks.

The [read and commit tests](../tests/unit/observation/README.md) exercise
interleaved previews, group and page dependencies, cancellation, retry,
ID collisions and interruptions during reservation rollback.
The [integrity matrix](../tests/unit/integrity/README.md) includes retained
observers, assigned numbers, local frames and interrupted publication.

### Independent reconstruction

`canvas.rebuild()` starts with an empty OM and uses the current logical inputs
without consuming pending edits. This is an independent check on the geometry
of an imported drawing. The [binding examples](../tests/roundtrip/logical_cases.py)
exercise each declared coordinate, dimension and mode on every registered
owner. The [fixture tests](../tests/roundtrip/test_canvas_import.py)
compare both paths at multiple page frames and raster sizes. For source fidelity,
use `layout()`. A fresh projection can assign new IDs and resource indices,
and omits opaque XML and unrelated document metadata.

The [molecule adapter](../src/cdxml_om/canvas/adapters/graph/atoms.py) uses
one atom specification for creation and substitution. Replacing a nitrogen
with implicit carbon updates the element, hydrogen count and automatic label
in a single transaction. The solver measures the final node and its incident
bonds. Labels with extensions or inbound references retain their identity.
The [text adapter](../src/cdxml_om/canvas/adapters/runs.py) matches logical
spans to the original native runs. A Unicode span may use one run or several
runs with different fonts.

## Module boundaries

| Responsibility | Modules | Dependencies and state |
| --- | --- | --- |
| Define and place drawings | [`canvas/`](../src/cdxml_om/canvas/) | Logical objects hold local controls. Adapters build the typed OM on demand and reuse text and arc geometry. |
| Declare the API | [Base models](../src/cdxml_om/core/models.py), [descriptors](../src/cdxml_om/core/fields.py), [generated models](../src/cdxml_om/_generated/models/) | Handwritten base types load first. Generated descriptors delegate to the owning document. |
| Interpret XML | [`core/codecs/`](../src/cdxml_om/core/codecs/) and [`core/schema/`](../src/cdxml_om/core/schema/) | Editing and validation share value conversion, tag matching, child content and resource numbering rules. |
| Query a document | [`core/registry/`](../src/cdxml_om/core/registry/) | Each document owns wrapper, membership, ID and reverse reference indexes. |
| Apply edits | [`core/editing/`](../src/cdxml_om/core/editing/) | Editors prepare changes and commit XML and index updates together. The registry has no dependency on editors. |
| Check the tree | [`validation/`](../src/cdxml_om/validation/) | Validation collects IDs, tables and links directly from the current tree, independently of the editor and its indexes. |
| Resolve pages | [`geometry/`](../src/cdxml_om/geometry/) | Select visible objects, connect nodes and compute paths, labels, bond contacts and extents from typed OM coordinates and inherited styles. |
| Lay out edits | [`layout/`](../src/cdxml_om/layout/) | [Automatic layout](layout.md) tracks affected objects and proposes coordinate changes. It uses geometry independently of the renderer and XML writer. |
| Render a page | [`svg/`](../src/cdxml_om/svg/) | The [SVG renderer](svg.md) places measured shapes in drawing order, applies device-specific adjustments and creates a separate SVG tree. All rendering state belongs to that call. |
| Coordinate operations | [`core/document.py`](../src/cdxml_om/core/document.py) | `CDXMLDocument` connects those components to [XML I/O](../src/cdxml_om/io/). |

[Import tests](../tests/unit/test_architecture.py) check the direction of static
runtime imports and detect cycles. The compiler can start before the generated
package exists. Its CLI loads the runtime-dependent coverage tools only for
coverage commands.

### Layout modules

[`logical.py`](../src/cdxml_om/layout/logical.py) coordinates the document's
editing session. When a caller moves an atom and reads a bond endpoint,
the scheduler selects the relevant edits and the solver evaluates them in
order. The [`Layout` plan](../src/cdxml_om/layout/plan.py) holds the candidate
values for one pass. The session commits changes only after validation.

| Subpackage | Responsibility | Example change |
| --- | --- | --- |
| [`scene/`](../src/cdxml_om/layout/scene/) | Maintain local controls, derived rules, origins and parent relationships | Preserve manual margins across grouping and ungrouping |
| [`schedule/`](../src/cdxml_om/layout/schedule/) | Select ordered work from control history and object references | Determine which edits must precede an endpoint read |
| [`engine/`](../src/cdxml_om/layout/engine/) | Measure positions and ancestor bounds, check constraints and prepare results | Compensate for rounding or reject an unreachable position |
| [`followers/`](../src/cdxml_om/layout/followers/) | Identify molecular neighbors and update labels, attachments and diagram captions | Change how a caption follows its owner |

Within layout the scheduler depends only on the scene. The solver uses the
scene, followers and the plan through their package interfaces. Both read
control semantics and dependencies from the [component adapters](../src/cdxml_om/geometry/operations/controls/).
Applications can continue importing `Layout`, `measure_fragment` and
`measure_text` from [`cdxml_om.layout`](../src/cdxml_om/layout/__init__.py).

## How layout and SVG share coordinates

The [bindings](../src/cdxml_om/geometry/coordinates/bindings.py) connect each typed
control to its generated OM descriptor. The public coordinate inventory covers
24 spatial fields and [69 owner and field pairs](../tests/unit/geometry/test_coordinates.py),
including print and window settings. Internally the same model also holds seven
dimensions and three settings for border direction, positioning and tracking.

[Component adapters](../src/cdxml_om/geometry/operations/controls/) interpret those
controls. A line with explicit endpoints can derive its bounding box. An older
line may store the endpoints in that same box. The line adapter checks which
controls are present, reads the endpoints and projects changes back in the
original convention. Each adapter also declares which changes to style, content
or references affect measurement.

The [geometry editor](../src/cdxml_om/core/editing/geometry.py) records
[gestures](../src/cdxml_om/geometry/operations/gestures.py), typed assignments
and style inputs. [LogicalGeometry](../src/cdxml_om/layout/logical.py) keeps
the inputs separate from the results of measuring them.

| Lifetime | What the document keeps |
| --- | --- |
| Imported controls | The [input store](../src/cdxml_om/geometry/coordinates/inputs.py) holds the typed values collected while indexing the document. Object keys have no XML identity. The native bridge retains the mapping to elements. |
| Logical edits | The [scene](../src/cdxml_om/layout/scene/store.py) keeps local controls, [parent transforms](../src/cdxml_om/geometry/operations/poses.py), style overrides and [constraints](../src/cdxml_om/layout/scene/constraints.py) such as caption offsets and frame margins. |
| Pending work | The [schedule](../src/cdxml_om/layout/schedule/queue.py) follows sheet ownership, references and joint selections. A group rotation can change the pivot for the next scale, so the solver preserves their order. |
| Computed results | The [placement cache](../src/cdxml_om/geometry/coordinates/state.py), [drawing](../src/cdxml_om/geometry/page/drawing.py) and output copy can all be discarded with `doc.clear_geometry_cache()`. The next read reconstructs the required values without replaying completed gestures. |

The [component declarations](../src/cdxml_om/geometry/operations/controls/dependencies.py)
identify each control's axes, the points behind a handle, the owner of
a measurement and the conditions for inheriting a transform. For example,
a bond uses its atoms' points. A modern arrow has its own endpoint fields.
The [document index](../src/cdxml_om/core/editing/sources.py) uses these
declarations to classify branches without measuring their contents.
It tracks connected components separately from eligibility for a transform.
A caption can require measurement without coupling disconnected molecules.

The [editor](../src/cdxml_om/core/editing/geometry.py) normalizes a selection
before looking up dependencies. A [shared reference](../src/cdxml_om/geometry/operations/reference.py)
finds the nearest common positioning parent when queuing, solving and reading
a relative position. On the first local write, an earlier sibling movement
can change the center. Later writes can use the established origin.
An inherited turn records the previous axes. The
[origin resolver](../src/cdxml_om/layout/scene/axes.py) measures a missing center
on demand or before an edit changes its inputs.

The [control history](../src/cdxml_om/layout/schedule/history.py) links each writer
to preceding writes to its slots. An independent endpoint query follows only
its input chain. When earlier edits affect a shared frame or label, the solver
can retain the projected control values until a measurement or export requires
the dependent placements in order. It reuses that projection. Only committed
inputs can populate a shared page plan. Ancestor motions, joint selections and
cross-page references may still need a [larger batch](../src/cdxml_om/layout/schedule/topology.py).

The old and candidate page plans have independent [cache writes](../src/cdxml_om/geometry/cache.py).
[Position checks](../src/cdxml_om/layout/engine/position.py) use the final projected
and rounded bounds. Undoing an exact suffix can restore a previous revision.
When an independent later edit survives, rollback allocates a fresh revision.
See [publication tests](../tests/unit/geometry/test_publication.py) and
[control reads](../tests/unit/geometry/test_demand.py).

[Input rules](../src/cdxml_om/layout/scene/rules.py) hold authored controls and
style changes. A derived rule holds a relationship, a reference to a manual
frame, an offset from the imported value while a link is unavailable, or
an instruction to omit the field. A [manual frame](../src/cdxml_om/layout/scene/bounds.py)
retains its local rectangle, orientation and edge allowances. An empty
group that rotates twice projects the original corners both times.
[Membership changes](../src/cdxml_om/layout/scene/membership.py) transfer these
references when members acquire or lose a parent.

A closed group can inherit a translation, rotation or uniform scale. Each
point's cache checks the source and composed transform at read time. A second
parent motion therefore leaves unrelated projections alone. If shared
vertices or labels need individual adjustments,
[composition](../src/cdxml_om/geometry/operations/compose.py) visits each
controller once. A table cell contributes its own translation to the outer
sheet. See [cell offsets](layout.md#transforms-and-constraints) and the runnable [group example](geometry.md).

[Reflow](../src/cdxml_om/layout/engine/reflow.py) measures a candidate in a private
[GeometryModel](../src/cdxml_om/geometry/coordinates/model.py). The
[solver](../src/cdxml_om/layout/engine/solver.py) verifies the final anchor,
including stationary captions. If edge rounding moves it outside tolerance,
the solver can retry once from the original inputs. [Retry tests](../tests/unit/layout/test_solver.py)
check that each trial has its own frame references. The solver publishes only
an accepted result. A failure rolls back interdependent commands, reference
changes and pending frame updates together. An [explicit transaction](layout.md#native-document-transactions)
also rolls back independent changes in the same transaction.

A [page plan](../src/cdxml_om/geometry/page/resolve.py) reuses
[connectivity](../src/cdxml_om/geometry/structure/connectivity.py) when
an atom moves. It updates incident edges, contact labels and dependent
marks, including remote rings, crossings and colored areas. The
[extent cache](../src/cdxml_om/geometry/page/extents.py) combines child
boxes in a binary tree. A changed leaf invalidates the path to the root.
The solver stages [cache changes](../src/cdxml_om/geometry/cache.py) until
it can publish the candidate. Visibility, membership, shared defaults,
nested cells or diagnostics may require a fresh plan.

The [spatial index](../src/cdxml_om/geometry/structure/spatial.py) identifies bonds
that could intersect. Canvas edits revisit those candidates and prior crossing
references. The exact test uses points from the same network. Very large spans
join a shared candidate set.

The [incremental tests](../tests/unit/geometry/test_incremental.py) count
recomputed marks on S27 and S31. The [workload tests](../tests/unit/geometry/test_sparse_geometry.py)
also detect full scans of previously measured tables. The [cache tests](../tests/unit/geometry/test_scene.py)
check the next edit after eviction. The [query tests](../tests/unit/geometry/test_logical_drawing.py)
exercise all six orders of a geometry query, CDXML export and SVG export.

1. [Selection](../src/cdxml_om/geometry/page/selection.py) collects visible
   objects, attached labels and their immediate containers, including the rules
   for hidden objects and replacements. Each table cell has its own coordinates
   and graph. The inner structure of an abbreviation stays local to its definition.
2. The [network](../src/cdxml_om/geometry/structure/network.py) indexes nodes
   across the page before connecting bonds. Labels at both ends are resolved
   before bond contacts. Colored molecular areas trace a closed perimeter in
   this graph. [Measurement](../src/cdxml_om/geometry/page/measure.py) groups
   marks by owner. For example, hydrogen bond 10 in H02 connects two fragments.
   Group 11 and the document include its ink. Each fragment keeps its own extent.
3. [Layout](../src/cdxml_om/layout/followers/neighborhood.py) follows affected connections
   and ancestors. Its [placement plan](../src/cdxml_om/layout/plan.py) overlays
   proposed coordinates so parents see the new child positions during
   measurement. [CDXML projection](../src/cdxml_om/core/editing/projection.py)
   expands the solved controls into native attributes. It copies the tree
   only when the output attributes change. It maps edited nodes and validation
   findings back to their original OM objects on demand.
4. [SVG](../src/cdxml_om/svg/_page.py) reads the shared page and controls
   stacking, viewport and encoding. Pixel snapping, dash spacing, seams and
   glyph compensation affect only output. Call [`resolve_page(page)`](layout.md#inspect-the-resolved-drawing)
   for a read-only snapshot with sources before device compensation.
   `Layout.issues` reports only problems encountered during that incremental
   pass. The snapshot reports geometry issues across the page.

For low-level callers, `Layout.graph(fragment)` now returns the graph of the
containing sheet. Use `measure_fragment(fragment)` for its local bounds.
Tag motion is computed from the current OM. The `tag_origin` argument to
`Layout` and `Reflow.__call__` and the `TagOrigin.matches` method were removed.

The [import checks](../tests/unit/test_architecture.py) keep layout and SVG
independent. Neither geometry nor layout imports `lxml`. The
[boundary tests](../tests/unit/geometry/test_boundaries.py) check access to
geometry solvers. [Page tests](../tests/roundtrip/test_page_geometry.py)
compare nodes, connections, labels and marks across all 107 drawings, callers
and output sizes. [Whole-page transforms](../tests/roundtrip/test_geometry_transforms.py)
cover translation, scaling and four rotations on the same documents. The
[3,381 edits](../tests/roundtrip/test_layout_sweep.py)
and [496 movements](../tests/roundtrip/test_layout_movements.py) test clipping
and continued editing after reload. The [39 controlled edits](../tests/roundtrip/test_layout_edits.py)
also have independent ChemDraw references.

## From sources to Python classes

1. **Review the evidence.** The [importers](../tools/schema_importer/) extract
   candidates from [pinned sources](../schema/sources/) and report differences.
   Reviewers consult the Revvity DTD, archived SDK, W3C XML requirements,
   ChemDraw samples and differential implementations in that order. PyCDXML
   supplies historical evidence only. See the [reviewed exceptions](../schema/overrides/).
   Importing a candidate leaves the canonical definitions intact.
2. **Compile the definitions.** In the [compiler](../tools/schema_compiler/),
   `loader/` reads the [canonical YAML](../schema/canonical/) into the
   immutable `Schema` defined in `ir.py`. `validate.py` runs [checks](../tools/schema_compiler/validation/)
   for objects, properties, references, content models and naming conflicts
   in a fixed order. Validation, generation and the [API diff](../tools/schema_api_diff/)
   share `SchemaIndex` to look up definitions.
3. **Emit static code.** [`generate.py`](../tools/schema_compiler/generate.py)
   calls the [renderers](../tools/schema_compiler/codegen/) to produce formatted
   Python models, creation records, enums, registries and metadata in
   [`_generated/`](../src/cdxml_om/_generated/). It also produces
   [`schema.lock.json`](../schema/schema.lock.json). Run `build` to write changes
   or `check` to recompute and compare. Commit affected outputs with changes to
   the schema or generator.

The generated models inherit the handwritten
[`CDXMLElement`](../src/cdxml_om/core/models.py) and declare fields with generic
[descriptors](../src/cdxml_om/core/fields.py). The document and validator in
turn use the generated [model mappings](../src/cdxml_om/_generated/schema_registry.py)
and [metadata tables](../src/cdxml_om/_generated/_metadata/__init__.py).
The [public package](../src/cdxml_om/__init__.py) exposes the models and enums.
Internally, `cite(source, locator)` resolves the source
URI and reuses the same record for each URI and locator pair.
See [ADR 0002](adr/0002-semantic-static-metadata.md).

The [layout planner](../tools/schema_compiler/codegen/layout.py) groups models
and [creation records](../src/cdxml_om/_generated/creation/) by document,
structure, drawing, text, resources, reactions, analysis and biology. Groups
only affect file placement. The planner infers imports from collections and
links, merging mutually dependent groups so annotations resolve at runtime.
Import public types from `cdxml_om` and `cdxml_om.creation`. Internal paths
can change with the schema.

The generator derives read, assignment and creation types from one property.
For example, reading `Node.position` yields `Point2D` or `None`. Creation and
assignment accept coordinate tuples. `BondValues` requires both endpoints and permits
an automatically allocated ID. The [creation renderer](../tools/schema_compiler/codegen/creation.py)
specializes `create()` and `create_many()` by collection element type.
Applications can import records from `cdxml_om.creation` on demand. See
[Create a batch](user-guide.md#create-a-batch).

[Value views](../src/cdxml_om/core/views.py) present another interpretation of a
single stored field. The compiler uses [codec declarations](../tools/schema_compiler/codec_specs.py)
to generate `Spectrum.samples` and `ObjectTag.numeric_value` and check for name
collisions. Each access reads the backing field. Writing samples uses the same
edit transaction as `Spectrum.data`. The renderer leaves decoding and reference
resolution to the object model.

## Following a bond through a round trip

[`CDXMLDocument`](../src/cdxml_om/core/document.py) owns the XML tree and delegates
operations to components that share the document registry. `doc.root` wraps the root in a generated
`CDXMLRoot`. Each model instance holds its document and XML element. Looking up
a node by ID and following a bond to that node return the same Python object
within one document.

```python
from cdxml_om import Bond, BondOrder, CDXMLDocument, Node

xml = """<CDXML><page id="1"><fragment id="2">
  <n id="3" p="0 0"/><n id="4" p="20 0"/>
  <b id="5" B="3" E="4" VendorNote="keep"/>
</fragment></page></CDXML>"""
doc = CDXMLDocument.from_string(xml)
node = doc.get(Node, 3)
bond = doc.get(Bond, 5)
assert node is not None and bond is not None
assert bond.begin is node
assert bond.order == BondOrder.SINGLE
assert "Order" not in bond.raw_attributes

bond.order = BondOrder.DOUBLE
doc.rename_id(node, 30)
assert bond.raw_attributes["Order"] == "2"
assert bond.raw_attributes["B"] == "30"
assert bond.begin is node

saved = CDXMLDocument.from_string(doc.to_string())
restored = saved.get(Bond, 5)
assert restored is not None and restored.order == BondOrder.DOUBLE
assert restored.begin is saved.get(Node, 30)
assert restored.raw_attributes["VendorNote"] == "keep"
assert saved.validate().is_valid
```

| Operation | Path through the code | Effect on the tree |
| --- | --- | --- |
| `from_string()` | [XML I/O](../src/cdxml_om/io/cdxml.py) parses the tree. [`ObjectRegistry`](../src/cdxml_om/core/registry/objects.py) indexes IDs and references. | Unknown content stays in place. Wrappers are created on demand. |
| Read `bond.order` | `Field` calls `read_field()` through `CDXMLElement`. [`FieldReader`](../src/cdxml_om/core/registry/fields.py) looks up `bond.order` metadata and runs the [codec](../src/cdxml_om/core/codecs/). | Missing `Order` reads as a single bond without adding an attribute. |
| Read `bond.begin` | `RefField` uses the document to decode `B`, look up the ID and check the target type. | Returns the wrapper for node 3 without copying it. |
| Assign and rename | [`FieldWriter`](../src/cdxml_om/core/editing/fields.py) checks and encodes the order. [`ReferenceEditor`](../src/cdxml_om/core/editing/references.py) follows the reverse index. | Sets `Order="2"` and changes both the node's `id` and the bond's `B` to `30`. |
| `to_string()` and reload | Serialize the full tree, then parse it into an independent document. | `VendorNote` survives and the reference resolves by its new ID. |

[XML fidelity](xml-fidelity.md) is structural. Comments, processing instructions
and unknown extensions stay in the tree. Bytes, quoting and indentation may change.

## Keeping edits consistent

**Tags and models.** [`bindings.py`](../src/cdxml_om/core/schema/bindings.py) maps tag spellings, field names and child collections to schema definitions.
The generated [`OBJECT_BY_XML_TAG`](../src/cdxml_om/_generated/schema_registry.py)
lists the 53 canonical tags. The public `MODEL_REGISTRY` also accepts declared
aliases, dispatching on 54 exact spellings. For example, the DTD's
`coloredmoleculararea` and S27's `ColoredMolecularArea` map to one class.
Content matching uses the canonical name. Ordinary serialization preserves
the input spelling. New areas use the ChemDraw spelling.
In the [S27 application check](chemdraw-corpus.md), ChemDraw 25.5 dropped
areas with lowercase tags on save. To convert existing areas explicitly,
call `doc.normalize_chemdraw_tags()` before export.
Undeclared tags remain navigable as `UnknownElement` instances.

**Identity and collections.** `ObjectRegistry` holds weak references to
wrappers. As long as a caller holds an instance, ID lookup, iteration and
reference resolution return that same instance. The cache lets go of deleted
objects once the last caller releases them. [Collections](../src/cdxml_om/core/editing/collections.py)
share an ordered sequence of XML nodes for each parent and target type.
Length checks create no wrappers. Indexing or slicing wraps only the selected
nodes. An iterator captures membership when it is created.

`find(Arrow)` selects matching XML tags before wrapping them. Global views
such as `doc.texts` provide navigation. `doc.pages` is an editable child
collection on the root.

**Indexes and writes.** `ObjectRegistry` coordinates [document IDs](../src/cdxml_om/core/ids/index.py),
[resource links](../src/cdxml_om/core/registry/resources.py) and
[collection membership](../src/cdxml_om/core/registry/membership.py).
Object, font and color references each use a separate
[`LinkIndex`](../src/cdxml_om/core/registry/links.py) so the same number can
identify different targets. Insertion and removal invalidate only the affected
parent collections, global views and parent order cache. Color moves also
refresh global ordering for modeled descendants within the moved rows.

With `doc.auto_layout` enabled, the [editor](../src/cdxml_om/core/editing/atoms.py)
checks whether it can synchronize a chemical label. `doc.update_atom()` can
set the element and hydrogen count together. Once the new text is in place,
the [layout engine](../src/cdxml_om/layout/engine/edits.py) measures the label and
its enclosing frames from the inside out. It returns coordinate changes only.
The editor commits the content and coordinates in the same transaction.
Serialization and SVG export read the completed edit.

The [geometry session](../src/cdxml_om/core/editing/layout.py) publishes the
dependent edits as one transaction. An error restores prior controls, parent
transforms and manual margins. Requesting writable nodes or disabling layout
[expands the current geometry into the source tree](xml-fidelity.md). This
starts a new coordinate basis, just like reopening the saved file.
With live XML handles, OM edits update the tree immediately until `reindex()`.

Physical field edits, IDs, resources and subtree changes share
[`MutationPlan`](../src/cdxml_om/core/editing/transaction.py). These operations
can change the relationships the solver needs. They resolve the inputs needed to compare the old and new relationships
and stage dependent geometry in the same transaction.
Editors check inputs and encode values first. The plan updates XML and indexes,
then reserves new IDs. If a commit fails, it undoes completed changes in reverse
order and rebuilds indexes from the restored XML. Interrupts such as
`KeyboardInterrupt` follow the [same recovery steps](../tests/unit/editing/test_transaction_recovery.py)
before propagating. `create_many()` [copies each mapping and its lists](../src/cdxml_om/core/editing/inputs.py)
as it arrives, preserving the identity of model instances.

After editing
structure, tags, IDs or links through `doc.tree` or `raw_element`, call
`doc.reindex()` before reading collections, looking up IDs, resolving references
or editing again. If a retag selects a different model, reacquire both the
object and its child collections. Stale handles reject writes.
`doc.wrap()` rejects elements owned by another document. Normal font edits
reuse local ID reservations. After access to mutable XML, the allocator
rechecks the table until the next `reindex()`.

- Use `rename_id()` to change a document ID. Ordinary assignment is disabled.
  By default, the operation checks all changes before atomically updating the
  ID and indexed inbound references. With `update_references=False`, references
  still point to the old ID.
- `doc.delete()` refuses deletion if an indexed reference enters the subtree
  from outside. A collection's lower-level `remove()` preserves following mixed
  text but skips reference protection and leaves references unchanged.
- The [ID allocator](../src/cdxml_om/core/ids/allocator.py) retains committed
  document IDs. The root, unknown elements and local resources stay outside
  document ID lookup. The allocator still reserves opaque IDs and parseable
  reference targets seen at load or reindex. Reindexing retains all prior
  reservations.

**Fonts and colors.** The [resource manager](../src/cdxml_om/core/editing/resources/manager.py)
and validator share [lookup rules](../src/cdxml_om/core/schema/resources.py).
Fonts have table-local IDs. Color indexes 0 and 1 select built-in colors and
the first table row has index 2. Colors and text runs have no object ID.
[Resource edits](../src/cdxml_om/core/editing/resources/plans.py) collect affected
explicit links before applying changes. Assigning `font.id` uses the same
link checks as `rename_font_id()`. Resource creation prevents dangling links
from silently binding to new rows. Moving a color can change a text run's
index while keeping its link to the same row. Numbers in unknown attributes
stay untouched. See [Fonts and colors](user-guide.md#fonts-and-colors).

**Child order.** [`TreeEditor`](../src/cdxml_om/core/editing/tree.py) and validation share
[content extraction](../src/cdxml_om/core/schema/content.py) and the
[content model matcher](../src/cdxml_om/core/content_model.py). They apply
DTD sequences, choices and occurrence rules to known direct children and
significant `#PCDATA`, skipping unknown extensions, comments and processing
instructions. Repeated appends resume from the last accepting state.
If appending fails, the matcher considers other insertion gaps. An entire
batch must fit one gap. Explicit IDs take priority during allocation.

## Validation and regression tests

Loading requires well-formed XML with a `CDXML` root. The parser disables
external DTD loading, network access and entity substitution. A document can
still open for inspection or repair when known fields are invalid. On
`doc.validate()`, the [validator](../src/cdxml_om/validation/document.py)
walks the current tree, checks fields, child order and cardinality, and records
IDs and pending links. It then checks duplicates, references and resources and
returns a `ValidationReport`. Validation uses its own snapshot and leaves the
live indexes untouched. A clean report
does not establish full DTD conformance, chemical correctness or successful
reopening in ChemDraw.

[Feature coverage](../tools/schema_coverage/) separates catalog validation,
pytest run evidence and per-feature results. Each source file is parsed once
per catalog load. Reports verify the input fingerprints and distinguish typed
operations, round trips and application observations.

| Change | Start here | Verify with |
| --- | --- | --- |
| Fields, enums or tag aliases | [Definitions](schema.md) and [source differences](schema-maintenance.md) | Run `python -m tools.schema_compiler build`, compare with `check` and add [feature tests](feature-tests.md). |
| Generated code structure or citation format | `models.py`, `records.py`, `metadata.py` and `templates/` in [`codegen/`](../tools/schema_compiler/codegen/) | [Generator tests](../tests/unit/compiler/test_schema_generation.py) and the generated diff |
| Fields and subtree edits | [`FieldReader`](../src/cdxml_om/core/registry/fields.py), [`FieldWriter`](../src/cdxml_om/core/editing/fields.py) and [`editing/tree.py`](../src/cdxml_om/core/editing/tree.py) | [Mutation tests](../tests/unit/editing/test_mutation.py) and [content models](../tests/unit/runtime/test_content_model_integration.py) |
| Object identity and references | [`registry/objects.py`](../src/cdxml_om/core/registry/objects.py) and [`editing/references.py`](../src/cdxml_om/core/editing/references.py) | [Indexes](../tests/unit/runtime/test_registry_indexes.py) and [lifetime and rollback](../tests/unit/runtime/test_runtime_lifecycle.py) |
| Fonts and colors | [`schema/resources.py`](../src/cdxml_om/core/schema/resources.py) and [`editing/resources/plans.py`](../src/cdxml_om/core/editing/resources/plans.py) | [Resource lookup](../tests/unit/runtime/test_resources.py) and [edits](../tests/unit/editing/test_resource_edits.py) |
| Compatibility with large drawings | [S27 and S31 regression tests](../tests/roundtrip/test_feng_energy_diagrams.py) | Two structural round trips, arrow links, areas, rich text and exact restoration after batch edits |
| Save and reopen in ChemDraw | [Skydive task packs (Chinese)](zh-CN/skydive.md) and [corpus records](chemdraw-corpus.md) | Per-file observations tied to application versions, tracked separately from [feature coverage](coverage.md) |

The [developer guide](developer-guide.md) lists all checks and the release
workflow. [RDKit comparisons](rdkit-differential.md) provide an optional
molecular graph check.
