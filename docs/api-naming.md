# Public API naming

English | [简体中文](zh-CN/api-naming.md)

The 53 generated model class names were reviewed against their XML tags and
ChemDraw terminology. The complete class inventory appears in the
[feature-support guide](feature-support.md). Classes retain established domain
abbreviations such as `CDXMLRoot`, `GEPBand`, `TLCPlate`, `RLogic`, and `SGDatum`.
`RxnStereo` and `RxnParticipation` likewise retain the `Rxn` spelling used by
CDXML properties. Generated field and collection attributes use lower
snake_case, and enum members use uppercase names.

## Collection names

Collection names are written explicitly in `schema/canonical/objects.yaml`.
The compiler emits those names verbatim; it does not guess English plurals.
Compound collection names use underscores, and irregular plurals use their
normal English form:

| Previous collection name | Current collection name |
| --- | --- |
| `altgroups` | `alt_groups` |
| `bioshapes` | `bio_shapes` |
| `bracketattachments` | `bracket_attachments` |
| `bracketedgroups` | `bracketed_groups` |
| `chemicalpropertys` | `chemical_properties` |
| `coloredmolecularareas` | `colored_molecular_areas` |
| `crossreferences` | `cross_references` |
| `crossingbonds` | `crossing_bonds` |
| `embeddedobjects` | `embedded_objects` |
| `gepbands` | `gep_bands` |
| `geplanes` | `gep_lanes` |
| `gepplates` | `gep_plates` |
| `geometrys` | `geometries` |
| `objecttags` | `object_tags` |
| `plasmidmarkers` | `plasmid_markers` |
| `plasmidmaps` | `plasmid_maps` |
| `plasmidregions` | `plasmid_regions` |
| `regnums` | `registry_numbers` |
| `represents` | `representations` |
| `rlogicitems` | `r_logic_items` |
| `rlogics` | `r_logics` |
| `schemes` | `reaction_schemes` |
| `sgcomponents` | `sg_components` |
| `sgdatums` | `sg_data` |
| `spectrums` | `spectra` |
| `steps` | `reaction_steps` |
| `stoichiometrygrids` | `stoichiometry_grids` |
| `tlclanes` | `tlc_lanes` |
| `tlcplates` | `tlc_plates` |
| `tlcspots` | `tlc_spots` |

These names apply to parent-scoped model collections. The separate
document-wide `document.reaction_schemes` collection is the preferred
navigational API; `document.schemes` remains a compatibility alias. For
example, create a reaction through a parent collection:

```python
page = document.pages[0]
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
```

## Field and enum migration

Replace the old Python names in callers and keyword arguments. Keep the XML
spellings below when using raw attributes.

| Previous Python API | Current Python API | XML spelling |
| --- | --- | --- |
| `Curve.curve_points3_d` | `Curve.curve_points_3d` | `CurvePoints3D` |
| `BracketedGroup.bracketed_object_i_ds` | `BracketedGroup.bracketed_object_ids` | `BracketedObjectIDs` |
| `CDXMLRoot.chem_propt_psa` | `CDXMLRoot.chem_prop_t_psa` | `ChemProptPSA` |
| `Bond.crossing_bondss` | `Bond.crossing_bonds_text` | `CrossingBondss` |
| `BioShape.immunoglobin_width` | `BioShape.immunoglobulin_width` | `ImmunoglobinWidth` |
| `BioShape.immunoglobin_height` | `BioShape.immunoglobulin_height` | `ImmunoglobinHeight` |
| `BioShapeType.IMMUNOGLOBIN` | `BioShapeType.IMMUNOGLOBULIN` | `Immunoglobin` |

The DTD contains two distinct Bond attributes. `Bond.crossing_bonds` is the
SDK-documented reference list from `CrossingBonds`. `Bond.crossing_bonds_text`
is the opaque string attribute `CrossingBondss`, which has no separately
documented semantics. Keeping these APIs distinct preserves the source
contract without guessing what the extra `s` means.

## Migrating from the prototype at `5c6671d`

The [Schema comparison](schema-maintenance.md) counted 200 changes. Of the
137 potential breaks, 67 are collection renames across parent classes (30
distinct pairs), six are field renames and one removes the old enum member.
The remaining 63 affect types, references and content rules.

| Change | How to update a caller |
| --- | --- |
| Six line-height fields | Handle missing values and `"auto"` before arithmetic. `Text` and `RLogic` have `line_height`. `Text` and `CDXMLRoot` have both `label_line_height` and `caption_line_height`. Integer values still work. |
| `Represent.attribute_id` | Branch on `isinstance(value, str)` for symbolic names such as `"Charge"`. Legacy integer codes remain integers. |
| `Bond.bond_circular_ordering` | The tuple type, target and null marker changed together. Use `Bond` objects for nonzero positions and retain `None` placeholders when writing back. Only this field maps zero to `None`. |
| 53 content models | Create children through typed collections and run `document.validate()` after editing. Known child order, alternatives and significant text now affect validity. Check the resulting position if a caller assumed append-only insertion. |

The 63 additions comprise the replacement enum member and 62 resolved
resource properties (45 color and 17 font). Existing numeric fields remain
available. Use `run.font_resource` or `run.color_resource` when the caller
needs a resolved resource. See [resource scope and defaults](compatibility.md).

The comparison only covers generated APIs. For document-scoped IDs, replace
`obj.id = new_id` with `document.rename_id(obj, new_id)` to update modeled
references atomically. Use `document.delete(obj)` to reject external references
before removal. After raw edits to IDs, references or tree structure, call
`document.reindex()` before lookups. Code handling validation issues should
also handle severity `"info"` and can group results by `issue.category`.
