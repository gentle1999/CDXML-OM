# Public API naming

English | [简体中文](zh-CN/api-naming.md)

The 53 generated model class names were reviewed against their XML tags and
ChemDraw terminology. The complete class inventory appears in the
[feature-support guide](feature-support.md). Classes retain established domain
abbreviations such as `CDXMLRoot`, `GEPBand`, `TLCPlate`, `RLogic`, and `SGDatum`.
`RxnStereo` and `RxnParticipation` likewise retain the `Rxn` spelling used by
CDXML properties. Generated field and collection attributes use lower
snake_case, and enum members use uppercase names.

![A node's p attribute becomes a Point2D on the first node, then receives a new x coordinate.](assets/guide/en/field.svg)

In the [editing example](user-guide.md), `n` is the tag, `nodes` is the collection and `position` is the Python name of `p`.

## Collection names

Find the Python collection on a parent by looking up the child tag below.
The [object definitions](../schema/canonical/objects.yaml) specify each name.
The table uses DTD spellings. ChemDraw's `ColoredMolecularArea` also belongs
to `colored_molecular_areas`.

| XML child | Python collection |
| --- | --- |
| `altgroup` | `alt_groups` |
| `annotation` | `annotations` |
| `arrow` | `arrows` |
| `b` | `bonds` |
| `bioshape` | `bio_shapes` |
| `border` | `borders` |
| `bracketattachment` | `bracket_attachments` |
| `bracketedgroup` | `bracketed_groups` |
| `chemicalproperty` | `chemical_properties` |
| `color` | `colors` |
| `coloredmoleculararea` | `colored_molecular_areas` |
| `colortable` | `color_tables` |
| `constraint` | `constraints` |
| `crossingbond` | `crossing_bonds` |
| `crossreference` | `cross_references` |
| `curve` | `curves` |
| `embeddedobject` | `embedded_objects` |
| `font` | `fonts` |
| `fonttable` | `font_tables` |
| `fragment` | `fragments` |
| `geometry` | `geometries` |
| `gepband` | `gep_bands` |
| `geplane` | `gep_lanes` |
| `gepplate` | `gep_plates` |
| `graphic` | `graphics` |
| `group` | `groups` |
| `marker` | `markers` |
| `n` | `nodes` |
| `objecttag` | `object_tags` |
| `page` | `pages` |
| `plasmidmap` | `plasmid_maps` |
| `plasmidmarker` | `plasmid_markers` |
| `plasmidregion` | `plasmid_regions` |
| `regnum` | `registry_numbers` |
| `represent` | `representations` |
| `rlogic` | `r_logics` |
| `rlogicitem` | `r_logic_items` |
| `s` | `runs` |
| `scheme` | `reaction_schemes` |
| `sequence` | `sequences` |
| `sgcomponent` | `sg_components` |
| `sgdatum` | `sg_data` |
| `spectrum` | `spectra` |
| `splitter` | `splitters` |
| `step` | `reaction_steps` |
| `stoichiometrygrid` | `stoichiometry_grids` |
| `t` | `texts` |
| `table` | `tables` |
| `templategrid` | `template_grids` |
| `tlclane` | `tlc_lanes` |
| `tlcplate` | `tlc_plates` |
| `tlcspot` | `tlc_spots` |

Use `document.reaction_schemes` to browse schemes throughout the document.
Select a page to create a reaction and its steps.

```python
page = document.pages[0]
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
```

## Creation records and navigation

Child collections expose `create()`, `create_many()` and `remove()`.
`document.pages` is the root's child collection. The document-wide `groups`,
`texts`, `graphics`, `arrows` and `reaction_schemes` views expose
`CollectionView[T]` for navigation. Create or remove objects through a parent.

Creation keys are Python field names. The typed record for a model is named
`<Model>Values`, for example `cdxml_om.creation.NodeValues`. Use the numeric
fields `font_id` and `color` at creation. Assign `font_resource` and
`color_resource` on the resulting text run to link resource objects. See
[Create a batch](user-guide.md#create-a-batch).

## Fields and enums

`node.geometry` exposes [native geometry](layout.md#inspect-a-components-coordinates). Use
`node.node_geometry` for the atom's configuration and
`node_geometry=NodeGeometry.TETRAHEDRAL` at creation. The following Python
names have distinct XML spellings.

| Python name | XML spelling |
| --- | --- |
| `Node.node_geometry` | `Geometry` |
| `Curve.curve_points_3d` | `CurvePoints3D` |
| `BracketedGroup.bracketed_object_ids` | `BracketedObjectIDs` |
| `CDXMLRoot.chem_prop_t_psa` | `ChemProptPSA` |
| `Bond.crossing_bonds_text` | `CrossingBondss` |
| `BioShape.immunoglobulin_width` | `ImmunoglobinWidth` |
| `BioShape.immunoglobulin_height` | `ImmunoglobinHeight` |
| `BioShapeType.IMMUNOGLOBULIN` | `Immunoglobin` |

`Bond.crossing_bonds` is the reference list for `CrossingBonds`. The DTD
also declares `CrossingBondss`, an opaque string available as
`Bond.crossing_bonds_text`. Each field keeps its own XML spelling.

## Writing fields

- Use `document.rename_id(obj, new_id)` to update a document ID and its
  modeled references together. Use `document.delete(obj)` to check for
  references that would lose their target.
- In `Node.bond_ordering` and `Bond.bond_circular_ordering`, `None` marks
  a zero slot. Preserve those positions when reordering bonds. Inspect
  the original numbers with `raw_reference_ids("bond_ordering")`.
- `Graphic.rectangle_type` and similar fields accept integer codes or enum
  members. For example, `graphic.rectangle_type = RectangleStyle.FILLED`
  writes `RectangleType="Filled"` in XML. See
  [drawing field types](compatibility.md#python-types-for-drawing-fields)
  for enum names and missing values.
