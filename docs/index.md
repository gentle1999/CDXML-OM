# CDXML-OM documentation

English | [简体中文](zh-CN/index.md)

This documentation describes the typed XML object model, the source evidence
it covers, and its conservative compatibility boundaries. It does not claim
complete CDXML grammar validation or ChemDraw interoperability.

## User guides

- [User guide](user-guide.md) — opening, navigating, editing, creating, text,
  reactions, validation, and raw XML access.
- [Feature support](feature-support.md) — supported models and APIs, exact
  pinned-source scope, and explicit limits.
- [Public API naming](api-naming.md) — Python names for generated model
  collections, fields, acronyms, and source spelling exceptions.
- [Compatibility and preservation](compatibility.md) — parsing, identity,
  mixed content, mutation, and validation behavior.
- [XML fidelity and encodings](xml-fidelity.md) — accepted encodings, retained
  structures, and structural versus lexical guarantees.
- [Runtime performance](performance.md) — reproducible 1k/10k/50k indexed
  lookup benchmark methodology and results.
- [ChemDraw corpus and application evidence](chemdraw-corpus.md) — provenance,
  structural round trips, candidate preparation, and application verification.
- [Interactive examples](examples.md) — three bilingual notebooks and safe
  execution/update commands.

## Developer guides

- [Developer guide](developer-guide.md) — evidence-first schema and runtime
  changes, code generation, tests, and release checks.
- [Architecture](architecture.md) — generated schema and retained-tree runtime.
- [Schema and compiler](schema.md) — canonical schema, static generation, and
  provenance.
- [Schema maintenance](schema-maintenance.md) — offline API snapshot diffs and
  explicit pinned-source hash checking.
- [Offline ingestion](ingestion.md) — safe local-source candidate imports.
- [Specification evidence baseline](specification-baseline.md) — DTD/SDK source
  facts and unresolved source anomalies.
- [Coverage methodology](coverage.md) — denominators, test evidence, and fresh
  report commands.
- [Optional RDKit differential checks](rdkit-differential.md) — a development-
  only graph comparison that imports no RDKit into the runtime package.
- [Feature-to-test index](feature-tests.md) — all 762 DTD attribute cases,
  grouped by exact XML owner.
- [Release process](releasing.md) — version tags, artifact checks, PyPI Trusted
  Publishing, and GitHub releases.
- [Release artifact audit](release-audit.md) — package contents, DTD source
  boundary, and maintainer follow-up.

## Architecture decisions

- [ADR 0001: conservative references, IDs, and mixed content](adr/0001-conservative-reference-and-content-boundaries.md)
- [ADR 0002: semantic static metadata organization](adr/0002-semantic-static-metadata.md)

The repository [README](../README.md) contains installation and a runnable
quick-start example. See the [Chinese documentation index](zh-CN/index.md) for
Simplified Chinese pages.
