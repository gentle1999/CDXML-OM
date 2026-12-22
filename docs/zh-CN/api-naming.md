# 公共 API 命名

[English](../api-naming.md) | 简体中文

我们已根据 XML 标签和 ChemDraw 术语审查全部 53 个生成模型的类名。完整类名清单见
[特性支持说明](feature-support.md)。类名保留成熟的领域缩写，例如 `CDXMLRoot`、
`GEPBand`、`TLCPlate`、`RLogic` 和 `SGDatum`。`RxnStereo` 与
`RxnParticipation` 也保留 CDXML 属性使用的 `Rxn` 拼写。生成字段和集合使用小写
snake_case，枚举成员使用大写名称。

## 集合名称

集合名在 `schema/canonical/objects.yaml` 中逐项明确写出。编译器会原样生成这些名称，
不会猜测英语复数。复合集合名使用下划线，不规则复数使用规范形式：

| 旧集合名 | 当前集合名 |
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

这些名称用于父对象下的模型集合。文档级导航 API 优先使用
`document.reaction_schemes`；`document.schemes` 仍作为兼容别名。创建反应对象时，可从有效父集合开始：

```python
page = document.pages[0]
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
```

## 字段和枚举迁移

更新调用代码和关键字参数中的旧名称。直接访问 XML 时沿用右栏拼写。

| 旧 Python API | 当前 Python API | XML 拼写 |
| --- | --- | --- |
| `Curve.curve_points3_d` | `Curve.curve_points_3d` | `CurvePoints3D` |
| `BracketedGroup.bracketed_object_i_ds` | `BracketedGroup.bracketed_object_ids` | `BracketedObjectIDs` |
| `CDXMLRoot.chem_propt_psa` | `CDXMLRoot.chem_prop_t_psa` | `ChemProptPSA` |
| `Bond.crossing_bondss` | `Bond.crossing_bonds_text` | `CrossingBondss` |
| `BioShape.immunoglobin_width` | `BioShape.immunoglobulin_width` | `ImmunoglobinWidth` |
| `BioShape.immunoglobin_height` | `BioShape.immunoglobulin_height` | `ImmunoglobinHeight` |
| `BioShapeType.IMMUNOGLOBIN` | `BioShapeType.IMMUNOGLOBULIN` | `Immunoglobin` |

DTD 为 Bond 声明了两个不同属性。`Bond.crossing_bonds` 是 SDK 文档记录的
`CrossingBonds` 引用列表。`Bond.crossing_bonds_text` 是不透明字符串属性
`CrossingBondss`，目前没有独立语义说明。两个 API 分开保留源定义，不对多出的 `s` 猜测含义。

## 从原型 `5c6671d` 迁移

[Schema 差异工具](schema-maintenance.md)共统计到 200 项变化。137 项可能影响兼容性，其中包括
67 处父类集合改名（对应 30 组不同名称）、6 个字段改名和 1 个旧枚举成员移除。
另外 63 项涉及值类型、引用和内容规则。

| 变化 | 调用方如何调整 |
| --- | --- |
| 6 个行高字段 | 参与计算前先处理缺失值和 `"auto"`。涉及 `Text` 和 `RLogic` 的 `line_height`，以及 `Text` 和 `CDXMLRoot` 的 `label_line_height`、`caption_line_height`。原有整数值仍然有效。 |
| `Represent.attribute_id` | 用 `isinstance(value, str)` 区分 `"Charge"` 等符号名称。旧版整数编码仍返回整数。 |
| `Bond.bond_circular_ordering` | 元组类型、引用目标和空位标记同时变化。非零位置使用 `Bond` 对象，写回时保留 `None` 占位。只有这个字段将零解析为 `None`。 |
| 53 个内容模型 | 通过类型化集合创建子元素，编辑后调用 `document.validate()`。已知子元素的顺序、可选分支和有效文本会影响验证结果。过去假定新元素总在末尾的调用方应核对实际插入位置。 |

63 项新增功能包括替换后的枚举成员和 62 个资源解析属性（45 个颜色、17 个字体）。
原有数值字段仍可使用。需要解析到资源时，可读取 `run.font_resource` 或 `run.color_resource`。
作用域和默认值见[兼容性说明](compatibility.md)。

差异工具只比较生成的 API。手写接口也有变化。将文档级 ID 赋值 `obj.id = new_id`
改为 `document.rename_id(obj, new_id)`，以同步更新已建模引用。需要检查外部引用时用
`document.delete(obj)` 删除对象。直接修改 XML 树结构、ID 或引用后，在索引查询前调用
`document.reindex()`。处理验证结果时应兼容 `"info"` 级别，也可按 `issue.category` 分类。
