# Developer guide

English | [简体中文](zh-CN/developer-guide.md)

Pick the layer that owns the behavior. The [architecture guide](architecture.md)
follows a drawing from source XML to a logical edit and back. Run the checks
below from the repository root.

## Set up the checkout

```sh
uv sync --locked --extra dev
uv run --no-sync pytest -q
```

For RDKit inputs, structure cleanup and all drawing guides, use
`uv sync --locked --extra dev --extra rdkit`. Keep `--no-sync` on subsequent
`uv run` commands to use that environment.

## Choose a test run

| Command after `uv run --no-sync` | Scope |
| --- | --- |
| `pytest` | Fast parsing, Canvas, editing, layout, SVG and round-trip checks |
| `pytest tests/unit/svg` | An explicit directory, file or test ID replaces the default selection |
| `python -m tests.ci HEAD^` | Reproduce the automatic test selection for the last commit |
| `pytest tests` | All suites with representative object edits, movement distances and SVG views |
| `pytest tests --exhaustive` | All suites with every recorded edit and rendering combination |

Every [CI run](../.github/workflows/ci.yml) tests Python 3.11, 3.12, 3.13 and 3.14
in parallel. Keep the matrix in sync with the Python classifiers in
[`pyproject.toml`](../pyproject.toml). On pull requests and pushes to `main`, the
[selector](../tests/ci.py) chooses tests by changed file. Documentation changes
run guide and badge tests on each version, with drawing examples on 3.12 using
RDKit. Code changes run core checks, relevant suites, changed unit tests and
package verification on each version. Mixed changes also run documentation tests.

Python 3.12 handles Ruff and, for code changes, type checks, notebooks, ChemDraw
and SVG evidence, and generated files. Run `gh workflow run ci.yml --ref main`
to run `pytest tests` on all four versions. The [release workflow](../.github/workflows/release.yml)
runs exhaustive tests on 3.11 and verifies both distributions on every supported version.
The 36 installed ChemDraw samples require the [local sample directory](chemdraw-corpus.md).

## Find the code and its tests

![CDXML, the XML tree, typed fields and canvas controls in both directions. The solved OM also feeds SVG.](assets/guide/en/architecture.svg)

| Change | Start in | Focused tests under `tests/` |
| --- | --- | --- |
| Canvas, groups, templates and style sheets | [canvas](../src/cdxml_om/canvas/) and [CDS](../src/cdxml_om/io/cds.py) | `unit/canvas`, `roundtrip/test_canvas_import.py` |
| Molecules, reactions and stereochemistry | [importers](../src/cdxml_om/canvas/importers/) and [cleanup](../src/cdxml_om/canvas/cleanup/) | `unit/rdkit`, [native cleanup replays](cleanup.md#comparison-with-native-chemdraw-cleanup) |
| Logical controls and native fields | [adapters](../src/cdxml_om/canvas/adapters/) and [layout](../src/cdxml_om/layout/) | `unit/authority`, `unit/layout`, `unit/unification`, `unit/incremental` |
| Commit, rollback, identity and numbering | [core](../src/cdxml_om/core/) and [ID registry](../src/cdxml_om/core/ids/) | `unit/editing`, `unit/integrity`, `unit/observation`, `unit/runtime` |
| Page geometry and rendering | [geometry](../src/cdxml_om/geometry/) and [svg](../src/cdxml_om/svg/) | `unit/geometry`, `unit/svg`, [controlled edits](layout.md#39-controlled-edits) |
| Fields, codecs and generated models | [canonical schema](../schema/canonical/) and [compiler](../tools/schema_compiler/) | `unit/compiler`, `coverage`, `typecheck` |
| Guides, examples and packages | [examples](../examples/), [tools](../tools/) and [package configuration](../pyproject.toml) | `unit/tooling`, `unit/rdkit/test_drawing_guides.py`, `unit/distribution` |

Pass the listed paths to pytest with the `tests/` prefix. For example,
`uv run --no-sync pytest -q tests/unit/incremental tests/unit/observation`
checks dependency invalidation and read isolation. Also check
[import boundaries](../tests/unit/test_architecture.py) and
[round trips](../tests/roundtrip/) when changing shared behavior.

For a documentation change, edit both languages, add new navigation links to
both [indexes](index.md) and register the pair in
[test_documentation.py](../tests/unit/tooling/test_documentation.py).
[Examples](examples.md) lists scripts for refreshing the SVGs and notebooks.

## Start with evidence

The four files in `schema/canonical/` define the model, field, collection,
enum and reference data used to generate static Python in `src/cdxml_om/_generated/`.
The runtime does not load YAML or the source DTD.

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

In the development environment, check the schema before and after regenerating the models.

```sh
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

Run these checks in the development environment. To include every chemical
input test, synchronize both extras before pytest. The corpus and SVG commands
validate recorded files and hashes without launching ChemDraw.

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pyright
uv run --no-sync mypy
uv run --no-sync pytest tests
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.run_notebooks --check
uv run --no-sync python -m tools.chemdraw_corpus validate
uv run --no-sync python -m tools.svg_coverage check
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
