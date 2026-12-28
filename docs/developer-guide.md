# Developer guide

English | [简体中文](zh-CN/developer-guide.md)

CDXML-OM is schema-driven. The four files in `schema/canonical/` define model,
field, collection, enum, and reference facts. The schema compiler loads them
into a validated IR and generates static Python under
`src/cdxml_om/_generated/`. Runtime code does not load YAML or the source DTD;
generated artifacts are changed only by running code generation.

## Start with evidence

Before changing a schema fact, read the [architecture](architecture.md),
[schema guide](schema.md), [specification baseline](specification-baseline.md),
and [source notes](../schema/sources/README.md). The offline importer can turn
a local DTD or archived SDK page into a review candidate, but it never applies
candidate data to canonical files. Follow the [ingestion guide](ingestion.md)
and verify source provenance before promotion.

The checked-in DTD is pinned by hash and is used by full-checkout schema
generation. Its current source evidence does not establish redistribution
permission; see the [release audit](release-audit.md). Do not claim that source
coverage or a round trip proves ChemDraw application compatibility.

## Change canonical schema

Edit canonical YAML, not files under `_generated/`. Use stable schema IDs and
provide provenance for facts taken from external sources.

### Add an object

Add its tag, public class name, category, ID scope, and allowed parents to
`schema/canonical/objects.yaml`. Declare parent child collections there with
explicit Python names; do not rely on generated pluralization. Add source-backed
properties to `schema/canonical/properties.yaml` and list their owner IDs.
Document-only roots, table-local IDs, and objects without IDs have distinct
scopes. Check the naming conventions in [API naming](api-naming.md).

Add a lifecycle test that creates the object through a legal parent collection,
reads/writes modeled values, serializes, reparses, and checks wrapper identity.
Unknown children and attributes around the new model should remain untouched.

### Add a property or enum

Define one property record in `properties.yaml` with stable ID, owner(s), Python
name, XML spelling, storage, datatype, requiredness/default, status, and
provenance. Use an explicit reference target or enum only when evidence
supports it; do not infer CDX IDs, reference semantics, or lexical meaning
from an XML name alone. Text-valued properties must declare text storage.

For an enum, add an entry to `enums.yaml` and list only source-backed Python
members, XML values, numeric CDX values, and representation. Link the property
to that enum in canonical schema. A removed enum member or changed numeric
value is an API compatibility event; inspect it with the schema API diff.

### Add a codec

Check the [existing codecs](../src/cdxml_om/core/codecs/) for the required XML
spellings. For a new type, follow these steps.

1. Declare the kind, read type and additional inputs in the
   [compiler's type table](../tools/schema_compiler/codec_specs.py). The compiler
   checks the schema and derives read, assignment and creation types from these
   declarations. Enums and references also need property metadata.
2. Implement the [`Codec` protocol](../src/cdxml_om/core/codecs/base.py) in the
   appropriate `core/codecs/` module. Register it in [`_CODECS`](../src/cdxml_om/core/codecs/__init__.py).
   Keep the compiler independently bootstrappable and runtime dependencies
   limited to the standard library and `lxml`.
3. Test valid and invalid values, boundary cases and round trips. If assignment
   and read types differ, cover valid assignments, subsequent reads and invalid
   inputs in [`tests/typecheck/`](../tests/typecheck/).

### Record a compatibility exception

Prefer a precise canonical declaration—such as an XML alias, explicit
reference target, or ID scope—when it is backed by evidence. Validator
exceptions are recorded in the canonical `objects.yaml` exception list and
must name a supported rule, exact target, rationale, and source provenance.
`schema_compiler check` rejects unused or incomplete exceptions. Do not add an
exception merely to silence a validation error. The offline candidate importer
and source review files are evidence tools, not alternate runtime schema
inputs.

## Generate and verify

Install locked development dependencies, check the schema, then regenerate and
check again:

```sh
uv sync --locked --extra dev
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.schema_compiler build
uv run --no-sync python -m tools.schema_compiler check
```

The project uses public PyPI as its default uv index. When updating the
lockfile, review package versions, hashes and download hosts. If a local
mirror changes the recorded sources, run `uv lock --no-config` from the
project root and check the diff before committing. Use `uv sync --locked`
for reproducible installs.

Review changes to canonical YAML, the lock, and generated files together. Run
the schema/API diff against a baseline before a release:

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/base/schema/canonical schema/canonical
```

The explicit `check-upstream-dtd` command fetches the pinned upstream bytes and
compares their digest. It is not a runtime or automatic CI network check. For
local DTD acquisition and digest verification, use the exact instructions in
the [source notes](../schema/sources/README.md). Schema/API tooling details are
in [schema maintenance](schema-maintenance.md).

## Run the checks

For focused checks, run a command such as `uv run --no-sync pytest tests/unit/editing`.
[`tests/unit/`](../tests/unit/) groups tests by `runtime/`, `editing/`, `compiler/`,
`tooling/` and `distribution/`. The top-level [`test_architecture.py`](../tests/unit/test_architecture.py)
checks import boundaries for the runtime and development tools. The
[round-trip suite](../tests/roundtrip/) covers real drawings and controlled edits.

Before submitting a schema or runtime change, run the checks used by CI:

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pyright
uv run --no-sync mypy
uv run --no-sync pytest
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.run_notebooks --check
uv run --no-sync python tools/check_package.py
```

Source-bound feature tests are declared in `tests/coverage/feature_cases.json`
and `sdk_extension_cases.json`. Add meaningful lifecycle cases for a newly
modeled feature and refresh test evidence through the documented compiler
workflow; do not increase counts without new semantic coverage. The
[coverage guide](coverage.md) defines the separate known, implemented, tested,
round-trip, and ChemDraw-verified states.

## Release

Update only `src/cdxml_om/_version.py` for a release version. Use the
[release guide](releasing.md) to lock dependencies, audit and install the exact
wheel and sdist, verify their contents, and tag the already-reviewed default
branch. Branch protection remains a repository maintainer setting; the checked
in workflow does not change GitHub settings. The package audit does not resolve
the external DTD redistribution review item.
