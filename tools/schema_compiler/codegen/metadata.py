"""Lay out metadata modules by schema name and assemble their read-only tables."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal

from tools.schema_compiler.errors import GenerationError
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import EnumSpec, ObjectSpec, PropertySpec, SourceRef

from .records import datatype_record, enum_record, object_declarations, property_record
from .syntax import MAPPING_IMPORTS, literal, module_component, typed_mapping

_TEMPLATES = Path(__file__).with_name("templates")


def _table_module(
    doc: str, name: str, value_type: str, entries: Iterable[str], *imports: str
) -> str:
    return "\n".join(
        [
            f'"""{doc}"""',
            "from __future__ import annotations",
            MAPPING_IMPORTS,
            *imports,
            typed_mapping(name, value_type, entries),
        ]
    )


def _source_refs(index: SchemaIndex) -> Iterator[SourceRef]:
    for datatype in index.datatypes.values():
        yield from datatype.provenance
    for enum in index.enums.values():
        yield from enum.provenance
    for obj in index.objects.values():
        yield from obj.provenance
    for prop in index.properties.values():
        yield from prop.provenance
        if prop.resource_reference is not None:
            yield from prop.resource_reference.provenance


def _sources(index: SchemaIndex) -> str:
    uris: dict[str, str] = {}
    for ref in _source_refs(index):
        if uris.setdefault(ref.source, ref.uri) != ref.uri:
            raise GenerationError(f"schema provenance source {ref.source!r} has conflicting URIs")
    return _table_module(
        "Pooled, static source URI constants for generated metadata.",
        "SOURCE_URIS",
        "str",
        (f"{literal(key)}: {literal(uri)}" for key, uri in sorted(uris.items())),
    )


def _datatypes(index: SchemaIndex) -> str:
    return _table_module(
        "Generated datatype metadata.",
        "DATATYPE_METADATA",
        "DatatypeMetadata",
        (f"{literal(spec.id)}: {datatype_record(spec)}" for spec in index.datatypes.values()),
        "from .provenance import cite",
        "from .types import DatatypeMetadata",
    )


def _enum_module(spec: EnumSpec) -> str:
    return "\n".join(
        [
            f'"""Metadata for the {spec.python_name} enum spec."""',
            "from __future__ import annotations",
            "from ..provenance import cite",
            "from ..types import EnumMetadata, EnumValueMetadata",
            f"ENUM_METADATA_ENTRY = {enum_record(spec)}",
        ]
    )


def _object_module(spec: ObjectSpec) -> str:
    return "\n".join(
        [
            f'"""Metadata for the {spec.python_name} ObjectSpec."""',
            "from __future__ import annotations",
            "from types import MappingProxyType",
            "from cdxml_om.core.content_model import ContentModel",
            "from ..properties import PROPERTY_METADATA",
            "from ..provenance import cite",
            "from ..types import ChildMetadata, ObjectMetadata",
            object_declarations(spec),
        ]
    )


def _named_package(index: SchemaIndex, kind: Literal["enum", "object"]) -> dict[str, str]:
    """Give each spec a module. Index entries in deterministic module order."""
    package = f"_metadata/{kind}s"
    outputs: dict[str, str] = {}
    ids: dict[str, str] = {}
    specs: Iterable[EnumSpec | ObjectSpec] = (
        index.enums.values() if kind == "enum" else index.objects.values()
    )
    for spec in sorted(specs, key=lambda item: item.id):
        if isinstance(spec, EnumSpec):
            module = module_component(spec.python_name)
            source = _enum_module(spec)
        else:
            module = module_component(spec.id)
            source = _object_module(spec)
        if module in ids:
            raise GenerationError(
                f"{kind} specs {ids[module]!r} and {spec.id!r} normalize to module {module!r}"
            )
        ids[module] = spec.id
        outputs[f"{package}/{module}.py"] = source

    doc = (
        "Read-only mapping of named enum metadata."
        if kind == "enum"
        else "Read-only mapping of canonical ObjectSpec metadata objects."
    )
    modules = sorted(ids)
    table = f"{kind.upper()}_METADATA"
    value_type = f"{kind.title()}Metadata"
    outputs[f"{package}/__init__.py"] = _table_module(
        doc,
        table,
        value_type,
        (f"{literal(ids[key])}: _{kind}_{key}" for key in modules),
        f"from ..types import {value_type}",
        *(f"from .{key} import {table}_ENTRY as _{kind}_{key}" for key in modules),
    )
    return outputs


def _property_group(prop: PropertySpec) -> str:
    match prop.owners:
        case ():
            raise GenerationError(f"property spec {prop.id!r} has no owner for module grouping")
        case (owner,):
            module = module_component(owner)
            return "owner_shared" if module == "shared" else module
        case _:
            return "shared"


def _property_package(index: SchemaIndex) -> dict[str, str]:
    groups: dict[str, list[PropertySpec]] = {}
    for prop in index.properties.values():
        groups.setdefault(_property_group(prop), []).append(prop)

    outputs: dict[str, str] = {}
    modules = sorted(groups)
    for module in modules:
        properties = sorted(groups[module], key=lambda prop: prop.id)
        outputs[f"_metadata/properties/{module}.py"] = _table_module(
            f"Properties grouped by logical schema owner: {module}.",
            "PROPERTY_METADATA_GROUP",
            "PropertyMetadata",
            (f"{literal(prop.id)}: {property_record(prop, index)}" for prop in properties),
            "from ..provenance import cite",
            "from ..types import PropertyMetadata, ResourceReferenceMetadata",
        )
    outputs["_metadata/properties/__init__.py"] = _table_module(
        "Read-only mapping of canonical property metadata objects.",
        "PROPERTY_METADATA",
        "PropertyMetadata",
        (f"**_properties_{key}" for key in modules),
        "from ..types import PropertyMetadata",
        *(f"from .{key} import PROPERTY_METADATA_GROUP as _properties_{key}" for key in modules),
    )
    return outputs


def render_metadata(index: SchemaIndex) -> dict[str, str]:
    """Return sources relative to the generated package, without importing it."""
    return {
        "_metadata/__init__.py": (
            '"""Read-only tables for the canonical CDXML schema."""\n'
            "from .datatypes import DATATYPE_METADATA as DATATYPE_METADATA\n"
            "from .enums import ENUM_METADATA as ENUM_METADATA\n"
            "from .objects import OBJECT_METADATA as OBJECT_METADATA\n"
            "from .properties import PROPERTY_METADATA as PROPERTY_METADATA\n"
        ),
        "_metadata/types.py": (_TEMPLATES / "types.py.in").read_text(encoding="utf-8"),
        "_metadata/provenance.py": (_TEMPLATES / "provenance.py.in").read_text(encoding="utf-8"),
        "_metadata/sources.py": _sources(index),
        "_metadata/datatypes.py": _datatypes(index),
        **_named_package(index, "enum"),
        **_property_package(index),
        **_named_package(index, "object"),
    }
