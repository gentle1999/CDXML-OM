"""Render metadata records as Python constructor expressions."""

from __future__ import annotations

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import (
    ChildSpec,
    ContentModelSpec,
    DatatypeSpec,
    EnumSpec,
    ObjectSpec,
    PropertySpec,
    ResourceReferenceSpec,
    SourceRef,
)

from .syntax import call, literal, mapping_expr, tuple_expr


def citations(refs: tuple[SourceRef, ...]) -> str:
    """Keep the first source spelling in schema order for each URI and locator."""
    seen: set[tuple[str, str]] = set()
    entries: list[str] = []
    for ref in refs:
        identity = (ref.uri, ref.locator)
        if identity not in seen:
            seen.add(identity)
            entries.append(f"cite({literal(ref.source)}, {literal(ref.locator)})")
    return tuple_expr(entries)


def datatype_record(spec: DatatypeSpec) -> str:
    return call(
        "DatatypeMetadata",
        python_type=literal(spec.python_type),
        kind=literal(spec.kind),
        codec=literal(spec.codec),
        minimum=literal(spec.minimum),
        maximum=literal(spec.maximum),
        status=literal(spec.status),
        provenance=citations(spec.provenance),
    )


def enum_record(spec: EnumSpec) -> str:
    values = (
        call(
            "EnumValueMetadata",
            name=literal(value.name),
            xml_value=literal(value.xml_value),
            cdx_value=literal(value.cdx_value),
        )
        for value in spec.values
    )
    return call(
        "EnumMetadata",
        python_name=literal(spec.python_name),
        underlying_datatype=literal(spec.underlying_datatype),
        representation=literal(spec.representation),
        values=tuple_expr(values),
        status=literal(spec.status),
        provenance=citations(spec.provenance),
    )


def _resource_record(ref: ResourceReferenceSpec | None) -> str:
    if ref is None:
        return "None"
    return call(
        "ResourceReferenceMetadata",
        field_name=literal(ref.field_name),
        target=literal(ref.target),
        scope=literal(ref.scope),
        selector=literal(ref.selector),
        index_offset=literal(ref.index_offset),
        provenance=citations(ref.provenance),
    )


def property_record(prop: PropertySpec, index: SchemaIndex) -> str:
    ref = prop.reference
    return call(
        "PropertyMetadata",
        owners=literal(prop.owners),
        name=literal(prop.name),
        xml_name=literal(prop.xml_name),
        storage=literal(prop.storage),
        cdx_id=literal(prop.cdx_id),
        cdx_constant=literal(prop.cdx_constant),
        datatype=literal(prop.datatype),
        codec=literal(prop.codec or index.datatypes[prop.datatype].codec),
        required=literal(prop.required),
        default=literal(prop.default),
        cardinality=literal(prop.cardinality),
        reference_target=literal(ref.target_type if ref else None),
        reference_many=literal(ref.many if ref else False),
        reference_null_sentinel=literal(ref.null_sentinel if ref else None),
        enum=literal(prop.enum),
        status=literal(prop.status),
        provenance=citations(prop.provenance),
        xml_aliases=literal(prop.xml_aliases),
        resource_reference=_resource_record(prop.resource_reference),
    )


def _child_record(child: ChildSpec) -> str:
    return call(
        "ChildMetadata",
        object_type=literal(child.object_type),
        collection_name=literal(child.collection_name),
        min_occurs=literal(child.min_occurs),
        max_occurs=literal(child.max_occurs),
    )


def _content_model(model: ContentModelSpec) -> tuple[list[str], str]:
    """Emit children first to keep type inference shallow even for deep DTD trees."""
    declarations: list[str] = []

    def visit(node: ContentModelSpec) -> str:
        children = tuple_expr(visit(child) for child in node.children)
        name = f"_CONTENT_MODEL_{len(declarations):04d}"
        expression = call(
            "ContentModel",
            kind=literal(node.kind),
            occurrence=literal(node.occurrence),
            name=literal(node.name),
            children=children,
        )
        declarations.append(f"{name}: ContentModel = {expression}")
        return name

    root = visit(model)
    return declarations, root


def object_declarations(obj: ObjectSpec) -> str:
    declarations: list[str] = []
    optional: dict[str, str] = {}
    if obj.content_model is not None:
        declarations, optional["content_model"] = _content_model(obj.content_model)
        declarations.append("")
    if obj.chemdraw_tag is not None:
        optional["chemdraw_tag"] = literal(obj.chemdraw_tag)

    keys = (literal(prop_id) for prop_id in obj.properties)
    record = call(
        "ObjectMetadata",
        python_name=literal(obj.python_name),
        xml_tag=literal(obj.xml_tag),
        cdx_id=literal(obj.cdx_id),
        cdx_constant=literal(obj.cdx_constant),
        category=literal(obj.category),
        id_scope=literal(obj.id_scope),
        allowed_parents=literal(obj.allowed_parents),
        status=literal(obj.status),
        children=tuple_expr(_child_record(child) for child in obj.children),
        properties=mapping_expr(f"{key}: PROPERTY_METADATA[{key}]" for key in keys),
        **optional,
        provenance=citations(obj.provenance),
    )
    declarations.append(f"OBJECT_METADATA_ENTRY = {record}")
    return "\n".join(declarations)
