# XML fidelity and encodings

English | [简体中文](zh-CN/xml-fidelity.md)

CDXML-OM keeps the parsed `lxml` document tree as the serialization source.
Typed wrappers read and edit that tree, so unmodeled extensions and document
structure remain available after unrelated typed edits.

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

## Retained XML

The parser does not load external DTD subsets, resolve external entities, or
access the network. Internal DTD declarations and unresolved entity references
can remain in the retained tree. Comments, processing instructions, CDATA sections,
namespaces, unknown elements and attributes, mixed text, and child order are
retained and can be serialized again. Namespaced elements remain opaque when
their expanded name differs from a modeled CDXML element; for example,
`{urn:vendor}n` is not dispatched as the unnamespaced `n` model.

Typed field access is lazy. Reading a typed value does not rewrite its source
attribute. Assigning a field writes the new value to that field's XML
attribute; unrelated raw attributes and unknown subtrees remain in the retained
tree. Raw `lxml` access remains available through `document.tree` and each
wrapper's `raw_element`.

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
