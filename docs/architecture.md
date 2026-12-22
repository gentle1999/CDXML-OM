# Architecture

English | [简体中文](zh-CN/architecture.md)

CDXML-OM treats the CDXML schema as its source of truth. Specification evidence
is normalized into immutable schema IR, then generators emit static Python
models, enums, registries, and validation metadata. The runtime wraps the
original `lxml` tree so typed access and edits do not discard unknown elements,
attributes, or ordering.

```text
specification evidence → canonical schema → schema IR → static generators
                                                   ↓
                                  models / enums / registry / metadata
                                                   ↓
                       lossless XML wrapper → document → semantic adapters
```

The runtime keeps a full `lxml` element tree and layers secure CDXML input and
output beneath the document facade. Generated descriptors read values lazily
from generated property metadata; exact XML tags select one of the 53 static
DTD-backed wrappers while undeclared tags remain generic, navigable wrappers.
The generated `CDXMLRoot` is distinct from the handwritten `CDXMLDocument`
facade. Wrapper identity is cached by the original lxml element. Object-ID
lookup is restricted to document-scoped modeled objects; local resource IDs,
the root, and undeclared element IDs are not assumed to share that namespace.
At load and explicit reindex, the registry builds a document-scoped ID map, a
separate duplicate-ID map, and a reverse index from target IDs to source
reference properties. `document.get(id)` and `document.references_to(obj)` use
these indexes; typed ID/reference edits and typed child attachment/removal
update them incrementally. Duplicate IDs remain ambiguous rather than selecting
one element.

Typed setters and live parent-scoped child collections encode and modify
generated known properties. Canonical objects retain the recursive DTD content
tree (sequence, choice, and occurrence operators) alongside the flattened
collection metadata. Validation matches direct source-known child elements and
significant PCDATA against that tree. Typed creation chooses a legal insertion
gap before changing the DOM or reserving an ID; opaque extensions are retained
and never reordered to make a match. Removal preserves following mixed-content
text and does not cascade references. Document-scoped IDs are allocated
monotonically. Typed allocation reserves existing opaque `id` attributes and
parseable raw reference IDs observed at load or reindex for the document
lifetime; typed allocations reserve new IDs without rescanning the tree. Raw
changes to tree structure, document IDs, or reference attributes require
`document.reindex()` before indexed lookup or reference resolution. Reindexing
preserves IDs already observed by the allocator. Font IDs have an independent
table-local allocator; color rows and rich-text runs have no object ID.
Document-scoped IDs are read-only through normal field assignment;
`document.rename_id()` validates the new ID and atomically updates known
indexed inbound references by default. Its explicit
`update_references=False` option leaves those references unchanged.
`document.delete()` refuses deletion when an indexed reference from outside
the removed subtree targets the object. Lower-level collection removal remains
available without reference checks. `validate()` reports known schema
violations without rejecting load or altering the tree, including complete DTD
content-model mismatches for known direct children, child cardinality, and
illegal parent routes. Undeclared extension elements, namespaces, comments, and
processing instructions remain opaque and are excluded from DTD matching;
significant direct text participates as `#PCDATA`. Documents remain editable
when temporarily invalid. Validation does not claim complete XML DTD
validation or chemical validity. Core dependencies are intentionally limited
to `lxml`; RDKit is not a core dependency.

Generated metadata is maintained as ordinary static Python in the repository
under `cdxml_om._generated._metadata/`, organized by named objects, enums,
logical property owners/shared properties, and evidence sources. Schema
changes should be accompanied by their regenerated artifacts. The public
`schema_metadata` module is a compatibility re-export facade. Metadata objects
are frozen/slotted and shared properties retain object identity. This static
layout keeps runtime imports independent of YAML, DTD, SDK catalogs, and
compiler tooling; semantic organization and its rationale are recorded in
[ADR 0002](adr/0002-semantic-static-metadata.md).

The source order for future schema reconciliation is the current Revvity
CDXML DTD, archived CambridgeSoft SDK documentation, W3C XML requirements,
ChemDraw-generated files, and differential implementations. PyCDXML can be
consulted as historical evidence only. Imported evidence is a candidate, not an
automatic replacement for reviewed canonical definitions.
