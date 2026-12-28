"""Plan importable modules for generated models and matching creation records."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import cast

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import ObjectSpec

# File layout only. The schema still supplies every class, field and relationship.
_FAMILIES = {
    "resources": ("color_table", "color", "font_table", "font"),
    "text": (
        "text",
        "text_run",
        "annotation",
        "object_tag",
        "cross_reference",
        "registry_number",
    ),
    "drawing": (
        "graphic",
        "arrow",
        "curve",
        "geometry",
        "constraint",
        "represent",
        "embedded_object",
    ),
    "structure": (
        "fragment",
        "node",
        "bond",
        "colored_molecular_area",
        "bracketed_group",
        "bracket_attachment",
        "crossing_bond",
        "rlogic",
        "rlogic_item",
        "chemical_property",
    ),
    "reactions": (
        "reaction_scheme",
        "reaction_step",
        "stoichiometry_grid",
        "sg_component",
        "sg_datum",
    ),
    "analysis": (
        "spectrum",
        "tlc_plate",
        "tlc_lane",
        "tlc_spot",
        "gep_plate",
        "gep_lane",
        "gep_band",
        "marker",
    ),
    "biology": ("sequence", "bio_shape", "plasmid_map", "plasmid_region", "plasmid_marker"),
    "document": (
        "cdxml_root",
        "page",
        "table",
        "group",
        "alt_group",
        "template_grid",
        "border",
        "splitter",
    ),
}
_MODULE = {key: name for name, keys in _FAMILIES.items() for key in keys}


@dataclass(frozen=True, slots=True)
class ModelModule:
    """A family of models and the model imports needed to resolve annotations."""

    name: str
    objects: tuple[ObjectSpec, ...]
    imports: tuple[str, ...]

    @property
    def creatable(self) -> tuple[ObjectSpec, ...]:
        return tuple(obj for obj in self.objects if obj.allowed_parents)


def _dependencies(index: SchemaIndex, obj: ObjectSpec) -> set[str]:
    targets = {child.object_type for child in obj.children}
    for key in obj.properties:
        prop = index.properties[key]
        if prop.reference is not None and prop.reference.target_type != "*":
            targets.add(prop.reference.target_type)
        if prop.resource_reference is not None:
            targets.add(prop.resource_reference.target)
    return targets


def model_modules(index: SchemaIndex) -> tuple[ModelModule, ...]:
    """Keep mutually referring families together, including for new schema variants."""
    names = {key: _MODULE.get(key, "extensions") for key in index.objects}
    dependencies = {key: _dependencies(index, obj) for key, obj in index.objects.items()}
    while True:
        imports: dict[str, dict[str, set[str]]] = {
            name: defaultdict(set) for name in sorted(set(names.values()))
        }
        for key, targets in dependencies.items():
            for target in sorted(targets):
                if names[key] != names[target]:
                    imports[names[key]][names[target]].add(index.objects[target].python_name)
        try:
            # Runtime get_type_hints() needs real imports even for forward references.
            order = tuple(TopologicalSorter(imports).static_order())
            break
        except CycleError as exc:
            cycle = set(cast(list[str], exc.args[1]))
            shared = min(cycle)
            names = {key: shared if name in cycle else name for key, name in names.items()}

    return tuple(
        ModelModule(
            name,
            tuple(obj for obj in index.objects.values() if names[obj.id] == name),
            tuple(
                f"from .{module} import {', '.join(sorted(models))}"
                for module, models in sorted(imports[name].items())
            ),
        )
        for name in order
    )
