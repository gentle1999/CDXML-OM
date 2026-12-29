"""Public document API over the retained XML tree and its runtime components."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from os import PathLike
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypeVar, overload

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    Bond,
    CDXMLRoot,
    Color,
    ColorTable,
    Font,
    FontTable,
    Fragment,
    Graphic,
    Group,
    Node,
    Page,
    ReactionScheme,
    Text,
    TextRun,
)
from cdxml_om._version import PROGRAM
from cdxml_om.core.editing.collections import XMLBackedCollection
from cdxml_om.core.editing.fields import FieldWriter, ProjectionScope
from cdxml_om.core.editing.geometry import GeometryEditor
from cdxml_om.core.editing.history import Entry, Retain, control_history
from cdxml_om.core.editing.importer import Importer
from cdxml_om.core.editing.inputs import snapshot
from cdxml_om.core.editing.placement import MemberOrder as MemberOrder
from cdxml_om.core.editing.references import ReferenceEditor
from cdxml_om.core.editing.resources.manager import ResourceManager
from cdxml_om.core.editing.tree import TreeEditor
from cdxml_om.core.errors import ParseError
from cdxml_om.core.fields import CollectionView, ElementCollection
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.core.registry.objects import ProjectionInputs
from cdxml_om.core.registry.versions import clone_tree
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.schema.bindings import (
    RESOURCE_LINKS,
    SPEC_ID_BY_MODEL,
    SPEC_ID_BY_XML_TAG,
    root_error,
)
from cdxml_om.core.transactions import Access, Transaction, Transactions, operation
from cdxml_om.io.cds import parse_style_source
from cdxml_om.io.cdxml import parse_cdxml_file, parse_cdxml_string, serialize_cdxml, write_cdxml
from cdxml_om.validation import ValidationReport

if TYPE_CHECKING:
    from contextlib import AbstractContextManager, ExitStack

    from cdxml_om._generated.creation import NodeValues, TextRunValues
    from cdxml_om.core.markers import MarkerValue
    from cdxml_om.core.views import NumericInput
    from cdxml_om.geometry.coordinates import GeometryModel
    from cdxml_om.geometry.coordinates.bindings import Binding, CoordinateValue
    from cdxml_om.geometry.coordinates.state import Control, Parameter, Query
    from cdxml_om.geometry.operations.context import FollowerTarget
    from cdxml_om.geometry.operations.gestures import MotionBatch
    from cdxml_om.geometry.operations.markers import NewMarker
    from cdxml_om.geometry.page.drawing import Drawing

T = TypeVar("T", bound=CDXMLElement)


class CDXMLDocument:
    """A secure, navigable view over a complete retained CDXML document tree.

    Indexing captures geometric inputs. Wrappers and measurements remain lazy.
    Typed reads preserve the spelling of source attributes. Serialization keeps
    unknown nodes, comments, processing instructions and the DTD declaration.
    """

    __slots__ = (
        "_tree",
        "__objects",
        "__reader",
        "__fields",
        "__editor",
        "__references",
        "__resources",
        "__logical_labels",
        "__remaining_labels",
        "_transactions",
        "_access",
    )

    def __init__(self, tree: etree.ElementTree) -> None:
        """Own a full copy of caller-supplied XML, including nodes outside the root."""
        self._initialize(clone_tree(tree))

    @classmethod
    def _from_owned_tree(cls, tree: etree.ElementTree) -> CDXMLDocument:
        """Adopt a private parse result or revision branch without a second tree copy."""
        document = cls.__new__(cls)
        document._initialize(tree)
        return document

    def _initialize(self, tree: etree.ElementTree) -> None:
        if error := root_error(tree.getroot()):
            raise ParseError(error)
        self._access = Access[None]()
        self._tree = tree
        self.__logical_labels: set[Node] = set()
        self.__remaining_labels: dict[Fragment, tuple[Node, ...]] = {}
        controls = Importer()
        self.__objects = ObjectRegistry(self, tree, controls)
        self.__reader = FieldReader(self._objects)
        self.__fields = FieldWriter(self._objects, controls)
        self.__editor = TreeEditor(self._objects, self._fields)
        self.__references = ReferenceEditor(self._objects, self._editor, self._fields.layout)
        self.__resources = ResourceManager(self._objects, self._editor, self._fields)
        self._transactions = Transactions(
            self._edit_scope, self._fields.layout.resolve, access=self._access
        )

    def __cdxml_check_access__(self) -> None:
        """Apply the same ownership check to handles retained before begin()."""
        self._access.check()

    def __cdxml_operation__(self) -> AbstractContextManager[None]:
        """Hold the editor while a public operation uses a live tree or index."""
        return self._access.operation()

    @property
    def _objects(self) -> ObjectRegistry:
        self._access.check()
        return self.__objects

    @property
    def _reader(self) -> FieldReader:
        self._access.check()
        return self.__reader

    @property
    def _fields(self) -> FieldWriter:
        self._access.check()
        return self.__fields

    @property
    def _editor(self) -> TreeEditor:
        self._access.check()
        return self.__editor

    @property
    def _references(self) -> ReferenceEditor:
        self._access.check()
        return self.__references

    @property
    def _resources(self) -> ResourceManager:
        self._access.check()
        return self.__resources

    @contextmanager
    def _edit_scope(self, nested: bool) -> Generator[None, None, None]:
        """Public commit and explicit flush cover the same document inputs."""
        # A transaction context can have been obtained before entering a rule.
        self.__cdxml_check_unrestricted__()
        layout = self._fields.layout
        with layout.savepoint() if nested else layout.batch(native=True):
            yield
            if not nested:
                layout.resolve()

    @property
    def auto_layout(self) -> bool:
        """Update dependent placements on typed edits. Disable for single-field patches."""
        self.__cdxml_check_unrestricted__()
        return self._fields.layout.enabled

    @auto_layout.setter
    def auto_layout(self, enabled: bool) -> None:
        self.__cdxml_check_unrestricted__()
        if type(enabled) is not bool:
            raise TypeError("auto_layout requires a boolean")
        self._fields.layout.configure(enabled)

    def __copy__(self) -> CDXMLDocument:
        """A document copy owns its tree, wrappers, indexes and transaction state."""
        return self.copy()

    def __deepcopy__(self, memo: dict[int, object]) -> CDXMLDocument:
        branch = self.copy()
        memo[id(self)] = branch
        return branch

    @classmethod
    def new(cls) -> CDXMLDocument:
        """Create a blank document. Add the first page with `doc.pages.create()`."""
        tag = OBJECT_METADATA[CDXMLRoot.__spec_id__].xml_tag
        return cls._from_owned_tree(etree.ElementTree(etree.Element(tag, CreationProgram=PROGRAM)))

    @operation
    def mark_generator(self) -> None:
        """Credit this export while preserving the original creating application.

        Canvas calls this on its private branch. An imported native document
        retains its original metadata unless its owner requests this edit.
        """
        self.__cdxml_check_unrestricted__()
        root = self.root
        creator = root.creation_program
        if not creator or not creator.strip():
            root.creation_program = PROGRAM
        elif creator != PROGRAM and root.modification_program != PROGRAM:
            root.modification_program = PROGRAM

    @classmethod
    def from_string(cls, source: str | bytes | bytearray) -> CDXMLDocument:
        """Parse a Unicode string or original XML bytes without network access."""
        tree = parse_cdxml_string(source)
        return cls._from_owned_tree(tree)

    @classmethod
    def from_file(cls, source: str | PathLike[str]) -> CDXMLDocument:
        """Parse a local file using its declared byte encoding; URLs are not fetched."""
        tree = parse_cdxml_file(source)
        return cls._from_owned_tree(tree)

    @classmethod
    def __cdxml_style_source__(cls, source: Path | str | bytes | bytearray) -> CDXMLDocument:
        """Bind document defaults from CDXML or binary ChemDraw stationery."""
        return cls._from_owned_tree(parse_style_source(source))

    @operation
    def copy(self) -> CDXMLDocument:
        """Branch from the current typed result without exposing or reparsing XML.

        The branch owns its objects, indexes and edit session. Local gesture
        history and cache entries belong to the source, never to the copy.
        """
        self.__cdxml_check_unrestricted__()
        layout = self._fields.layout
        layout.resolve()
        output = layout.projection.take(self._tree)
        return self._from_owned_tree(output if output is not None else clone_tree(self._tree))

    @property
    def geometry_version(self) -> int:
        """Document-local revision. A change can invalidate more than one sheet."""
        self.__cdxml_check_unrestricted__()
        return self._fields.layout.model.version

    @property
    def layout_pending(self) -> bool:
        """Whether logical geometry edits still await a layout read."""
        self.__cdxml_check_unrestricted__()
        return self._fields.layout.model.pending

    @operation
    def clear_geometry_cache(self) -> None:
        """Discard all computed coordinates and output plans, retaining edits and their order."""
        self.__cdxml_check_unrestricted__()
        self._fields.layout.clear_cache()

    @property
    def in_transaction(self) -> bool:
        """Whether this document has a user-managed transaction."""
        self.__objects.__cdxml_check_unscoped__()
        return self._transactions.in_transaction

    def begin(self) -> Transaction[None]:
        """Open a transaction for manual commit or rollback."""
        self.__objects.__cdxml_check_unscoped__()
        return self._transactions.begin()

    def begin_nested(self) -> Transaction[None]:
        """Open a savepoint in an active transaction without solving pending work.

        A successful child merges into its parent. A failed flush rolls back
        only the current level. Only the root commit publishes the document.
        """
        self.__objects.__cdxml_check_unscoped__()
        return self._transactions.begin_nested()

    @property
    def in_nested_transaction(self) -> bool:
        """Whether an explicit savepoint is open in this transaction."""
        self.__objects.__cdxml_check_unscoped__()
        return self._transactions.in_nested_transaction

    def transaction(self) -> AbstractContextManager[Transaction[None]]:
        """Commit a group of typed edits and their layout together.

        A failed solve or an exception leaving the block restores the original
        object identities, fields and previously pending operations. Use
        begin_nested() for savepoints. Writable XML access is excluded.
        """
        self.__objects.__cdxml_check_unscoped__()
        return self._transactions.transaction()

    def flush(self) -> None:
        """Solve pending edits while keeping the current transaction reversible."""
        self.__objects.__cdxml_check_unscoped__()
        self._transactions.flush()

    def commit(self) -> None:
        """Release the active savepoint or solve and commit the root transaction."""
        self.__objects.__cdxml_check_unscoped__()
        self._transactions.commit()

    def rollback(self) -> None:
        """Restore the current level, including edits pending when it opened.

        If the originating task or thread has finished, discard all levels
        of the abandoned manual transaction.
        """
        self.__objects.__cdxml_check_unscoped__()
        self._transactions.rollback()

    def __cdxml_canvas_projection__(self) -> None:
        """A private canvas output can contain provisional coordinate spellings."""
        self.__cdxml_check_unrestricted__()
        self._fields.layout.projection.logical_inputs = True

    def __cdxml_snapshot__(self) -> Callable[[], CDXMLDocument]:
        """Retain a completed canvas projection without reconstructing its OM."""
        self.__cdxml_check_unrestricted__()
        layout = self._fields.layout
        layout.resolve()
        branch = self._objects.__cdxml_versions__.retain()
        restore = layout.projection.pin() if layout.model.edited else None
        document = type(self)

        def read() -> CDXMLDocument:
            tree, targets = branch()
            result = document._from_owned_tree(tree)
            if restore is not None:
                restore(
                    result._fields.layout.projection,
                    lambda item: result.wrap(targets[unwrap(item)]),
                )
            return result

        return read

    def __cdxml_preserve_snapshots__(self) -> None:
        self._objects.__cdxml_versions__.freeze()

    @contextmanager
    def __cdxml_constructing__(
        self, parent: Page | Group | None = None
    ) -> Generator[None, None, None]:
        """Only the native setup and finalization belong to the enclosing OM operation."""
        fields = self._fields
        with fields.delegated() as caller, fields.layout.constructing(parent):
            with fields.delegated(caller):
                yield

    @contextmanager
    def __cdxml_ordering__(self, order: MemberOrder) -> Generator[None, None, None]:
        """Use the draft's insertion positions for this projection interval only."""
        self.__cdxml_check_unrestricted__()
        with restore_writer(self._editor, "member_order"):
            self._editor.member_order = order
            yield

    @contextmanager
    def __cdxml_trailing__(
        self, parent: CDXMLElement, kind: type[CDXMLElement], count: int
    ) -> Generator[None, None, None]:
        """Reserve the final members of one ordered collection for the given role."""
        self.__cdxml_check_access__()
        order = self._editor.member_order
        if not count or order is None:
            yield
            return
        spec = SPEC_ID_BY_MODEL[kind]
        element = unwrap(parent)
        self._fields.require_member(spec, element)
        with restore_writer(order, "suffix"):
            order.suffix = element, spec, count
            yield

    def __cdxml_batch__(self) -> AbstractContextManager[None]:
        """Internal atomic edit boundary for a logical canvas projection."""
        return self._fields.layout.batch()

    def __cdxml_projecting__(
        self,
        fields: frozenset[str] | None,
        members: frozenset[str] | None = None,
        scope: ProjectionScope | None = None,
        inputs: ProjectionInputs | None = None,
    ) -> AbstractContextManager[None]:
        """Check adapter reads and writes in this document only, including nested projections."""
        return self._fields.projecting(fields, members, scope, inputs)

    def __cdxml_project_parts__(
        self, slot: Binding, assignments: tuple[tuple[CDXMLElement, CoordinateValue], ...]
    ) -> None:
        """A single logical degree of freedom can drive several native components."""
        self._fields.require_target(slot.property_id)
        for owner, _ in assignments:
            self._fields.require_owner(owner)
        with self._fields.delegated():
            self._fields.layout.project_parts(slot, assignments)

    def __cdxml_project_geometry__(
        self, target: GeometryModel, *, writes: tuple[Binding, ...]
    ) -> None:
        """Project related sibling controls together, including their final frames."""
        for slot in writes:
            self._fields.require_target(slot.property_id)
        for change in target:
            self._fields.require_owner(change.owner)
        with self._fields.delegated():
            self._fields.layout.project_geometry(target, writes)

    def __cdxml_project_motions__(self, batch: MotionBatch) -> None:
        """Project nested canvas gestures and their final member targets together."""
        self.__cdxml_check_unrestricted__()
        self._fields.layout.project_motions(batch)

    def __cdxml_motion_inputs__(
        self, owner: CDXMLElement, fields: frozenset[str], values: Mapping[str, object]
    ) -> tuple[tuple[Control, ...], tuple[Parameter, ...]]:
        """Decode motion inputs with the same contracts as standalone targets."""
        with self._fields.delegated():
            return self._fields.component_inputs(owner, fields, values)

    def __cdxml_project_controls__(
        self,
        rows: Mapping[CDXMLElement, tuple[frozenset[str], Mapping[str, object]]],
        parts: tuple[tuple[Control, ...], ...] = (),
        followers: tuple[tuple[CDXMLElement, FollowerTarget], ...] = (),
        *,
        motion: MotionBatch | None = None,
    ) -> None:
        """Apply independent component fields together, retaining per-owner declarations."""
        self.__cdxml_check_unrestricted__()
        with self._fields.delegated():
            self._fields.project_controls(rows, parts, followers, motion=motion)

    def __cdxml_check_link__(self, target: CDXMLElement) -> None:
        """Check access to a future link while the declaring component rule is active."""
        if (inputs := self._fields.inputs) is not None:
            inputs.require_field(target, Node.id.property_id)
        self._objects.require_current(target, "annotation target")

    def __cdxml_project_link__(self, owner: CDXMLElement, key: str, target: CDXMLElement) -> None:
        """Bind a reserved link only when the projection finalizes its visible targets."""
        self.__cdxml_check_unrestricted__()
        self._fields.require_target(Node.id.property_id)
        self._references.project_link(owner, key, target)

    def __cdxml_project_pose__(self, changes: tuple[NewMarker, ...]) -> None:
        """Install nonprinting local pose metadata in the active projection."""
        undo = self._objects.__cdxml_transaction__
        if undo is None:
            raise RuntimeError("a pose target needs an active projection batch")
        self._fields.require_member(Annotation.__spec_id__)
        for marker in changes:
            self._fields.require_owner(marker.owner)
        with self._fields.delegated():
            self._editor.pose_markers(changes, undo)

    def __cdxml_before_change__(self, append_to: etree.Element | None = None) -> None:
        self._fields.layout.before_change(append_to)

    def __cdxml_changing__(self, element: etree.Element, undo: ExitStack) -> None:
        self._fields.layout.changing(element, undo)

    def __cdxml_retire_palette__(self) -> bool:
        """Remove a new temporary color table only after its last reference vanished."""
        table = self.color_table
        if table is None:
            return False
        used = self._objects.ids.__cdxml_resource_values__("color")
        if any(index not in (BuiltinColor.BLACK.index, BuiltinColor.WHITE.index) for index in used):
            return False
        self.root.color_tables.remove(table)
        return True

    def __cdxml_control_history__(
        self, undo: ExitStack, restore: Iterable[Entry], retain: Retain, refit: set[CDXMLElement]
    ) -> AbstractContextManager[None]:
        """Amend a private projection from the original typed controls."""
        return control_history(self._fields.layout, undo, restore, retain, refit)

    def __cdxml_recording__(self, undo: ExitStack) -> AbstractContextManager[None]:
        """Tie the logical effects of a physical mutation to its local inverses."""
        return self._fields.layout.recording(undo)

    def __cdxml_changed__(self, touched: set[etree.Element] | None = None) -> None:
        self._fields.layout.changed(touched)

    def __cdxml_label_cleanup__(self, fragment: Fragment) -> tuple[Node, ...]:
        """Return the label followers still owned by the native motion."""
        if (remaining := self.__remaining_labels.get(fragment)) is not None:
            return remaining
        return self._fields.layout.label_cleanup(fragment)

    def __cdxml_delegate_labels__(
        self, fragment: Fragment, followers: tuple[Node, ...], logical: frozenset[Node]
    ) -> None:
        """Assign complete source captions to the component that recovered them.

        Only the private projection carries this partition. A detached document
        or editable snapshot owns all its motion followers again.
        """
        self.__cdxml_check_unrestricted__()
        if not self._fields.layout.projection.logical_inputs or fragment in self.__remaining_labels:
            raise RuntimeError("caption ownership must be bound once on a canvas projection")
        self.__logical_labels.update(logical)
        self.__remaining_labels[fragment] = tuple(node for node in followers if node not in logical)

    def __cdxml_project_labels__(self, target: GeometryModel) -> None:
        """Publish all delegated caption baselines as one reaction target."""
        self.__cdxml_check_unrestricted__()
        for change in target:
            self._fields.require_target(change.slot.property_id)
            self._fields.require_owner(change.owner)
        with self._fields.delegated():
            self._fields.layout.project_labels(target)

    def __cdxml_logical_label__(self, node: Node) -> bool:
        """Whether a logical component supplies the complete final baseline."""
        return node in self.__logical_labels

    def __cdxml_check_structure__(self, owner: CDXMLElement) -> None:
        if (inputs := self._fields.inputs) is not None:
            inputs.require_structure(owner)

    def __cdxml_check_parent__(self, owner: CDXMLElement) -> None:
        if (inputs := self._fields.inputs) is not None:
            inputs.require_parent(owner)

    def __cdxml_observe_children__(self, owner: CDXMLElement) -> None:
        self.__cdxml_check_structure__(owner)
        fields = self._fields
        if fields.layout.model.pending:
            with fields.delegated():
                fields.layout.require_markers(owner)

    def __cdxml_observe_text__(self, owner: CDXMLElement) -> None:
        if (inputs := self._fields.inputs) is not None:
            inputs.require_collection(owner, TextRun.__spec_id__)
            inputs.require_field(owner, TextRun.content.property_id)

    def __cdxml_check_unrestricted__(self) -> None:
        """A scoped rule cannot inspect raw XML or scan a whole document."""
        self.__objects.__cdxml_check_unrestricted__()

    def __cdxml_drawing__(self, owner: Query = None) -> Drawing:
        layout = self._fields.layout
        layout.resolve(owner)
        if self._objects.raw_exposed:
            # A live lxml handle can change outside the editor until reindex().
            layout.model.drawing.invalidate()
        return layout.model.drawing

    @operation
    def __cdxml_expose_xml__(self) -> None:
        """A caller can now change local IDs without passing through an editor."""
        self.__cdxml_check_unrestricted__()
        self.__cdxml_preserve_snapshots__()
        self._fields.layout.synchronize()
        self._fields.layout.model.drawing.invalidate()
        self._objects.__cdxml_note_raw_access__()

    @property
    def tree(self) -> etree.ElementTree:
        """The retained full lxml tree (including document-level nodes)."""
        self.__cdxml_expose_xml__()
        return self._tree

    @property
    def root(self) -> CDXMLRoot:
        wrapper = self.wrap(self._tree.getroot())
        if not isinstance(wrapper, CDXMLRoot):
            raise RuntimeError("generated registry mismatch for CDXML document root")
        return wrapper

    @property
    def pages(self) -> ElementCollection[Page]:
        return self.root.pages

    def geometry(
        self, *items: CDXMLElement, include_external_vertices: bool = True
    ) -> GeometryEditor:
        """Select components for one shared transform without changing their parents.

        By default a group bond or molecular area carries its external vertices.
        Set `include_external_vertices=False` to move only the selected branches.
        A directly selected bond or area always carries its defining vertices.
        """
        return GeometryEditor(
            self._objects, self._fields, items, _include_external_vertices=include_external_vertices
        )

    def group(self, *items: CDXMLElement) -> Group:
        """Wrap siblings in a persistent group at the first member's position in tree order."""
        with self._fields.delegated():
            return self._editor.group(items)

    def ungroup(self, group: Group) -> tuple[CDXMLElement, ...]:
        """Promote a group's members in place, preserving their identities and coordinates."""
        with self._fields.delegated():
            return self._editor.ungroup(group)

    def _all_elements_of_tag(self, tag: str, model_type: type[T]) -> CollectionView[T]:
        return XMLBackedCollection(
            self._objects, self._editor, None, SPEC_ID_BY_XML_TAG[tag], model_type, ""
        )

    @property
    def groups(self) -> CollectionView[Group]:
        return self._all_elements_of_tag("group", Group)

    @property
    def texts(self) -> CollectionView[Text]:
        return self._all_elements_of_tag("t", Text)

    @property
    def graphics(self) -> CollectionView[Graphic]:
        return self._all_elements_of_tag("graphic", Graphic)

    @property
    def arrows(self) -> CollectionView[Arrow]:
        return self._all_elements_of_tag("arrow", Arrow)

    @property
    def reaction_schemes(self) -> CollectionView[ReactionScheme]:
        return self._all_elements_of_tag("scheme", ReactionScheme)

    @property
    def font_table(self) -> FontTable | None:
        self._editor.observe_collection(None, FontTable.__spec_id__)
        return self._resources.font_table

    @property
    def color_table(self) -> ColorTable | None:
        self._editor.observe_collection(None, ColorTable.__spec_id__)
        return self._resources.color_table

    @property
    def fonts(self) -> tuple[Font, ...]:
        """Font rows in the unique root FontTable, or an empty tuple."""
        table = self.font_table
        return tuple(table.fonts) if table is not None else ()

    @property
    def colors(self) -> tuple[Color, ...]:
        """Color rows in the unique root ColorTable, or an empty tuple."""
        table = self.color_table
        return tuple(table.colors) if table is not None else ()

    @overload
    def __cdxml_resource__(self, target: Literal["font"], value: int) -> Font: ...

    @overload
    def __cdxml_resource__(self, target: Literal["color"], value: int) -> Color | BuiltinColor: ...

    def __cdxml_resource__(
        self, target: Literal["font", "color"], value: int
    ) -> Font | Color | BuiltinColor:
        """Resolve an effective style in the same scope as a typed resource field."""
        self._editor.check_collection(None, target)
        with self._fields.delegated():
            row = self._reader.resource(target, value)
        if isinstance(row, (Font, Color, BuiltinColor)):
            return row
        raise RuntimeError(f"unexpected {target} resource type")

    def __cdxml_index__(self, row: Font | Color | BuiltinColor) -> int:
        """Return a resource number without exposing a writable table or its XML."""
        target = "font" if isinstance(row, Font) else "color"
        self._editor.check_collection(None, target)
        if isinstance(row, Font) and (inputs := self._fields.inputs) is not None:
            inputs.require_field(row, Font.id.property_id)
        with self._fields.delegated():
            return self._resources.index_of(row, RESOURCE_LINKS[target], target)

    def create_font_table(self) -> FontTable:
        """Insert the optional root FontTable before pages, if absent."""
        self._editor.observe_collection(None, FontTable.__spec_id__)
        with self._fields.delegated():
            return self._resources.create_font_table()

    def create_color_table(self) -> ColorTable:
        """Insert the optional root ColorTable before fonts and pages, if absent."""
        self._editor.observe_collection(None, ColorTable.__spec_id__)
        with self._fields.delegated():
            return self._resources.create_color_table()

    def get_or_create_font(self, name: str, *, charset: str | None = None) -> Font:
        """Return an exact known Font row or append one to the root FontTable.

        Matching compares every retained font attribute except its table-local
        ``id``. Rows carrying additional vendor attributes are kept distinct.
        """
        self._editor.observe_collection(None, FontTable.__spec_id__)
        with self._fields.delegated():
            return self._resources.get_or_create_font(name, charset=charset)

    def get_or_create_color(self, red: float, green: float, blue: float) -> Color | BuiltinColor:
        """Return an exact color resource, preserving reserved/default indexes.

        A new table starts with the source-defined white and black rows at
        indexes 2 and 3 before a custom color is appended. Unknown row
        attributes prevent exact deduplication.
        """
        self._editor.observe_collection(None, ColorTable.__spec_id__)
        with self._fields.delegated():
            return self._resources.get_or_create_color(red, green, blue)

    @operation
    def move_color(self, color: Color, new_index: int) -> None:
        """Move a row to a CDXML color index (first row 2), updating known links."""
        self._resources.move_color(color, new_index)

    @operation
    def rename_font_id(self, font: Font, new_id: int) -> None:
        """Rename a unique table-local font ID and its known references atomically."""
        self._resources.rename_font_id(font, new_id)

    @operation
    def delete_resource(self, resource: Font | Color) -> None:
        """Delete an unreferenced row and adjust later color indexes.

        Refuses deletion of the last row in a table or a referenced resource.
        Only resource links declared in the schema participate.
        """
        self._resources.delete_resource(resource)

    @property
    def objects(self) -> ObjectRegistry:
        """Identity-preserving registry for modeled object wrappers and IDs."""
        return self._objects

    @operation
    def references_to(self, target: CDXMLElement) -> tuple[ObjectReference, ...]:
        """Return indexed references to a same-document modeled object."""
        self.__cdxml_check_structure__(target)
        fields = self._fields
        if isinstance(target, Bond) and target.document is self:
            with fields.delegated():
                fields.layout.require_field(target, Bond.crossing_bonds.property_id)
        return self._objects.__cdxml_references_to__(target)

    @operation
    def reindex(self) -> None:
        """Rebuild object indexes after structural, ID, or reference raw-XML edits.

        Direct edits through ``raw_element`` bypass typed index synchronization.
        Call this method after raw changes to IDs, references, or tree structure
        before reading collections, looking up IDs, resolving links or editing again.
        IDs observed by the allocator remain reserved for the document lifetime.
        """
        self.__cdxml_check_unrestricted__()
        self._fields.layout.synchronize(reindexing=True)
        self._objects.__cdxml_reindex__()
        self._fields.layout.reset()
        self.__cdxml_changed__()

    def update_atom(self, node: Node, *, element: int, num_hydrogens: int | None) -> None:
        """Change an elemental atom and its explicit hydrogen count in one transaction.

        Supply None to clear the count. With auto_layout enabled a simple automatic
        label is synchronized and an ambiguous explicit label raises MutationError.
        With auto_layout disabled only the two requested fields are edited.
        """
        with self._fields.delegated():
            self._fields.update_atom(node, element=element, num_hydrogens=num_hydrogens)

    @operation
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
        self._fields.require_target("id")
        self._fields.require_owner(target)
        self._references.rename_id(target, new_id, update_references=update_references)

    def delete(self, target: CDXMLElement, *, on_reference: Literal["error"] = "error") -> None:
        """Safely remove an attached modeled subtree without cascading references.

        References from outside the subtree block deletion and are available as
        ``ObjectDeletionError.references``. References whose source and target
        are both inside the removed subtree disappear with that subtree.
        """
        self._fields.require_member(getattr(target, "__spec_id__", ""))
        self._fields.require_owner(target)
        with self._fields.delegated():
            self._references.delete(target, on_reference=on_reference)

    @operation
    def normalize_chemdraw_tags(self) -> int:
        """Use observed ChemDraw spellings in place and return the number changed.

        Normal serialization keeps existing tag names. Use this before exporting
        older DTD-spelled areas to ChemDraw, which drops lowercase area tags.
        Both names dispatch to the same model, so wrappers and indexes stay valid.
        """
        self.__cdxml_check_unrestricted__()
        self.__cdxml_before_change__()
        self.__cdxml_preserve_snapshots__()
        undo = self._objects.__cdxml_transaction__
        changed = 0
        for metadata in OBJECT_METADATA.values():
            if metadata.chemdraw_tag is None:
                continue
            for element in self._tree.iter(metadata.xml_tag):
                if undo is not None:
                    undo.callback(setattr, element, "tag", element.tag)
                element.tag = metadata.chemdraw_tag
                changed += 1
        if changed:
            self.__cdxml_changed__()
        return changed

    @operation
    def to_string(
        self,
        *,
        encoding: str = "unicode",
        xml_declaration: bool = True,
        pretty_print: bool = False,
    ) -> str:
        """Serialize the full tree; structure is preserved, not source bytes."""
        self.__cdxml_check_unrestricted__()
        output = self._fields.layout.output(self._tree)
        return serialize_cdxml(
            output.tree if output is not None else self._tree,
            encoding=encoding,
            xml_declaration=xml_declaration,
            pretty_print=pretty_print,
        )

    @operation
    def to_svg(
        self,
        *,
        page: int = 1,
        frame: Literal["auto", "page", "content"] | BoundingBox = "auto",
        padding: float = 2.0,
        strict: bool = False,
        raster_size: tuple[int, int] | None = None,
        transparent_background: bool = False,
        source_color_space: Literal["srgb", "mac-generic-rgb"] = "srgb",
    ) -> str:
        """Render a logical page (numbered from 1) to standalone SVG in points.

        Pass a pixel (width, height) as raster_size to match fixed dashes
        and hydrogen dots to a ChemDraw export. The automatic frame also
        accounts for graphic margins and pen widths on a known pixel grid.
        A BoundingBox frame uses fixed coordinates in points. Use padding=0
        to preserve an already padded frame across edits. Set transparent_background
        to omit the paper colour while retaining object and cell fills.
        Select source_color_space="mac-generic-rgb" for ChemDraw Mac paints.
        The default interprets the document RGB values as sRGB.
        """
        self.__cdxml_check_unrestricted__()
        from cdxml_om.svg import render_page

        if not 1 <= page <= len(self.pages):
            raise ValueError(f"page {page} is unavailable ({len(self.pages)} pages)")
        return render_page(
            self.pages[page - 1],
            padding=padding,
            frame=frame,
            strict=strict,
            raster_size=raster_size,
            transparent_background=transparent_background,
            source_color_space=source_color_space,
        ).svg

    @operation
    def to_file(
        self,
        destination: str | PathLike[str],
        *,
        encoding: str = "UTF-8",
        xml_declaration: bool = True,
        pretty_print: bool = False,
    ) -> None:
        """Write the complete tree with a declaration matching the output bytes."""
        self.__cdxml_check_unrestricted__()
        output = self._fields.layout.output(self._tree)
        write_cdxml(
            output.tree if output is not None else self._tree,
            destination,
            encoding=encoding,
            xml_declaration=xml_declaration,
            pretty_print=pretty_print,
        )

    @operation
    def find(self, model_type: type[T]) -> list[T]:
        """Return modeled or unknown elements matching a wrapper type in tree order."""
        self.__cdxml_check_unrestricted__()
        if issubclass(Annotation, model_type):
            self._fields.layout.require_markers(None)
        matches: list[T] = []
        for element in self._objects.__cdxml_candidates__(model_type):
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
        """Wrap a node owned by this XML document, including a detached subtree."""
        return self._objects.wrap(element)

    @operation
    def validate(self) -> ValidationReport:
        """Return schema-backed findings without changing or rejecting the tree."""
        self.__cdxml_check_unrestricted__()
        from cdxml_om.validation.document import validate_tree

        output = self._fields.layout.output(self._tree)
        if output is None:
            return validate_tree(self._tree, self.wrap)
        return validate_tree(output.tree, lambda element: self.wrap(output.source_of(element)))

    def create_child(
        self,
        parent: etree.Element,
        object_type: str,
        collection_name: str,
        values: Mapping[str, object],
    ) -> CDXMLElement:
        """Create one generated child after all attributes and references validate."""
        row = snapshot(values) if self._fields.inputs is not None else values
        with self._fields.delegated():
            return self._editor.create_child(parent, object_type, collection_name, row)

    def remove_child(self, parent: etree.Element, object_type: str, value: CDXMLElement) -> None:
        """Detach one direct collection member without cascading references."""
        with self._fields.delegated():
            self._editor.remove_child(parent, object_type, value)

    def raw_reference_id(
        self, element: etree.Element, property_id: str
    ) -> int | tuple[int, ...] | None:
        self._objects.ensure_owned(element)
        if (inputs := self._fields.inputs) is not None:
            inputs.require_field(self.wrap(element), property_id)
        with self._fields.delegated():
            return self._fields.layout.reference_id(element, property_id, self._reader)

    def read_resource_field(self, element: etree.Element, property_id: str) -> object:
        """Resolve a resource-specific numeric link without treating it as an ObjectID."""
        self._objects.ensure_owned(element)
        if (inputs := self._fields.inputs) is not None:
            inputs.require_field(self.wrap(element), property_id)
        with self._fields.delegated():
            return self._reader.read_resource_field(element, property_id)

    def write_resource_field(self, element: etree.Element, property_id: str, value: object) -> None:
        """Set a resource link from a same-document resource wrapper or built-in color."""
        self._fields.require_target(property_id)
        self._fields.require_owner(element)
        with self._fields.delegated():
            self._resources.write_resource_field(element, property_id, value)

    def __cdxml_apply_atom__(
        self,
        node: Node,
        fields: NodeValues,
        *,
        retire: Text | None = None,
        label: tuple[Text, str, Point2D | None] | None = None,
    ) -> None:
        """Apply the chemical part of a logical atom and its label lifetime together."""
        with self._fields.delegated():
            self._editor.apply_atom(node, fields, retire, label)

    def __cdxml_insert_runs__(
        self, text: Text, before: TextRun, values: list[TextRunValues]
    ) -> None:
        """Insert styled text without replacing the runs following the edit."""
        self._objects.require_current(text, "text")
        with self._fields.delegated():
            self._editor.create_many(
                unwrap(text), TextRun.__spec_id__, "runs", values, before_run=before
            )

    @operation
    def __cdxml_attributes__(self, owner: CDXMLElement) -> dict[str, str]:
        self.__cdxml_check_unrestricted__()
        return self._fields.layout.attributes(owner)

    def __cdxml_extra_data__(self, owner: CDXMLElement, allowed: tuple[str, ...]) -> bool:
        self.__cdxml_check_structure__(owner)
        with self._fields.delegated():
            return self._reader.has_extra_data(
                unwrap(owner), self.__cdxml_attributes__(owner), allowed
            )

    @staticmethod
    def __cdxml_check_scalar__(property_id: str, value: object, tag_type: object = None) -> None:
        """Validate a detached component's typed input before any document is allocated."""
        context = {"TagType": str(tag_type)} if tag_type is not None else None
        FieldWriter.encode_scalar(property_id, value, context)

    def __cdxml_input__(self, owner: CDXMLElement, property_id: str) -> object:
        """Typed authored control, before any gestures still waiting for layout."""
        generation = self._access.generation
        self.__objects.ensure_owned(unwrap(owner))
        fields = self.__fields
        if fields.inputs is not None:
            fields.inputs.require_field(owner, property_id)
        value = fields.layout.read_input(owner, property_id, self.__reader)
        return self._access.observed(generation, value)

    def __cdxml_numeric__(self, owner: CDXMLElement, key: str) -> NumericInput | None:
        """A numeric view observes the same declared dependency as its literal field."""
        generation = self._access.generation
        self.__objects.ensure_owned(unwrap(owner))
        fields = self.__fields
        if fields.inputs is not None:
            fields.inputs.require_field(owner, key)
        return self._access.observed(generation, fields.layout.numeric(owner, key))

    def __cdxml_marker__(self, owner: Annotation) -> MarkerValue | None:
        """Typed interpretation has the same access and declaration checks as both fields."""
        self.__objects.ensure_owned(unwrap(owner))
        fields = self.__fields
        if (inputs := fields.inputs) is not None:
            inputs.require_field(owner, Annotation.keyword.property_id)
            inputs.require_field(owner, Annotation.content.property_id)
        with fields.delegated():
            return fields.layout.read_marker(owner, self.__reader)

    def __cdxml_field__(self, owner: CDXMLElement, property_id: str) -> object:
        # Check the caller and element once at the descriptor boundary.
        # A full export already owns the editor. Only a pending solve needs
        # a new multi-step operation when a scalar is read independently.
        generation = self._access.generation
        self.__objects.ensure_owned(unwrap(owner))
        fields = self.__fields
        inputs = fields.inputs
        if inputs is not None:
            inputs.require_field(owner, property_id)
        with fields.observing():
            fields.layout.require_field(owner, property_id)
            value = fields.layout.read_input(owner, property_id, self.__reader)
            self._access.observed(generation, value)
        if inputs is not None and isinstance(value, CDXMLElement):
            inputs.follow(owner, property_id, value)
        return value

    def read_field(self, element: etree.Element, property_id: str) -> object:
        return self.__cdxml_field__(self.wrap(element), property_id)

    def field_is_explicit(self, element: etree.Element, property_id: str) -> bool:
        generation = self._access.generation
        self.__objects.ensure_owned(element)
        owner = self.wrap(element)
        fields = self.__fields
        if fields.inputs is not None:
            fields.inputs.require_field(owner, property_id)
        with fields.observing():
            value = fields.layout.is_explicit(owner, property_id, self.__reader)
            return self._access.observed(generation, value)

    def decode_value(self, property_id: str, raw_value: str, element: etree.Element) -> object:
        # A contextual codec can consult sibling attributes on the raw XML node.
        self.__cdxml_check_unrestricted__()
        return self._reader.decode_value(property_id, raw_value, element)

    def write_field(self, element: etree.Element, property_id: str, value: object) -> None:
        fields = self._fields
        with fields.delegated() as caller:
            fields.write_field(element, property_id, value)
        if caller is not None:
            caller.assigned(self.wrap(element), property_id)

    def read_collection(
        self,
        element: etree.Element,
        object_type: str,
    ) -> ElementCollection[CDXMLElement]:
        self._objects.ensure_owned(element)
        return self._editor.collection(element, object_type)


__all__ = ["CDXMLDocument"]
