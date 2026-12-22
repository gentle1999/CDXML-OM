# Schema maintenance

English | [简体中文](zh-CN/schema-maintenance.md)

The canonical YAML files under `schema/canonical/` are the source of truth for
generated public models. The compiler and API-diff command consume those files
through the same schema IR loader and validator. Neither tool runs as part of
the installed runtime package.

The API-diff loader reads the four canonical files only; the `objects.yaml`
snapshot includes its validation exceptions. It does not load the repository's
other schema evidence or override files as extra API declarations.

## Compare API snapshots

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
