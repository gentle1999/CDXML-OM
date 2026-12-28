"""Static public-type assertions for the expanded generated CDXML models."""

from typing import assert_type

from cdxml_om import (
    AltGroup,
    Arrow,
    BioShape,
    Bond,
    BracketAttachment,
    BracketedGroup,
    CDXMLDocument,
    CDXMLElement,
    CDXMLRoot,
    ChemicalProperty,
    ColoredMolecularArea,
    ColorTable,
    Constraint,
    CrossingBond,
    CrossReference,
    Curve,
    ElementList,
    EmbeddedObject,
    FontTable,
    Fragment,
    GenericList,
    Geometry,
    GEPBand,
    GEPLane,
    GEPPlate,
    Graphic,
    Group,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Point2D,
    Point3D,
    ReactionScheme,
    ReactionStep,
    RegistryNumber,
    Represent,
    RLogic,
    RLogicItem,
    SGComponent,
    SGDatum,
    Spectrum,
    StoichiometryGrid,
    TemplateGrid,
    TLCLane,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.core.fields import ChildCollection, ElementCollection, Field, InputField, RefListField


def expanded_document_types(document: CDXMLDocument, root: CDXMLRoot) -> None:
    assert_type(CDXMLDocument.new(), CDXMLDocument)
    assert_type(root.mac_print_info, bytes | None)
    assert_type(root.rxn_autonumber_conditions, bool | None)
    assert_type(root.show_prime_labels, bool | None)
    assert_type(root.rxn_autonumber_start, int | None)
    assert_type(root.residue_wrap_count, int | None)
    assert_type(root.bgalpha, float | None)
    assert_type(document.root, CDXMLRoot)
    assert_type(document.normalize_chemdraw_tags(), int)
    assert_type(document.find(ColoredMolecularArea), list[ColoredMolecularArea])
    assert_type(root.color_tables, ElementCollection[ColorTable])
    assert_type(root.font_tables, ElementCollection[FontTable])
    assert_type(root.pages, ElementCollection[Page])
    assert_type(root.template_grids, ElementCollection[TemplateGrid])
    assert_type(CDXMLRoot.color_tables, ChildCollection[ColorTable])
    assert_type(CDXMLRoot.font_tables, ChildCollection[FontTable])
    assert_type(CDXMLRoot.pages, ChildCollection[Page])
    assert_type(CDXMLRoot.template_grids, ChildCollection[TemplateGrid])


def reviewed_collection_types(
    page: Page,
    group: Group,
    fragment: Fragment,
    graphic: Graphic,
    scheme: ReactionScheme,
    bracket_attachment: BracketAttachment,
    bracketed_group: BracketedGroup,
    tlc_plate: TLCPlate,
    tlc_lane: TLCLane,
    gep_plate: GEPPlate,
    gep_lane: GEPLane,
    gep_band: GEPBand,
    plasmid_map: PlasmidMap,
    plasmid_region: PlasmidRegion,
    plasmid_marker: PlasmidMarker,
    grid: StoichiometryGrid,
    component: SGComponent,
    logic: RLogic,
    spectrum: Spectrum,
) -> None:
    assert_type(page.alt_groups, ElementCollection[AltGroup])
    assert_type(page.reaction_steps, ElementCollection[ReactionStep])
    assert_type(page.reaction_schemes, ElementCollection[ReactionScheme])
    assert_type(page.spectra, ElementCollection[Spectrum])
    assert_type(page.embedded_objects, ElementCollection[EmbeddedObject])
    assert_type(page.cross_references, ElementCollection[CrossReference])
    assert_type(page.bracketed_groups, ElementCollection[BracketedGroup])
    assert_type(page.geometries, ElementCollection[Geometry])
    assert_type(page.tlc_plates, ElementCollection[TLCPlate])
    assert_type(page.gep_plates, ElementCollection[GEPPlate])
    assert_type(page.chemical_properties, ElementCollection[ChemicalProperty])
    assert_type(page.bio_shapes, ElementCollection[BioShape])
    assert_type(page.stoichiometry_grids, ElementCollection[StoichiometryGrid])
    assert_type(page.plasmid_maps, ElementCollection[PlasmidMap])
    assert_type(page.object_tags, ElementCollection[ObjectTag])
    assert_type(page.r_logics, ElementCollection[RLogic])
    assert_type(group.reaction_steps, ElementCollection[ReactionStep])
    assert_type(group.reaction_schemes, ElementCollection[ReactionScheme])
    assert_type(group.spectra, ElementCollection[Spectrum])
    assert_type(group.alt_groups, ElementCollection[AltGroup])
    assert_type(group.plasmid_maps, ElementCollection[PlasmidMap])
    assert_type(fragment.registry_numbers, ElementCollection[RegistryNumber])
    assert_type(fragment.colored_molecular_areas, ElementCollection[ColoredMolecularArea])
    assert_type(graphic.representations, ElementCollection[Represent])
    assert_type(scheme.reaction_steps, ElementCollection[ReactionStep])
    assert_type(bracket_attachment.crossing_bonds, ElementCollection[CrossingBond])
    assert_type(bracketed_group.bracket_attachments, ElementCollection[BracketAttachment])
    assert_type(bracketed_group.bracketed_groups, ElementCollection[BracketedGroup])
    assert_type(tlc_plate.tlc_lanes, ElementCollection[TLCLane])
    assert_type(tlc_lane.tlc_spots, ElementCollection[TLCSpot])
    assert_type(gep_plate.gep_lanes, ElementCollection[GEPLane])
    assert_type(gep_lane.gep_bands, ElementCollection[GEPBand])
    assert_type(gep_band.embedded_objects, ElementCollection[EmbeddedObject])
    assert_type(plasmid_map.plasmid_regions, ElementCollection[PlasmidRegion])
    assert_type(plasmid_map.plasmid_markers, ElementCollection[PlasmidMarker])
    assert_type(plasmid_region.plasmid_markers, ElementCollection[PlasmidMarker])
    assert_type(plasmid_marker.object_tags, ElementCollection[ObjectTag])
    assert_type(plasmid_marker.numeric_value, int | float)
    assert_type(plasmid_marker.positioning_offset, Point2D | None)
    assert_type(plasmid_map.ring_radius, float | None)
    assert_type(plasmid_map.number_base_pairs, int | None)
    assert_type(plasmid_region.region_start, int | None)
    assert_type(plasmid_region.region_end, int | None)
    assert_type(plasmid_region.region_offset, float | None)
    assert_type(grid.sg_components, ElementCollection[SGComponent])
    assert_type(component.sg_data, ElementCollection[SGDatum])
    assert_type(logic.r_logic_items, ElementCollection[RLogicItem])
    assert_type(spectrum.object_tags, ElementCollection[ObjectTag])


def reviewed_field_types(
    root: CDXMLRoot,
    bond: Bond,
    curve: Curve,
    bracketed_group: BracketedGroup,
    bio_shape: BioShape,
) -> None:
    assert_type(root.chem_prop_t_psa, str | None)
    assert_type(bond.crossing_bonds_text, str | None)
    assert_type(bond.crossing_bonds, tuple[CDXMLElement, ...])
    assert_type(curve.curve_points_3d, tuple[Point3D, ...] | None)
    assert_type(bracketed_group.bracketed_object_ids, tuple[CDXMLElement, ...])
    assert_type(bio_shape.immunoglobulin_width, str | None)
    assert_type(bio_shape.immunoglobulin_height, str | None)


def expanded_geometry_types(
    arrow: Arrow,
    bio_shape: BioShape,
    curve: Curve,
    node: Node,
    plasmid_region: PlasmidRegion,
) -> None:
    assert_type(arrow.center_3d, Point3D | None)
    assert_type(arrow.head_3d, Point3D | None)
    assert_type(arrow.tail_3d, Point3D | None)
    assert_type(arrow.arrow_equilibrium_ratio, float | None)
    assert_type(arrow.arrowhead_width, float | None)
    assert_type(arrow.arrowhead_center_size, float | None)
    assert_type(arrow.arrow_shaft_spacing, float | None)
    assert_type(arrow.alpha, float | None)
    assert_type(node.atom_id, int | None)
    assert_type(node.is_explicit(Node.element), bool)
    assert_type(bio_shape.major_axis_end_3d, Point3D | None)
    assert_type(bio_shape.minor_axis_end_3d, Point3D | None)
    assert_type(curve.curve_points, tuple[Point2D, ...] | None)
    assert_type(curve.curve_points_3d, tuple[Point3D, ...] | None)
    assert_type(node.xyz, Point3D | None)
    assert_type(node.attachments, tuple[Node, ...])
    assert_type(Node.attachments, RefListField[Node])
    assert_type(plasmid_region.center_3d, Point3D | None)
    assert_type(plasmid_region.major_axis_end_3d, Point3D | None)
    assert_type(plasmid_region.minor_axis_end_3d, Point3D | None)


def expanded_irregular_value_types(node: Node) -> None:
    assert_type(node.element_list, ElementList | None)
    assert_type(node.generic_list, GenericList | None)
    assert_type(Node.element_list, Field[ElementList | None])
    assert_type(Node.generic_list, Field[GenericList | None])


def expanded_spectrum_and_value_types(spectrum: Spectrum, object_tag: ObjectTag) -> None:
    assert_type(spectrum.data, str)
    assert_type(Spectrum.data, InputField[str, tuple[float, ...] | list[float] | None])
    assert_type(spectrum.samples, tuple[float, ...])
    spectrum.samples = [1.0, 2.5, 3.0]
    assert_type(spectrum.samples, tuple[float, ...])
    assert_type(object_tag.value, int | float | str)
    assert_type(object_tag.numeric_value, int | float)
    assert_type(ObjectTag.value, InputField[int | float | str, None])


def sdk_extension_types(
    bond: Bond,
    constraint: Constraint,
    curve: Curve,
    geometry: Geometry,
    graphic: Graphic,
    node: Node,
    plate: TLCPlate,
) -> None:
    assert_type(node.bgcolor, int | None)
    assert_type(bond.bgcolor, int | None)
    assert_type(graphic.bgcolor, int | None)
    assert_type(curve.bgcolor, int | None)
    assert_type(geometry.bond_length, float | None)
    assert_type(geometry.label_font, int | None)
    assert_type(geometry.label_size, float | None)
    assert_type(geometry.label_face, int | None)
    assert_type(geometry.label_color, int | None)
    assert_type(geometry.point_is_directed, bool | None)
    assert_type(constraint.bond_length, float | None)
    assert_type(constraint.label_size, float | None)
    assert_type(constraint.point_is_directed, bool)
    assert_type(plate.bgcolor, int | None)
