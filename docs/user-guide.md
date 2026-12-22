# User guide

English | [简体中文](zh-CN/user-guide.md)

CDXML-OM exposes typed Python wrappers over the original XML document. Start
with the [README quick start](../README.md); this guide covers common document
tasks and links to the precise [support boundaries](feature-support.md).

## Open a document

Pass a local path to `from_file()`. If a caller already has the original XML
bytes, pass them to `from_string()` so the XML encoding declaration and BOM can
be interpreted by the XML parser:

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_file("drawing.cdxml")
# Or: document = CDXMLDocument.from_string(xml_bytes)
```

For an already-decoded Python string, `from_string(text)` parses it as UTF-8
and corrects a stale encoding label in its XML declaration. These methods
accept local input; they do not fetch URLs or external entities. See
[XML fidelity and encodings](xml-fidelity.md) for byte encodings, DTD behavior,
and preservation details.

## Navigate objects

Parent collections follow the CDXML hierarchy and return live views. Use them
when the parent is known. `find()` scans the document in XML order; `get()`
uses the document's indexed object IDs and can check the expected wrapper type:

```python
from cdxml_om import Bond, Node

page = document.pages[0]
fragment = page.fragments[0]
nodes = fragment.nodes.all()
carbon = document.get(Node, 12)
all_bonds = document.find(Bond)
```

An ID lookup returns `None` when no matching document-scoped object exists. A
duplicate document ID raises an ambiguity error rather than selecting one
element. Font IDs are local to a FontTable; they are not document-object IDs.
See [compatibility](compatibility.md) for scope and lookup details.

## Edit fields

Generated properties expose typed values. Assigning one validates and encodes
that field while leaving unrelated XML attributes in the retained document:

```python
carbon.charge = -1
carbon.position = (12.5, 8.0)
```

Coordinates are represented by `Point2D` when read. `raw_attributes` returns a
read-only snapshot of all XML attributes, including attributes without a typed
field. Field names and special spellings are listed in the
[public API naming guide](api-naming.md).

## Create objects

Create through the parent collection that models the XML relationship. Required
fields are checked before insertion. Document-scoped IDs are allocated for
new document objects, and reference fields accept wrappers from the same
document:

```python
page = document.pages.create()
fragment = page.fragments.create()
carbon = fragment.nodes.create(element=6, position=(0.0, 0.0))
oxygen = fragment.nodes.create(element=8, position=(10.0, 0.0))
bond = fragment.bonds.create(begin=carbon, end=oxygen, order=1)
```

`create()` is available on parent-scoped collections. Document-wide
collections such as `document.find()` results are navigational; create through
the object's parent collection. Creation validates all supplied fields before
inserting the child, so a failed create leaves the XML unchanged. When the
parent has a known DTD content model, `create()` chooses a legal insertion gap
and leaves existing and unknown nodes in place. If existing recognized children
already make a legal order impossible, or expressing the insertion would
require rewriting mixed text, it raises `MutationError` instead of moving
content.

## Keep IDs and references safe

Document-scoped `id` properties are read-only through normal assignment:
`node.id = 9` raises `MutationError`. Use `document.rename_id()` to validate a
new unique ID and rewrite every known, parseable inbound scalar or list
reference as one atomic edit:

```python
from cdxml_om import CDXMLDocument, Node

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="6"/>'
    '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
    "</fragment></page></CDXML>"
)
node = document.get(Node, 3)
assert node is not None
document.rename_id(node, 9)
assert document.get(Node, 9) is node
```

The target must be the current attached wrapper from this document and have a
valid document-scoped ID. Duplicate and previously reserved IDs are rejected.
All reference values are prepared before XML changes, so a failed rename leaves
the document unchanged. Passing `update_references=False` is an explicit unsafe
choice: it changes the ID while leaving old inbound reference values dangling.

`document.references_to(node)` returns indexed `ObjectReference` records with
`source`, `property_id`, and `target_id`. Safe deletion refuses external
references by default and reports them structurally:

```python
from cdxml_om import CDXMLDocument, Node, ObjectDeletionError

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="6"/>'
    '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
    "</fragment></page></CDXML>"
)
node = document.get(Node, 3)
assert node is not None
try:
    document.delete(node)
except ObjectDeletionError as error:
    print(error.target_id)
    for reference in error.references:
        print(reference.source, reference.property_id, reference.target_id)
```

`document.delete(target, on_reference="error")` is currently for attached,
document-scoped objects. It checks known, parseable external references into
modeled document objects in the target subtree; references wholly within the
removed subtree disappear with it. Unknown XML and malformed reference-like
values cannot be interpreted or protected automatically, though validation
reports malformed values in known reference fields. The lower-level
`collection.remove(obj)` remains an unchecked detach operation. It preserves
following mixed text but does not protect inbound references.

## Edit rich text

CDXML text is represented by a `Text` object with live `runs`. Each `TextRun`
has a `content` value and formatting fields. `Text.plain_text` concatenates
descendant run text for convenient display:

```python
text = page.texts[0]
text.runs[0].content = "Updated label"
print(text.plain_text)
```

Replacing run content is allowed when the run has no child nodes. If it
contains nested or opaque XML, the setter refuses the edit to avoid deleting
that content. Unedited runs, their formatting, and their positions remain in
the retained tree.

## Fonts and colors

Raw values such as `TextRun.font_id` and `TextRun.color` remain available. The
resolved siblings `font_resource` and `color_resource` read or set the
corresponding root-table resource. Nodes provide the same relationship through
`label_font_resource` and `label_color_resource`. Resource IDs and color indexes
have their own table scope; unresolved, invalid, or ambiguous values raise
`ResourceResolutionError`, separate from document-object reference errors.

`document.fonts` and `document.colors` return tuple snapshots. The helpers reuse
an exact plain table row or create one when needed:

```python
from cdxml_om import BuiltinColor, CDXMLDocument

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><t id="2"><s>Label</s></t></page></CDXML>'
)
run = document.texts[0].runs[0]

white = document.get_or_create_color(1.0, 1.0, 1.0)
assert white is BuiltinColor.WHITE
assert document.color_table is None

font = document.get_or_create_font("Arial")
color = document.get_or_create_color(0.25, 0.5, 0.75)
run.font_resource = font
run.color_resource = color
assert run.font_id == font.id
assert run.font_resource is font
assert run.color_resource is color
```

Built-in indexes 0 and 1 represent black and white. With no `ColorTable`, raw
indexes 2 and 3 also resolve to white and black. If a custom color needs a new
table, CDXML-OM creates the default white and black rows first, then appends the
requested color. An exact existing white/black row is returned before the
built-in value; rows with opaque extra XML are kept distinct.

## Work with reactions

Reaction scheme and step collections are parent-scoped. `ReactionStep`
`reactants`, `products`, and `arrows` expose tuples of wrappers when their raw
document IDs resolve. Assign wrappers from the same document; the operation
encodes the whole reference list before changing XML:

```python
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
product_fragment = page.fragments.create()
step.reactants = (fragment,)
step.products = (product_fragment,)

raw_reactant_ids = step.raw_reference_ids("reactants")
```

Raw IDs remain available if a reference is dangling or ambiguous. The API does
not infer chemistry roles or assess chemical appropriateness.
`document.validate()` reports known schema, structure, reference, resource, and
modeled content-model issues. See the [feature support guide](feature-support.md)
for the exact reference fields.

## Validate

Validation returns a report and never repairs or rewrites the document:

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="invalid"/></fragment></page></CDXML>'
)
report = document.validate()
if not report.is_valid:
    for issue in report.errors:
        subject = issue.element.xml_tag if issue.element is not None else issue.property_id
        print(issue.category, issue.severity, issue.code, subject, issue.message)
```

Each issue has a category (`schema`, `structure`, `references`, `resources`, or
`document`) and a severity (`error`, `warning`, or `info`). `report.errors`,
`report.warnings`, and `report.infos` provide filtered views; errors determine
`is_valid`. The report covers known field codecs, required values, ID scope,
typed references, resources, parent/child rules, cardinality, and known DTD
content models for recognized direct children and significant text. Known
direct child elements outside their parent's declared model are reported as
invalid choices. Unknown extension elements stay in place but are ignored as
element tokens; significant direct text and tails around them are still checked
against the parent's content model. This is not complete DTD grammar
validation, chemical validation, or a guarantee that ChemDraw accepts or
renders the file. Check
[feature support](feature-support.md) and the [ChemDraw corpus evidence guide](chemdraw-corpus.md)
before relying on a compatibility claim.

## Use raw XML when needed

Every wrapper exposes `raw_element`, and the document exposes the complete
`lxml` tree as `document.tree`. This escape hatch is useful for extension
attributes or XML not yet represented by the schema:

```python
node.raw_element.set("VendorAttribute", "kept")
```

Raw edits bypass typed validation and incremental ID/reference index updates.
After raw changes to tree structure, document IDs, or reference attributes,
call `document.reindex()` before indexed lookup, reference resolution, or
reverse-reference queries. Typed fields and collection creation keep those
indexes synchronized. Prefer typed mutation for modeled content.

Use the safe `document.delete()` operation described above for normal object
deletion. After raw structure, ID, or reference edits, `document.reindex()` is
required before indexed lookup, reference resolution, or reverse-reference
queries. See [compatibility](compatibility.md) for current reference and
mutation semantics.

## Preservation guarantees

The retained `lxml` tree is the serialization source. Unknown tags, attributes,
comments, processing instructions, CDATA sections, namespaces, and child order
survive unrelated typed edits. The guarantee is structural and conservative at
the lexical level; output is not byte-identical to the source. See
[XML fidelity](xml-fidelity.md) for tested encodings and the exact boundary.
