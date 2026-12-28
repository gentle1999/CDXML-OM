"""Check object identity scopes, parents, children and generated model members."""

from __future__ import annotations

import keyword

from tools.schema_compiler.ir import ObjectSpec

from .content import validate_content_model
from .context import VALID_STATUSES, ValidationContext
from .names import XML_NAME


def _identity(ctx: ValidationContext, obj: ObjectSpec, location: str) -> None:
    if obj.id_scope not in {"document", "local", "none"}:
        ctx.add(
            "INVALID_ID_SCOPE",
            f"invalid ID scope {obj.id_scope!r}; expected document, local, or none",
            location,
        )
    id_property = next(
        (
            ctx.index.properties[property_id]
            for property_id in obj.properties
            if property_id in ctx.index.properties
            and ctx.index.properties[property_id].name == "id"
        ),
        None,
    )
    has_id_property = id_property is not None
    if obj.id_scope != "none" and not has_id_property:
        ctx.add(
            "MISSING_SCOPED_ID_PROPERTY",
            "scoped object requires an object ID property",
            location,
        )
    if obj.id_scope == "document" and id_property is not None:
        if id_property.datatype != "object_id":
            ctx.add(
                "DOCUMENT_ID_DATATYPE",
                "document-scoped object IDs must use the object_id datatype",
                location,
            )
    if obj.id_scope == "local" and id_property is not None:
        if id_property.datatype != "local_id":
            ctx.add(
                "LOCAL_ID_DATATYPE",
                "local object IDs must use the local_id datatype",
                location,
            )
    if obj.id_scope == "none" and has_id_property:
        ctx.add(
            "UNSCOPED_ID_PROPERTY",
            "object without an ID scope cannot expose an ID property",
            location,
        )


def _collections(ctx: ValidationContext, obj: ObjectSpec, location: str) -> None:
    if len(set(obj.allowed_parents)) != len(obj.allowed_parents):
        ctx.add("DUPLICATE_PARENT", "allowed parent list contains a duplicate", location)
    for parent in obj.allowed_parents:
        if parent != "$document" and parent not in ctx.index.objects:
            ctx.add("UNRESOLVED_PARENT", f"unresolved parent object {parent!r}", location)
        owner = ctx.index.objects.get(parent)
        if owner is not None and not any(child.object_type == obj.id for child in owner.children):
            ctx.add("PARENT_CHILD_MISMATCH", f"no collection on parent {parent!r}", location)

    if len(set(obj.properties)) != len(obj.properties):
        ctx.add("DUPLICATE_PROPERTY_LINK", "property list contains a duplicate", location)
    for property_id in obj.properties:
        if property_id not in ctx.index.properties:
            ctx.add("UNRESOLVED_PROPERTY", f"unresolved property {property_id!r}", location)

    collection_names: set[str] = set()
    child_types: set[str] = set()
    for child in obj.children:
        if child.object_type in child_types:
            ctx.add(
                "DUPLICATE_CHILD_TYPE",
                f"multiple collections for {child.object_type!r}",
                location,
            )
        child_types.add(child.object_type)
        if child.object_type not in ctx.index.objects:
            ctx.add("UNRESOLVED_CHILD", f"unresolved child object {child.object_type!r}", location)
        if not child.collection_name.isidentifier() or keyword.iskeyword(child.collection_name):
            ctx.add(
                "INVALID_COLLECTION_NAME",
                f"invalid collection name {child.collection_name!r}",
                location,
            )
        if child.collection_name in collection_names:
            ctx.add(
                "CHILD_COLLECTION_COLLISION",
                f"duplicate collection {child.collection_name!r}",
                location,
            )
        collection_names.add(child.collection_name)
        if child.min_occurs < 0 or (
            child.max_occurs is not None and child.max_occurs < child.min_occurs
        ):
            ctx.add("INVALID_CARDINALITY", "invalid child occurrence bounds", location)


def validate_objects(ctx: ValidationContext) -> None:
    object_numeric: list[tuple[int, str]] = []
    for obj in ctx.schema.objects:
        location = f"object:{obj.id}"
        validate_content_model(ctx, obj, location)
        if obj.status not in VALID_STATUSES:
            ctx.add("INVALID_STATUS", f"invalid status {obj.status!r}", location)
        _identity(ctx, obj, location)
        if not obj.provenance:
            ctx.add("MISSING_PROVENANCE", "object requires provenance", location)
        if not obj.python_name.isidentifier() or keyword.iskeyword(obj.python_name):
            ctx.add("INVALID_PYTHON_NAME", f"invalid class name {obj.python_name!r}", location)
        if not XML_NAME.fullmatch(obj.xml_tag):
            ctx.add("INVALID_XML_NAME", f"invalid XML tag {obj.xml_tag!r}", location)
        if obj.chemdraw_tag is not None:
            if not XML_NAME.fullmatch(obj.chemdraw_tag):
                ctx.add("INVALID_XML_NAME", f"invalid ChemDraw tag {obj.chemdraw_tag!r}", location)
            if obj.xml_tag == "CDXML":
                ctx.add("INVALID_ROOT_TAG", "the root tag must remain exactly CDXML", location)
        if obj.cdx_id is not None:
            if not 0x8000 <= obj.cdx_id <= 0xFFFF:
                ctx.report(
                    "INVALID_OBJECT_NAMESPACE",
                    f"object numeric ID {obj.cdx_id:#x} is outside the object-tag namespace",
                    location,
                )
            object_numeric.append((obj.cdx_id, location))
            if not obj.cdx_constant:
                ctx.add(
                    "MISSING_CDX_CONSTANT", "numeric object ID requires its CDX constant", location
                )
        elif obj.cdx_constant is not None:
            ctx.add("MISSING_CDX_ID", "CDX constant requires a numeric object ID", location)
        _collections(ctx, obj, location)
    ctx.unique(object_numeric, "DUPLICATE_OBJECT_CDX_ID", "object numeric ID")


def validate_members(ctx: ValidationContext) -> None:
    """Cross-check links once validation has visited both objects and properties."""
    for obj in ctx.schema.objects:
        property_names: set[str] = set()
        for key in obj.properties:
            prop = ctx.index.properties.get(key)
            if prop is not None:
                property_names.add(prop.name)
                if view := ctx.index.value_view(prop):
                    property_names.add(view.name)
                if prop.resource_reference is not None:
                    property_names.add(prop.resource_reference.field_name)
        for child in obj.children:
            if child.collection_name in property_names:
                ctx.add(
                    "MODEL_ATTRIBUTE_COLLISION",
                    f"child collection {child.collection_name!r} collides with property",
                    f"object:{obj.id}",
                )
            if (
                child.object_type in ctx.index.objects
                and obj.id not in ctx.index.objects[child.object_type].allowed_parents
            ):
                ctx.add(
                    "CHILD_PARENT_MISMATCH",
                    f"{child.object_type!r} does not allow parent {obj.id!r}",
                    f"object:{obj.id}",
                )
