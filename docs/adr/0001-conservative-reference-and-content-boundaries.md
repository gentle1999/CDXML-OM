# ADR 0001: Conservative reference, ID, and mixed-content boundaries

English | [简体中文](../zh-CN/adr/0001-conservative-reference-and-content-boundaries.md)

- Status: Accepted
- Date: 2026-10-05

## Context

CDXML combines document object IDs, table-local resource IDs, ID arrays, and
mixed XML content. Some source constructs are only partially described by the
pinned DTD and SDK evidence. The object model must remain loss-preserving when
the target or resource semantics are ambiguous, rather than inferring meaning
from an XML attribute name or a likely chemistry convention.

## Decisions

1. **ID scope is explicit schema metadata.** Only generated object types marked
   `document` participate in document lookup and reference resolution. Font
   IDs are local to their FontTable; TextRun and Color have no object ID. An
   unknown tag's `id` attribute is never assumed to be a document object ID.
   Typed allocation reserves opaque IDs observed during the document lifetime.
   ID and reverse-reference lookup use document-scoped indexes; raw structural,
   ID, or reference edits require an explicit `document.reindex()`. IDs
   observed and removed between reindexes remain in the allocator's history,
   but transient raw values that were never indexed cannot be remembered.
2. **ReactionStep object arrays resolve conservatively.** `reactants`,
   `products`, and `arrows` expose tuples of generic `CDXMLElement` wrappers,
   not chemically narrowed model types. This preserves valid variation such
   as legacy arrows represented by `<graphic>`. Raw numeric IDs remain
   accessible when a reference is dangling or ambiguous; assignment validates
   all targets before changing XML.
3. **TextRun content edits do not destroy opaque mixed content.** Reads are
   non-mutating and expose character data. Replacing `.content` is supported
   only when the run has no child nodes; otherwise a structured mutation error
   is raised. This avoids silently deleting elements, comments, or other
   retained content nested in a run.
4. **Resource links use explicit scope-specific metadata.** Font IDs resolve
   only within the unique root FontTable. Color indexes 0 and 1 are immutable
   built-in black and white values; indexes from 2 address rows in the unique
   root ColorTable. Without a table, indexes 2 and 3 resolve to the sourced
   default white and black values. The raw numeric attributes remain available
   beside generated resolved-resource properties, and missing or ambiguous
   links raise `ResourceResolutionError`. Resource helpers deduplicate only
   exact plain rows; unknown attributes or nested content keep rows distinct.
   Creating the first ColorTable inserts white and black at indexes 2 and 3
   before a custom color so existing default-index links retain their meaning.
5. **Safe document identity operations are explicit.** Document-object IDs
   cannot be assigned through normal fields. `document.rename_id()` validates
   and atomically updates known inbound references by default;
   `update_references=False` is an explicit low-level option. Safe
   `document.delete()` refuses externally referenced targets. Collection
   removal remains an unchecked escape hatch.
6. **DTD content models govern validation and typed insertion.** The canonical
   schema retains the complete recursive source model alongside flattened
   collection metadata. Validation matches known direct children and
   significant text without repairing XML; typed creation selects a
   representable legal gap and preserves opaque nodes in place.

![A bond uses the document registry to look up node 6. A text run looks up font 6 in its font table.](../assets/guide/en/id-scopes.svg)

## Consequences

The parser and serializer preserve raw IDs, resource indexes, and mixed content
alongside these scoped views. Object references and resource links remain
separate relationships with separate duplicate and ambiguity rules. Chemical
reaction validation still requires application-level interpretation outside
this runtime. Serialization preserves XML structure, not original source
bytes.

See [compatibility notes](../compatibility.md), [coverage](../coverage.md),
and the [offline schema ingestion guide](../ingestion.md).
