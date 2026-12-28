# ADR 0002: Semantically organized static metadata

English | [简体中文](../zh-CN/adr/0002-semantic-static-metadata.md)

Status: accepted

## Context

The full source-backed schema produces metadata for hundreds of properties,
53 element models, enums, codecs, child routes, and source references. A single
generated module was unwieldy, but splitting it into numbered size-based
chunks would make ownership and review arbitrary. Runtime package consumers
must also remain independent of build-time YAML, DTD, SDK catalogs, and compiler
tools.

## Decision

The compiler generates static Python in `cdxml_om._generated._metadata/`.
Each object and enum has its own module. Properties are grouped by owner,
and owners import a single definition of each shared property. Separate
modules hold the frozen metadata types, datatype definitions and source URIs.

Generated metadata cites evidence in place. For example, the display property
of a bond includes `cite("revvity_dtd", "b Display enumeration; default Solid")`.
The private helper in `provenance.py` looks up the source ID in the read-only
`SOURCE_URIS` mapping in `sources.py`. It caches each `ProvenanceMetadata`
record by resolved URI and locator so source aliases share one record.

The four read-only tables live in `_generated._metadata`. Record classes
live in `_generated._metadata.types`.
Generated wrapper classes, registries, enums, and metadata are static imports;
the runtime does not parse JSON/YAML schema files, interpret the schema, or use
`exec`/`eval`/JIT model construction. Python imports the static modules
normally. Schema changes should be accompanied by the generated artifacts. The
compiler deterministically sorts imports and formats emitted source. It checks
the generated tree recursively, rejects unexpected files, and only removes
stale Python files bearing the generated-file notice.

![Tracing the Display property from bond metadata through cite to its source URI](../assets/guide/en/metadata.svg)

## Consequences

Reviewers can read a source ID and locator next to the definition they support.
Within each provenance tuple, the compiler keeps the first occurrence of each
URI and locator pair in schema order. Consumers can inspect the resulting
records in the metadata tables, for example
`PROPERTY_METADATA["bond.display"].provenance`.

This layout is an implementation organization, not a claim of complete DTD
grammar or ChemDraw behavior. Coverage remains reported independently by the
source-bound feature evidence system.
