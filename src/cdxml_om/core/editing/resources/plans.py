"""Stage changes to table rows and the schema-declared links that depend on them."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from lxml import etree

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om.core.codecs import decode_property_value, encode_property_value
from cdxml_om.core.editing.text import TextGap
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.ids import IdRegistry, local_row_id
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.schema.attributes import AttributeEdit, read_property_attribute
from cdxml_om.core.schema.bindings import RESOURCE_LINKS, spec_id_for
from cdxml_om.core.schema.resources import resource_table


def initial_rows(
    ids: IdRegistry,
    table_type: str,
    first_row: Mapping[str, object] | None,
) -> tuple[str, list[Mapping[str, object]]] | None:
    """Materialize the no-table fallback only when it has users or a custom row."""
    if table_type == "font_table" and first_row is not None:
        return "font", [first_row]
    if table_type != "color_table":
        return None
    offset = RESOURCE_LINKS["color"].index_offset
    users = ids.__cdxml_resource_values__("color")
    if first_row is None and offset not in users and offset + 1 not in users:
        return None
    rows: list[Mapping[str, object]] = [
        {"r": 1.0, "g": 1.0, "b": 1.0},
        {"r": 0.0, "g": 0.0, "b": 0.0},
    ]
    if first_row is not None:
        rows.append(first_row)
    return "color", rows


def check_color_append(
    objects: ObjectRegistry, table: etree.Element, count: int, *, new_table: bool
) -> None:
    """A position cannot be skipped. Refuse to bind an unrelated dangling link."""
    offset = RESOURCE_LINKS["color"].index_offset
    start = (
        offset
        if new_table
        else offset + len(objects.__cdxml_collections__.positions(table, "color"))
    )
    used = objects.ids.__cdxml_resource_values__("color")
    for value in range(start, start + count):
        if value in used and not (new_table and value in (offset, offset + 1)):
            raise MutationError(f"adding a color would capture dangling color index {value}")


def plan_links(
    objects: ObjectRegistry,
    target: Literal["color", "font"],
    replacements: Mapping[int, int | None],
) -> list[AttributeEdit]:
    """Check all affected users, including links that would capture a new ID."""
    index = objects.__cdxml_resources__
    index.require_parseable(target)
    objects.ids.require_inbound(
        replacements.keys(), lambda value: index.users(target, value), resource=target
    )
    edits: list[AttributeEdit] = []
    for value, destination in replacements.items():
        if value == destination:
            continue
        for element, key in index.users(target, value):
            if destination is None:
                raise MutationError(
                    f"{target} {value} is still referenced by {key}", property_id=key
                )
            try:
                raw, name = read_property_attribute(element, PROPERTY_METADATA[key], key)
                if raw is None or name is None or decode_property_value(key, raw) != value:
                    raise MutationError(f"{key} changed without reindexing", property_id=key)
                encoded = encode_property_value(key, destination)
            except CodecError as exc:
                raise MutationError(f"cannot safely update {key}: {exc}", property_id=key) from exc
            edits.append(AttributeEdit(element, key, name, encoded))
    return edits


def plan_font_id(objects: ObjectRegistry, plan: MutationPlan, edit: AttributeEdit) -> bool:
    """Share scope and link checks between Font.id assignment and rename_font_id."""
    row = edit.element
    assert edit.value is not None
    destination = int(edit.value)
    table = resource_table(objects.__cdxml_collections__, RESOURCE_LINKS["font"].scope, "font.id")
    if table is None or row.getparent() is not table:
        raise MutationError("font must be in the root font table", property_id="font.id")
    objects.ids.require_local_edit(row, "font")
    old = local_row_id(row, "font")
    if old is not None and not objects.__cdxml_resources__.is_unique(row, old):
        raise MutationError(f"font ID {old} is ambiguous or unindexed", property_id="font.id")
    if old == destination:
        return False
    plan.ids.claim(destination, table=table, edit=edit)
    replacements: dict[int, int | None] = {destination: None}
    if old is not None:
        replacements[old] = destination
    plan.attributes(plan_links(objects, "font", replacements))
    plan.attributes([edit])
    return True


def color_removal_plan(
    objects: ObjectRegistry, table: etree.Element, color: etree.Element
) -> list[AttributeEdit]:
    rows = objects.__cdxml_collections__.members(table, "color")
    offset = RESOURCE_LINKS["color"].index_offset
    removed = rows.index(color) + offset
    shifts: dict[int, int | None] = {removed: None}
    shifts.update({index: index - 1 for index in range(removed + 1, len(rows) + offset)})
    return plan_links(objects, "color", shifts)


def _install_rows(
    table: etree.Element, children: list[etree.Element], tails: list[TextGap]
) -> None:
    table[:] = children
    # Gaps belong to the table. A reordered row must not carry spacing or text away.
    for element, tail in zip(children, tails, strict=True):
        tail.restore(table, element)


def move_color(
    objects: ObjectRegistry, table: etree.Element, color: etree.Element, new_index: int
) -> None:
    """Permute color rows among existing slots without moving other XML nodes."""
    offset = RESOURCE_LINKS["color"].index_offset
    original = list(table)
    rows = [child for child in original if spec_id_for(child) == "color"]
    if type(new_index) is not int or not offset <= new_index < offset + len(rows):
        raise MutationError(f"expected a color index between {offset} and {offset + len(rows) - 1}")
    old_position = rows.index(color)
    if old_position + offset == new_index:
        return

    new_rows = rows.copy()
    new_rows.insert(new_index - offset, new_rows.pop(old_position))
    by_row = {row: index for index, row in enumerate(new_rows, offset)}
    replacements = {index: by_row[row] for index, row in enumerate(rows, offset)}
    edits = plan_links(objects, "color", replacements)

    ordered = iter(new_rows)
    children = [next(ordered) if spec_id_for(child) == "color" else child for child in original]
    tails = [TextGap.tail(child) for child in original]
    plan = MutationPlan(objects, "color move")
    plan.attributes(edits)

    plan.reorder(
        table,
        "color",
        rows,
        change=lambda: _install_rows(table, children, tails),
        restore=lambda: _install_rows(table, original, tails),
    )
    plan.commit()
