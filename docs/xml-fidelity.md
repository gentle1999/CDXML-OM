# XML fidelity and encodings

English | [简体中文](zh-CN/xml-fidelity.md)

For a structural round trip, open the file with `CDXMLDocument.from_file` and
write with `to_file`. For logical edits, use [Canvas](canvas.md) and its normal
`save` method. The canvas records the [exporting program](compatibility.md#program-credits-on-export)
on its copy. `from_stylesheet` and `rebuild` each start a fresh document and
cannot preserve arbitrary source extensions.

CDXML-OM retains the parsed `lxml` tree, including unmodeled extensions.
[Automatic layout](layout.md) keeps geometric edits in the object model.
When you save or validate, the CDXML adapter projects changed attributes onto
an output copy. When the resulting attributes match the retained tree, the
adapter uses it directly. The file contains the projected coordinates.
Local axes set only in the native editor and extra margin constraints last for the session, even after clearing the geometry cache. [Canvas groups](geometry.md) can also store their axes in CDXML annotations.

![Carbon–oxygen fragment with the visible heading from an XML extension probe](assets/render/03_unknown_preservation.svg)

This [preservation sample](../examples/render_samples/03_unknown_preservation.cdxml) includes a namespaced note. The preview shows only the supported objects. Verify the note in the saved XML. Strict SVG export reports the unsupported page object.

For a single-field patch, set `doc.auto_layout = False` before assigning
the field. This first synchronizes any outstanding edits. Disabling layout,
requesting `doc.tree` or `item.raw_element`, or calling `doc.reindex()`
replaces the session axes and manual margins with the projected fields.
The document's `geometry_version` changes when those references are lost.
Use `item.raw_attributes` to inspect coordinates without handing off to
writable XML.

## Choosing an input method

Use `CDXMLDocument.from_file(path)` or pass bytes to
`CDXMLDocument.from_string(data)` when you have the original XML bytes. The
parser follows an XML byte-order mark or the encoding declaration. UTF-8,
UTF-8 with a BOM, UTF-16LE, and UTF-16BE are covered by the runtime tests.

Use `CDXMLDocument.from_string(text)` when the input is already a Python
Unicode string. The string is encoded as UTF-8 for parsing. If it contains an
XML declaration with another encoding label, CDXML-OM replaces that label with
UTF-8; it does not reinterpret already-decoded characters using the old label.

Serialization uses UTF-8 Unicode text by default. `to_file()` writes bytes in
the requested concrete encoding and emits a matching declaration. `from_file()`
accepts local paths; it does not fetch URLs.

Legacy encodings can use numeric character references for ordinary text and
attributes. CDATA, comments and processing instructions would preserve those
references literally. If encoding changes the document on reload, `to_string()`
and `to_file()` raise `ValueError`. Encoding checks finish before the destination
is opened, so an existing file stays intact. Use UTF-8 in this case.

`CDXMLDocument(tree)` copies the supplied XML tree, including siblings of
the root. The caller can continue editing the external tree independently.
`doc.copy()`, `copy.copy(doc)` and `copy.deepcopy(doc)` each give the new
document its own registry. Live elements, collections, geometry editors and
transactions belong to one session. To edit an element independently, copy the
document and look up the element in the copy. See the
[tree ownership tests](../tests/unit/integrity/ids/test_document_tree_ownership.py).

## Retained XML

The parser does not load external DTD subsets, resolve external entities, or
access the network. Internal DTD declarations and unresolved entity references
can remain in the retained tree. Comments, processing instructions, CDATA sections,
namespaces, unknown elements and attributes, mixed text, and child order are
retained and can be serialized again. Namespaced elements remain opaque when
their expanded name differs from a modeled CDXML element; for example,
`{urn:vendor}n` is not dispatched as the unnamespaced `n` model.

## Accessing XML after an edit

`item.raw_attributes` returns a read-only snapshot with current projected
values, including unknown attributes. Reading it, saving or drawing SVG
leaves the retained coordinate strings in place. Transforms preserve separators
and the spelling of unchanged coordinates. For a changed value, the native
editor keeps the original decimal places if they can express the result
exactly. A `Canvas` also retains explicit padding such as `1.250`. It treats a
shortest decimal such as `1.25` as a value with no fixed number of places.
For example, moving it by `0.25` gives `1.50` in the native editor and `1.5`
on the canvas. This keeps a [preview](../tests/unit/integrity/session/test_drag_controls.py)
from setting the precision of a later edit. Reopening a saved document gives
the next edit a new source spelling.

`doc.tree`, `doc.objects.tree` and `item.raw_element` return live, writable
handles. Asking for one applies pending changes to the original nodes and
keeps further OM edits visible through the handle. The document bypasses
the geometry cache while the tree can change externally. Direct XML writes
bypass layout. Finish making them and call `doc.reindex()` before indexed
lookups or further edits. This rebuilds the indexes and resumes deferred
layout. Obtain a new handle before the next round of raw XML edits.

The same synchronization applies to raw nodes returned by
`doc.objects.elements_by_id()`, `candidates()`, `reference_elements()` and
`reference_targets()`. Lazy iterators check the document when yielding a
node. For ordinary lookups, `doc.get()`, `doc.find()` and typed child
collections keep layout deferred. See the [raw node tests](../tests/unit/editing/test_raw_registry.py).

`Canvas.from_document()` and `canvas.to_document()` each create an
independently editable branch that includes the latest coordinates.
Later edits stay local to that branch. See the
[branch isolation tests](../tests/unit/editing/test_branch_ownership.py).

## Preservation guarantees

CDXML-OM aims for **structural losslessness**: after parsing and serialization,
the XML element tree, attributes, child order, document-level comments and
processing instructions, namespaces, and opaque nodes are retained. The
preservation tests compare those structures after a typed edit and a
parse–serialize–reparse cycle.

The writer is **lexically conservative** for untouched content, including
unrecognized attributes and unresolved entity references. A typed edit
canonicalizes the value it writes, and `lxml` may normalize XML syntax during
serialization.

Output is **not byte-identical** to the input. Attribute quote style, encoding,
XML declaration spelling, whitespace, and other lexical details may change.
Use the retained tree and raw attribute values when those distinctions matter;
do not use serialized byte equality as a preservation test.
