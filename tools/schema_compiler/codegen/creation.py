"""Emit keyword and batch input contracts for parent-scoped collections."""

from __future__ import annotations

from tools.schema_compiler.codegen.layout import ModelModule
from tools.schema_compiler.codegen.models import value_imports
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import ObjectSpec


def _record(index: SchemaIndex, obj: ObjectSpec) -> list[str]:
    lines = [f"class {obj.python_name}Values(TypedDict, total=False):"]
    for key in obj.properties:
        prop = index.properties[key]
        lines.append(f"    {prop.name}: {index.field_type(prop).creation_type}")
    if not obj.properties:
        lines.append("    pass")
    return lines


def _signatures(names: list[str], *, many: bool) -> list[str]:
    method = "create_many" if many else "create"
    lines: list[str] = []
    for name in names:
        if len(names) > 1:
            lines.append("    @overload")
        args = f"values: Iterable[{name}Values]" if many else f"**values: Unpack[{name}Values]"
        result = f"list[{name}]" if many else name
        lines.append(f'    def {method}(self: "Creation[{name}]", {args}) -> {result}:')
        lines.append("        ..." if len(names) > 1 else "        raise NotImplementedError")
    if len(names) > 1:
        args = "values: Iterable[Mapping[str, object]]" if many else "**values: object"
        lines.append(f"    def {method}(self, {args}) -> object: raise NotImplementedError")
    return lines


def _records(index: SchemaIndex, objects: tuple[ObjectSpec, ...]) -> str:
    # TypedDict required keys are determined at runtime. Use evaluated annotations.
    references = {
        index.objects[ref.target_type].python_name
        for obj in objects
        for key in obj.properties
        if (ref := index.properties[key].reference) is not None and ref.target_type != "*"
    }
    lines = [
        '"""Input records for parent-scoped creation."""',
        "from collections.abc import Sequence as InputSequence",
        "from typing import Required, TypedDict",
        *value_imports(index, objects),
    ]
    if references:
        lines.append(f"from ..models import {', '.join(sorted(references))}")
    for obj in objects:
        lines.extend(_record(index, obj))
    return "\n".join(lines)


def render_creation(index: SchemaIndex, layout: tuple[ModelModule, ...]) -> dict[str, str]:
    """Keep ElementCollection[Model] while narrowing both methods by their receiver."""
    names = [obj.python_name for obj in index.objects.values() if obj.allowed_parents]
    lines = [
        '"""Static creation contracts. The runtime uses the XML editor directly."""',
        "from typing import Generic, TypeVar",
    ]
    if names:
        lines.extend(
            [
                "from collections.abc import Iterable",
                "from typing import Unpack",
                f"from ..models import {', '.join(sorted(names))}",
            ]
        )
    if len(names) > 1:
        lines.extend(["from collections.abc import Mapping", "from typing import overload"])
    modules: dict[str, str] = {}
    for module in layout:
        objects = module.creatable
        if not objects:
            continue
        modules[f"creation/{module.name}.py"] = _records(index, objects)
        records = ", ".join(f"{obj.python_name}Values" for obj in objects)
        lines.append(f"from .{module.name} import {records}")
    lines.append('_T = TypeVar("_T")')
    lines.append("class Creation(Generic[_T]):")
    if not names:
        lines.append("    pass")
    lines.extend(_signatures(names, many=False))
    lines.extend(_signatures(names, many=True))
    lines.append("__all__ = [")
    lines.extend(f'    "{name}Values",' for name in sorted(names, key=str.casefold))
    lines.append("]")
    modules["creation/__init__.py"] = "\n".join(lines)
    return modules
