"""Compare field bindings, read and write types, and reference scopes."""

from __future__ import annotations

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import PropertySpec, ReferenceSpec, ResourceReferenceSpec

from ..report import Changes


def _resource_reference_summary(
    resource_reference: ResourceReferenceSpec | None,
) -> dict[str, object] | None:
    if resource_reference is None:
        return None
    return {
        "field_name": resource_reference.field_name,
        "target": resource_reference.target,
        "scope": resource_reference.scope,
        "selector": resource_reference.selector,
        "index_offset": resource_reference.index_offset,
    }


def _reference_summary(reference: ReferenceSpec | None) -> dict[str, object] | None:
    if reference is None:
        return None
    return {
        "target_type": reference.target_type,
        "many": reference.many,
        "null_sentinel": reference.null_sentinel,
    }


def _field_summary(item: PropertySpec) -> dict[str, object]:
    return {
        "id": item.id,
        "name": item.name,
        "xml_name": item.xml_name,
        "storage": item.storage,
        "datatype": item.datatype,
        "codec": item.codec,
        "required": item.required,
        "default": item.default,
        "cardinality": item.cardinality,
        "enum": item.enum,
        "reference": _reference_summary(item.reference),
        "resource_reference": _resource_reference_summary(item.resource_reference),
    }


def _effective_field_type(prop: PropertySpec, index: SchemaIndex) -> dict[str, object]:
    """Describe the generated Python type and its schema-backed runtime codec."""
    codec = None
    datatype = None
    enum_name = None
    if prop.reference is None:
        if prop.enum is not None:
            enum_name = index.enums[prop.enum].python_name
        else:
            spec = index.datatypes[prop.datatype]
            codec = prop.codec or spec.codec
            datatype = {
                "id": spec.id,
                "python_type": spec.python_type,
                "kind": spec.kind,
                "codec": spec.codec,
                "minimum": spec.minimum,
                "maximum": spec.maximum,
            }
    field = index.field_type(prop)
    return {
        "python_type": field.python_type,
        "descriptor": field.descriptor,
        "write_type": field.write_type,
        "creation_type": field.creation_type,
        "storage": prop.storage,
        "datatype": datatype,
        "codec": codec,
        "enum": enum_name,
        "reference": _reference_summary(prop.reference),
    }


def _resource(path: str, old: PropertySpec, new: PropertySpec, out: Changes) -> None:
    before = _resource_reference_summary(old.resource_reference)
    after = _resource_reference_summary(new.resource_reference)
    if before is None or after is None:
        out.transition("resource-reference", path, before, after)
        return
    for name, kind in (
        ("field_name", "resource-reference-renamed"),
        ("target", "resource-reference-target-changed"),
        ("scope", "resource-reference-scope-changed"),
        ("selector", "resource-reference-selector-changed"),
        ("index_offset", "resource-reference-index-offset-changed"),
    ):
        out.record(kind, f"{path}/{name}", before[name], after[name])


def _reference(
    path: str, old: ReferenceSpec | None, new: ReferenceSpec | None, out: Changes
) -> None:
    if old is None or new is None:
        out.transition(
            "reference", path, _reference_summary(old), _reference_summary(new), added_breaks=True
        )
        return
    out.record("reference-target-changed", f"{path}/target_type", old.target_type, new.target_type)
    out.record("reference-many-changed", f"{path}/many", old.many, new.many)
    out.transition(
        "reference-null-sentinel",
        f"{path}/null_sentinel",
        old.null_sentinel,
        new.null_sentinel,
        added_breaks=True,
    )


def compare_fields(old: SchemaIndex, new: SchemaIndex, out: Changes) -> None:
    for key in old.properties.keys() | new.properties.keys():
        before, after = old.properties.get(key), new.properties.get(key)
        left = set(before.owners) if before else set[str]()
        right = set(after.owners) if after else set[str]()
        for owner in left ^ right:
            out.transition(
                "field",
                f"objects/{owner}/fields/{key}",
                _field_summary(before) if before and owner in left else None,
                _field_summary(after) if after and owner in right else None,
                added_breaks=after is not None and after.required and after.default is None,
            )
        if before is None or after is None:
            continue
        old_type = _effective_field_type(before, old)
        new_type = _effective_field_type(after, new)
        for owner in left & right:
            path = f"objects/{owner}/fields/{key}"
            out.record("field-renamed", f"{path}/name", before.name, after.name)
            out.record(
                "field-xml-name-changed", f"{path}/xml_name", before.xml_name, after.xml_name
            )
            out.record("field-type-changed", path, old_type, new_type)
            out.record(
                "field-requiredness-changed", f"{path}/required", before.required, after.required
            )
            out.record("field-default-changed", f"{path}/default", before.default, after.default)
            _resource(f"{path}/resource_reference", before, after, out)
        _reference(f"properties/{key}/reference", before.reference, after.reference, out)
