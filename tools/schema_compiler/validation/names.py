"""Names shared by the XML vocabulary and generated Python modules."""

from __future__ import annotations

import re

from tools.schema_compiler.codec_specs import RUNTIME_TYPES, VIEW_TYPES

from .context import ValidationContext

XML_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
RESERVED_MODEL_NAMES = frozenset(
    {
        "self",
        "children",
        "geometry",
        "raw_element",
        "raw_attributes",
        "xml_tag",
        "id_text",
        "is_explicit",
        "text",
        "tail",
        "plain_text",
        "raw_reference_id",
        "raw_reference_ids",
        "document",
        "parent",
        "to_element",
        "to_file",
        "to_string",
        "validate",
    }
)
RESERVED_GENERATED_TYPE_NAMES = frozenset(
    {
        # Imports and module globals emitted by enums.py, models/,
        # _metadata/, schema_registry.py, and the public package.
        # A generated class/enum with any of these names can
        # shadow a base class, descriptor, annotation, or registry export.
        *(name for names in RUNTIME_TYPES.values() for name in names),
        "Field",
        "FieldDescriptor",
        "InputField",
        "InputSequence",
        *VIEW_TYPES,
        "RequiredRefListField",
        "ReadOnlyField",
        "Creation",
        "CollectionView",
        "ElementCollection",
        "Iterable",
        "Generic",
        "Required",
        "TypedDict",
        "TypeVar",
        "Unpack",
        "overload",
        "_T",
        "RefField",
        "RefListField",
        "ResourceRefField",
        "BuiltinColor",
        "ChildCollection",
        "CDXMLElement",
        "CDXMLDocument",
        "ClassVar",
        "IntEnum",
        "IntFlag",
        "StrEnum",
        "Final",
        "Mapping",
        "MappingProxyType",
        "TypeAlias",
        "dataclass",
        "Scalar",
        "ProvenanceMetadata",
        "ChildMetadata",
        "DatatypeMetadata",
        "EnumValueMetadata",
        "EnumMetadata",
        "PropertyMetadata",
        "ResourceReferenceMetadata",
        "ObjectMetadata",
        "MODEL_REGISTRY",
        "OBJECT_BY_XML_TAG",
        "OBJECT_BY_SPEC_ID",
        "SCHEMA_HASH",
        "DATATYPE_METADATA",
        "ENUM_METADATA",
        "PROPERTY_METADATA",
        "OBJECT_METADATA",
        "int",
        "str",
        "bytes",
        "float",
        "bool",
        "list",
        "tuple",
    }
)


def reserved_member(name: str) -> bool:
    """Private members can shadow slots, descriptors or wrapper lifecycle checks."""
    return (
        name.startswith("_")
        or name in RESERVED_MODEL_NAMES
        or name in RESERVED_GENERATED_TYPE_NAMES
    )


def validate_names(ctx: ValidationContext) -> None:
    ctx.unique(
        [(item.id, f"object:{item.id}") for item in ctx.schema.objects],
        "DUPLICATE_OBJECT_ID",
        "object id",
    )
    ctx.unique(
        [(item.python_name, f"object:{item.id}") for item in ctx.schema.objects],
        "DUPLICATE_PYTHON_NAME",
        "Python class name",
    )
    ctx.unique(
        [
            (tag, f"object:{item.id}")
            for item in ctx.schema.objects
            for tag in (item.xml_tag, item.chemdraw_tag)
            if tag is not None
        ],
        "OBJECT_XML_TAG_COLLISION",
        "XML object tag",
    )
    ctx.unique(
        [(item.id, f"property:{item.id}") for item in ctx.schema.properties],
        "DUPLICATE_PROPERTY_ID",
        "property id",
    )
    ctx.unique(
        [(item.id, f"datatype:{item.id}") for item in ctx.schema.datatypes],
        "DUPLICATE_DATATYPE_ID",
        "datatype id",
    )
    ctx.unique(
        [(item.id, f"enum:{item.id}") for item in ctx.schema.enums],
        "DUPLICATE_ENUM_ID",
        "enum id",
    )
    ctx.unique(
        [(item.python_name, f"enum:{item.id}") for item in ctx.schema.enums],
        "DUPLICATE_ENUM_NAME",
        "Python enum name",
    )
    for name in sorted(
        {item.python_name for item in ctx.schema.objects}
        & {item.python_name for item in ctx.schema.enums}
    ):
        ctx.add("MODEL_ENUM_NAME_COLLISION", f"name {name!r} is both a model and enum", "schema")

    records = {f"{obj.python_name}Values" for obj in ctx.schema.objects if obj.allowed_parents}
    exports = {obj.python_name for obj in ctx.schema.objects}
    exports.update(enum.python_name for enum in ctx.schema.enums)
    for name in sorted(records & exports):
        ctx.add(
            "CREATION_RECORD_NAME_COLLISION",
            f"generated input record {name!r} collides with a model or enum",
            "schema",
        )


def validate_runtime_names(ctx: ValidationContext) -> None:
    """Check names reserved by this generator and the current Python runtime."""
    for obj in ctx.schema.objects:
        if obj.python_name in RESERVED_GENERATED_TYPE_NAMES:
            ctx.add(
                "RESERVED_GENERATED_TYPE_NAME",
                f"class name {obj.python_name!r} collides with a generated import or builtin",
                f"object:{obj.id}",
            )
        location = f"object:{obj.id}"
        for child in obj.children:
            if reserved_member(child.collection_name):
                ctx.add(
                    "RESERVED_MODEL_NAME",
                    f"child collection name {child.collection_name!r} is reserved",
                    location,
                )
    for enum_spec in ctx.schema.enums:
        if enum_spec.python_name in RESERVED_GENERATED_TYPE_NAMES:
            ctx.add(
                "RESERVED_GENERATED_TYPE_NAME",
                f"enum name {enum_spec.python_name!r} collides with a generated import or builtin",
                f"enum:{enum_spec.id}",
            )
    for prop in ctx.schema.properties:
        location = f"property:{prop.id}"
        if reserved_member(prop.name):
            ctx.add("RESERVED_MODEL_NAME", f"property name {prop.name!r} is reserved", location)
        link = prop.resource_reference
        if link is not None and reserved_member(link.field_name):
            ctx.add(
                "RESERVED_RESOURCE_FIELD_NAME",
                f"resource field name {link.field_name!r} is reserved",
                f"{location}.resource_reference",
            )
