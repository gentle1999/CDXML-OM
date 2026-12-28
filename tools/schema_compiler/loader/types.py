"""Load datatypes and their optional enumerated vocabularies."""

from __future__ import annotations

from tools.schema_compiler.ir import DatatypeSpec, EnumSpec, EnumValueSpec

from .records import Record


def datatype_spec(row: Record) -> DatatypeSpec:
    return DatatypeSpec(
        id=row.text("id"),
        python_type=row.text("python_type"),
        kind=row.text("kind"),
        codec=row.text("codec"),
        minimum=row.optional_number("minimum"),
        maximum=row.optional_number("maximum"),
        status=row.text("status"),
        provenance=row.provenance(),
    )


def enum_spec(row: Record) -> EnumSpec:
    values = tuple(
        EnumValueSpec(
            name=value.text("name"),
            xml_value=value.text("xml_value"),
            cdx_value=value.optional_integer("cdx_value"),
        )
        for value in row.rows("values")
    )
    return EnumSpec(
        id=row.text("id"),
        python_name=row.text("python_name"),
        underlying_datatype=row.text("underlying_datatype"),
        representation=row.text("representation"),
        values=values,
        status=row.text("status"),
        provenance=row.provenance(),
    )
