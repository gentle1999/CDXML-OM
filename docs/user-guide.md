# User guide

English | [简体中文](zh-CN/user-guide.md)

CDXML-OM exposes typed Python wrappers over the original XML document. Start
with the [README quick start](../README.md); this guide covers common document
tasks and links to the precise [support boundaries](feature-support.md).

See [SVG export and comparison](svg.md) to inspect a drawing before or after edits.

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

Parent collections are live views. `find()` returns a list in XML order.
For generated models, it wraps only matching elements. `get()` looks up
document IDs and can check the expected wrapper type.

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

Set `carbon.geometry.position = (12.5, 8.0)` to move the atom. See
[Group and transform objects](geometry.md) to edit a selection or choose
a reference point. The example below targets the `p` field directly.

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

`document.pages` is a child collection on the root, so it supports creation.
Document-wide views such as `document.texts` and `document.groups` provide
navigation. Choose `page.texts` or another parent's text collection for insertion.

### Create a batch

`create_many()` accepts an iterable of field mappings and returns the new
objects in input order. Create the nodes first, then use the attached nodes
as endpoints in a second batch. The final call deliberately reuses an ID to
check that a failed batch leaves the document intact.

```python
from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.creation import NodeValues

document = CDXMLDocument.from_string("<CDXML/>")
fragment = document.pages.create().fragments.create()
rows: list[NodeValues] = [
    {"element": 6, "position": (0.0, 0.0)},
    {"element": 8, "position": (10.0, 0.0)},
    {"element": 7, "position": (20.0, 0.0)},
]
a, b, c = fragment.nodes.create_many(rows)
bonds = fragment.bonds.create_many([{"begin": a, "end": b}, {"begin": b, "end": c}])
assert bonds[0].end is bonds[1].begin is b

before = document.to_string()
try:
    fragment.nodes.create_many([{"element": 6}, {"id": a.id}])
except MutationError:
    assert document.to_string() == before
else:
    raise AssertionError("Duplicate ID accepted")
assert document.validate().is_valid
```

`create_many()` copies each mapping and its list values as they arrive.
A generator can reuse a dictionary, coordinate list or reference list across
rows. Each row keeps the values it yielded, including the original model
instances in a reference list. After consuming the input, the method checks
fields, references and the parent content model. Explicit IDs take priority.
Omitted IDs get unused numbers.
The entire batch occupies one consecutive range. If insertion would require
moving existing nodes or rewriting mixed text, the call fails. Each call
commits independently, so a failed bond batch leaves earlier nodes intact.

mypy and Pyright check keyword names and record fields, including the required
`begin` and `end` endpoints of a `Bond`. Inline dictionaries work directly.
For a separately prepared list, import `NodeValues`, `BondValues` or another
model's record from `cdxml_om.creation`. The runtime checks numeric ranges,
ID conflicts, document ownership and XML order.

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

`TextRun.font_id` and `TextRun.color` store the font ID and color index.
Read or assign the corresponding resources through `font_resource` and
`color_resource`. A node uses `label_font_resource` and `color_resource`.
Missing, invalid or ambiguous resources raise `ResourceResolutionError`.
Its `reason` attribute distinguishes the three cases.

`document.fonts` and `document.colors` return tuple snapshots. This example
assigns a font and color to a label, renumbers the font, moves the color
and deletes an unused blue row. The label keeps the same resources throughout.

```python
from cdxml_om import BuiltinColor, CDXMLDocument, Color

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

document.rename_font_id(font, 7)
assert run.font_id == 7 and run.font_resource is font

blue = document.get_or_create_color(0.0, 0.0, 1.0)
assert isinstance(color, Color) and isinstance(blue, Color)
assert run.color == 4
document.move_color(color, 5)
assert run.color == 5 and run.color_resource is color
document.delete_resource(blue)
assert run.color == 4 and run.color_resource is color
assert document.validate().is_valid
```

Built-in indexes 0 and 1 represent black and white. With no `ColorTable`, raw
indexes 2 and 3 also resolve to white and black. If a custom color needs a new
table, CDXML-OM creates the default white and black rows first, then appends the
requested color. When the drawing already uses index 2 or 3, calling
`create_color_table()` or `root.color_tables.create()` also creates both rows.
An exact white or black row takes precedence over a built-in value. Rows
carrying extra XML stay distinct.

Automatic font ID allocation skips missing IDs with existing users. Color
positions cannot skip a number. Appending a row that would capture a dangling
color link fails, so repair the affected numeric link first.

**Use CDXML indexes when moving colors.** The first row, `document.colors[0]`,
has index 2. The custom color above moves from 4 to 5 and returns to 4 when
the preceding blue row is deleted. Both `move_color()` and `delete_resource()`
adjust explicit color links declared in the schema. `rename_font_id()`
updates the font and its links even if a document object has the same number.

Direct assignment to `font.id` also updates known font links.
`delete_resource()` refuses to remove a referenced row or the last row in a
table. External object references to modeled descendants inside a row also
block deletion. Unknown attributes retain their original numbers. A low-level
collection `remove()` skips these checks and can leave text pointing at a
different resource.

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

Read `item.raw_attributes` for a snapshot that includes current coordinates
and extension attributes. For a writable handle, use `item.raw_element` or
`document.tree`. This synchronizes the retained tree, so existing handles
can observe later changes. For example, add a vendor attribute as follows.

```python
node.raw_element.set("VendorAttribute", "kept")
node.document.reindex()
```

Call `document.reindex()` after raw edits to refresh indexes and resume
[deferred layout](layout.md). Do this before reading collections, resolving
links or editing again. If a tag change selects a different model, reacquire the wrapper.
Typed operations keep the indexes synchronized automatically.

`document.validate()` checks the projected XML and leaves the live indexes
untouched. See [compatibility](compatibility.md) for details.

## Preservation guarantees

The CDXML adapter projects geometric changes onto the retained structure.
Unknown tags, attributes,
comments, processing instructions, CDATA sections, namespaces, and child order
survive unrelated typed edits. The guarantee is structural and conservative at
the lexical level; output is not byte-identical to the source. See
[XML fidelity](xml-fidelity.md) for tested encodings and the exact boundary.
