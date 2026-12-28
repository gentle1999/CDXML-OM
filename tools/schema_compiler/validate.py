"""Run independent schema checks in deterministic diagnostic order."""

from __future__ import annotations

from tools.schema_compiler.errors import SchemaIssue
from tools.schema_compiler.ir import Schema
from tools.schema_compiler.validation.context import ValidationContext
from tools.schema_compiler.validation.names import validate_names, validate_runtime_names
from tools.schema_compiler.validation.objects import validate_members, validate_objects
from tools.schema_compiler.validation.properties import validate_properties
from tools.schema_compiler.validation.types import validate_datatypes, validate_enums


def validate_schema(schema: Schema, *, check_runtime_names: bool = True) -> tuple[SchemaIssue, ...]:
    """Return all detectable schema issues in stable order."""
    ctx = ValidationContext(schema)
    validate_names(ctx)
    if check_runtime_names:
        validate_runtime_names(ctx)
    validate_objects(ctx)
    validate_properties(ctx)
    validate_datatypes(ctx)
    validate_enums(ctx)
    validate_members(ctx)
    return ctx.finish()
