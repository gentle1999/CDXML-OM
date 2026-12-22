# Changelog

## Unreleased

### M1 · Migration from the prototype at `5c6671d`

- **Breaking API changes.** Update 30 collection names, six fields and
  `BioShapeType.IMMUNOGLOBIN` using the [migration table](docs/api-naming.md)
  or [中文迁移表](docs/zh-CN/api-naming.md). XML spellings are unchanged.
  The document-wide `document.schemes` alias remains available.
- Replace direct document ID assignment with `document.rename_id(obj, new_id)`.
  Use `document.delete(obj)` for reference checks and `document.reindex()`
  after raw XML edits to structure, IDs or references.
- Handle `"auto"` line heights, symbolic `Represent.attribute_id` values and
  nullable `Bond` slots in `Bond.bond_circular_ordering`. Numeric line heights
  and legacy integer property codes remain supported.
- Child insertion and validation use all 53 recursive content models.
  Check known child order, alternatives and significant text. Validation issues
  now include categories and support informational findings.
- Added 62 resolved font and color properties alongside the numeric fields,
  resource helpers, persistent ID and inbound reference indexes, and a
  [13-file corpus](docs/chemdraw-corpus.md) with structural round-trip tests.
- Locked dependencies to public PyPI with the same versions and file hashes.
  CI and release builds check the corpus and tutorial outputs. Distribution
  archives exclude the DTD, fixtures and development tools.

### Initial prototype

- Established a pinned-source static model for all 53 declarations, 762 DTD
  owner/attribute pairs, two PCDATA features, and a separately measured set of
  23 SDK extension pairs. Source-bound feature evidence covers typed reads,
  writes, mutations, and serialize/reload behavior; see the feature-support
  guide for exact denominators and limits.
- Added the immutable canonical schema IR, deterministic semantic code
  generation, generated metadata modules, and source/schema hash lock.
- Added a secure retained-`lxml` runtime with lazy typed fields, stable wrapper
  identity, scoped IDs, references, live child collections, atomic typed
  mutation, structured schema validation, and unknown-content preservation.
- Added source-reviewed value codecs for coordinates, geometry, enums, lists,
  references, mixed text, and context-dependent object tags. These mappings do
  not imply complete DTD content-model validation or chemical interpretation.
- Added offline DTD/SDK candidate ingestion, source provenance, compatibility
  guidance, bilingual documentation, and executable notebooks.
- Added strict Ruff, Pyright, and mypy checks; package verification; CI checks;
  and a tag-based release workflow. These are repository configurations, not
  evidence that a remote release has run.
- User-reported manual observations: six current sample files opened and
  rendered normally in Windows ChemDraw Professional 25.5.0.5789; an earlier
  curve payload produced “vector too long”. The replacement curve is pending
  retest. No screenshots or independent application-verification artifact
  were supplied; see the [manual sample log](examples/render_samples/README.md).
