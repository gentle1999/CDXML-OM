# Compatibility and preservation

English | [简体中文](zh-CN/compatibility.md)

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
parent collection. `.schemes` remains a compatibility alias for
`document.reaction_schemes`.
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
treated as document IDs. Typed allocation reserves document IDs and raw
reference IDs observed at load or reindex, plus IDs introduced by typed
mutations, for the document lifetime. It does not rescan the tree on each
allocation. Local Font IDs are independently allocated and validated per
table.

Font and color links have generated resolved sibling properties while keeping
their raw integer/index fields available. For example, `TextRun.font_id` stays
an integer and `TextRun.font_resource` resolves it against the unique root
FontTable using FontTable-local IDs. A missing, duplicate, or ambiguous table
entry raises `ResourceResolutionError`; document object lookup never includes
font IDs. Color resource properties such as `TextRun.color_resource` resolve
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
Safe deletion currently accepts document-scoped targets only because font and
color resource links have separate scopes; resource/table deletion is rejected
until those links can be checked. Lower-level collection removal and raw XML
edits remain less restrictive escape hatches.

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
normalized. `LineHeight`, `LabelLineHeight`, and `CaptionLineHeight` accept
integers or the exact token `"auto"`, which remains a string in the object
model and serialized XML. For `Bond.bond_circular_ordering`, each nonzero slot
resolves to a `Bond` and each zero slot resolves to `None`; the tuple keeps the
original slot order. Zero has this meaning only for `BondCircularOrdering`.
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
the direct segments clears their previous child tails). The archived SDK says
Spectrum data is stored in CDXML PCDATA, but the pinned sources do not establish
a numeric sample separator/encoding. This API is lexical, not a spectrum
parser; it does not resolve or fetch entities.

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
to tree structure, document IDs, or reference attributes, call
`document.reindex()` before indexed lookup, reference resolution, or reverse
reference queries. Reindexing retains IDs the allocator observed earlier in the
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
CambridgeSoft SDK documentation. The checked-in corpus currently has 13 files:
two unchanged RDKit-hosted samples whose embedded metadata names ChemDraw
6.0.1, and 11 unchanged contributor-reported exports created in Windows
ChemDraw 25.5.0.5789. Their manifest records the distinct
provenance and redistribution basis. Embedded application metadata and
contributor reports are not independent ChemDraw verification; all 13 files
remain marked `not-verified` for application reopen. Automated parse and
round-trip checks do not change that status. The application observations
below concern separate render-sample artifacts. Binary CDX support and
chemistry adapters are not part of this runtime. The core package has no RDKit
dependency.

The reasoning behind the conservative ID, reference, mixed-content, and
resource-linking boundaries is recorded in
[ADR 0001](adr/0001-conservative-reference-and-content-boundaries.md).

## Application observations

The user reports that the six current files other than the curve probe opened
and rendered normally in Windows ChemDraw Professional 25.5.0.5789. The earlier
two-point 2D+3D curve payload (SHA-256
`abb94c07688e56763deb6a73e57bccc69cc6f60d69758f9b54b60525ef39d28c`) produced
“vector too long”; the curve probe has since been regenerated with a
source-grounded 2D candidate and is pending retest. No screenshots or
independently reproducible application artifact were supplied. See the
[sample guide](../examples/render_samples/README.md) for the observed-file
hashes and source notes. The changed curve has not been rechecked, and none of
these reports changes the source-bound `ChemDrawVerified` status.
