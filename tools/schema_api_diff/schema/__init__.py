"""Compare two schema snapshots with the same compiler rules."""

from __future__ import annotations

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import Schema

from ..report import Changes, SchemaApiDiff
from .fields import compare_fields
from .models import compare_enums, compare_objects


def compare_schemas(before: Schema, after: Schema) -> SchemaApiDiff:
    """Report changes to models, fields, collections, references and enums."""
    out = Changes()
    out.record(
        "schema-version-changed", "schema.version", before.version, after.version, breaking=False
    )
    old, new = SchemaIndex(before), SchemaIndex(after)
    compare_objects(old, new, out)
    compare_fields(old, new, out)
    compare_enums(old, new, out)
    return SchemaApiDiff(before.version, after.version, out.ordered())
