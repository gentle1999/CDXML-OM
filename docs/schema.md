# Canonical schema and compiler

English | [简体中文](zh-CN/schema.md)

Canonical files live in `schema/canonical/`; source manifests and notes live in
`schema/sources/`; reviewed compatibility exceptions belong in
`schema/overrides/`. The compiler converts YAML into frozen, slotted Python IR
objects. No runtime package module loads YAML.

![DTD, SDK and CDXML sources become candidates for review before compiling canonical definitions to Python.](assets/guide/en/schema.svg)

All four YAML files use format version 2. In `properties.yaml`, each
property declares an `owners` list of object IDs. A property on a single
object uses the same form, for example `owners: [node]`. The importer merges
owners by ID and the compiler checks them against the object declarations.

The canonical schema generates a thin static model for every one of the 53
declarations in the pinned DTD, including `CDXMLRoot`, XML-only constructs,
and the 15 declared tags absent from the SDK object inventory. The generated
models expose all 762 DTD owner/attribute pairs. Twenty additional SDK XML
attributes and three Curve case aliases are tracked as a separate extension
set. Source references and schema status describe evidence, not ChemDraw
acceptance; runtime behavior and test coverage are summarized separately in
[coverage](coverage.md).

Each object also stores the full recursive DTD content tree, including
`EMPTY`, `#PCDATA`, sequence, choice, and occurrence operators. The compiler
retains these trees in immutable runtime metadata while keeping the existing
flat child collection declarations. Validation applies complete ordered
matching to known direct children and significant PCDATA. Typed child creation
uses the same source model to find a legal representable insertion gap without
moving existing or opaque nodes. Unknown extension elements are preserved and
excluded from DTD matching.

Every object definition declares an explicit ID scope (`document`, `local`, or
`none`). Drawing/document objects use document scope; Font IDs are scoped to
their FontTable; tables, text runs, and color rows have no object-ID scope.
Each child collection also declares its public Python name explicitly in the
canonical object schema. The compiler emits that name verbatim and does not
infer a plural from an XML tag or class name; see the
[API naming guide](api-naming.md) to match XML spellings to Python names.
Shared binary properties are represented once with an explicit owner list.
Properties stored as character data (`TextRun.content` and direct lexical
`Spectrum.data`) declare text storage rather than pretending to be XML
attributes. String enums may omit numeric CDX values when the SDK does not
document them. A DTD `CDATA` field is not upgraded to a richer semantic type
without source evidence; known points, references, enums, lists, and
context-dependent ObjectTag values use their explicit codecs.

The [drawing field table](compatibility.md#python-types-for-drawing-fields) lists
numeric and binary interfaces backed by ChemDraw files and drawing tests.
`alpha`, `bgalpha` and `ArrowEquilibriumRatio` use the finite floating-point
convention exercised by the renderer. The pinned DTD declares these as `CDATA`.
`ShowPrimeLabels` and the two plasmid marker positioning fields have separate
ChemDraw evidence and do not change the pinned DTD coverage denominator.

CDX object/property IDs are included only when directly supported by source
evidence. XML `id` attributes do not automatically imply CDX object IDs or
global ID scope. The schema lock hashes canonical inputs and records external
source digests only when source bytes are actually available locally.

Run `python -m tools.schema_compiler check`, `build`, or `coverage` from the
repository root. Generation is deterministic. Commit the files under
`src/cdxml_om/_generated/` alongside changes to the canonical schema.

In `_generated/_metadata/`, each object and enum has its own module. Properties
are grouped by owner, with shared properties defined once. Generated definitions
use the private helper `cite(source_id, locator)` to link to evidence. Read
the resolved records from `cdxml_om._generated._metadata`, for example
`PROPERTY_METADATA["bond.display"].provenance`. Runtime imports need only the
generated Python modules.

Generation sorts imports and formats generated Python with Ruff from the
development extra; Ruff remains a development dependency and is not required
to use the runtime package. For offline DTD/SDK evidence import and candidate
diffs, see the [schema ingestion guide](ingestion.md).
