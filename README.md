# CDXML-OM

English | [简体中文](README.zh-CN.md)

[![Python ≥3.11](https://img.shields.io/badge/Python-%E2%89%A53.11-blue)](pyproject.toml) [![MIT License](https://img.shields.io/badge/License-MIT-blue)](LICENSE) [![Single-source version](https://img.shields.io/badge/Version-single--source%20configuration-1f6feb)](src/cdxml_om/_version.py) [![Typed package](https://img.shields.io/badge/Typing-py.typed-blue)](src/cdxml_om/py.typed) [![Strict type checks](https://img.shields.io/badge/Types-Pyright%20%2B%20mypy%20strict-8a2be2)](pyproject.toml)

[![Ruff lint and format](https://img.shields.io/badge/Ruff-lint%20%2B%20format%20configured-46a2f1)](pyproject.toml) [![Pytest suite](https://img.shields.io/badge/Tests-pytest%20configured-0a9edc)](tests/) [![CI and releases configured](https://img.shields.io/badge/CI%20%2B%20release-GitHub%20Actions%20configured-lightgrey)](.github/workflows/release.yml) [![Generated static models](https://img.shields.io/badge/Models-53%20static%20wrappers-2ea44f)](docs/architecture.md) [![CDXML XML model](https://img.shields.io/badge/XML-lxml%20tree%20preservation-00599c)](docs/compatibility.md)

[![Pinned DTD scope](https://img.shields.io/badge/Pinned%20DTD-53%20elements%20%2F%20762%20pairs-2ea44f)](docs/feature-support.md) [![PCDATA and SDK extension scope](https://img.shields.io/badge/PCDATA%20%2B%20SDK-2%2F2%20%2B%2023%2F23%20round--trip-2ea44f)](docs/feature-support.md) [![Bilingual documentation](https://img.shields.io/badge/Docs-English%20%2B%20Simplified%20Chinese-blue)](docs/index.md) [![Runtime dependencies](https://img.shields.io/badge/Runtime-lxml%20%2B%20optional%20RDKit-blue)](pyproject.toml) [![ChemDraw paired fixtures](https://img.shields.io/badge/ChemDraw%20paired%20fixtures-58%2F59-blue)](docs/chemdraw-corpus.md)

These 15 badges describe static configuration and source scope, not live CI,
package-index, or download statistics. The pinned-source test counts do not
imply complete DTD grammar conformance or ChemDraw application verification.

CDXML-OM is a typed, schema-driven Python object model for reading, editing,
validating, and writing ChemDraw CDXML documents. Its generated runtime maps
all 53 elements and 762 owner/attribute pairs in the pinned Revvity DTD, plus a
separately measured set of SDK-documented XML extensions.

## Features

- Draw on a new [canvas](docs/canvas.md) or open CDXML with `Canvas.from_file()`.
  Edit levels, molecules and arrows in centimetres and export both CDXML and SVG.
  `canvas.layout()` preserves source extensions. `canvas.rebuild()` constructs
  a fresh drawing from the logical objects.
  [Draw S31](examples/feng_s31/draw.py) or [move an intermediate and its labels](examples/feng_s31/edit.py).
- Start from a [ChemDraw style sheet](docs/stylesheets.md) with
  `Canvas.from_file("journal.cds")` or reuse the settings of a CDXML template. With the optional RDKit
  extra, create editable molecules and reactions from RDKit objects, SMILES, MOL
  blocks, InChI or RXN blocks. [Draw the same scene in two styles](examples/rdkit_drawing/draw.py).
- [Clean up structures, reactions and contracted sequences](docs/stylesheets.md#automatic-and-manual-cleanup).
  New drawings use automatic layout. Opening CDXML preserves the original arrangement.
  Use `clean_up=False` to keep a supplied 2D pose when creating an object.
  See the [comparison with native ChemDraw cleanup](docs/stylesheets.md#comparison-with-native-chemdraw-cleanup).
- Preview a group of edits with `tx.flush()`. A
  [canvas transaction](docs/canvas.md#preview-and-commit-a-group-of-edits)
  or [document transaction](docs/layout.md#native-document-transactions)
  commits on normal exit and rolls back if an exception leaves the block.
- Typed models, fields, enums, and live child collections generated from a
  reviewed canonical schema.
- Retains the complete `lxml` tree, including unknown tags, attributes, and
  ordering; wrapper identity is stable for each underlying element.
- Secure local XML parsing without network access or external-entity loading.
- [Group and transform objects](docs/geometry.md) with `obj.geometry` or
  `doc.geometry(*items)`. Edit positions and endpoints in page coordinates
  or along a group's local axes, rotate or scale a selection, and save groups in CDXML.
  Once established, the local origin stays fixed when you move individual
  members. The default rotation center follows the contents.
- [Automatic layout](docs/layout.md) resolves the edits needed for a query
  or export. Independent components on the same sheet can remain pending. Use
  `cdxml_om.geometry.coordinates_of(obj)` for projected
  control fields and [`resolve_page(page)`](docs/layout.md#inspect-the-resolved-drawing)
  for effective positions, connections and diagnostics.
  Use `doc.update_atom()` for a combined element and hydrogen edit or set
  `doc.auto_layout = False` for a single-field patch.
- [Export a page to SVG](docs/svg.md) using its current coordinates, labels,
  bonds and drawing objects. Rendering uses only the runtime dependency.
- Retains recursive DTD content rules; validation checks known child order and
  choices, and typed child creation inserts at a legal position when possible.
- Source-bound feature tests cover typed reads, writes, mutations and
  serialization. File-level interoperability is tracked separately.

In [three Windows ChemDraw 25.5.0.5789 experiments](docs/chemdraw-corpus.md),
**58 of 59** source fixtures passed both save/reopen scenarios. The original
`mol1` still shows overlapping labels and an extra H query label. The revised
[visual curve probe](examples/render_samples/README.md) opened at 100% zoom
without the earlier “vector too long” error. These file-level observations
are separate from the feature catalog (`ChemDrawVerified=0`).

## Install from a checkout

The repository version is a development release; these instructions install
from the checkout rather than assuming a package-index release.

```bash
# From the repository root; installs the package and its runtime dependency.
uv sync

# Or, using pip from the repository root:
python -m pip install -e .
```

Python 3.11 or newer is required. The only required runtime dependency is
`lxml`. To run the molecular and reaction input example from the repository root,
use `uv run --extra rdkit python examples/rdkit_drawing/draw.py` or install the
extra with `python -m pip install -e '.[rdkit]'`.

## Versioning and releases

The single version source is `src/cdxml_om/_version.py`. Hatchling reads its
`__version__` assignment without importing the runtime package; `cdxml_om.__version__`
and built distribution metadata come from that same value. For a release, edit
only that assignment, then run `uv lock`, `uv sync`, and
`uv run python tools/check_package.py` before building or publishing. The uv
cache key includes the version file so editable metadata is refreshed after a
version change. Do not add a second version literal to `pyproject.toml` or
`__init__.py`. The tag-triggered build and publishing procedure is documented in
the [release guide](docs/releasing.md).

## Example

This example starts with an empty document, creates and edits a small graph,
validates it, writes it, reloads it, and checks that bond references resolve to
the reloaded node wrappers:

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_string("<CDXML/>")
page = document.pages.create()
fragment = page.fragments.create()
carbon = fragment.nodes.create(element=6, position=(0.0, 0.0))
oxygen = fragment.nodes.create(element=8, position=(10.0, 0.0))
bond = fragment.bonds.create(begin=carbon, end=oxygen, order=1)

bond.order = 2
oxygen.charge = -1
report = document.validate()
assert report.is_valid, report.errors

document.to_file("example.cdxml")
reloaded = CDXMLDocument.from_file("example.cdxml")
reloaded_fragment = reloaded.pages[0].fragments[0]
reloaded_bond = reloaded_fragment.bonds[0]
assert reloaded_bond.begin is reloaded_fragment.nodes[0]
assert reloaded_bond.end is reloaded_fragment.nodes[1]
assert reloaded.validate().is_valid
```

To insert multiple nodes or bonds at once, use [`create_many()`](docs/user-guide.md#create-a-batch)
on their parent collection. Each batch validates its inputs and commits as one edit.

Font and color resource links have resolved siblings while preserving their raw
numeric fields: `run.font_id` remains the table-local ID, while
`run.font_resource` returns its `Font` row. `run.color_resource` resolves to a
`Color` row or a `BuiltinColor` value for the reserved/default colors.
`document.get_or_create_font(...)` and `document.get_or_create_color(...)`
reuse exact plain rows and preserve vendor-specific content.

Validation checks known schema constraints and modeled direct DTD content; it
is not chemical validation or complete XML DTD validation. Unknown extensions
remain opaque and are ignored by content matching. Removing an object does not cascade or rewrite
its references. See the [feature-support guide](docs/feature-support.md) for
the exact mapped elements and boundaries. Use `document.references_to(node)`
to find modeled fields that point to an object. Structural, ID, or reference
changes made through `raw_element` require `document.reindex()` before reading
collections, looking up IDs, resolving links or editing again. To keep known
resource links consistent, use [`rename_font_id()`, `move_color()` and
`delete_resource()`](docs/user-guide.md#fonts-and-colors).

## Export SVG

Use `document.to_svg()` for the current drawing or render one of the
[manual samples](examples/render_samples/README.md) from the checkout.

```bash
python -m cdxml_om.svg examples/render_samples/02_reaction_and_resources.cdxml -o reaction.svg
```

The [SVG guide](docs/svg.md) covers page selection, diagnostics, limitations
and offline comparisons with PNGs exported by ChemDraw.
The [SVG feature matrix](docs/svg-coverage.md) links drawings to visual checks and known differences.

## Interactive notebooks

Install the optional notebook tools with `uv sync --extra notebooks`. The
[notebook guide](docs/examples.md) links three bilingual examples covering
core edits, richer document features, validation, and preservation. Execute and
check their saved outputs with:

```bash
uv run --no-sync python -m tools.run_notebooks --check
```

The runner uses temporary kernels and working directories, not a security
sandbox; execute only reviewed, trusted notebooks.

## Development

Install development tools and run the schema, style, typing, and test checks:

```bash
uv sync --extra dev
uv run python -m tools.schema_compiler check
uv run python -m tools.schema_compiler build
uv run python -m tools.schema_compiler coverage
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run mypy
uv run pytest
uv run --no-sync python -m tools.run_notebooks --check
```

Project documentation is indexed at [docs](docs/index.md). The package is
licensed under the [MIT License](LICENSE).

The [public API naming guide](docs/api-naming.md) lists generated collection
and field names alongside their XML spellings.
