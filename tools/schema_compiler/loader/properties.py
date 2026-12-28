"""Decode scalar fields, document references and table-local resource selectors."""

from __future__ import annotations

from tools.schema_compiler.ir import PropertySpec, ReferenceSpec, ResourceReferenceSpec

from .records import Record
from .yaml_input import issue


def _reference(row: Record) -> ReferenceSpec | None:
    target = row.optional_text("reference")
    if target is not None:
        return ReferenceSpec(
            target_type=target,
            many=row.flag("reference_many"),
            null_sentinel=row.optional_integer("reference_null_sentinel"),
        )
    for key in ("reference_null_sentinel", "reference_many"):
        if row.data.get(key) is not None:
            raise issue("SCHEMA_FIELD", f"{key!r} requires a reference declaration", row.location)
    return None


def _resource_reference(row: Record | None) -> ResourceReferenceSpec | None:
    if row is None:
        return None
    return ResourceReferenceSpec(
        field_name=row.text("field_name"),
        target=row.text("target"),
        scope=row.text("scope"),
        selector=row.text("selector"),
        index_offset=row.integer("index_offset", 0),
        provenance=row.provenance(),
    )


def property_spec(row: Record) -> PropertySpec:
    if "owner" in row.data or "owners" not in row.data:
        raise issue("SCHEMA_FIELD", "declare property owners with an 'owners' list", row.location)
    return PropertySpec(
        id=row.text("id"),
        owners=row.strings("owners"),
        name=row.text("name"),
        xml_name=row.text("xml_name"),
        storage=row.text("storage", "attribute"),
        datatype=row.text("datatype"),
        codec=row.optional_text("codec"),
        cdx_id=row.optional_integer("cdx_id"),
        cdx_constant=row.optional_text("cdx_constant"),
        required=row.flag("required"),
        default=row.scalar("default"),
        cardinality=row.text("cardinality", "one"),
        reference=_reference(row),
        resource_reference=_resource_reference(row.nested("resource_reference")),
        enum=row.optional_text("enum"),
        status=row.text("status"),
        provenance=row.provenance(),
        xml_aliases=row.strings("xml_aliases"),
    )
