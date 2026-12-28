"""Generate typed model classes, enum definitions and model registries."""

from __future__ import annotations

import ast

from tools.schema_compiler.codec_specs import RUNTIME_TYPES, VIEW_TYPES
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import EnumSpec, ObjectSpec, PropertySpec

from .layout import ModelModule
from .syntax import MAPPING_IMPORTS, literal, typed_mapping

_ENUM_BASES = {"int": "IntEnum", "str": "StrEnum", "intflag": "IntFlag"}
# Ruff removes imports that a particular schema doesn't use.
_MODEL_IMPORTS = """\
from __future__ import annotations

from typing import ClassVar

from cdxml_om.core.fields import (
    ChildCollection, Field, InputField, ReadOnlyField, RefField, RefListField,
    RequiredRefListField, ResourceRefField,
)
from cdxml_om.core.resources import BuiltinColor
"""


def _fields(prop: PropertySpec, index: SchemaIndex) -> list[str]:
    field = index.field_type(prop)
    argument = f"property_id={literal(prop.id)}"
    lines = [
        f"    {prop.name}: {field.descriptor}[{field.argument}] = {field.descriptor}({argument})"
    ]
    resource = prop.resource_reference
    if view := index.value_view(prop):
        lines.append(f"    {view.name} = {view.descriptor}({prop.name})")
    if resource is not None:
        target = index.objects[resource.target].python_name
        if resource.target == "color":
            target += " | BuiltinColor"
        lines.append(
            f"    {resource.field_name}: ResourceRefField[{target} | None] = "
            f"ResourceRefField({argument})"
        )
    return lines


def value_imports(index: SchemaIndex, objects: tuple[ObjectSpec, ...]) -> list[str]:
    """Share value type names between read descriptors and creation records."""
    lines = ["from cdxml_om.core.models import CDXMLElement"]
    properties = [index.properties[key] for obj in objects for key in obj.properties]
    # Match complete names even inside annotations such as tuple[Point2D, ...].
    annotations = {index.field_type(prop).argument for prop in properties}
    referenced = {
        node.id
        for annotation in annotations
        for node in ast.walk(ast.parse(annotation, mode="eval"))
        if isinstance(node, ast.Name)
    }
    for module, names in RUNTIME_TYPES.items():
        used = [name for name in names if name in referenced]
        if used:
            lines.append(f"from cdxml_om.core.{module} import {', '.join(used)}")
    enums = {index.enums[prop.enum].python_name for prop in properties if prop.enum is not None}
    if enums:
        lines.append(f"from ..enums import {', '.join(sorted(enums, key=str.casefold))}")
    return lines


def _render_family(index: SchemaIndex, module: ModelModule) -> str:
    lines = [
        '"""Statically generated classes for the canonical CDXML schema subset."""',
        _MODEL_IMPORTS,
        "from cdxml_om.core.views import " + ", ".join(VIEW_TYPES),
    ]
    lines.extend(value_imports(index, module.objects))
    lines.extend(module.imports)

    for obj in module.objects:
        lines.extend(
            [
                f"class {obj.python_name}(CDXMLElement):",
                f"    __spec_id__: ClassVar[str] = {literal(obj.id)}",
                "    __slots__ = ()",
            ]
        )
        for prop_id in obj.properties:
            lines.extend(_fields(index.properties[prop_id], index))
        for child in obj.children:
            target = index.objects[child.object_type].python_name
            lines.append(
                f"    {child.collection_name}: ChildCollection[{target}] = ChildCollection("
                f"object_type={literal(child.object_type)}, "
                f"collection_name={literal(child.collection_name)},)"
            )
    return "\n".join(lines)


def render_models(index: SchemaIndex, layout: tuple[ModelModule, ...]) -> dict[str, str]:
    """Export all models through the stable models package."""
    exports = ['"""Generated CDXML models, grouped by subject."""']
    modules: dict[str, str] = {}
    for module in layout:
        modules[f"models/{module.name}.py"] = _render_family(index, module)
        for obj in module.objects:
            exports.append(f"from .{module.name} import {obj.python_name} as {obj.python_name}")
    modules["models/__init__.py"] = "\n".join(exports)
    return modules


def _enum_class(enum: EnumSpec) -> str:
    lines = [f"class {enum.python_name}({_ENUM_BASES[enum.representation]}):"]
    for member in enum.values:
        value = member.xml_value if enum.representation == "str" else member.cdx_value
        lines.append(f"    {member.name} = {literal(value)}")
    return "\n".join(lines)


def render_enums(index: SchemaIndex) -> str:
    bases = sorted({_ENUM_BASES[enum.representation] for enum in index.enums.values()})
    lines = ['"""Statically generated enums from canonical schema."""']
    if bases:
        lines.append(f"from enum import {', '.join(bases)}")
    lines.extend(_enum_class(enum) for enum in index.enums.values())
    return "\n".join(lines)


def render_registry(index: SchemaIndex, digest: str) -> str:
    objects = index.objects.values()
    names = sorted((obj.python_name for obj in objects), key=str.casefold)
    model_type = "type[CDXMLElement]"
    by_id = (
        f"{literal(obj.id)}: {obj.python_name}" for obj in sorted(objects, key=lambda obj: obj.id)
    )
    by_tag = (
        f"{literal(obj.xml_tag)}: {obj.python_name}"
        for obj in sorted(objects, key=lambda obj: obj.xml_tag)
    )
    return "\n".join(
        [
            '"""Generated static model registry."""',
            MAPPING_IMPORTS,
            "from cdxml_om.core.models import CDXMLElement",
            f"from .models import {', '.join(names)}" if names else "",
            f"SCHEMA_HASH: Final[str] = {literal(digest)}",
            typed_mapping("OBJECT_BY_SPEC_ID", model_type, by_id),
            typed_mapping("OBJECT_BY_XML_TAG", model_type, by_tag),
        ]
    )
