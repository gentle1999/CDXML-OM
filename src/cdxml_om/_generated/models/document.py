# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Statically generated classes for the canonical CDXML schema subset."""

from __future__ import annotations

from typing import ClassVar

from cdxml_om.core.fields import (
    ChildCollection,
    Field,
    InputField,
    ReadOnlyField,
    RefField,
    RefListField,
    ResourceRefField,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.values import CaptionLineHeight, LineHeight

from ..enums import (
    AminoAcidTermini,
    CaptionJustification,
    DrawingSpace,
    LabelJustification,
    LineType,
    PageDefinition,
    Side,
)
from .analysis import GEPPlate, Spectrum, TLCPlate
from .biology import BioShape, PlasmidMap, Sequence
from .drawing import Arrow, Constraint, Curve, EmbeddedObject, Geometry, Graphic
from .reactions import ReactionScheme, ReactionStep, StoichiometryGrid
from .resources import Color, ColorTable, Font, FontTable
from .structure import Bond, BracketedGroup, ChemicalProperty, Fragment, RLogic
from .text import Annotation, CrossReference, ObjectTag, Text


class CDXMLRoot(CDXMLElement):
    __spec_id__: ClassVar[str] = "cdxml_root"
    __slots__ = ()
    residue_zig_zag: Field[bool | None] = Field(property_id="chemdraw.residue_zig_zag")
    number_residue_blocks: Field[bool | None] = Field(property_id="chemdraw.number_residue_blocks")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    show_residue_id: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_residue_id")
    show_prime_labels: Field[bool | None] = Field(property_id="chemdraw.CDXML.show_prime_labels")
    rxn_autonumber_style: Field[str | None] = Field(property_id="dtd.CDXML.rxn_autonumber_style")
    rxn_autonumber_start: Field[int | None] = Field(property_id="dtd.CDXML.rxn_autonumber_start")
    rxn_autonumber_format: Field[str | None] = Field(property_id="dtd.CDXML.rxn_autonumber_format")
    rxn_autonumber_conditions: Field[bool | None] = Field(
        property_id="dtd.CDXML.rxn_autonumber_conditions"
    )
    residue_wrap_count: Field[int | None] = Field(property_id="dtd.CDXML.residue_wrap_count")
    residue_block_count: Field[int | None] = Field(property_id="dtd.CDXML.residue_block_count")
    chem_prop_p_ka: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_p_ka")
    chem_prop_log_s: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_log_s")
    chem_prop_fragment_label: Field[str | None] = Field(
        property_id="dtd.CDXML.chem_prop_fragment_label"
    )
    chem_prop_id: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_id")
    win_print_info: Field[str | None] = Field(property_id="dtd.CDXML.win_print_info")
    window_size: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.CDXML.window_size"
    )
    window_position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.CDXML.window_position"
    )
    window_is_zoomed: InputField[bool, None] = InputField(property_id="dtd.CDXML.window_is_zoomed")
    show_terminal_carbon_labels: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_terminal_carbon_labels"
    )
    show_sequence_unlinked_branches: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_sequence_unlinked_branches"
    )
    show_sequence_termini: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_sequence_termini"
    )
    show_sequence_bonds: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_sequence_bonds"
    )
    show_non_terminal_carbon_labels: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_non_terminal_carbon_labels"
    )
    show_bond_stereo: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_stereo")
    show_bond_rxn: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_rxn")
    show_bond_query: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_query")
    show_atom_stereo: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_stereo")
    show_atom_query: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_query")
    show_atom_number: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_number")
    show_atom_enhanced_stereo: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_atom_enhanced_stereo"
    )
    print_margins: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="dtd.CDXML.print_margins")
    name: Field[str | None] = Field(property_id="dtd.CDXML.name")
    modification_user_name: Field[str | None] = Field(
        property_id="dtd.CDXML.modification_user_name"
    )
    modification_program: Field[str | None] = Field(property_id="dtd.CDXML.modification_program")
    modification_date: Field[str | None] = Field(property_id="dtd.CDXML.modification_date")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    magnification: Field[int | None] = Field(property_id="dtd.CDXML.magnification")
    mac_print_info: Field[bytes | None] = Field(property_id="dtd.CDXML.mac_print_info")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_line_height: Field[LineHeight | None] = Field(property_id="dtd.CDXML.label_line_height")
    label_justification: InputField[LabelJustification, None] = InputField(
        property_id="dtd.CDXML.label_justification"
    )
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    label_color: Field[int | None] = Field(property_id="dtd.CDXML.label_color")
    label_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.label_color"
    )
    interpret_chemically: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.interpret_chemically"
    )
    hide_implicit_hydrogens: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.hide_implicit_hydrogens"
    )
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    fractional_widths: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.fractional_widths"
    )
    fix_in_place_gap: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.CDXML.fix_in_place_gap"
    )
    fix_in_place_extent: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.CDXML.fix_in_place_extent"
    )
    creation_user_name: Field[str | None] = Field(property_id="dtd.CDXML.creation_user_name")
    creation_program: Field[str | None] = Field(property_id="dtd.CDXML.creation_program")
    creation_date: Field[str | None] = Field(property_id="dtd.CDXML.creation_date")
    comment: Field[str | None] = Field(property_id="dtd.CDXML.comment")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    chem_prop_t_psa: Field[str | None] = Field(property_id="dtd.CDXML.chem_propt_psa")
    chem_prop_name: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_name")
    chem_prop_mr: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_mr")
    chem_prop_m_over_z: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_m_over_z")
    chem_prop_mol_wt: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_mol_wt")
    chem_prop_melting_pt: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_melting_pt")
    chem_prop_log_p: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_log_p")
    chem_prop_henry: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_henry")
    chem_prop_gibbs: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_gibbs")
    chem_prop_formula: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_formula")
    chem_prop_exact_mass: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_exact_mass")
    chem_prop_e_form: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_e_form")
    chem_prop_crit_vol: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_crit_vol")
    chem_prop_crit_temp: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_crit_temp")
    chem_prop_crit_pres: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_crit_pres")
    chem_prop_cmr: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_cmr")
    chem_prop_c_log_p: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_c_log_p")
    chem_prop_boiling_pt: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_boiling_pt")
    chem_prop_analysis: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_analysis")
    chain_angle: Field[float | None] = Field(property_id="dtd.CDXML.chain_angle")
    cartridge_data: Field[str | None] = Field(property_id="dtd.CDXML.cartridge_data")
    caption_size: Field[float | None] = Field(property_id="dtd.CDXML.caption_size")
    caption_line_height: Field[CaptionLineHeight | None] = Field(
        property_id="dtd.CDXML.caption_line_height"
    )
    caption_justification: InputField[CaptionJustification, None] = InputField(
        property_id="dtd.CDXML.caption_justification"
    )
    caption_font: Field[int | None] = Field(property_id="dtd.CDXML.caption_font")
    caption_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_font"
    )
    caption_face: Field[int | None] = Field(property_id="dtd.CDXML.caption_face")
    caption_color: Field[int | None] = Field(property_id="dtd.CDXML.caption_color")
    caption_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bond_spacing_abs: Field[float | None] = Field(property_id="dtd.CDXML.bond_spacing_abs")
    bond_spacing: Field[float | None] = Field(property_id="dtd.CDXML.bond_spacing")
    bond_length: Field[float | None] = Field(property_id="dtd.CDXML.bond_length")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    bgalpha: Field[float | None] = Field(property_id="dtd.CDXML.bgalpha")
    amino_acid_termini: InputField[AminoAcidTermini, None] = InputField(
        property_id="dtd.CDXML.amino_acid_termini"
    )
    color_tables: ChildCollection[ColorTable] = ChildCollection(
        object_type="color_table",
        collection_name="color_tables",
    )
    font_tables: ChildCollection[FontTable] = ChildCollection(
        object_type="font_table",
        collection_name="font_tables",
    )
    pages: ChildCollection[Page] = ChildCollection(
        object_type="page",
        collection_name="pages",
    )
    template_grids: ChildCollection[TemplateGrid] = ChildCollection(
        object_type="template_grid",
        collection_name="template_grids",
    )


class Page(CDXMLElement):
    __spec_id__: ClassVar[str] = "page"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    width: Field[float | None] = Field(property_id="dtd.page.width")
    splitter_positions: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.page.splitter_positions"
    )
    print_trim_marks: InputField[bool, None] = InputField(property_id="dtd.page.print_trim_marks")
    page_overlap: Field[float | None] = Field(property_id="dtd.page.page_overlap")
    page_definition: InputField[PageDefinition, None] = InputField(
        property_id="dtd.page.page_definition"
    )
    height_pages: InputField[int, None] = InputField(property_id="dtd.page.height_pages")
    header_position: Field[float | None] = Field(property_id="dtd.page.header_position")
    header: Field[str | None] = Field(property_id="dtd.page.header")
    width_pages: InputField[int, None] = InputField(property_id="dtd.page.width_pages")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    height: Field[float | None] = Field(property_id="dtd.page.height")
    footer_position: Field[float | None] = Field(property_id="dtd.page.footer_position")
    footer: Field[str | None] = Field(property_id="dtd.page.footer")
    drawing_space: InputField[DrawingSpace, None] = InputField(property_id="dtd.page.drawing_space")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounds_in_parent: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="dtd.page.bounds_in_parent")
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    bgalpha: Field[float | None] = Field(property_id="dtd.CDXML.bgalpha")
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    fragments: ChildCollection[Fragment] = ChildCollection(
        object_type="fragment",
        collection_name="fragments",
    )
    groups: ChildCollection[Group] = ChildCollection(
        object_type="group",
        collection_name="groups",
    )
    graphics: ChildCollection[Graphic] = ChildCollection(
        object_type="graphic",
        collection_name="graphics",
    )
    alt_groups: ChildCollection[AltGroup] = ChildCollection(
        object_type="alt_group",
        collection_name="alt_groups",
    )
    curves: ChildCollection[Curve] = ChildCollection(
        object_type="curve",
        collection_name="curves",
    )
    reaction_steps: ChildCollection[ReactionStep] = ChildCollection(
        object_type="reaction_step",
        collection_name="reaction_steps",
    )
    reaction_schemes: ChildCollection[ReactionScheme] = ChildCollection(
        object_type="reaction_scheme",
        collection_name="reaction_schemes",
    )
    spectra: ChildCollection[Spectrum] = ChildCollection(
        object_type="spectrum",
        collection_name="spectra",
    )
    embedded_objects: ChildCollection[EmbeddedObject] = ChildCollection(
        object_type="embedded_object",
        collection_name="embedded_objects",
    )
    sequences: ChildCollection[Sequence] = ChildCollection(
        object_type="sequence",
        collection_name="sequences",
    )
    cross_references: ChildCollection[CrossReference] = ChildCollection(
        object_type="cross_reference",
        collection_name="cross_references",
    )
    splitters: ChildCollection[Splitter] = ChildCollection(
        object_type="splitter",
        collection_name="splitters",
    )
    tables: ChildCollection[Table] = ChildCollection(
        object_type="table",
        collection_name="tables",
    )
    bracketed_groups: ChildCollection[BracketedGroup] = ChildCollection(
        object_type="bracketed_group",
        collection_name="bracketed_groups",
    )
    borders: ChildCollection[Border] = ChildCollection(
        object_type="border",
        collection_name="borders",
    )
    geometries: ChildCollection[Geometry] = ChildCollection(
        object_type="geometry",
        collection_name="geometries",
    )
    constraints: ChildCollection[Constraint] = ChildCollection(
        object_type="constraint",
        collection_name="constraints",
    )
    tlc_plates: ChildCollection[TLCPlate] = ChildCollection(
        object_type="tlc_plate",
        collection_name="tlc_plates",
    )
    gep_plates: ChildCollection[GEPPlate] = ChildCollection(
        object_type="gep_plate",
        collection_name="gep_plates",
    )
    chemical_properties: ChildCollection[ChemicalProperty] = ChildCollection(
        object_type="chemical_property",
        collection_name="chemical_properties",
    )
    arrows: ChildCollection[Arrow] = ChildCollection(
        object_type="arrow",
        collection_name="arrows",
    )
    bio_shapes: ChildCollection[BioShape] = ChildCollection(
        object_type="bio_shape",
        collection_name="bio_shapes",
    )
    stoichiometry_grids: ChildCollection[StoichiometryGrid] = ChildCollection(
        object_type="stoichiometry_grid",
        collection_name="stoichiometry_grids",
    )
    plasmid_maps: ChildCollection[PlasmidMap] = ChildCollection(
        object_type="plasmid_map",
        collection_name="plasmid_maps",
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    r_logics: ChildCollection[RLogic] = ChildCollection(
        object_type="rlogic",
        collection_name="r_logics",
    )


class Group(CDXMLElement):
    __spec_id__: ClassVar[str] = "group"
    __slots__ = ()
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    integral: InputField[bool, None] = InputField(property_id="group.integral")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    bonds: ChildCollection[Bond] = ChildCollection(
        object_type="bond",
        collection_name="bonds",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    fragments: ChildCollection[Fragment] = ChildCollection(
        object_type="fragment",
        collection_name="fragments",
    )
    groups: ChildCollection[Group] = ChildCollection(
        object_type="group",
        collection_name="groups",
    )
    graphics: ChildCollection[Graphic] = ChildCollection(
        object_type="graphic",
        collection_name="graphics",
    )
    alt_groups: ChildCollection[AltGroup] = ChildCollection(
        object_type="alt_group",
        collection_name="alt_groups",
    )
    curves: ChildCollection[Curve] = ChildCollection(
        object_type="curve",
        collection_name="curves",
    )
    reaction_steps: ChildCollection[ReactionStep] = ChildCollection(
        object_type="reaction_step",
        collection_name="reaction_steps",
    )
    reaction_schemes: ChildCollection[ReactionScheme] = ChildCollection(
        object_type="reaction_scheme",
        collection_name="reaction_schemes",
    )
    spectra: ChildCollection[Spectrum] = ChildCollection(
        object_type="spectrum",
        collection_name="spectra",
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    plasmid_maps: ChildCollection[PlasmidMap] = ChildCollection(
        object_type="plasmid_map",
        collection_name="plasmid_maps",
    )
    r_logics: ChildCollection[RLogic] = ChildCollection(
        object_type="rlogic",
        collection_name="r_logics",
    )
    arrows: ChildCollection[Arrow] = ChildCollection(
        object_type="arrow",
        collection_name="arrows",
    )
    bio_shapes: ChildCollection[BioShape] = ChildCollection(
        object_type="bio_shape",
        collection_name="bio_shapes",
    )


class AltGroup(CDXMLElement):
    __spec_id__: ClassVar[str] = "alt_group"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    valence: Field[int | None] = Field(property_id="dtd.altgroup.valence")
    text_frame: InputField[BoundingBox | None, tuple[float, float, float, float] | list[float]] = (
        InputField(property_id="dtd.altgroup.text_frame")
    )
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    group_frame: InputField[BoundingBox | None, tuple[float, float, float, float] | list[float]] = (
        InputField(property_id="dtd.altgroup.group_frame")
    )
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    fragments: ChildCollection[Fragment] = ChildCollection(
        object_type="fragment",
        collection_name="fragments",
    )
    groups: ChildCollection[Group] = ChildCollection(
        object_type="group",
        collection_name="groups",
    )
    graphics: ChildCollection[Graphic] = ChildCollection(
        object_type="graphic",
        collection_name="graphics",
    )


class TemplateGrid(CDXMLElement):
    __spec_id__: ClassVar[str] = "template_grid"
    __slots__ = ()
    extent: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.templategrid.extent"
    )
    pane_height: Field[float | None] = Field(property_id="dtd.templategrid.pane_height")
    num_rows: Field[int | None] = Field(property_id="dtd.templategrid.num_rows")
    num_columns: Field[int | None] = Field(property_id="dtd.templategrid.num_columns")


class Splitter(CDXMLElement):
    __spec_id__: ClassVar[str] = "splitter"
    __slots__ = ()
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    page_definition: InputField[PageDefinition, None] = InputField(
        property_id="dtd.page.page_definition"
    )


class Table(CDXMLElement):
    __spec_id__: ClassVar[str] = "table"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    pages: ChildCollection[Page] = ChildCollection(
        object_type="page",
        collection_name="pages",
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class Border(CDXMLElement):
    __spec_id__: ClassVar[str] = "border"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    side: Field[Side] = Field(property_id="dtd.border.side")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
