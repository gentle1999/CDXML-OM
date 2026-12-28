# 公共 API 命名

[English](../api-naming.md) | 简体中文

我们已根据 XML 标签和 ChemDraw 术语审查全部 53 个生成模型的类名。完整类名清单见
[特性支持说明](feature-support.md)。类名保留成熟的领域缩写，例如 `CDXMLRoot`、
`GEPBand`、`TLCPlate`、`RLogic` 和 `SGDatum`。`RxnStereo` 与
`RxnParticipation` 也保留 CDXML 属性使用的 `Rxn` 拼写。生成字段和集合使用小写
snake_case，枚举成员使用大写名称。

![节点的 p 字段映射到节点集合中第一个对象的 Point2D，再修改其横坐标。](../assets/guide/zh/field.svg)

在[编辑示例](user-guide.md)中，`n` 是 XML 标签，`nodes` 是集合名，`position` 对应字段 `p`。

## 集合名称

在下表中按 CDXML 子元素标签查找父对象的 Python 集合名。集合由
[对象定义](../../schema/canonical/objects.yaml)指定。表中使用 DTD 的标准拼写，
ChemDraw 导出的 `ColoredMolecularArea` 同样属于 `colored_molecular_areas`。

| XML 子元素 | Python 集合 |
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

用 `document.reaction_schemes` 遍历整份文档的反应方案。要新建反应和步骤，先选择所属页面。

```python
page = document.pages[0]
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
```

## 创建参数和文档级视图

父对象的子集合提供 `create()`、`create_many()` 和 `remove()`。`document.pages` 属于根元素。
文档级的 `groups`、`texts`、`graphics`、`arrows` 和 `reaction_schemes` 返回
`CollectionView[T]`，供浏览使用。增删时请选择具体的父对象。

创建参数沿用模型的 Python 字段名。记录类型在模型名后加 `Values`，例如 `cdxml_om.creation.NodeValues`。
创建富文本片段时可传入数字字段 `font_id` 和 `color`。若要关联资源对象，可在创建后给
`font_resource` 和 `color_resource` 赋值。示例见[批量创建](user-guide.md#批量创建)。

## 字段和枚举

`node.geometry` 提供[原生几何接口](layout.md#怎样判断坐标的用途)。读写原子构型用 `node.node_geometry`，
创建节点时传 `node_geometry=NodeGeometry.TETRAHEDRAL`。下表列出容易混淆的 Python 名称及其 XML 拼写。

| Python 名称 | XML 拼写 |
| --- | --- |
| `Node.node_geometry` | `Geometry` |
| `Curve.curve_points_3d` | `CurvePoints3D` |
| `BracketedGroup.bracketed_object_ids` | `BracketedObjectIDs` |
| `CDXMLRoot.chem_prop_t_psa` | `ChemProptPSA` |
| `Bond.crossing_bonds_text` | `CrossingBondss` |
| `BioShape.immunoglobulin_width` | `ImmunoglobinWidth` |
| `BioShape.immunoglobulin_height` | `ImmunoglobinHeight` |
| `BioShapeType.IMMUNOGLOBULIN` | `Immunoglobin` |

`Bond.crossing_bonds` 是 `CrossingBonds` 引用列表。DTD 还单独声明了 `CrossingBondss`，
它对应不透明字符串 `Bond.crossing_bonds_text`。两者按各自的原始拼写读写。

## 写入字段

- 用 `document.rename_id(obj, new_id)` 统一更新文档 ID 和已建模的引用。
  用 `document.delete(obj)` 检查删除是否会留下悬空引用。
- `Node.bond_ordering` 和 `Bond.bond_circular_ordering` 中的 `None` 对应原始零值。
  调整顺序时保留这些占位，用 `raw_reference_ids("bond_ordering")` 查看原始编号。
- `Graphic.rectangle_type` 等字段接受整数编码或枚举成员。例如，
  `graphic.rectangle_type = RectangleStyle.FILLED` 在 XML 中写入 `RectangleType="Filled"`。
  其他枚举和缺失值规则见[绘图字段的 Python 类型](compatibility.md#绘图字段的-python-类型)。
