"""Check property definitions, owner links and per-owner name uniqueness."""

from __future__ import annotations

import keyword
import math

from tools.schema_compiler.codec_specs import SUPPORTED_CODECS
from tools.schema_compiler.ir import PropertySpec, ResourceReferenceSpec, Scalar

from .context import VALID_STATUSES, ValidationContext
from .names import XML_NAME
from .references import validate_reference, validate_resource


def _default_matches(value: Scalar, python_type: str) -> bool:
    if python_type == "int":
        return type(value) is int
    if python_type == "float":
        return type(value) in {int, float}
    if python_type == "str":
        return isinstance(value, str)
    if python_type == "bytes":
        # The schema's Scalar cannot represent binary defaults.
        return False
    if python_type == "bool":
        return isinstance(value, bool)
    return True


def _storage(ctx: ValidationContext, prop: PropertySpec, location: str) -> None:
    if prop.name == "id" and (
        prop.storage != "attribute"
        or prop.xml_name != "id"
        or prop.xml_aliases
        or prop.default is not None
        or prop.reference is not None
        or prop.resource_reference is not None
        or prop.enum is not None
    ):
        ctx.add(
            "INVALID_ID_BINDING",
            "object identity requires a plain id attribute without aliases or a default",
            location,
        )
    if not prop.name.isidentifier() or keyword.iskeyword(prop.name):
        ctx.add("INVALID_PROPERTY_NAME", f"invalid Python field name {prop.name!r}", location)
    if prop.storage not in {"attribute", "text"}:
        ctx.add("INVALID_PROPERTY_STORAGE", f"invalid storage {prop.storage!r}", location)
    if prop.storage == "attribute" and not XML_NAME.fullmatch(prop.xml_name):
        ctx.add("INVALID_XML_NAME", f"invalid XML property name {prop.xml_name!r}", location)
    if prop.storage != "attribute" and prop.xml_aliases:
        ctx.add(
            "INVALID_XML_ALIAS_STORAGE",
            "only attribute properties can have XML aliases",
            location,
        )
    if len(set(prop.xml_aliases)) != len(prop.xml_aliases):
        ctx.add("DUPLICATE_XML_ALIAS", "XML alias list contains a duplicate", location)
    if prop.xml_name in prop.xml_aliases:
        ctx.add("DUPLICATE_XML_ALIAS", "XML alias repeats the canonical name", location)
    for alias in prop.xml_aliases:
        if not XML_NAME.fullmatch(alias):
            ctx.add("INVALID_XML_NAME", f"invalid XML property alias {alias!r}", location)
    if prop.storage == "text" and prop.xml_name != prop.name:
        ctx.add(
            "INVALID_TEXT_STORAGE_NAME",
            "text-stored properties use their Python field name as the metadata name",
            location,
        )


def _datatype(ctx: ValidationContext, prop: PropertySpec, location: str) -> None:
    datatype = ctx.index.datatypes.get(prop.datatype)
    if datatype is None:
        ctx.add("UNRESOLVED_DATATYPE", f"unresolved datatype {prop.datatype!r}", location)
    if prop.codec is not None:
        allowed = {datatype.codec} if datatype else set[str]()
        if prop.enum is not None:
            allowed.add("enum")
            enum = ctx.index.enums.get(prop.enum)
            if enum is not None and enum.representation == "intflag":
                allowed.add("bond_order")
        if prop.reference is not None and prop.reference.many:
            allowed.add("object_id_list")
        if not prop.codec.isidentifier():
            ctx.add("INVALID_CODEC", f"invalid codec name {prop.codec!r}", location)
        elif prop.codec not in SUPPORTED_CODECS:
            ctx.add("UNSUPPORTED_CODEC", f"unknown codec {prop.codec!r}", location)
        elif datatype and prop.codec not in allowed:
            ctx.add(
                "INCOMPATIBLE_CODEC",
                f"cannot use {prop.codec!r} for a {prop.datatype!r} property",
                location,
            )
    if prop.enum is not None:
        enum = ctx.index.enums.get(prop.enum)
        if enum is None:
            ctx.add("UNRESOLVED_ENUM", f"unresolved enum {prop.enum!r}", location)
        elif enum.underlying_datatype != prop.datatype:
            ctx.add("ENUM_DATATYPE_MISMATCH", "enum and property datatypes differ", location)


def _default(ctx: ValidationContext, prop: PropertySpec, location: str) -> None:
    if ctx.index.value_view(prop) and prop.default is None and not prop.required:
        ctx.add("INVALID_DEFAULT", "a value view requires a non-null backing field", location)
    if prop.default is not None:
        if prop.enum is not None and prop.enum in ctx.index.enums:
            enum = ctx.index.enums[prop.enum]
            if not any(value.xml_value == prop.default for value in enum.values):
                ctx.add(
                    "INVALID_ENUM_DEFAULT",
                    f"default {prop.default!r} is not an enum XML value",
                    location,
                )
        elif prop.reference is not None and prop.reference.many and prop.default == "":
            pass
        elif prop.datatype in ctx.index.datatypes:
            datatype = ctx.index.datatypes[prop.datatype]
            python_type = datatype.python_type
            if not _default_matches(prop.default, python_type):
                ctx.add("INVALID_DEFAULT", f"default does not match {python_type}", location)
            elif isinstance(prop.default, float) and not math.isfinite(prop.default):
                ctx.add("INVALID_DEFAULT", "numeric defaults must be finite", location)
            elif isinstance(prop.default, (int, float)) and (
                (datatype.minimum is not None and prop.default < datatype.minimum)
                or (datatype.maximum is not None and prop.default > datatype.maximum)
            ):
                ctx.add("INVALID_DEFAULT", "default outside the datatype range", location)


def validate_properties(ctx: ValidationContext) -> None:
    owner_links: dict[str, list[str]] = {}
    for obj in ctx.schema.objects:
        for property_id in obj.properties:
            owner_links.setdefault(property_id, []).append(obj.id)
    targets: dict[str, ResourceReferenceSpec] = {}
    property_numeric: list[tuple[int, str]] = []
    xml_properties: list[tuple[tuple[str, str], str]] = []
    python_properties: list[tuple[tuple[str, str], str]] = []
    for prop in ctx.schema.properties:
        location = f"property:{prop.id}"
        if prop.status not in VALID_STATUSES:
            ctx.add("INVALID_STATUS", f"invalid status {prop.status!r}", location)
        if not prop.provenance:
            ctx.add("MISSING_PROVENANCE", "property requires provenance", location)
        if not prop.owners:
            ctx.add("UNRESOLVED_PROPERTY_OWNER", "property requires at least one owner", location)
        if len(set(prop.owners)) != len(prop.owners):
            ctx.add(
                "DUPLICATE_PROPERTY_OWNER", "property owner list contains a duplicate", location
            )
        actual_owners = owner_links.get(prop.id, [])
        if len(actual_owners) != len(prop.owners) or set(actual_owners) != set(prop.owners):
            ctx.report(
                "INVALID_PROPERTY_LINK_COUNT",
                f"property is linked to {actual_owners!r}; expected owners {prop.owners!r}",
                location,
            )
        for owner in prop.owners:
            if owner not in ctx.index.objects:
                ctx.add("UNRESOLVED_PROPERTY_OWNER", f"unresolved owner {owner!r}", location)
            if prop.storage == "attribute":
                xml_properties.append(((owner, prop.xml_name), location))
                xml_properties.extend(((owner, alias), location) for alias in prop.xml_aliases)
            python_properties.append(((owner, prop.name), location))
            if view := ctx.index.value_view(prop):
                python_properties.append(((owner, view.name), location))
            if prop.resource_reference is not None:
                python_properties.append(((owner, prop.resource_reference.field_name), location))
        _storage(ctx, prop, location)
        _datatype(ctx, prop, location)
        if prop.cdx_id is not None:
            if not 0 <= prop.cdx_id < 0x8000:
                ctx.report(
                    "INVALID_PROPERTY_NAMESPACE",
                    f"property numeric ID {prop.cdx_id:#x} is outside the property namespace",
                    location,
                )
            property_numeric.append((prop.cdx_id, location))
            if not prop.cdx_constant:
                ctx.add(
                    "MISSING_CDX_CONSTANT",
                    "numeric property ID requires its CDX constant",
                    location,
                )
        elif prop.cdx_constant is not None:
            ctx.add("MISSING_CDX_ID", "CDX constant requires a numeric property ID", location)
        validate_reference(ctx, prop, location)
        if prop.resource_reference is not None:
            validate_resource(ctx, prop, prop.resource_reference, targets)
        _default(ctx, prop, location)

    ctx.unique(xml_properties, "PROPERTY_XML_NAME_COLLISION", "XML property name")
    ctx.unique(python_properties, "PROPERTY_PYTHON_NAME_COLLISION", "Python property name")
    ctx.unique(property_numeric, "DUPLICATE_PROPERTY_CDX_ID", "property numeric ID")
