"""Build independent, reusable illustration parts in the drawing's current units."""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import cast

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.document import CDXMLDocument
from cdxml_om.geometry.coordinates.bindings import binding_on

from ...appearance import Ink, Length, Setting, Typeface
from ...coordinates import ORIGIN, Unit, number
from ...parts import Corners, Links, Parameter, Part, PartKey, Path, Target, Vertex
from ...style import rgb
from ..appearance import PAPER_FIELDS
from .values import local


def _parameter(
    kind: str, key: str, prop: PropertyMetadata, fields: dict[str, object], unit: Unit
) -> Parameter:
    value = fields[prop.name]

    def vertex(raw: object) -> Vertex:
        size = 3 if prop.datatype in ("point_3d", "curve_points_3d") else 2
        if not isinstance(raw, tuple) or len(cast(tuple[object, ...], raw)) != size:
            raise ValueError(f"{prop.name} needs a {size}D coordinate tuple")
        coords = tuple(unit.convert(number(x), Unit.CM) for x in cast(tuple[object, ...], raw))
        return Vertex(coords[0], coords[1], coords[2] if len(coords) == 3 else None)

    if prop.reference_target:
        if not prop.reference_many and isinstance(value, PartKey):
            return Target(value)
        if prop.reference_many and isinstance(value, tuple):
            targets: list[Target | None] = []
            for item in cast(tuple[object, ...], value):
                if isinstance(item, PartKey):
                    targets.append(Target(item))
                elif item is None and prop.reference_null_sentinel is not None:
                    targets.append(None)
                else:
                    raise TypeError(f"{prop.name} needs logical part keys")
            return Links(tuple(targets))
        raise TypeError(f"{prop.name} needs logical part keys")
    if prop.resource_reference:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{prop.name} needs a colour or font family, not a resource ID")
        return Ink(rgb(value)) if prop.resource_reference.target == "color" else Typeface(value)
    if prop.datatype in ("point_2d", "point_3d"):
        return vertex(value)
    if prop.datatype == "bounding_box":
        if not isinstance(value, tuple) or len(cast(tuple[object, ...], value)) != 4:
            raise ValueError(f"{prop.name} needs four coordinates")
        box = cast(tuple[object, ...], value)
        return Corners(vertex(box[:2]), vertex(box[2:]))
    if prop.datatype in ("curve_points_2d", "curve_points_3d"):
        if not isinstance(value, tuple):
            raise ValueError(f"{prop.name} needs a tuple of points")
        return Path(tuple(vertex(p) for p in cast(tuple[object, ...], value)))
    # Check scalar types now, before an invalid recipe can enter the canvas.
    CDXMLDocument.__cdxml_check_scalar__(key, value, fields.get("tag_type"))
    binding = binding_on(OBJECT_BY_SPEC_ID[kind], key)
    parameter = local(value, ORIGIN, prop.name, binding)
    if parameter is None:
        raise TypeError(f"invalid value for {kind}.{prop.name}")
    return parameter


def make_part(
    unit: Unit,
    kind: str,
    children: tuple[Part, ...],
    key: PartKey | None,
    fields: dict[str, object],
) -> Part:
    model = OBJECT_METADATA.get(kind)
    if model is None:
        raise ValueError(f"unknown component kind {kind!r}")
    if key is not None and not isinstance(cast(object, key), PartKey):
        raise TypeError("component identity must be a PartKey")
    for child in children:
        if not isinstance(cast(object, child), Part) or not any(
            c.object_type == child.kind for c in model.children
        ):
            raise ValueError(f"invalid child of {kind}")
    properties = {p.name: (k, p) for k, p in model.properties.items() if p.name != "id"}
    values: list[tuple[str, Parameter]] = []
    for name in fields:
        if name not in properties:
            raise ValueError(f"unknown component field {kind}.{name}")
        field, prop = properties[name]
        values.append((field, _parameter(kind, field, prop, fields, unit)))
    for name, (_, prop) in properties.items():
        if prop.required and name not in fields:
            raise ValueError(f"missing required component field {kind}.{name}")
    return Part(kind, tuple(values), children, key)


def validate_parts(parts: tuple[Part, ...]) -> None:
    """Check local links across the complete page, including forward references."""
    kinds: dict[PartKey, str] = {}
    references: list[tuple[PropertyMetadata, Target]] = []

    def visit(parent: str, child: Part) -> None:
        if not isinstance(cast(object, child), Part) or not any(
            route.object_type == child.kind for route in OBJECT_METADATA[parent].children
        ):
            raise ValueError(f"invalid child of {parent}")
        if key := child.identity:
            if key in kinds:
                raise ValueError("duplicate logical part key")
            kinds[key] = child.kind
        fields = OBJECT_METADATA[child.kind].properties
        for field, value in child.fields:
            prop = fields.get(field)
            if prop is None or prop.name == "id":
                raise ValueError(f"invalid component field {child.kind}.{field}")
            if isinstance(value, Target):
                references.append((prop, value))
            elif isinstance(value, Links):
                references.extend((prop, t) for t in value.targets if t is not None)
            elif prop.reference_target:
                raise TypeError(f"{prop.name} needs logical part keys")
        for member in child.children:
            visit(child.kind, member)

    for part in parts:
        visit("page", part)
    for prop, target in references:
        kind = kinds.get(target.owner) if isinstance(target.owner, PartKey) else None
        if kind is None:
            qualifier = "required " if prop.required else ""
            raise ValueError(f"unresolved {qualifier}reference in {prop.name}")
        if (
            prop.reference_target not in (kind, "*")
            or "common.id" not in OBJECT_METADATA[kind].properties
        ):
            raise ValueError(f"invalid reference to {kind} in {prop.name}")


def sheet_settings(unit: Unit, fields: Mapping[str, object]) -> tuple[Setting, ...]:
    """Use the same explicit defaults as a recovered page, without native IDs."""
    options = make_part(unit, "page", (), None, dict(fields))
    result: list[Setting] = []
    for key, value in options.fields:
        name = PROPERTY_METADATA[key].name
        if name not in PAPER_FIELDS or not isinstance(
            value, (Ink, Length, Typeface, Enum, str, int, float)
        ):
            raise ValueError(f"invalid sheet setting {name}")
        result.append(Setting(name, value))
    return tuple(result)
