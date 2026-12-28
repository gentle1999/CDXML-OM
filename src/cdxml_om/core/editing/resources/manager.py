"""Resolve and create table resources separately from document object IDs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TypeVar, cast

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import ResourceReferenceMetadata
from cdxml_om._generated.models import Color, ColorTable, Font, FontTable
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.editing.fields import FieldWriter
from cdxml_om.core.editing.resources import plans as resource_edits
from cdxml_om.core.editing.tree import TreeEditor
from cdxml_om.core.errors import CodecError, MutationError, ResourceResolutionError
from cdxml_om.core.ids import local_row_id
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.schema.bindings import collection_name, field_for
from cdxml_om.core.schema.resources import resource_table

T = TypeVar("T", bound=CDXMLElement)


class ResourceManager:
    """Resolve a resource in one unique root table using its declared selector."""

    __slots__ = ("_objects", "_editor", "_fields")

    def __init__(self, objects: ObjectRegistry, editor: TreeEditor, fields: FieldWriter) -> None:
        self._objects = objects
        self._editor = editor
        self._fields = fields

    def _resource_table(self, scope: str, property_id: str) -> CDXMLElement | None:
        table = resource_table(self._objects.__cdxml_collections__, scope, property_id)
        return self._objects.wrap(table) if table is not None else None

    def _create_table(
        self, spec: str, model: type[T], *, first_row: Mapping[str, object] | None = None
    ) -> T:
        if self._resource_table(spec, spec) is not None:
            raise MutationError(f"root {OBJECT_METADATA[spec].xml_tag!r} table already exists")
        root = self._objects.__cdxml_collections__.root
        table = self._editor.create_child(
            root, spec, collection_name(root, spec), {}, first_row=first_row
        )
        if not isinstance(table, model):
            raise RuntimeError(f"generated registry mismatch for {spec!r}")
        return table

    @property
    def font_table(self) -> FontTable | None:
        table = self._resource_table("font_table", "document.fonts")
        return table if isinstance(table, FontTable) else None

    @property
    def color_table(self) -> ColorTable | None:
        table = self._resource_table("color_table", "document.colors")
        return table if isinstance(table, ColorTable) else None

    def create_font_table(self) -> FontTable:
        return self._create_table("font_table", FontTable)

    def create_color_table(self) -> ColorTable:
        return self._create_table("color_table", ColorTable)

    def get_or_create_font(self, name: str, *, charset: str | None = None) -> Font:
        """Return an exact known Font row or append one to the root FontTable.

        Matching compares every retained font attribute except its table-local
        ``id``. Rows carrying additional vendor attributes are kept distinct.
        """
        name_raw = self._fields.encode("font.name", name)
        charset_raw = self._fields.encode("font.charset", charset)
        if name_raw is None:
            raise MutationError("font name cannot be empty", property_id="font.name")
        requested_attributes = {"name": name_raw}
        if charset_raw is not None:
            requested_attributes["charset"] = charset_raw

        table = self.font_table
        if table is not None:
            for font in table.fonts:
                attrs = dict(font.raw_attributes)
                attrs.pop("id", None)
                if (
                    attrs != requested_attributes
                    or len(unwrap(font))
                    or (unwrap(font).text or "").strip()
                ):
                    continue
                local_id = local_row_id(unwrap(font), "font")
                if local_id is None:
                    continue
                if not self._objects.__cdxml_resources__.is_unique(unwrap(font), local_id):
                    raise ResourceResolutionError(
                        f"font.id: table-local ID {local_id} is ambiguous",
                        property_id="font.id",
                        resource_value=local_id,
                        reason="ambiguous",
                    )
                return font
            return table.fonts.create(name=name, charset=charset)
        return self._create_table("font_table", FontTable, first_row=requested_attributes).fonts[0]

    def get_or_create_color(self, red: float, green: float, blue: float) -> Color | BuiltinColor:
        """Return an exact color resource, preserving reserved/default indexes.

        A new table starts with the source-defined white and black rows at
        indexes 2 and 3 before a custom color is appended. Unknown row
        attributes prevent exact deduplication.
        """
        values = (red, green, blue)
        raw_values = tuple(
            self._fields.encode(f"color.{channel}", value)
            for channel, value in zip(("r", "g", "b"), values, strict=True)
        )
        if any(value is None for value in raw_values):
            raise MutationError("RGB components cannot be cleared")
        encoded = cast(tuple[str, str, str], raw_values)
        requested_rgb = tuple(
            cast(float, decode_property_value(f"color.{channel}", raw))
            for channel, raw in zip(("r", "g", "b"), encoded, strict=True)
        )
        table = self.color_table
        if table is not None:
            for color in table.colors:
                attributes = dict(color.raw_attributes)
                if (
                    set(attributes) != {"r", "g", "b"}
                    or len(unwrap(color))
                    or (unwrap(color).text or "").strip()
                ):
                    continue
                try:
                    existing_rgb = (color.r, color.g, color.b)
                except CodecError:
                    continue
                if existing_rgb == requested_rgb:
                    return color

        built_in = self._builtin_color_for_rgb(requested_rgb)
        if built_in is not None:
            return built_in
        if table is not None:
            return table.colors.create(r=red, g=green, b=blue)

        new_table = self._create_table(
            "color_table", ColorTable, first_row={"r": red, "g": green, "b": blue}
        )
        return new_table.colors[-1]

    @staticmethod
    def _builtin_color_for_rgb(rgb: tuple[float, ...]) -> BuiltinColor | None:
        for color in (BuiltinColor.BLACK, BuiltinColor.WHITE):
            if rgb == color.rgb:
                return color
        return None

    def write_resource_field(self, element: etree.Element, property_id: str, value: object) -> None:
        """Set a resource link from a same-document resource wrapper or built-in color."""
        self._objects.ensure_attached(element, "edited element")
        property_id, prop = field_for(element, property_id)
        relationship = prop.resource_reference
        if relationship is None:
            raise MutationError(
                f"{property_id!r} has no generated resource relationship",
                property_id=property_id,
            )
        if value is None:
            self._fields.write_field(element, property_id, None)
            return

        index = self.index_of(value, relationship, property_id)
        self._fields.write_field(element, property_id, index)

    def index_of(
        self, value: object, relationship: ResourceReferenceMetadata, property_id: str
    ) -> int:
        """Resolve a row for both typed assignments and projected style arguments."""
        target_type = OBJECT_BY_SPEC_ID[relationship.target]
        if isinstance(value, BuiltinColor):
            if relationship.target != "color" or relationship.selector != "position":
                raise MutationError(
                    f"{property_id} does not accept built-in colors", property_id=property_id
                )
            return value.index
        if type(value) is not target_type:
            raise MutationError(
                f"{property_id} requires a {target_type.__name__} resource",
                property_id=property_id,
            )
        self._objects.require_current(value, f"{property_id} resource")
        table = self._resource_table(relationship.scope, property_id)
        if table is None:
            raise MutationError(f"{property_id} resource table is absent", property_id=property_id)
        row = unwrap(value)
        if row.getparent() is not unwrap(table):
            raise MutationError(
                f"{property_id} resource is not a direct member of the root table",
                property_id=property_id,
            )
        if relationship.selector == "local_id":
            return self._objects.__cdxml_resources__.require_local_id(
                row, relationship.target, property_id
            )
        if relationship.selector == "position":
            positions = self._objects.__cdxml_collections__.positions(
                unwrap(table), relationship.target
            )
            return positions[row] + relationship.index_offset
        raise RuntimeError(f"unsupported resource selector {relationship.selector!r}")

    def _require_row(self, row: object) -> ColorTable | FontTable:
        if not isinstance(row, (Font, Color)):
            raise MutationError("expected a Font or Color table row")
        self._fields.require_resource_edit()
        self._objects.require_current(row, "resource row")
        table = self.color_table if isinstance(row, Color) else self.font_table
        if table is None or unwrap(row).getparent() is not unwrap(table):
            raise MutationError("resource is not a direct member of its root table")
        return table

    def rename_font_id(self, font: object, new_id: int) -> None:
        if not isinstance(font, Font):
            raise MutationError("expected a Font row")
        self._require_row(font)
        self._fields.write_field(unwrap(font), "font.id", new_id)

    def move_color(self, color: object, new_index: int) -> None:
        if not isinstance(color, Color):
            raise MutationError("expected a Color row")
        table = self._require_row(color)
        resource_edits.move_color(self._objects, unwrap(table), unwrap(color), new_index)

    def delete_resource(self, resource: Font | Color) -> None:
        table = unwrap(self._require_row(resource))
        if isinstance(resource, Font):
            self._objects.ids.require_local_edit(unwrap(resource), "font")
            local_id = self._objects.__cdxml_resources__.require_local_id(
                unwrap(resource), "font", "font.id"
            )
            changes = resource_edits.plan_links(self._objects, "font", {local_id: None})
            spec = "font"
        else:
            changes = resource_edits.color_removal_plan(self._objects, table, unwrap(resource))
            spec = "color"
        if len(self._objects.__cdxml_collections__.members(table, spec)) <= 1:
            raise MutationError("removing the last row would leave an empty resource table")
        self._editor.remove_child(table, spec, resource, protect=True, changes=changes)
