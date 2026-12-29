from typing import assert_type

from cdxml_om import (
    Arrow,
    Bond,
    BondOrder,
    BoundingBox,
    BuiltinColor,
    CaptionLineHeight,
    CDXMLDocument,
    CDXMLElement,
    CDXMLRoot,
    Color,
    ColorTable,
    EnhancedStereoGroup,
    EnhancedStereoType,
    Font,
    FontTable,
    Fragment,
    GeometryEditor,
    Graphic,
    Group,
    LineHeight,
    LineHeightMode,
    Node,
    NodeGeometry,
    ObjectDeletionError,
    ObjectReference,
    OvalStyle,
    OvalType,
    Page,
    Point2D,
    Point3D,
    ReactionScheme,
    ReactionStep,
    RectangleStyle,
    RectangleType,
    Represent,
    RepresentAttribute,
    ResourceResolutionError,
    Text,
    TextRun,
    ValidationIssue,
    ValidationReport,
)
from cdxml_om.core.fields import (
    ChildCollection,
    CollectionView,
    ElementCollection,
    Field,
    InputField,
    ReadOnlyField,
    RefField,
    RefListField,
    ResourceRefField,
)
from cdxml_om.geometry import (
    ComponentCoordinate,
    CoordinateSpace,
    GeometryIssue,
    ResolvedItem,
    ResolvedPage,
    Role,
    coordinates_of,
    resolve_page,
)
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.coordinates.bindings import HEAD, POSITION


def public_model_types(document: CDXMLDocument, bond: Bond, fragment: Fragment, node: Node) -> None:
    assert_type(node.element, int)
    document.update_atom(node, element=7, num_hydrogens=2)
    assert_type(node.position, Point2D | None)
    assert_type(node.node_geometry, NodeGeometry)
    assert_type(node.geometry, GeometryEditor)
    handle = document.geometry(fragment, bond)
    assert_type(handle, GeometryEditor)
    assert_type(handle.absolute_position, Point2D | None)
    assert_type(handle.bounds, BoundingBox | None)
    assert_type(node.geometry.parent_space, CoordinateSpace)
    absolute = handle.page_space.absolute
    assert_type(absolute, CoordinateSpace)
    assert_type(handle.in_space(absolute), GeometryEditor)
    assert_type(handle.absolute_bounds, BoundingBox | None)
    assert_type(handle.in_space(absolute).head, Point2D | None)
    assert_type(handle.in_space(absolute).points, tuple[Point2D, ...])
    node.geometry.position = (1, 2)
    node.geometry.absolute_position = Point2D(3, 4)
    node.geometry.relative_position = (4, 9)
    assert_type(node.geometry.position_in(fragment.geometry.local_space), Point2D | None)
    handle.translate(5, 1)
    handle.rotate(10, origin=Point2D(2, 3))
    handle.scale(2, origin=(2, 1))
    assert_type(document.group(fragment), Group)
    assert_type(document.ungroup(document.groups[0]), tuple[CDXMLElement, ...])
    assert_type(coordinates_of(node), tuple[ComponentCoordinate, ...])
    assert_type(coordinates_of(node)[0].name, str)
    assert_type(coordinates_of(node)[0].role, Role)
    page = resolve_page(document.pages[0])
    assert_type(page, ResolvedPage)
    assert_type(page.bounds, BoundingBox | None)
    assert_type(page.connections[bond], tuple[Node, Node])
    assert_type(page[node], ResolvedItem)
    assert_type(page[node].anchor, Point2D | None)
    assert_type(page[node].controlled_by, CDXMLElement)
    assert_type(page[node].text_source, CDXMLElement | None)
    assert_type(page.issues, tuple[GeometryIssue, ...])
    assert_type(STORED.get(node, POSITION), Point2D | None)
    assert_type(STORED.get(document.find(Arrow)[0], HEAD), Point3D | None)
    assert_type(node.charge, int)
    assert_type(bond.begin, Node)
    assert_type(bond.order, BondOrder)
    assert_type(fragment.nodes, ElementCollection[Node])
    assert_type(fragment.nodes.create(position=(1.0, 2.0)), Node)
    assert_type(node.fragments, ElementCollection[Fragment])
    assert_type(document.objects.references_to(node), tuple[ObjectReference, ...])
    assert_type(document.references_to(node), tuple[ObjectReference, ...])
    assert_type(bond.raw_reference_id("bond.begin"), int | tuple[int, ...] | None)
    assert_type(Node.id, ReadOnlyField[int | None])
    assert_type(Font.id, Field[int])
    assert_type(fragment.nodes.create_many([{"element": 6}, {"position": (2, 3)}]), list[Node])
    assert_type(fragment.bonds.create(begin=node, end=node, order=1.5), Bond)
    assert_type(fragment.bonds.create_many([{"begin": node, "end": node}]), list[Bond])
    assert_type(Node.element, InputField[int, None])
    assert_type(Node.position, InputField[Point2D | None, tuple[float, float] | list[float]])
    assert_type(Bond.order, InputField[BondOrder, float | None])
    assert_type(Bond.begin, RefField[Node])
    assert_type(Fragment.nodes, ChildCollection[Node])
    assert_type(TextRun.font_resource, ResourceRefField[Font | None])
    assert_type(TextRun.color_resource, ResourceRefField[Color | BuiltinColor | None])


def assignment_and_creation_inputs(
    node: Node, bond: Bond, scheme: ReactionScheme, fragments: list[Fragment]
) -> None:
    node.position = (12.5, 8.0)
    node.position = [12.5, 8.0]
    assert_type(node.position, Point2D | None)
    bond.order = 1
    bond.order = 1.5
    assert_type(bond.order, BondOrder)
    node.bond_ordering = [bond, None]
    assert_type(node.bond_ordering, tuple[Bond | None, ...])
    step = scheme.reaction_steps.create(reactants=fragments)
    step.reactants = fragments
    assert_type(step.reactants, tuple[CDXMLElement, ...])
    scheme.reaction_steps.create_many([{"reactants": fragments}])
    node.element = None
    bond.order = None
    step.reactants = None
    assert_type(node.element, int)
    assert_type(bond.order, BondOrder)
    assert_type(step.reactants, tuple[CDXMLElement, ...])


def public_document_types(document: CDXMLDocument) -> None:
    assert_type(document.pages, ElementCollection[Page])
    assert_type(document.groups, CollectionView[Group])
    assert_type(document.texts, CollectionView[Text])
    assert_type(document.graphics, CollectionView[Graphic])
    assert_type(document.arrows, CollectionView[Arrow])
    assert_type(document.reaction_schemes, CollectionView[ReactionScheme])
    assert_type(document.find(Node), list[Node])
    assert_type(document.get(1), CDXMLElement | None)
    assert_type(document.get(Node, 1), Node | None)
    assert_type(document.pages.create(), Page)
    assert_type(document.validate(), ValidationReport)
    assert_type(document.validate().issues, tuple[ValidationIssue, ...])
    assert_type(document.font_table, FontTable | None)
    assert_type(document.color_table, ColorTable | None)
    assert_type(document.fonts, tuple[Font, ...])
    assert_type(document.colors, tuple[Color, ...])
    assert_type(document.get_or_create_font("Arial"), Font)
    assert_type(document.get_or_create_color(1.0, 0.0, 0.0), Color | BuiltinColor)


def public_resource_types(run: TextRun, font: Font, color: Color) -> None:
    assert_type(run.font_resource, Font | None)
    assert_type(run.color_resource, Color | BuiltinColor | None)
    run.font_resource = font
    run.color_resource = color
    run.color_resource = BuiltinColor.WHITE
    assert_type(run.document.move_color(color, 2), None)
    assert_type(run.document.rename_font_id(font, 12), None)
    assert_type(run.document.delete_resource(color), None)
    assert_type(run.document.delete_resource(font), None)


def source_compatibility_types(
    root: CDXMLRoot,
    text: Text,
    represent: Represent,
    node: Node,
    bond: Bond,
) -> None:
    assert_type(root.label_line_height, LineHeight | None)
    assert_type(text.line_height, LineHeight | None)
    assert_type(text.caption_line_height, CaptionLineHeight | None)
    assert_type(root.caption_line_height, CaptionLineHeight | None)
    assert_type(represent.attribute_id, RepresentAttribute)
    assert_type(node.enhanced_stereo_type, EnhancedStereoType | None)
    assert_type(node.bond_ordering, tuple[Bond | None, ...])
    assert_type(Node.bond_ordering, RefListField[Bond | None])
    assert_type(bond.bond_circular_ordering, tuple[Bond | None, ...])
    assert_type(Bond.bond_circular_ordering, RefListField[Bond | None])


def public_resource_errors(error: ResourceResolutionError) -> None:
    assert_type(error.property_id, str)
    assert_type(error.resource_value, int | None)
    assert_type(error.reason, str)


def symbolic_and_numeric_values(page: Page, node: Node, text: Text) -> None:
    graphic = page.graphics.create(
        rectangle_type=RectangleStyle.ROUND_EDGE_DASHED, oval_type=OvalStyle.EMPTY
    )
    assert_type(graphic.rectangle_type, RectangleStyle | int | None)
    assert_type(graphic.oval_type, OvalStyle | int | None)
    assert_type(node.enhanced_stereo_type, EnhancedStereoGroup | int | None)
    assert_type(text.caption_line_height, LineHeightMode | int | float | None)
    graphic.rectangle_type = RectangleStyle.FILLED
    graphic.oval_type = OvalStyle.CIRCLE
    node.enhanced_stereo_type = EnhancedStereoGroup.AND
    text.line_height = LineHeightMode.AUTO
    text.caption_line_height = LineHeightMode.VARIABLE
    assert_type(page.texts.create(line_height=LineHeightMode.AUTO, caption_line_height=12), Text)


def public_deletion_error_types(error: ObjectDeletionError) -> None:
    assert_type(error.target_id, int | None)
    assert_type(error.references, tuple[ObjectReference, ...])


def public_expanded_types(
    document: CDXMLDocument,
    arrow: Arrow,
    color: Color,
    font: Font,
    graphic: Graphic,
    group: Group,
    step: ReactionStep,
    text: Text,
) -> None:
    assert_type(arrow.head_3d, Point3D | None)
    assert_type(arrow.angular_size, int | float | None)
    assert_type(graphic.angular_size, int | float | None)
    assert_type(graphic.tail_3d, Point3D | None)
    assert_type(graphic.rectangle_type, RectangleType | None)
    assert_type(graphic.oval_type, OvalType | None)
    assert_type(group.fragments, ElementCollection[Fragment])
    assert_type(group.bonds, ElementCollection[Bond])
    assert_type(text.runs, ElementCollection[TextRun])
    assert_type(text.runs.create(content="x"), TextRun)
    assert_type(step.reactants, tuple[CDXMLElement, ...])
    assert_type(step.products, tuple[CDXMLElement, ...])
    assert_type(step.arrows, tuple[CDXMLElement, ...])
    assert_type(step.raw_reference_ids("reactants"), tuple[int, ...] | None)
    assert_type(font.id, int)
    assert_type(font.charset, str | None)
    assert_type(color.r, float)
    assert_type(document.create_font_table(), FontTable)
    assert_type(document.create_color_table(), ColorTable)
    assert_type(Group.fragments, ChildCollection[Fragment])
    assert_type(ReactionStep.reactants, RefListField[CDXMLElement])
