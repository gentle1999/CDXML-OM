"""Validate datatype definitions and enumeration representations."""

from __future__ import annotations

import keyword
import math

from tools.schema_compiler.codec_specs import DATATYPE_CODECS, PROPERTY_CODECS
from tools.schema_compiler.ir import DatatypeSpec

from .context import VALID_STATUSES, ValidationContext


def _range_problem(datatype: DatatypeSpec) -> str | None:
    lower, upper = datatype.minimum, datatype.maximum
    bounds = [value for value in (lower, upper) if value is not None]
    if bounds and datatype.kind not in {"integer", "float"}:
        return "only numeric datatypes may set bounds"
    if any(isinstance(value, float) and not math.isfinite(value) for value in bounds):
        return "numeric bounds must be finite"
    if datatype.kind == "integer" and any(type(value) is not int for value in bounds):
        return "integer datatypes require integer bounds"
    if lower is not None and upper is not None and lower > upper:
        return "minimum exceeds maximum"
    if datatype.id in {"object_id", "local_id"}:
        # The allocator reserves zero for explicit IDs and starts automatic IDs at one.
        if lower is None or upper is None or lower < 0 or upper < 1:
            return "ID allocation requires nonnegative bounds with at least one positive ID"
    return None


def validate_datatypes(ctx: ValidationContext) -> None:
    for datatype in ctx.schema.datatypes:
        location = f"datatype:{datatype.id}"
        if datatype.status not in VALID_STATUSES:
            ctx.add("INVALID_STATUS", f"invalid status {datatype.status!r}", location)
        if not datatype.provenance:
            ctx.add("MISSING_PROVENANCE", "datatype requires provenance", location)
        if datatype.kind not in {
            "integer",
            "string",
            "float",
            "boolean",
            "geometry",
            "sequence",
            "structured",
        }:
            ctx.add("INVALID_DATATYPE_KIND", f"invalid kind {datatype.kind!r}", location)
        spec = DATATYPE_CODECS.get(datatype.codec)
        if not datatype.codec.isidentifier():
            ctx.add("INVALID_CODEC", f"invalid codec name {datatype.codec!r}", location)
        elif datatype.codec in PROPERTY_CODECS:
            ctx.add("INCOMPATIBLE_CODEC", "codec requires property metadata", location)
        elif spec is None:
            ctx.add("UNSUPPORTED_CODEC", f"unknown codec {datatype.codec!r}", location)
        elif (datatype.kind, datatype.python_type) != (spec.kind, spec.python_type):
            ctx.add(
                "CODEC_TYPE_MISMATCH",
                f"{datatype.codec!r} requires kind {spec.kind!r} and type {spec.python_type!r}",
                location,
            )
        expected = {"object_id": "object_id", "local_id": "integer"}.get(datatype.id)
        if expected is not None and expected != datatype.codec:
            ctx.add("INVALID_ID_CODEC", f"ID datatype requires codec {expected!r}", location)
        if problem := _range_problem(datatype):
            ctx.add("INVALID_DATATYPE_RANGE", problem, location)


def validate_enums(ctx: ValidationContext) -> None:
    for enum in ctx.schema.enums:
        location = f"enum:{enum.id}"
        if enum.status not in VALID_STATUSES:
            ctx.add("INVALID_STATUS", f"invalid status {enum.status!r}", location)
        if not enum.provenance:
            ctx.add("MISSING_PROVENANCE", "enum requires provenance", location)
        if not enum.python_name.isidentifier() or keyword.iskeyword(enum.python_name):
            ctx.add("INVALID_ENUM_NAME", f"invalid Python enum name {enum.python_name!r}", location)
        if enum.underlying_datatype not in ctx.index.datatypes:
            ctx.add(
                "UNRESOLVED_DATATYPE",
                f"unresolved enum underlying datatype {enum.underlying_datatype!r}",
                location,
            )
        if enum.representation not in {"int", "str", "intflag"}:
            ctx.add(
                "INVALID_ENUM_REPRESENTATION",
                f"invalid representation {enum.representation!r}",
                location,
            )
        if enum.representation in {"int", "intflag"} and enum.underlying_datatype != "integer":
            ctx.add("ENUM_REPRESENTATION_TYPE", "integer enum requires integer datatype", location)
        if enum.representation == "str" and enum.underlying_datatype != "string":
            ctx.add("ENUM_REPRESENTATION_TYPE", "string enum requires string datatype", location)
        if not enum.values:
            ctx.add("EMPTY_ENUM", "enum must define at least one value", location)

        for attribute, label in (("name", "member name"), ("xml_value", "XML enum value")):
            values: list[tuple[str | int, str]] = [
                (getattr(value, attribute), location) for value in enum.values
            ]
            ctx.unique(values, "DUPLICATE_ENUM_VALUE", label)
        ctx.unique(
            [(value.cdx_value, location) for value in enum.values if value.cdx_value is not None],
            "DUPLICATE_ENUM_VALUE",
            "CDX enum value",
        )
        for value in enum.values:
            if not value.name.isidentifier() or keyword.iskeyword(value.name):
                ctx.add("INVALID_ENUM_MEMBER", f"invalid member name {value.name!r}", location)
            if enum.representation in {"int", "intflag"} and value.cdx_value is None:
                ctx.add(
                    "MISSING_ENUM_CDX_VALUE",
                    "integer enum member requires a verified CDX numeric value",
                    location,
                )
