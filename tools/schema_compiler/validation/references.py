"""Validate document references, resource selectors and shared target scopes."""

from __future__ import annotations

import keyword

from tools.schema_compiler.ir import PropertySpec, ResourceReferenceSpec

from .context import ValidationContext


def validate_reference(ctx: ValidationContext, prop: PropertySpec, location: str) -> None:
    if prop.cardinality not in {"one", "many"}:
        ctx.add(
            "INVALID_CARDINALITY",
            f"invalid property cardinality {prop.cardinality!r}",
            location,
        )
    if prop.reference is not None:
        if (
            prop.reference.target_type != "*"
            and prop.reference.target_type not in ctx.index.objects
        ):
            ctx.add(
                "UNRESOLVED_REFERENCE_TARGET",
                f"unresolved target {prop.reference.target_type!r}",
                location,
            )
        elif prop.reference.target_type != "*":
            target = ctx.index.objects[prop.reference.target_type]
            if target.id_scope != "document":
                ctx.add(
                    "REFERENCE_ID_SCOPE",
                    f"{target.id!r} has no document-scoped ID",
                    location,
                )
        if prop.storage != "attribute" or prop.enum is not None:
            ctx.add(
                "INVALID_REFERENCE_BINDING",
                "object references require an XML attribute without enum conversion",
                location,
            )
        if prop.datatype != "object_id":
            ctx.add("REFERENCE_DATATYPE", "object references must use object_id datatype", location)
        if prop.cardinality == "many" and not prop.reference.many:
            ctx.add(
                "REFERENCE_CARDINALITY",
                "many-valued reference must set reference.many",
                location,
            )
        effective_codec = prop.codec
        if effective_codec is None and prop.datatype in ctx.index.datatypes:
            effective_codec = ctx.index.datatypes[prop.datatype].codec
        if prop.reference.many:
            if effective_codec != "object_id_list":
                ctx.add(
                    "REFERENCE_LIST_CODEC",
                    "many-valued object references must use the object_id_list codec",
                    location,
                )
        elif effective_codec != "object_id":
            ctx.add(
                "REFERENCE_SCALAR_CODEC",
                "single object references must use the object_id codec",
                location,
            )
        if prop.cardinality == "one" and prop.reference.many:
            ctx.add("REFERENCE_CARDINALITY", "single reference cannot set reference.many", location)
        if prop.reference.null_sentinel is not None:
            if not prop.reference.many:
                ctx.add(
                    "REFERENCE_NULL_SENTINEL_CARDINALITY",
                    "a null sentinel is only valid for a many-valued reference",
                    location,
                )
            sentinel = prop.reference.null_sentinel
            if type(sentinel) is not int:
                ctx.add(
                    "REFERENCE_NULL_SENTINEL_TYPE",
                    "reference null sentinel must be an integer",
                    location,
                )
            if prop.datatype != "object_id":
                ctx.add(
                    "REFERENCE_NULL_SENTINEL_DATATYPE",
                    "a reference null sentinel requires the object_id datatype",
                    location,
                )
            datatype = ctx.index.datatypes.get(prop.datatype)
            if datatype is not None and type(sentinel) is int:
                if (datatype.minimum is not None and sentinel < datatype.minimum) or (
                    datatype.maximum is not None and sentinel > datatype.maximum
                ):
                    ctx.add(
                        "REFERENCE_NULL_SENTINEL_RANGE",
                        "reference null sentinel is outside the object ID datatype range",
                        location,
                    )
    elif prop.cardinality == "many":
        ctx.add("UNSUPPORTED_MANY_PROPERTY", "many-valued properties must be references", location)


def _resource_selector(ctx: ValidationContext, link: ResourceReferenceSpec, location: str) -> None:
    target = ctx.index.objects.get(link.target)
    scope = ctx.index.objects.get(link.scope)
    if target is None:
        ctx.add(
            "UNRESOLVED_RESOURCE_TARGET",
            f"unresolved resource target {link.target!r}",
            location,
        )
    if scope is None:
        ctx.add(
            "UNRESOLVED_RESOURCE_SCOPE",
            f"unresolved resource scope {link.scope!r}",
            location,
        )
    elif target is not None and not any(
        child.object_type == link.target for child in scope.children
    ):
        ctx.add(
            "RESOURCE_SCOPE_TARGET_MISMATCH",
            f"scope {link.scope!r} does not contain {link.target!r}",
            location,
        )
    if link.selector not in {"local_id", "position"}:
        ctx.add(
            "INVALID_RESOURCE_SELECTOR",
            f"invalid selector {link.selector!r}",
            location,
        )
    if link.index_offset < 0:
        ctx.add(
            "INVALID_RESOURCE_INDEX_OFFSET",
            "resource index offset must be non-negative",
            location,
        )
    if link.selector == "local_id":
        if target is not None and target.id_scope != "local":
            ctx.add(
                "RESOURCE_LOCAL_ID_SCOPE",
                "local_id resource selectors require a local-ID target",
                location,
            )
        if link.index_offset != 0:
            ctx.add(
                "RESOURCE_LOCAL_ID_OFFSET",
                "local-ID resource selectors must use index_offset 0",
                location,
            )
    elif link.selector == "position" and target is not None:
        if target.id_scope != "none":
            ctx.add(
                "RESOURCE_POSITION_ID_SCOPE",
                "position resource selectors require an unscoped target",
                location,
            )
    if link.target == "color" and link.index_offset in (0, 1):
        ctx.add("RESOURCE_COLOR_OFFSET", "color indices 0 and 1 are built-in colors", location)


def validate_resource(
    ctx: ValidationContext,
    prop: PropertySpec,
    link: ResourceReferenceSpec,
    targets: dict[str, ResourceReferenceSpec],
) -> None:
    location = f"property:{prop.id}.resource_reference"
    if prop.reference is not None:
        ctx.add(
            "RESOURCE_REFERENCE_CONFLICT",
            "a property cannot be both an object reference and a resource reference",
            location,
        )
    if prop.storage != "attribute" or prop.cardinality != "one":
        ctx.add(
            "RESOURCE_REFERENCE_SHAPE",
            "resource references must be scalar XML attributes",
            location,
        )
    if prop.datatype not in {"integer", "local_id"}:
        ctx.add(
            "RESOURCE_REFERENCE_DATATYPE",
            "resource references require an integer or local_id datatype",
            location,
        )
    if not link.field_name.isidentifier() or keyword.iskeyword(link.field_name):
        ctx.add(
            "INVALID_RESOURCE_FIELD_NAME",
            f"invalid Python resource field name {link.field_name!r}",
            location,
        )
    if not link.provenance:
        ctx.add(
            "MISSING_RESOURCE_REFERENCE_PROVENANCE",
            "resource reference semantics require provenance",
            location,
        )
    _resource_selector(ctx, link, location)
    # The runtime maintains one reverse index per target, shared by every field.
    first = targets.setdefault(link.target, link)
    if (link.scope, link.selector, link.index_offset) != (
        first.scope,
        first.selector,
        first.index_offset,
    ):
        ctx.add(
            "RESOURCE_TARGET_CONFLICT",
            f"all links to {link.target!r} must use the same table, selector, and index offset "
            f"({first.scope!r}, {first.selector!r}, {first.index_offset})",
            location,
        )
