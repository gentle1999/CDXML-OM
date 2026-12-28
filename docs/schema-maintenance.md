# Schema maintenance

English | [简体中文](zh-CN/schema-maintenance.md)

The canonical YAML files under `schema/canonical/` are the source of truth for
generated public models. The compiler and API-diff command consume those files
through the same schema IR loader and validator. Neither tool runs as part of
the installed runtime package.

The API-diff loader reads the four canonical files only; the `objects.yaml`
snapshot includes its validation exceptions. It does not load the repository's
other schema evidence or override files as extra API declarations.

## Regenerate the Python package

![DTD, SDK and CDXML sources become candidates for review before compiling canonical definitions to Python.](assets/guide/en/schema.svg)

After editing the canonical schema or compiler, run both commands from the
repository root.

```sh
uv run --no-sync python -m tools.schema_compiler build
uv run --no-sync python -m tools.schema_compiler check
```

Both commands render the complete package in a temporary directory. Ruff
sorts imports and removes unused imports in one pass, then formats the tree
in a second pass. `check` compares the result with the working tree.
`build` writes changed files and removes obsolete Python files that carry
the generated notice. If an unexpected Python file lacks the notice,
`build` stops before modifying the project.

The compiler lives in `tools/schema_compiler/`. Start with `generate.py` for
the build steps and schema lock. `index.py` resolves IDs and field types for
both the generator and the API comparison tool. Under `codegen/`, edit
`layout.py` for model and creation module placement and import order,
`models.py` for descriptors and registries, and `creation.py` for input records
and collection signatures. Use `records.py` for metadata values and citations
and `metadata.py` for metadata module layout. The
[package entry point](../src/cdxml_om/__init__.py) lists public models and enums.
The fixed metadata classes and `cite` helper live in `codegen/templates/`.
They are Python source files that the compiler reads as text, so a clean
build can start without an existing generated package.

## Compare API snapshots

The compiler and importer write format 2. The comparison tool can also read
version 1 snapshots. It converts single `owner` entries into `owners` lists in
memory and reports the file version separately from changes to the API.

`tools.schema_api_diff` compares two schema snapshots without editing either
one. Each input can be a project root, a `schema/` directory, or a directory
containing the four canonical YAML files. Compare the current schema with a
baseline from Git or another checkout:

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/old-checkout/schema/canonical \
  schema/canonical
```

Text output is intended for review. Use JSON for automation:

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/old-checkout schema --format json
```

Reports are deterministic and include schema version changes, added/removed
classes and fields, Python class/field/collection renames, field type and
requiredness/default changes, reference target/cardinality changes, and enum
or enum-member changes. Reference null-sentinel additions, removals, and value
changes are reported separately as breaking at
`properties/<property-id>/reference/null_sentinel`; the effective field type
also records whether list slots are nullable. Reports also include resolved
resource-reference additions, removals, renames, and resolution changes, along
with recursive DTD content-model changes. Content-model changes are
conservatively marked as potentially breaking because they can alter accepted
child structure or legal insertion positions. Stable schema IDs are used to
match declarations; changing an ID appears as a removal and an addition because
the tool cannot infer that two unrelated IDs represent a rename. Additions are marked
additive; removals and behavior-changing edits are marked breaking. Review the
report in context before deciding whether a change is safe for users.

An object's `xml_tag` is its DTD name. An optional `chemdraw_tag` records
an exact spelling observed in a source file and used for new elements.
Declare it with the source and locator in `schema/overrides/full_schema.yaml`
as well as in the canonical schema. The comparison reports `chemdraw-tag-changed`
as breaking because it changes the tag written by collection creation.

## Compare two wheels

Different generator versions can produce different signatures from the same
schema. Inspect the two distributions before release.

```sh
uv run --no-sync python -m tools.schema_api_diff compare-wheels \
  /path/to/previous.whl /path/to/current.whl --format json
```

The tool parses Python source in each archive without installing or importing
the packages. It checks public exports, classes, members, creation records and
enums. Review removals, changes to existing declarations and new required keys
in existing records. Widening the accepted input type also triggers a warning.
Both comparison commands accept `--fail-on-breaking` to exit with status 2 on
potentially breaking changes. Check the impact with type tests and installed
runtime tests. Static comparison cannot verify dynamic members or behavior.

## Check the pinned upstream DTD

The explicit developer command fetches the configured upstream DTD and checks
its bytes against the digest recorded in `schema/schema.lock.json`:

```sh
uv run --no-sync python -m tools.schema_api_diff check-upstream-dtd
```

This command requires network access and is never run by package import,
runtime parsing, schema comparison, or ordinary tests. It checks whether the
upstream bytes still match the locally pinned digest; it does not update the
schema lock or canonical schema. Review changed source bytes and update the
schema through the normal evidence and code-generation workflow. When a full
checkout needs a local DTD copy, follow the explicit download, digest-check,
and install instructions in the [source notes](../schema/sources/README.md).
No automatic network check is required for routine development or CI.
