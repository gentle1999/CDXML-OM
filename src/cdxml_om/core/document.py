"""Secure parser, retained-tree document API, and lazy typed field access."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import Enum
from os import PathLike
from typing import Literal, TypeVar, cast, overload

from lxml import etree

from cdxml_om._generated import enums as generated_enums
from cdxml_om._generated.models import (
    Arrow,
    CDXMLRoot,
    Color,
    ColorTable,
    Font,
    FontTable,
    Graphic,
    Group,
    Page,
    ReactionScheme,
    Text,
)
from cdxml_om._generated.schema_metadata import (
    DATATYPE_METADATA,
    ENUM_METADATA,
    OBJECT_METADATA,
    PROPERTY_METADATA,
    ObjectMetadata,
    PropertyMetadata,
)
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.attributes import property_xml_names, read_property_attribute
from cdxml_om.core.codecs import decode_property_value, encode_property_value
from cdxml_om.core.collections import XMLBackedCollection
from cdxml_om.core.content import content_tokens
from cdxml_om.core.errors import (
    CodecError,
    MutationError,
    ObjectDeletionError,
    ParseError,
    ReferenceResolutionError,
    ResourceResolutionError,
)
from cdxml_om.core.fields import ElementCollection
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.ids import IdManager
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.io.cdxml import parse_cdxml_file, parse_cdxml_string, serialize_cdxml, write_cdxml
from cdxml_om.validation import ValidationReport

T = TypeVar("T", bound=CDXMLElement)
_SPEC_ID_BY_XML_TAG = {metadata.xml_tag: spec_id for spec_id, metadata in OBJECT_METADATA.items()}


def _direct_mixed_text(element: etree.Element) -> str:
    """Read only an element's own PCDATA, excluding descendant element text."""
    return (element.text or "") + "".join(child.tail or "" for child in element)


class CDXMLDocument:
    """A secure, navigable view over a complete retained CDXML document tree.

    Typed reads are lazy and never rewrite source attributes. The original tree,
    including unknown XML nodes, comments, processing instructions, and DTD
    declaration, remains the serialization source.
    """

    __slots__ = ("_tree", "_objects", "_id_manager", "_local_id_managers")

    def __init__(self, tree: etree.ElementTree) -> None:
        root = tree.getroot()
        if root.tag != "CDXML":
            raise ParseError(f"expected root tag 'CDXML', found {root.tag!r}")
        self._tree = tree
        self._objects = ObjectRegistry(self, tree)
        self._id_manager = IdManager(self._collect_reserved_ids())
        self._local_id_managers: dict[etree.Element, IdManager] = {}

    @classmethod
    def from_string(cls, source: str | bytes | bytearray) -> CDXMLDocument:
        """Parse a Unicode string or original XML bytes without network access."""
        tree = parse_cdxml_string(source)
        return cls(tree)

    @classmethod
    def from_file(cls, source: str | PathLike[str]) -> CDXMLDocument:
        """Parse a local file using its declared byte encoding; URLs are not fetched."""
        tree = parse_cdxml_file(source)
        return cls(tree)

    @property
    def tree(self) -> etree.ElementTree:
        """The retained full lxml tree (including document-level nodes)."""
        return self._tree

    @property
    def root(self) -> CDXMLRoot:
        wrapper = self.wrap(self._tree.getroot())
        if not isinstance(wrapper, CDXMLRoot):
            raise RuntimeError("generated registry mismatch for CDXML document root")
        return wrapper

    @property
    def pages(self) -> ElementCollection[Page]:
        root = self._tree.getroot()
        return self._children_of_tag(root, "page", Page, "page", "pages")

    @property
    def groups(self) -> ElementCollection[Group]:
        return self._all_elements_of_tag("group", Group)

    @property
    def texts(self) -> ElementCollection[Text]:
        return self._all_elements_of_tag("t", Text)

    @property
    def graphics(self) -> ElementCollection[Graphic]:
        return self._all_elements_of_tag("graphic", Graphic)

    @property
    def arrows(self) -> ElementCollection[Arrow]:
        return self._all_elements_of_tag("arrow", Arrow)

    @property
    def reaction_schemes(self) -> ElementCollection[ReactionScheme]:
        return self._all_elements_of_tag("scheme", ReactionScheme)

    @property
    def schemes(self) -> ElementCollection[ReactionScheme]:
        """Compatibility alias for :attr:`reaction_schemes`."""
        return self.reaction_schemes

    @property
    def font_table(self) -> FontTable | None:
        return self._root_table("fonttable", FontTable)

    @property
    def color_table(self) -> ColorTable | None:
        return self._root_table("colortable", ColorTable)

    @property
    def fonts(self) -> tuple[Font, ...]:
        """Font rows in the unique root FontTable, or an empty tuple."""
        table = self._resource_table("font_table", property_id="document.fonts", value=None)
        return tuple(table.fonts) if isinstance(table, FontTable) else ()

    @property
    def colors(self) -> tuple[Color, ...]:
        """Color rows in the unique root ColorTable, or an empty tuple."""
        table = self._resource_table("color_table", property_id="document.colors", value=None)
        return tuple(table.colors) if isinstance(table, ColorTable) else ()

    def create_font_table(self) -> FontTable:
        """Insert the optional root FontTable before pages, if absent."""
        return self._create_root_table("fonttable", FontTable)

    def create_color_table(self) -> ColorTable:
        """Insert the optional root ColorTable before fonts and pages, if absent."""
        return self._create_root_table("colortable", ColorTable)

    def get_or_create_font(self, name: str, *, charset: str | None = None) -> Font:
        """Return an exact known Font row or append one to the root FontTable.

        Matching compares every retained font attribute except its table-local
        ``id``. Rows carrying additional vendor attributes are kept distinct.
        """
        name_raw = self._prepare_field_value(None, "font.name", name)
        charset_raw = self._prepare_field_value(None, "font.charset", charset)
        if name_raw is None:
            raise MutationError("font name cannot be empty", property_id="font.name")
        requested_attributes = {"name": name_raw}
        if charset_raw is not None:
            requested_attributes["charset"] = charset_raw

        table = self._resource_table("font_table", property_id="document.fonts", value=None)
        if isinstance(table, FontTable):
            for font in table.fonts:
                attrs = dict(font.raw_attributes)
                attrs.pop("id", None)
                if (
                    attrs != requested_attributes
                    or len(font.raw_element)
                    or (font.raw_element.text or "").strip()
                ):
                    continue
                try:
                    local_id = font.id
                except CodecError:
                    continue
                if type(local_id) is not int:
                    # A row without a usable table-local identity cannot be
                    # returned as a resource suitable for assignment.
                    continue
                duplicates = 0
                for sibling in table.fonts:
                    try:
                        sibling_id = sibling.id
                    except CodecError:
                        continue
                    if sibling_id == local_id:
                        duplicates += 1
                if duplicates > 1:
                    raise ResourceResolutionError(
                        f"font.id: table-local ID {local_id} is ambiguous",
                        property_id="font.id",
                        resource_value=local_id,
                        reason="ambiguous",
                    )
                return font
        else:
            table = self.create_font_table()

        created = table.fonts.create(name=name, charset=charset)
        if type(created) is not Font:
            raise RuntimeError("generated registry mismatch for FontTable.fonts")
        return created

    def get_or_create_color(self, red: float, green: float, blue: float) -> Color | BuiltinColor:
        """Return an exact color resource, preserving reserved/default indexes.

        A new table starts with the source-defined white and black rows at
        indexes 2 and 3 before a custom color is appended. Unknown row
        attributes prevent exact deduplication.
        """
        values = (red, green, blue)
        raw_values = tuple(
            self._prepare_field_value(None, f"color.{channel}", value)
            for channel, value in zip(("r", "g", "b"), values, strict=True)
        )
        if any(value is None for value in raw_values):
            raise MutationError("RGB components cannot be cleared")
        encoded = cast(tuple[str, str, str], raw_values)
        requested_rgb = tuple(
            cast(float, decode_property_value(f"color.{channel}", raw))
            for channel, raw in zip(("r", "g", "b"), encoded, strict=True)
        )
        table = self._resource_table("color_table", property_id="document.colors", value=None)
        if isinstance(table, ColorTable):
            for color in table.colors:
                attributes = dict(color.raw_attributes)
                if (
                    set(attributes) != {"r", "g", "b"}
                    or len(color.raw_element)
                    or (color.raw_element.text or "").strip()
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
            created = table.colors.create(r=red, g=green, b=blue)
            if type(created) is not Color:
                raise RuntimeError("generated registry mismatch for ColorTable.colors")
            return created

        built_in = self._builtin_color_for_rgb(requested_rgb)
        if built_in is not None:
            return built_in

        # Validate all rows before mutating the tree so helper input failures
        # cannot leave a newly created table behind.
        defaults = ((1.0, 1.0, 1.0), (0.0, 0.0, 0.0))
        for components in (*defaults, values):
            for channel, component in zip(("r", "g", "b"), components, strict=True):
                self._prepare_field_value(None, f"color.{channel}", component)
        table = self.create_color_table()
        white = table.colors.create(r=1.0, g=1.0, b=1.0)
        black = table.colors.create(r=0.0, g=0.0, b=0.0)
        created = table.colors.create(r=red, g=green, b=blue)
        if type(white) is not Color or type(black) is not Color or type(created) is not Color:
            raise RuntimeError("generated registry mismatch for ColorTable.colors")
        return created

    @staticmethod
    def _builtin_color_for_rgb(rgb: tuple[float, ...]) -> BuiltinColor | None:
        for color in (BuiltinColor.BLACK, BuiltinColor.WHITE):
            if rgb == color.rgb:
                return color
        return None

    @property
    def objects(self) -> ObjectRegistry:
        """Identity-preserving registry for modeled object wrappers and IDs."""
        return self._objects

    def references_to(self, target: CDXMLElement) -> tuple[ObjectReference, ...]:
        """Return indexed references to a same-document modeled object."""
        return self._objects.references_to(target)

    def reindex(self) -> None:
        """Rebuild object indexes after structural, ID, or reference raw-XML edits.

        Direct edits through ``raw_element`` bypass typed index synchronization.
        Call this method after raw changes to IDs, references, or tree structure
        before using document ID lookup, reference resolution, or reverse lookup.
        IDs observed by the allocator remain reserved for the document lifetime.
        """
        self._objects.reindex()
        self._refresh_reserved_ids()

    def rename_id(
        self,
        target: CDXMLElement,
        new_id: int,
        *,
        update_references: bool = True,
    ) -> None:
        """Rename a document-scoped object ID and its indexed inbound references.

        All incoming values are validated and encoded before the first XML
        change. With ``update_references=False``, inbound reference attributes
        intentionally retain the old ID and become dangling.
        """
        if type(update_references) is not bool:
            raise TypeError("update_references must be bool")
        _, metadata = self._require_current_object(target, "rename target")
        if metadata.id_scope != "document":
            raise MutationError("only document-scoped objects can be renamed")
        id_property = next(
            (
                property_id
                for property_id, prop in metadata.properties.items()
                if prop.name == "id" and prop.datatype == "object_id"
            ),
            None,
        )
        if id_property is None:
            raise MutationError(f"{metadata.python_name} has no document ID property")
        id_prop = metadata.properties[id_property]
        try:
            old_raw, id_xml_name = read_property_attribute(target.raw_element, id_prop, id_property)
            old_id_value = (
                decode_property_value(id_property, old_raw) if old_raw is not None else None
            )
        except CodecError as exc:
            raise MutationError(f"rename target has an invalid ID: {exc}") from exc
        if (
            id_xml_name is None
            or not isinstance(old_id_value, int)
            or isinstance(old_id_value, bool)
        ):
            raise MutationError("rename target has no valid document-scoped ID")
        old_id = old_id_value
        matches = self._objects.elements_by_id(old_id)
        if len(matches) != 1 or matches[0] is not target.raw_element:
            raise MutationError(f"cannot rename ambiguous or unindexed document ID {old_id}")

        try:
            new_raw = encode_property_value(id_property, new_id)
        except (CodecError, OverflowError, ValueError) as exc:
            raise MutationError(
                f"new object ID is invalid: {exc}", property_id=id_property
            ) from exc
        try:
            parsed_new_id = int(new_raw)
        except ValueError as exc:
            raise MutationError(
                "new object ID must be an integer", property_id=id_property
            ) from exc
        if parsed_new_id == old_id:
            return
        if self._objects.elements_by_id(parsed_new_id):
            raise MutationError(f"object ID {parsed_new_id} already exists in this document")
        if self._id_manager.is_reserved(parsed_new_id):
            raise MutationError(f"object ID {parsed_new_id} is already reserved")

        planned_attributes: list[tuple[etree.Element, str, str, str]] = []
        if update_references:
            seen_properties: set[tuple[etree.Element, str]] = set()
            for reference in self.references_to(target):
                source = reference.source.raw_element
                key = (source, reference.property_id)
                if key in seen_properties:
                    continue
                seen_properties.add(key)
                source_metadata = self._metadata_for_element(source)
                ref_prop = source_metadata.properties[reference.property_id]
                try:
                    raw_value, reference_xml_name = read_property_attribute(
                        source, ref_prop, reference.property_id
                    )
                    if raw_value is None or reference_xml_name is None:
                        raise MutationError(f"{reference.property_id} changed without reindexing")
                    decoded = decode_property_value(
                        reference.property_id,
                        raw_value,
                        context_attributes=dict(source.attrib),
                    )
                    if ref_prop.reference_many:
                        if not isinstance(decoded, tuple):
                            raise MutationError(
                                f"{reference.property_id} no longer contains ID {old_id}"
                            )
                        decoded_items = cast(tuple[object, ...], decoded)
                        if old_id not in decoded_items:
                            raise MutationError(
                                f"{reference.property_id} no longer contains ID {old_id}"
                            )
                        if (
                            ref_prop.reference_null_sentinel is not None
                            and parsed_new_id == ref_prop.reference_null_sentinel
                        ):
                            raise MutationError(
                                f"cannot rename ID {old_id} to null-slot sentinel "
                                f"{parsed_new_id} while {reference.property_id} references it",
                                property_id=reference.property_id,
                            )
                        replacement: object = tuple(
                            parsed_new_id if item == old_id else item for item in decoded_items
                        )
                    else:
                        if decoded != old_id:
                            raise MutationError(
                                f"{reference.property_id} no longer targets ID {old_id}"
                            )
                        replacement = parsed_new_id
                    encoded_reference = encode_property_value(
                        reference.property_id,
                        replacement,
                        context_attributes=dict(source.attrib),
                    )
                except MutationError:
                    raise
                except (CodecError, OverflowError, ValueError) as exc:
                    raise MutationError(
                        f"cannot safely update {reference.property_id}: {exc}",
                        property_id=reference.property_id,
                    ) from exc
                planned_attributes.append(
                    (source, reference.property_id, reference_xml_name, encoded_reference)
                )

        originals: list[tuple[etree.Element, str, str | None]] = [
            (target.raw_element, id_xml_name, old_raw)
        ]
        originals.extend(
            (
                source,
                xml_name,
                source.get(xml_name),
            )
            for source, _, xml_name, _ in planned_attributes
        )
        try:
            target.raw_element.set(id_xml_name, new_raw)
            for source, _, xml_name, encoded_reference in planned_attributes:
                source.set(xml_name, encoded_reference)
        except Exception as exc:
            self._restore_attributes(originals)
            raise MutationError("ID rename failed; all XML changes were rolled back") from exc

        try:
            self._objects.update_property(target.raw_element, id_property)
            for source, property_id, _, _ in planned_attributes:
                self._objects.update_property(source, property_id)
        except Exception as exc:
            self._restore_attributes(originals)
            self._objects.reindex()
            raise MutationError(
                "ID rename index update failed; XML changes were rolled back"
            ) from exc
        self._id_manager.reserve(parsed_new_id)

    def delete(self, target: CDXMLElement, *, on_reference: Literal["error"] = "error") -> None:
        """Safely remove an attached modeled subtree without cascading references.

        References from outside the subtree block deletion and are available as
        ``ObjectDeletionError.references``. References whose source and target
        are both inside the removed subtree disappear with that subtree.
        """
        if on_reference != "error":
            raise ValueError("the only supported deletion policy is on_reference='error'")
        spec_id, metadata = self._require_current_object(target, "deletion target")
        if metadata.id_scope != "document":
            raise MutationError(
                "safe deletion currently supports document-scoped objects only; "
                "resource-aware deletion is not available"
            )
        parent = target.raw_element.getparent()
        if parent is None:
            raise MutationError("the document root cannot be deleted")

        subtree_elements = tuple(target.raw_element.iter())
        subtree = set(subtree_elements)
        indexed_ids: dict[int, etree.Element] = {}
        for element in subtree_elements:
            object_id = self._objects.document_id_for(element)
            if object_id is None:
                continue
            matches = self._objects.elements_by_id(object_id)
            if len(matches) != 1:
                raise MutationError(
                    f"cannot safely delete a subtree containing ambiguous ID {object_id}"
                )
            indexed_ids[object_id] = element

        external_references: dict[tuple[etree.Element, str, int], ObjectReference] = {}
        for element in indexed_ids.values():
            wrapper = self.wrap(element)
            for reference in self.references_to(wrapper):
                source_element = reference.source.raw_element
                if source_element not in subtree:
                    external_references[
                        (source_element, reference.property_id, reference.target_id)
                    ] = reference
        if external_references:
            references = tuple(external_references.values())
            target_id = self._objects.document_id_for(target.raw_element)
            target_label = f"ID {target_id}" if target_id is not None else target.xml_tag
            raise ObjectDeletionError(
                f"cannot delete {target_label}; {len(references)} external reference "
                "property/properties still target this subtree",
                target_id=target_id,
                references=references,
            )
        self.remove_child(parent, spec_id, target)

    def _require_current_object(
        self, target: CDXMLElement, label: str
    ) -> tuple[str, ObjectMetadata]:
        if target.document is not self:
            raise MutationError(f"{label} belongs to a different document")
        if self.wrap(target.raw_element) is not target:
            raise MutationError(f"{label} wrapper is stale after a raw XML retag; reacquire it")
        self._ensure_attached(target.raw_element, label)
        spec_id = _SPEC_ID_BY_XML_TAG.get(target.xml_tag)
        if spec_id is None or type(target) is not OBJECT_BY_SPEC_ID[spec_id]:
            raise MutationError(f"{label} is not the current generated wrapper for its XML tag")
        return spec_id, OBJECT_METADATA[spec_id]

    @staticmethod
    def _restore_attributes(
        originals: list[tuple[etree.Element, str, str | None]],
    ) -> None:
        for element, xml_name, raw_value in reversed(originals):
            if raw_value is None:
                element.attrib.pop(xml_name, None)
            else:
                element.set(xml_name, raw_value)

    def to_string(
        self,
        *,
        encoding: str = "unicode",
        xml_declaration: bool = True,
        pretty_print: bool = False,
    ) -> str:
        """Serialize the full tree; structure is preserved, not source bytes."""
        return serialize_cdxml(
            self._tree,
            encoding=encoding,
            xml_declaration=xml_declaration,
            pretty_print=pretty_print,
        )

    def to_file(
        self,
        destination: str | PathLike[str],
        *,
        encoding: str = "UTF-8",
        xml_declaration: bool = True,
        pretty_print: bool = False,
    ) -> None:
        """Write the complete tree with a declaration matching the output bytes."""
        write_cdxml(
            self._tree,
            destination,
            encoding=encoding,
            xml_declaration=xml_declaration,
            pretty_print=pretty_print,
        )

    def find(self, model_type: type[T]) -> list[T]:
        """Return modeled or unknown elements matching a wrapper type in tree order."""
        matches: list[T] = []
        for element in self._tree.iter():
            if not isinstance(element.tag, str):
                continue
            wrapper = self.wrap(element)
            if isinstance(wrapper, model_type):
                matches.append(wrapper)
        return matches

    @overload
    def get(self, key: int) -> CDXMLElement | None: ...

    @overload
    def get(self, key: type[T], object_id: int) -> T | None: ...

    def get(self, key: object, object_id: object = None) -> CDXMLElement | None:
        if isinstance(key, type):
            if not issubclass(key, CDXMLElement):
                raise TypeError("typed lookup requires a CDXMLElement model type")
            if not isinstance(object_id, int) or isinstance(object_id, bool):
                raise TypeError("typed lookup requires an object ID")
            return self._objects.by_id(object_id, key)
        if object_id is not None or isinstance(key, bool) or not isinstance(key, int):
            raise TypeError("get expects an integer ID or a model type and integer ID")
        return self._objects.by_id(key)

    def wrap(self, element: etree.Element) -> CDXMLElement:
        return self._objects.wrap(element)

    def validate(self) -> ValidationReport:
        """Return schema-backed findings without changing or rejecting the tree."""
        from cdxml_om.validation.document import validate_document

        return validate_document(self)

    def _children_of_tag(
        self,
        element: etree.Element,
        tag: str,
        model_type: type[T],
        object_type: str,
        collection_name: str,
    ) -> XMLBackedCollection[T]:
        def load() -> tuple[T, ...]:
            items: list[T] = []
            for child in element:
                if not isinstance(child.tag, str) or child.tag != tag:
                    continue
                wrapper = self.wrap(child)
                if not isinstance(wrapper, model_type):
                    raise RuntimeError(f"registry mismatch for child tag {tag!r}")
                items.append(wrapper)
            return tuple(items)

        return XMLBackedCollection(
            load,
            lambda values: cast(
                T, self.create_child(element, object_type, collection_name, values)
            ),
            lambda value: self.remove_child(element, object_type, value),
        )

    def _all_elements_of_tag(self, tag: str, model_type: type[T]) -> XMLBackedCollection[T]:
        def load() -> tuple[T, ...]:
            result: list[T] = []
            for element in self._tree.iter():
                if not isinstance(element.tag, str) or element.tag != tag:
                    continue
                wrapper = self.wrap(element)
                if isinstance(wrapper, model_type):
                    result.append(wrapper)
            return tuple(result)

        def no_parent_create(values: Mapping[str, object]) -> T:
            del values
            raise MutationError("document-wide collections are navigational; create via parent")

        def no_parent_remove(value: T) -> None:
            del value
            raise MutationError("remove an object through its parent collection")

        return XMLBackedCollection(load, no_parent_create, no_parent_remove)

    def _root_table(self, tag: str, model_type: type[T]) -> T | None:
        elements = [
            child
            for child in self._tree.getroot()
            if isinstance(child.tag, str) and child.tag == tag
        ]
        if len(elements) > 1:
            raise ReferenceResolutionError(f"multiple root {tag!r} tables are ambiguous")
        if not elements:
            return None
        wrapper = self.wrap(elements[0])
        if not isinstance(wrapper, model_type):
            raise RuntimeError(f"generated registry mismatch for root table {tag!r}")
        return wrapper

    def _create_root_table(self, tag: str, model_type: type[T]) -> T:
        if self._root_table(tag, model_type) is not None:
            raise MutationError(f"root {tag!r} table already exists")
        root = self._tree.getroot()
        root_spec_id = _SPEC_ID_BY_XML_TAG.get("CDXML")
        child_spec_id = _SPEC_ID_BY_XML_TAG.get(tag)
        if root_spec_id is not None and child_spec_id is not None:
            root_metadata = OBJECT_METADATA[root_spec_id]
            child_spec = next(
                (child for child in root_metadata.children if child.object_type == child_spec_id),
                None,
            )
            if child_spec is not None:
                wrapper = self.create_child(root, child_spec_id, child_spec.collection_name, {})
                if not isinstance(wrapper, model_type):
                    raise RuntimeError(f"generated registry mismatch for root table {tag!r}")
                return wrapper

        # Compatibility for generated schemas predating a modeled CDXML root.
        element = etree.Element(tag)
        preceding_tags = {"page"} if tag == "fonttable" else {"fonttable", "page"}
        insertion = next(
            (
                index
                for index, child in enumerate(root)
                if isinstance(child.tag, str) and child.tag in preceding_tags
            ),
            len(root),
        )
        root.insert(insertion, element)
        wrapper = self.wrap(element)
        if not isinstance(wrapper, model_type):
            raise RuntimeError(f"generated registry mismatch for root table {tag!r}")
        return wrapper

    def _local_id_manager(self, scope_element: etree.Element) -> IdManager:
        manager = self._local_id_managers.get(scope_element)
        reserved: set[int] = set()
        for child in scope_element:
            if not isinstance(child.tag, str):
                continue
            spec_id = _SPEC_ID_BY_XML_TAG.get(child.tag)
            if spec_id is None or OBJECT_METADATA[spec_id].id_scope != "local":
                continue
            id_property = next(
                (
                    property_id
                    for property_id, prop in OBJECT_METADATA[spec_id].properties.items()
                    if prop.name == "id"
                ),
                None,
            )
            if id_property is None:
                continue
            raw_id = child.get(PROPERTY_METADATA[id_property].xml_name)
            if raw_id is None:
                continue
            try:
                candidate = decode_property_value(id_property, raw_id)
            except CodecError:
                continue
            if isinstance(candidate, int) and not isinstance(candidate, bool):
                reserved.add(candidate)
        if manager is None:
            manager = IdManager(reserved, datatype_id="local_id")
            self._local_id_managers[scope_element] = manager
        else:
            for local_id in reserved:
                manager.reserve(local_id)
        return manager

    def _collect_reserved_ids(self) -> set[int]:
        datatype = DATATYPE_METADATA["object_id"]
        maximum = datatype.maximum
        if not isinstance(maximum, int):
            raise RuntimeError("object_id datatype must have an integer maximum")
        reserved: set[int] = set()

        def add_tokens(raw_value: str, *, null_sentinel: int | None = None) -> None:
            for token in raw_value.split():
                try:
                    candidate = int(token)
                except ValueError:
                    continue
                if 0 <= candidate <= maximum and candidate != null_sentinel:
                    reserved.add(candidate)

        for element in self._tree.iter():
            raw_id = element.get("id")
            if not isinstance(element.tag, str):
                if raw_id is not None:
                    add_tokens(raw_id)
                continue
            spec_id = _SPEC_ID_BY_XML_TAG.get(element.tag)
            if spec_id is None:
                if raw_id is not None:
                    add_tokens(raw_id)
                continue
            metadata = OBJECT_METADATA[spec_id]
            if metadata.id_scope == "document" and raw_id is not None:
                add_tokens(raw_id)
            for prop in metadata.properties.values():
                if prop.reference_target is not None:
                    for xml_name in property_xml_names(prop):
                        raw_reference = element.get(xml_name)
                        if raw_reference is not None:
                            add_tokens(
                                raw_reference,
                                null_sentinel=prop.reference_null_sentinel,
                            )
        return reserved

    def _refresh_reserved_ids(self) -> None:
        for object_id in self._collect_reserved_ids():
            self._id_manager.reserve(object_id)

    def _metadata_for_element(self, element: etree.Element) -> ObjectMetadata:
        if not isinstance(element.tag, str) or element.tag not in _SPEC_ID_BY_XML_TAG:
            raise MutationError(f"XML tag {element.tag!r} has no generated object metadata")
        return OBJECT_METADATA[_SPEC_ID_BY_XML_TAG[element.tag]]

    def _property_for_element(self, element: etree.Element, property_id: str) -> PropertyMetadata:
        metadata = self._metadata_for_element(element)
        resolved_id = property_id
        prop = metadata.properties.get(resolved_id)
        if prop is None:
            matches = [
                (candidate_id, candidate)
                for candidate_id, candidate in metadata.properties.items()
                if candidate.name == property_id
            ]
            if len(matches) == 1:
                resolved_id, prop = matches[0]
        if prop is None:
            raise MutationError(
                f"property {property_id!r} does not belong to XML tag {element.tag!r}",
                property_id=property_id,
            )
        return prop

    def _ensure_attached(self, element: etree.Element, label: str) -> None:
        ancestor = element
        while ancestor.getparent() is not None:
            parent = ancestor.getparent()
            if parent is None:
                break
            ancestor = parent
        if ancestor is not self._tree.getroot():
            raise MutationError(f"{label} is detached from this document")

    @staticmethod
    def _coerce_mutation_value(value: object, prop: PropertyMetadata) -> object:
        if prop.codec in {"point_2d", "point_3d", "bounding_box"} and isinstance(
            value, (tuple, list)
        ):
            coordinates = cast(Sequence[object], value)
            expected_count = {"point_2d": 2, "point_3d": 3, "bounding_box": 4}[prop.codec]
            if len(coordinates) == expected_count:
                numbers: list[float] = []
                for item in coordinates:
                    if isinstance(item, bool) or not isinstance(item, (int, float)):
                        return cast(object, value)
                    numbers.append(float(item))
                if prop.codec == "point_2d":
                    return Point2D(numbers[0], numbers[1])
                if prop.codec == "point_3d":
                    return Point3D(numbers[0], numbers[1], numbers[2])
                return BoundingBox(numbers[0], numbers[1], numbers[2], numbers[3])
            return cast(object, value)
        if isinstance(value, (tuple, list)):
            value = cast(object, value)
        if prop.enum is None or isinstance(value, Enum):
            return value
        enum_metadata = ENUM_METADATA[prop.enum]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value
        selected = None
        for member in enum_metadata.values:
            if enum_metadata.representation == "intflag":
                try:
                    matches = float(member.xml_value) == float(value)
                except (OverflowError, ValueError):
                    matches = False
            else:
                matches = member.cdx_value == value
            if matches:
                selected = member
                break
        if selected is None:
            return value
        enum_type = cast(type[Enum], getattr(generated_enums, enum_metadata.python_name))
        if enum_metadata.representation == "str":
            enum_value: str | int = selected.xml_value
        elif selected.cdx_value is not None:
            enum_value = selected.cdx_value
        else:
            return value
        return enum_type(enum_value)

    def _reference_id_for_wrapper(
        self,
        value: object,
        property_id: str,
        target_type: str,
    ) -> int:
        if not isinstance(value, CDXMLElement):
            raise MutationError(
                f"{property_id} requires an attached CDXMLElement reference",
                property_id=property_id,
            )
        if target_type != "*":
            expected_type = OBJECT_BY_SPEC_ID[target_type]
            if type(value) is not expected_type:
                raise MutationError(
                    f"{property_id} requires an exact {expected_type.__name__} wrapper",
                    property_id=property_id,
                )
        if value.document is not self:
            raise MutationError(
                f"{property_id} target belongs to a different document",
                property_id=property_id,
            )
        if self.wrap(value.raw_element) is not value:
            raise MutationError(
                f"{property_id} target wrapper is stale after a raw XML retag; "
                "reacquire it after reindex",
                property_id=property_id,
            )
        self._ensure_attached(value.raw_element, f"{property_id} target")
        target_spec_id = _SPEC_ID_BY_XML_TAG.get(value.xml_tag)
        if target_spec_id is None or OBJECT_METADATA[target_spec_id].id_scope != "document":
            raise MutationError(
                f"{property_id} target has no document-scoped ID", property_id=property_id
            )
        target_metadata = OBJECT_METADATA[target_spec_id]
        id_property = next(
            (
                property_id
                for property_id, target_prop in target_metadata.properties.items()
                if target_prop.name == "id" and target_prop.datatype == "object_id"
            ),
            None,
        )
        if id_property is None:
            raise MutationError(f"{property_id} target type has no ID property")
        target_prop = target_metadata.properties[id_property]
        raw_target_id = value.raw_element.get(target_prop.xml_name)
        if raw_target_id is None:
            raise MutationError(f"{property_id} target has no object ID")
        try:
            target_id = decode_property_value(id_property, raw_target_id)
        except CodecError as exc:
            raise MutationError(
                f"{property_id} target has an invalid object ID", property_id=property_id
            ) from exc
        if not isinstance(target_id, int) or isinstance(target_id, bool):
            raise MutationError(
                f"{property_id} target has an invalid object ID", property_id=property_id
            )
        matches = self._objects.elements_by_id(target_id)
        if len(matches) != 1 or matches[0] is not value.raw_element:
            raise MutationError(
                f"{property_id} target ID {target_id} is not unique in this document",
                property_id=property_id,
            )
        return target_id

    def _prepare_field_value(
        self,
        element: etree.Element | None,
        property_id: str,
        value: object,
        *,
        context_attributes: Mapping[str, str] | None = None,
    ) -> str | None:
        prop = PROPERTY_METADATA[property_id]
        if value is None:
            if prop.required:
                raise MutationError(
                    f"required property {property_id!r} cannot be cleared",
                    property_id=property_id,
                )
            return None

        if prop.reference_target is not None:
            if prop.reference_many:
                if not isinstance(value, (tuple, list)):
                    raise MutationError(
                        f"{property_id} requires a sequence of object references",
                        property_id=property_id,
                    )
                values = cast(Sequence[object], value)
                encoded_ids: list[int] = []
                for item in values:
                    if item is None and prop.reference_null_sentinel is not None:
                        encoded_ids.append(prop.reference_null_sentinel)
                        continue
                    if item is None:
                        raise MutationError(
                            f"{property_id} does not allow null references",
                            property_id=property_id,
                        )
                    target_id = self._reference_id_for_wrapper(
                        item, property_id, prop.reference_target
                    )
                    if target_id == prop.reference_null_sentinel:
                        raise MutationError(
                            f"{property_id} cannot reference object ID {target_id}; "
                            "that value is its null-slot sentinel",
                            property_id=property_id,
                        )
                    encoded_ids.append(target_id)
                value = tuple(encoded_ids)
            else:
                value = self._reference_id_for_wrapper(value, property_id, prop.reference_target)
        else:
            try:
                value = self._coerce_mutation_value(value, prop)
            except (OverflowError, ValueError) as exc:
                raise MutationError(
                    "numeric value is outside the finite range", property_id=property_id
                ) from exc

        try:
            raw_value = encode_property_value(
                property_id, value, context_attributes=context_attributes
            )
        except (OverflowError, ValueError) as exc:
            raise MutationError(
                "numeric value is outside the finite range", property_id=property_id
            ) from exc
        except CodecError as exc:
            raise MutationError(str(exc), property_id=property_id) from exc

        if prop.name == "id" and element is not None:
            try:
                object_id = int(raw_value)
            except ValueError as exc:
                raise MutationError("object IDs must be integers", property_id=property_id) from exc
            spec_id = _SPEC_ID_BY_XML_TAG.get(element.tag) if isinstance(element.tag, str) else None
            if spec_id is None:
                raise MutationError(
                    "ID property has no generated object metadata", property_id=property_id
                )
            metadata = OBJECT_METADATA[spec_id]
            if metadata.id_scope == "none":
                raise MutationError("object has no ID scope", property_id=property_id)
            manager = self._id_manager
            if metadata.id_scope == "local":
                parent = element.getparent()
                if parent is None:
                    raise MutationError(
                        "local ID object has no containing table", property_id=property_id
                    )
                manager = self._local_id_manager(parent)
            old_raw = element.get(prop.xml_name)
            old_id: int | None = None
            if old_raw is not None:
                try:
                    old_id = int(old_raw)
                except ValueError:
                    old_id = None
            if object_id != old_id and manager.is_reserved(object_id):
                raise MutationError(
                    f"object ID {object_id} is already reserved in its scope",
                    property_id=property_id,
                )
        return raw_value

    def create_child(
        self,
        parent: etree.Element,
        object_type: str,
        collection_name: str,
        values: Mapping[str, object],
    ) -> CDXMLElement:
        """Create one generated child after all attributes and references validate."""
        self._ensure_attached(parent, "parent")
        metadata = OBJECT_METADATA.get(object_type)
        if metadata is None:
            raise MutationError(f"object type {object_type!r} is not generated")
        parent_spec_id = (
            _SPEC_ID_BY_XML_TAG.get(parent.tag) if isinstance(parent.tag, str) else None
        )
        parent_metadata = OBJECT_METADATA[parent_spec_id] if parent_spec_id is not None else None
        child_spec = None
        if parent_metadata is not None and parent_spec_id is not None:
            child_spec = next(
                (
                    child
                    for child in parent_metadata.children
                    if child.object_type == object_type and child.collection_name == collection_name
                ),
                None,
            )
            if child_spec is None or parent_spec_id not in metadata.allowed_parents:
                raise MutationError(
                    f"{metadata.python_name} is not available in "
                    f"{parent_metadata.python_name}.{collection_name}"
                )
        elif parent.tag == "CDXML" and "$document" in metadata.allowed_parents:
            # Older schema snapshots did not model the XML document root itself.
            if collection_name != "pages" or object_type != "page":
                raise MutationError(f"{metadata.python_name} is not a child of the CDXML document")
        else:
            raise MutationError("parent has no generated child collection metadata")

        if child_spec is not None:
            parent_name = parent_metadata.python_name if parent_metadata is not None else "CDXML"
            current_count = sum(
                1
                for child in parent
                if isinstance(child.tag, str) and child.tag == metadata.xml_tag
            )
            if child_spec.max_occurs is not None and current_count >= child_spec.max_occurs:
                raise MutationError(
                    f"{parent_name}.{collection_name} reached its maximum cardinality"
                )

        insertion_index = len(parent)
        if parent_metadata is not None and parent_metadata.content_model is not None:
            model = parent_metadata.content_model
            current_content = content_tokens(parent, model)
            gap = model.choose_insertion_gap(current_content.tokens, metadata.xml_tag)
            if gap is None:
                raise MutationError(
                    f"{metadata.python_name} cannot be inserted without violating "
                    f"{parent_metadata.python_name}'s DTD content model"
                )
            mapped_index = current_content.insertion_index(parent, gap)
            if mapped_index is None:
                raise MutationError(
                    f"the legal {metadata.python_name} content-model gap falls inside "
                    "retained text and cannot be represented without rewriting XML"
                )
            insertion_index = mapped_index

        values_by_name: dict[str, tuple[str, object]] = {}
        for property_id, prop in metadata.properties.items():
            values_by_name[prop.name] = (property_id, values.get(prop.name))
            values_by_name[property_id] = (property_id, values.get(property_id))

        supplied: set[str] = set()
        explicit_id: object | None = None
        attribute_values: dict[str, str] = {}
        text_values: dict[str, str] = {}
        contextual_values: dict[str, object] = {}
        for name, value in values.items():
            item = values_by_name.get(name)
            if item is None:
                raise MutationError(f"unknown {metadata.python_name} creation field {name!r}")
            property_id, _ = item
            if property_id in supplied:
                raise MutationError(f"property {property_id!r} was supplied more than once")
            supplied.add(property_id)
            prop = metadata.properties[property_id]
            if prop.name == "id":
                explicit_id = value
                continue
            if prop.codec == "object_tag_value":
                contextual_values[property_id] = value
                continue
            raw_value = self._prepare_field_value(None, property_id, value)
            if raw_value is not None:
                if prop.storage == "text":
                    text_values[property_id] = raw_value
                else:
                    attribute_values[prop.xml_name] = raw_value

        # Context-dependent XML values are encoded only after sibling lexical
        # attributes (notably ObjectTag.TagType) have been staged.
        for property_id, value in contextual_values.items():
            prop = metadata.properties[property_id]
            raw_value = self._prepare_field_value(
                None, property_id, value, context_attributes=attribute_values
            )
            if raw_value is not None:
                if prop.storage == "text":
                    text_values[property_id] = raw_value
                else:
                    attribute_values[prop.xml_name] = raw_value

        for property_id, prop in metadata.properties.items():
            allocator_supplies_id = prop.name == "id" and metadata.id_scope in {
                "document",
                "local",
            }
            if (
                prop.required
                and prop.default is None
                and property_id not in supplied
                and not allocator_supplies_id
            ):
                raise MutationError(
                    f"required creation field {prop.name!r} is missing",
                    property_id=property_id,
                )

        id_property = next(
            (property_id for property_id, prop in metadata.properties.items() if prop.name == "id"),
            None,
        )
        if metadata.id_scope != "none" and id_property is None:
            raise MutationError(f"{metadata.python_name} has no generated ID property")
        manager: IdManager | None = None
        id_value: int | None = None
        if metadata.id_scope == "document":
            manager = self._id_manager
        elif metadata.id_scope == "local":
            manager = self._local_id_manager(parent)
        if id_property is not None:
            if manager is None:
                raise MutationError(f"{metadata.python_name} has no supported ID manager")
            if explicit_id is None:
                id_value = manager.next_available()
            else:
                try:
                    raw_id = encode_property_value(id_property, explicit_id)
                except CodecError as exc:
                    raise MutationError(str(exc), property_id=id_property) from exc
                id_value = int(raw_id)
                if manager.is_reserved(id_value):
                    raise MutationError(
                        f"object ID {id_value} is already reserved in its scope",
                        property_id=id_property,
                    )

        attributes = dict(attribute_values)
        if id_property is not None and id_value is not None:
            id_prop = metadata.properties[id_property]
            attributes[id_prop.xml_name] = str(id_value)
        child = etree.Element(metadata.xml_tag)
        for name, value in attributes.items():
            child.set(name, value)
        for value in text_values.values():
            child.text = value
        if (
            parent_metadata is not None
            and parent_metadata.content_model is None
            and parent.tag == "CDXML"
            and child_spec is not None
        ):
            # Compatibility path for older developer schemas with no AST.
            order_by_tag = {
                OBJECT_METADATA[item.object_type].xml_tag: index
                for index, item in enumerate(parent_metadata.children)
            }
            target_order = order_by_tag.get(metadata.xml_tag)
            if target_order is not None:
                insertion_index = next(
                    (
                        index
                        for index, existing in enumerate(parent)
                        if isinstance(existing.tag, str)
                        and (existing_order := order_by_tag.get(existing.tag)) is not None
                        and existing_order > target_order
                    ),
                    len(parent),
                )
        parent.insert(insertion_index, child)
        if manager is not None and id_value is not None:
            manager.reserve(id_value)
        self._objects.index_subtree(child)
        return self.wrap(child)

    def remove_child(self, parent: etree.Element, object_type: str, value: CDXMLElement) -> None:
        """Detach one direct collection member without cascading references."""
        self._ensure_attached(parent, "parent")
        if value.document is not self:
            raise MutationError("cannot remove an element from a different document")
        expected_type = OBJECT_BY_SPEC_ID[object_type]
        if type(value) is not expected_type:
            raise MutationError(f"collection removal requires a {expected_type.__name__} wrapper")
        child = value.raw_element
        if child.getparent() is not parent:
            raise MutationError("element is detached or is not a direct member of this collection")
        metadata = OBJECT_METADATA[object_type]
        if metadata.id_scope == "local":
            self._local_id_manager(parent)
        tail = child.tail
        if tail is not None:
            index = parent.index(child)
            if index == 0:
                parent.text = (parent.text or "") + tail
            else:
                previous = parent[index - 1]
                previous.tail = (previous.tail or "") + tail
            child.tail = None
        self._objects.unindex_subtree(child)
        parent.remove(child)

    def raw_reference_id(
        self, element: etree.Element, property_id: str
    ) -> int | tuple[int, ...] | None:
        prop = self._property_for_element(element, property_id)
        metadata = self._metadata_for_element(element)
        canonical_property_id = (
            property_id
            if property_id in metadata.properties
            else next(
                candidate_id
                for candidate_id, candidate in metadata.properties.items()
                if candidate.name == property_id
            )
        )
        if prop.reference_target is None:
            raise MutationError(
                f"{property_id!r} is not a reference property", property_id=property_id
            )
        raw_value, _ = read_property_attribute(element, prop, canonical_property_id)
        if raw_value is None:
            return None
        decoded = self.decode_value(canonical_property_id, raw_value, element)
        if prop.reference_many:
            if not isinstance(decoded, tuple):
                raise CodecError(
                    "reference list did not decode to object IDs", property_id=property_id
                )
            values = cast(tuple[object, ...], decoded)
            ids: list[int] = []
            for item in values:
                if isinstance(item, bool) or not isinstance(item, int):
                    raise CodecError(
                        "reference list contains a non-integer ID", property_id=property_id
                    )
                ids.append(item)
            return tuple(ids)
        if not isinstance(decoded, int) or isinstance(decoded, bool):
            raise CodecError("reference did not decode to an object ID", property_id=property_id)
        return decoded

    def _resource_table(
        self,
        scope_id: str,
        *,
        property_id: str,
        value: int | None,
    ) -> CDXMLElement | None:
        scope_metadata = OBJECT_METADATA[scope_id]
        matches = [
            child
            for child in self._tree.getroot()
            if isinstance(child.tag, str) and child.tag == scope_metadata.xml_tag
        ]
        if len(matches) > 1:
            raise ResourceResolutionError(
                f"{property_id}: multiple root {scope_metadata.xml_tag!r} tables are ambiguous",
                property_id=property_id,
                resource_value=value,
                reason="ambiguous",
            )
        if not matches:
            return None
        wrapper = self.wrap(matches[0])
        expected = OBJECT_BY_SPEC_ID[scope_id]
        if type(wrapper) is not expected:
            raise RuntimeError(f"generated registry mismatch for {scope_metadata.xml_tag!r}")
        return wrapper

    @staticmethod
    def _resource_error(
        property_id: str,
        value: int | None,
        reason: str,
        message: str,
    ) -> ResourceResolutionError:
        return ResourceResolutionError(
            f"{property_id}: {message}",
            property_id=property_id,
            resource_value=value,
            reason=reason,
        )

    def read_resource_field(self, element: etree.Element, property_id: str) -> object:
        """Resolve a resource-specific numeric link without treating it as an ObjectID."""
        prop = self._property_for_element(element, property_id)
        relationship = prop.resource_reference
        if relationship is None:
            raise MutationError(
                f"{property_id!r} has no generated resource relationship",
                property_id=property_id,
            )
        try:
            raw_value, _ = read_property_attribute(element, prop, property_id)
        except CodecError as exc:
            raise self._resource_error(property_id, None, "invalid", str(exc)) from exc
        if raw_value is None:
            if prop.default is None and not prop.required:
                return None
            if prop.default is not None:
                raw_value = str(prop.default)
            else:
                raise self._resource_error(
                    property_id, None, "missing", "required resource index is absent"
                )
        try:
            decoded = self.decode_value(property_id, raw_value, element)
        except CodecError as exc:
            raise self._resource_error(property_id, None, "invalid", str(exc)) from exc
        if not isinstance(decoded, int) or isinstance(decoded, bool):
            raise self._resource_error(
                property_id, None, "invalid", "resource index is not an integer"
            )
        resource_value = decoded
        scope_metadata = OBJECT_METADATA[relationship.scope]
        target_metadata = OBJECT_METADATA[relationship.target]

        if relationship.selector == "position":
            if relationship.target == "color" and resource_value in {0, 1}:
                return BuiltinColor.BLACK if resource_value == 0 else BuiltinColor.WHITE
            if resource_value < relationship.index_offset:
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "invalid",
                    f"resource index precedes table offset {relationship.index_offset}",
                )
            table = self._resource_table(
                relationship.scope, property_id=property_id, value=resource_value
            )
            if table is None:
                if relationship.target == "color" and resource_value == 2:
                    return BuiltinColor.WHITE
                if relationship.target == "color" and resource_value == 3:
                    return BuiltinColor.BLACK
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "missing",
                    f"no {scope_metadata.xml_tag!r} table contains this resource",
                )
            rows = [
                child
                for child in table.raw_element
                if isinstance(child.tag, str) and child.tag == target_metadata.xml_tag
            ]
            row_index = resource_value - relationship.index_offset
            if row_index >= len(rows):
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "missing",
                    f"color table has no row at position {row_index}",
                )
            wrapper = self.wrap(rows[row_index])
            expected = OBJECT_BY_SPEC_ID[relationship.target]
            if type(wrapper) is not expected:
                raise RuntimeError(f"generated registry mismatch for {target_metadata.xml_tag!r}")
            return wrapper

        if relationship.selector == "local_id":
            table = self._resource_table(
                relationship.scope, property_id=property_id, value=resource_value
            )
            if table is None:
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "missing",
                    f"no {scope_metadata.xml_tag!r} table contains this local ID",
                )
            id_property = next(
                (
                    key
                    for key, candidate in target_metadata.properties.items()
                    if candidate.name == "id"
                ),
                None,
            )
            if id_property is None:
                raise RuntimeError(f"resource target {relationship.target!r} has no ID property")
            id_metadata = target_metadata.properties[id_property]
            matches: list[etree.Element] = []
            for child in table.raw_element:
                if not isinstance(child.tag, str) or child.tag != target_metadata.xml_tag:
                    continue
                try:
                    raw_id, _ = read_property_attribute(child, id_metadata, id_property)
                    candidate = (
                        decode_property_value(id_property, raw_id) if raw_id is not None else None
                    )
                except CodecError:
                    continue
                if candidate == resource_value and isinstance(candidate, int):
                    matches.append(child)
            if not matches:
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "missing",
                    f"no {target_metadata.python_name} has this table-local ID",
                )
            if len(matches) > 1:
                raise self._resource_error(
                    property_id,
                    resource_value,
                    "ambiguous",
                    f"multiple {target_metadata.python_name} rows have this table-local ID",
                )
            wrapper = self.wrap(matches[0])
            expected = OBJECT_BY_SPEC_ID[relationship.target]
            if type(wrapper) is not expected:
                raise RuntimeError(f"generated registry mismatch for {target_metadata.xml_tag!r}")
            return wrapper

        raise RuntimeError(f"unsupported resource selector {relationship.selector!r}")

    def write_resource_field(self, element: etree.Element, property_id: str, value: object) -> None:
        """Set a resource link from a same-document resource wrapper or built-in color."""
        self._ensure_attached(element, "edited element")
        prop = self._property_for_element(element, property_id)
        relationship = prop.resource_reference
        if relationship is None:
            raise MutationError(
                f"{property_id!r} has no generated resource relationship",
                property_id=property_id,
            )
        if value is None:
            self.write_field(element, property_id, None)
            return

        encoded_value: int
        target_type = OBJECT_BY_SPEC_ID[relationship.target]
        if isinstance(value, BuiltinColor):
            if relationship.target != "color" or relationship.selector != "position":
                raise MutationError(
                    f"{property_id} does not accept built-in colors", property_id=property_id
                )
            encoded_value = value.index
        else:
            if type(value) is not target_type:
                raise MutationError(
                    f"{property_id} requires a {target_type.__name__} resource",
                    property_id=property_id,
                )
            resource = value
            self._require_current_object(resource, f"{property_id} resource")
            table = self._resource_table(relationship.scope, property_id=property_id, value=None)
            if table is None:
                raise MutationError(
                    f"{property_id} resource table is absent", property_id=property_id
                )
            if resource.raw_element.getparent() is not table.raw_element:
                raise MutationError(
                    f"{property_id} resource is not a direct member of the root table",
                    property_id=property_id,
                )
            target_metadata = OBJECT_METADATA[relationship.target]
            if relationship.selector == "local_id":
                id_property = next(
                    (
                        key
                        for key, candidate in target_metadata.properties.items()
                        if candidate.name == "id"
                    ),
                    None,
                )
                if id_property is None:
                    raise RuntimeError(
                        f"resource target {relationship.target!r} has no ID property"
                    )
                id_metadata = target_metadata.properties[id_property]
                try:
                    raw_id, _ = read_property_attribute(
                        resource.raw_element, id_metadata, id_property
                    )
                    decoded_id = (
                        decode_property_value(id_property, raw_id) if raw_id is not None else None
                    )
                except CodecError as exc:
                    raise MutationError(
                        f"{property_id} resource has an invalid local ID",
                        property_id=property_id,
                    ) from exc
                if not isinstance(decoded_id, int) or isinstance(decoded_id, bool):
                    raise MutationError(
                        f"{property_id} resource has no valid local ID", property_id=property_id
                    )
                for sibling in table.raw_element:
                    if sibling is resource.raw_element or sibling.tag != target_metadata.xml_tag:
                        continue
                    try:
                        sibling_raw, _ = read_property_attribute(sibling, id_metadata, id_property)
                        sibling_id = (
                            decode_property_value(id_property, sibling_raw)
                            if sibling_raw is not None
                            else None
                        )
                    except CodecError:
                        continue
                    if sibling_id == decoded_id:
                        raise MutationError(
                            f"{property_id} resource local ID {decoded_id} is ambiguous",
                            property_id=property_id,
                        )
                encoded_value = decoded_id
            elif relationship.selector == "position":
                rows = [
                    child
                    for child in table.raw_element
                    if isinstance(child.tag, str) and child.tag == target_metadata.xml_tag
                ]
                try:
                    row_index = rows.index(resource.raw_element)
                except ValueError as exc:
                    raise MutationError(
                        f"{property_id} resource is not a table row", property_id=property_id
                    ) from exc
                encoded_value = row_index + relationship.index_offset
            else:
                raise RuntimeError(f"unsupported resource selector {relationship.selector!r}")

        # write_field pre-encodes the raw numeric property before changing XML.
        self.write_field(element, property_id, encoded_value)

    def read_field(self, element: etree.Element, property_id: str) -> object:
        prop = PROPERTY_METADATA[property_id]
        raw_value: str | None
        if prop.storage == "text":
            raw_value = (
                _direct_mixed_text(element)
                if element.tag == "spectrum"
                else "".join(element.itertext())
            )
        else:
            raw_value, _ = read_property_attribute(element, prop, property_id)
        if raw_value is None:
            if prop.reference_many:
                return ()
            if prop.default is not None:
                raw_value = str(prop.default)
            elif not prop.required:
                return None
            elif prop.reference_target is not None:
                raise ReferenceResolutionError(
                    f"required reference {property_id!r} has no XML attribute "
                    f"{property_xml_names(prop)!r}"
                )
            else:
                raise CodecError(
                    f"required XML attribute {property_xml_names(prop)!r} is missing",
                    property_id=property_id,
                    xml_tag=element.tag if isinstance(element.tag, str) else None,
                )

        value = self.decode_value(property_id, raw_value, element)
        if prop.reference_target is None:
            return value
        target_type = (
            None if prop.reference_target == "*" else OBJECT_BY_SPEC_ID[prop.reference_target]
        )
        if prop.reference_many:
            if not isinstance(value, tuple):
                raise CodecError(
                    f"reference list {property_id!r} did not decode to an ID tuple",
                    property_id=property_id,
                )
            resolved: list[CDXMLElement | None] = []
            target_ids = cast(tuple[object, ...], value)
            for target_id in target_ids:
                if not isinstance(target_id, int) or isinstance(target_id, bool):
                    raise CodecError(f"invalid object ID in reference {property_id!r}")
                if target_id == prop.reference_null_sentinel:
                    resolved.append(None)
                    continue
                resolved.append(self._resolve_reference(target_id, target_type, property_id))
            return tuple(resolved)
        if not isinstance(value, int) or isinstance(value, bool):
            raise CodecError(f"invalid object ID for reference {property_id!r}")
        return self._resolve_reference(value, target_type, property_id)

    def _resolve_reference(
        self,
        object_id: int,
        target_type: type[CDXMLElement] | None,
        property_id: str,
    ) -> CDXMLElement:
        try:
            result = self._objects.by_id(object_id, target_type)
        except ReferenceResolutionError as exc:
            raise ReferenceResolutionError(f"{property_id}: {exc}") from exc
        if result is None:
            target_name = target_type.__name__ if target_type is not None else "document object"
            raise ReferenceResolutionError(
                f"{property_id}: no {target_name} with object ID {object_id}"
            )
        return result

    def decode_value(self, property_id: str, raw_value: str, element: etree.Element) -> object:
        try:
            return decode_property_value(
                property_id, raw_value, context_attributes=dict(element.attrib)
            )
        except CodecError as exc:
            if exc.xml_tag is None and isinstance(element.tag, str):
                exc.xml_tag = element.tag
            raise

    def write_field(self, element: etree.Element, property_id: str, value: object) -> None:
        self._ensure_attached(element, "edited element")
        prop = self._property_for_element(element, property_id)
        metadata = self._metadata_for_element(element)
        if prop.name == "id" and metadata.id_scope == "document":
            raise MutationError(
                "document-scoped object IDs are read-only; use document.rename_id(...) instead",
                property_id=property_id,
            )
        target_xml_name = prop.xml_name
        if prop.storage != "text":
            try:
                _, existing_xml_name = read_property_attribute(element, prop, property_id)
            except CodecError as exc:
                raise MutationError(str(exc), property_id=property_id) from exc
            if existing_xml_name is not None:
                target_xml_name = existing_xml_name
        is_spectrum_text = prop.storage == "text" and element.tag == "spectrum"
        if prop.storage == "text" and len(element) and not is_spectrum_text:
            raise MutationError(
                f"cannot replace {property_id!r} because the element contains opaque children",
                property_id=property_id,
            )
        raw_value = self._prepare_field_value(
            element, property_id, value, context_attributes=dict(element.attrib)
        )
        if prop.xml_name == "TagType":
            candidate_attributes = dict(element.attrib)
            if raw_value is None:
                candidate_attributes.pop(prop.xml_name, None)
            else:
                candidate_attributes[prop.xml_name] = raw_value
            metadata = self._metadata_for_element(element)
            for value_property_id, value_prop in metadata.properties.items():
                if value_prop.codec != "object_tag_value":
                    continue
                existing_value = element.get(value_prop.xml_name)
                if existing_value is None and value_prop.default is not None:
                    existing_value = str(value_prop.default)
                if existing_value is None:
                    continue
                try:
                    decode_property_value(
                        value_property_id,
                        existing_value,
                        context_attributes=candidate_attributes,
                    )
                except CodecError as exc:
                    raise MutationError(str(exc), property_id=value_property_id) from exc
        if prop.storage == "text":
            element.text = raw_value
            if is_spectrum_text:
                # Replacing the parent PCDATA must not delete or reinterpret its
                # child elements. Store the replacement before children and clear
                # their old tails, which were part of the replaced PCDATA value.
                for child in element:
                    child.tail = None
            return
        if raw_value is None:
            element.attrib.pop(target_xml_name, None)
        else:
            element.set(target_xml_name, raw_value)

        metadata = self._metadata_for_element(element)
        canonical_property_id = property_id
        if canonical_property_id not in metadata.properties:
            canonical_property_id = next(
                key for key, candidate in metadata.properties.items() if candidate.name == prop.name
            )
        self._objects.update_property(element, canonical_property_id)
        if prop.name == "id" and raw_value is not None:
            if metadata.id_scope == "document":
                self._id_manager.reserve(int(raw_value))
            elif metadata.id_scope == "local":
                parent = element.getparent()
                if parent is not None:
                    self._local_id_manager(parent).reserve(int(raw_value))

    def read_collection(
        self,
        element: etree.Element,
        object_type: str,
    ) -> ElementCollection[CDXMLElement]:
        child_type = OBJECT_METADATA[object_type]
        model_type = OBJECT_BY_SPEC_ID[object_type]
        parent_metadata = self._metadata_for_element(element)
        child_spec = next(
            (child for child in parent_metadata.children if child.object_type == object_type),
            None,
        )
        if child_spec is None:
            raise MutationError(
                f"{parent_metadata.python_name} has no generated {object_type!r} collection"
            )
        return self._children_of_tag(
            element,
            child_type.xml_tag,
            model_type,
            object_type,
            child_spec.collection_name,
        )


__all__ = ["CDXMLDocument"]
