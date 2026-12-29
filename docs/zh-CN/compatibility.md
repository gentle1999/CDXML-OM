# 兼容性与内容保留

[English](../compatibility.md) | 简体中文

按最终用途选择检查方法。即使一段未知 XML 可以随文档保留，严格导出 SVG 时仍可能报告不支持该对象。

| 目标 | 检查方法 |
| --- | --- |
| 保留现有文档 | 查看 [XML 保真范围](xml-fidelity.md)，用 `CDXMLDocument.from_file` 打开文件。要编辑可识别的逻辑对象，可用[画布](canvas.md)保留底层文档。 |
| 让 ChemDraw 继续处理分组反应 | 保留分组工作稿，另存[页面级交换副本](chemistry.md#同位素和原子映射)。 |
| 读回金属中心 | 查看[配位构型恢复](stereochemistry.md)。有些构型需要非显示注释或显式氢才能唯一识别。 |
| 比较图面 | 参阅 [SVG 矩阵](svg-coverage.md)和[整理记录](cleanup.md)。若仅源编号变化而图形相同，绘图对照通过。对象引用仍需单独检查。 |

## 文档解析与编辑

解析器接受本地文件、Unicode 字符串和 XML 字节串，并由 libxml2 处理声明的编码。解析会
禁用外部实体解析、DTD 加载和网络访问。内部 DTD 声明和未展开实体引用保留在树中。根标签
不是精确的 `CDXML` 或 XML 格式错误时会抛出 `ParseError`；已知字段的错误值和未解析引用
会延后到类型化访问或显式验证时处理。

已知 XML 标签按精确名称（含命名空间）匹配。生成运行时覆盖固定 DTD 的全部 53 个声明，
包括类型化的 `CDXMLRoot`。`CDXMLDocument` 提供文档级接口。文档级的 `.groups`、`.texts`、
`.graphics`、`.arrows` 和 `.reaction_schemes` 集合用于导航。要创建或移除对象，请使用相应父对象的子集合。
另有 20 个 SDK 文档记录但 DTD 未声明的 XML 属性，以及 3 个
大小写变体 Curve 属性，作为独立扩展集处理。未知标签和属性仍可通过通用 `CDXMLElement`
wrapper 导航。

对象 ID 查找仅包括 `document` 作用域对象。重复文档 ID 会使查找和引用解析失败，不会任选
一个目标。`document.get(id)` 和 `document.references_to(obj)` 使用持久索引；类型化 ID/引用
修改以及类型化子对象创建/移除会同步更新索引。Font ID 限于各自的 FontTable，不会由
`document.get(Font, id)` 查找；Color 行和
TextRun 的 ID 作用域为 `none`。根 FontTable/ColorTable ID、Font ID 及未知标签的 `id` 不
会成为文档级查询的目标。[文档注册表](architecture.md#编号与引用)也为不透明对象的编号和悬空引用保留位置。
字体编号的分配与校验限于各自的表。类型化编辑通过索引分配编号。
向调用者提供可写 XML 后，注册表还可能扫描原树，检查新增编号和入向引用。
查询可用编号不会占用它。直接修改 XML 后，先调用 `document.reindex()` 再继续编辑。

字体和颜色链接具有由模式生成的解析属性，同时保留原始整数/索引字段。例如，
`TextRun.font_id` 仍是整数，`TextRun.font_resource` 则通过 FontTable 局部 ID 在唯一根
FontTable 中解析。资源缺失、无效或有歧义时会抛出 `ResourceResolutionError`。
它继承自 `ReferenceResolutionError`。如需检查 `reason`、`property_id` 和 `resource_value`，
应先捕获这个子类。文档对象查找不包含字体 ID。`TextRun.color_resource` 等颜色属性会将索引 0 和 1 解析为
`BuiltinColor.BLACK` 和 `BuiltinColor.WHITE`，再把索引 2 起映射到唯一根 ColorTable 的行。
没有 ColorTable 时，索引 2 和 3 分别表示有来源依据的默认白色和黑色。存在多个根表时，普通
资源链接会被视为有歧义。

`document.fonts` 和 `document.colors` 返回唯一根表中的行。`get_or_create_font()` 与
`get_or_create_color()` 会复用属性完全匹配的普通资源行；带有未知属性或嵌套内容的行会作为不同
资源保留。首次创建 ColorTable 时，颜色辅助方法先写入白色和黑色行，使索引 2 和 3 保持原有含义。
为解析后的资源赋值会更新原始整数/索引字段；赋值 `None` 会清除该字段。这些辅助方法不会规范化或
丢弃厂商资源数据。

通过普通字段赋值不能修改文档级 ID。请使用
`document.rename_id(obj, new_id)`：它会先校验所有值，再原子地更新 ID 和所有已索引的入向引用；
`update_references=False` 是明确的低层选项，会保留旧引用并使其悬空。若被删除子树之外仍有引用
指向目标，`document.delete(obj)` 会拒绝删除，并通过 `ObjectDeletionError` 提供目标 ID 和结构化引用信息。
完全位于被删子树内的引用会随子树一起消失。`document.delete()` 仅接受文档级对象。

[资源操作](user-guide.md#字体和颜色)有独立的作用域。`rename_font_id()` 会拒绝已保留的 ID，
也会拒绝已有悬空字体引用指向的新 ID。`move_color()` 使用从 2 开始的 CDXML 颜色索引。
`delete_resource()` 拒绝删除仍有引用的行、表中最后一行或整张表。
移动和删除色行时，库会同步更新受影响的索引。写入前只检查规范中已声明的显式资源引用，
未知属性保持原样。直接赋值 `font.id` 与 `rename_font_id()` 一样会更新已知链接。
底层集合的 `remove()` 和直接修改 XML 会绕过这些引用更新。资源行内的已建模对象若被外部引用，
`delete_resource()` 也会拒绝删除该行。

自动分配字体 ID 时会跳过已有悬空链接指向的编号。追加色行如果会让悬空引用意外指向新行，
会引发 `MutationError`。文档没有颜色表且已使用索引 2 或 3 时，直接建表也会补入白色和黑色行。
多行的顺序和回滚规则见[批量创建](user-guide.md#批量创建)。

ReactionStep 的 `reactants`、`products` 和 `arrows` 使用空白分隔的文档 ID 数组，类型化值
是通用 `CDXMLElement` wrapper 元组。目标可以是任意已建模文档对象，包括旧格式中以
`<graphic>` 表示的箭头。目标悬空或有歧义时仍可检查原始 ID。重新赋值会在修改 XML 前验证
所有引用。`document.rename_id` 会显式更新引用，`document.delete` 会拒绝存在外部引用的删除；
较低层的集合移除不会级联修改引用。

部分 XML 值保留各自来源中的词法形式。历史字段 `Represent.attribute_id` 会将
`Charge` 之类的符号属性名读取为字符串，将数字旧值读取为整数；符号名称不会被规范化。
行高、矩形和椭圆样式、增强立体化学分组支持整数和[具名枚举](#绘图字段的-python-类型)。
`AngularSize` 保留整数读值，也支持有限小数。实际箭头和兼容图形的角度可能不同。
[实验 03](experiment-03.md)还记录了两种扩展。标记 `plasmidmarker` 可以包含 `arrow`，
`group` 可以直接包含连接两个片段的 `b`。水分子对照中的 `Display2="DottedHydrogen"`
对应 `BondDisplay.DOTTED_HYDROGEN`。这个显示字段不会改变键级。

`Node.bond_ordering` 和 `Bond.bond_circular_ordering` 的非零位置解析为 `Bond`，零位置解析为
`None`，保留元组中的位置顺序。零值仅在这两个字段中表示空位。普通文档引用
仍可指向对象 ID `0`；反向引用查询、重命名、删除和 ID 分配都会正常处理这些引用。

Text `<s>` 文本片段以 `.content` 暴露字符数据，以类型化字段暴露格式属性。只读不会重写
DOM，所以原始内容和 CDATA 表示得以保留。替换 `.content` 会修改该片段的字符数据；若其
含子节点则拒绝修改，以免删除不透明混合内容。其他片段的未知属性和格式不变。
`Text.plain_text` 为便利起见拼接后代文本片段。

`spectrum.data` 暴露 `spectrum` 元素直接拥有的词法字符数据：元素的 `.text` 加直接子节点
的 tails。嵌套于 `objecttag`、`annotation` 或其他子元素中的文本不属于 spectrum 数据；注释、
处理指令文本和未展开实体引用不作为样本解释。设置 `.data` 会修改这些直接字符数据，同时
保留子对象及顺序，并清空旧的子节点尾随文本。`spectrum.samples` 将空白分隔的有限数值
读成元组。创建时可以传 `data=(400, 0.2, 500, 0.5)`，也可以直接修改 `samples`。
[探针文件](../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml)中的四个值
分别对应四个采样点。其他格式可继续通过 `data` 读写，访问不符合约定的 `samples` 会触发
`CodecError`。两种读法都不会展开或抓取外部实体。

Curve 的规范 DTD 拼法是 `ArrowheadType`、`ArrowheadHead`、`ArrowheadTail`。SDK 的大小写
变体 `ArrowHeadType`、`ArrowHeadHead`、`ArrowHeadTail` 作为别名接受。读取和修改会保留输入
中已有的拼法；如果同一字段的两种拼法同时出现，类型化读取和验证会报告冲突，不会静默
丢弃其中之一。

序列化使用保留的完整 `lxml` 树，可保留 XML 结构、文档级处理指令/注释、CDATA 边界、内部
DTD/实体引用和未知内容，但不是逐字节还原：libxml2 可能规范化引号、声明细节及词法形式。
通过 `raw_element` 的修改仍保留在序列化树中，并会被验证看到，但会绕过类型检查和索引同步。
直接修改树结构、标签、ID 或引用属性后，先调用 `document.reindex()`，再读取集合、按 ID 查找、
解析引用或继续编辑。如果标签变化导致模型类型改变，请重新获取对象。重建索引会保留分配器此前观察到的 ID；若某 ID 在两次重建之间通过原始
修改加入又删除，分配器无法跟踪它。

`document.validate()` 报告已知字段/值错误、必需字段、文档级及表内重复 ID、类型化对象和资源引用、
已知父子约束、子元素数量，以及已知直接子元素对完整有序 DTD 内容树的匹配情况。每条发现都带有 `category`（`schema`、`structure`、`references`、`resources` 或
`document`）和 `severity`（`error`、`warning` 或 `info`）；验证不会修复树。子元素最小数量由验证报告，
不由修改操作强制，因此移除必需子元素后可以得到一个中间无效树，之后再修复。如果生成元素位于未建模的父封装元素下，验证
会给出 warning，而不武断地认定源 XML 路由非法。内容匹配会忽略未声明扩展元素、命名空间扩展、注释和处理指令，
以保留不透明内容；重要直接文本作为 `#PCDATA` 参与匹配。它不是完整 XML DTD 验证、化学验证或应用互操作保证。

规范定义基于固定 Revvity DTD 和存档 CambridgeSoft SDK 文档。[59 份来源文件](chemdraw-corpus.md)
包括两个固定版本的 RDKit 样例、11 份贡献者导出、7 份 Skydive 采集文件和 39 份通过 Windows 应用接口创建的原件。
其中 58 份通过了两种保存重开检查。`mol1` 的原子数不变，但标签重叠，另存后出现了 H 查询标签。
对照实验见[实验 02](experiment-02.md)。

[样式表读取器](stylesheets.md)可以读取二进制 `.cds` 的文档默认值。当前尚不支持导入一般的 `.cdx` 绘图或写回 `.cds`。
创建分子和反应时可选装 RDKit，核心包不依赖 RDKit。保守 ID、引用、混合内容和资源链接
边界详见 [ADR 0001](adr/0001-conservative-reference-and-content-boundaries.md)。

## 创建程序与导出

新建文档和画布导出的 CDXML 在根节点的 `CreationProgram` 中记录 `CDXML-OM` 和当前包版本。
从 `.cds` 或 CDXML 模板新建画布时，画布只继承样式。模板的作者和创建程序不会传到新图。

打开已有文档时，按用途选择入口。

| 用途 | 创建程序标记 |
| --- | --- |
| 用 `Canvas.from_file`、`from_string` 或 `from_document` 打开并导出 | 若原有 `CreationProgram` 为空，填入当前程序。若已有其他程序或版本，则保留它，将当前程序写入 `ModificationProgram`。源文档不变。 |
| 用 `CDXMLDocument.from_file` 或 `from_string` 做保真往返 | `to_string()` 和 `to_file()` 保留现有元数据。要主动记录本次编辑，可在写出前调用 `doc.mark_generator()`，也可先用 `doc.copy()` 创建副本。 |
| 导出 SVG | 在 `<metadata>` 中写入 `dc:creator` 和 `xmp:CreatorTool`。不添加可见文字，也不复制 CDXML 作者信息。 |

标记中不写时间戳、用户名或本机路径。连续导出同一份绘图会得到相同结果。
在 ChemDraw 25.5.0.5789 中另存 CDXML 时，ChemDraw 会将 `CreationProgram` 改为自己的名称和版本。
字段含义见 [CDX 文档对象](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/Document.htm)。

## 绘图字段的 Python 类型

文档的 `chain_angle` 和文档、键上的 `bond_spacing` 现在返回 `float`，缺失时返回 `None`。
CDXML 里的角度和百分比可带小数，二进制文件里的整数缩放由 `.cds` 读取器处理。

更新后，下面 22 个原先按字符串读写的属性名在 54 个所属对象字段上使用了具体类型。
这些可选属性缺失时仍返回 `None`。旧 CDXML 可以直接打开。Python 代码请使用
`arrow.arrowhead_width = 250`、`region.region_start = 0` 或 `image.png = path.read_bytes()`。

| 读取类型 | Python 字段 |
| --- | --- |
| `float` | `alpha`、`bgalpha`、`fade_percent`、`arrowhead_center_size`、`arrowhead_width`、`arrow_shaft_spacing`、`arrow_equilibrium_ratio`、`neck_width`、`enzyme_receptor_size`、`ring_radius`、`region_offset`、`marker_offset` |
| `int` | `rxn_autonumber_start`、`residue_wrap_count`、`atom_id`、`external_connection_num`、`number_base_pairs`、`region_start`、`region_end` |
| `bool` | `rxn_autonumber_conditions` |
| `bytes` | `png`、`mac_print_info` |

数值使用文件中的单位。例如 `ring_radius` 的每 65,536 个单位对应 1 点。
`atom_id` 是单独的数字标签，文档对象查找仍使用 `id`。PNG 和 Mac 打印信息在 XML
中用十六进制字节对保存，写入时使用大写。OM 不解压或执行这些字节。
旧的文本片段 `TextRun.alpha` 已经是浮点数，其接口保持不变。

`Arrow.arrow_source` 和 `Arrow.arrow_target` 现在读写同一文档中的对象引用。
例如可直接将一个 `Bond` 赋给 `arrow.arrow_target`，更改目标编号时引用会同步更新。
`Text.word_wrap_width` 与下表的三种行高字段也支持小数，保留原有整数和枚举值。

下列字段接受整数编码或指定的 `StrEnum` 成员。赋值时可写
`graphic.rectangle_type = RectangleStyle.FILLED`，创建时可写
`page.graphics.create(rectangle_type=RectangleStyle.FILLED)`。末列是 XML 中的值。
在这两个 Python 接口中直接传入这些字符串会引发 `MutationError`。

| Python 字段 | 枚举 | XML 取值 |
| --- | --- | --- |
| `line_height`、`label_line_height` | `LineHeightMode.AUTO` | `"auto"` |
| `caption_line_height` | `LineHeightMode` | `"auto"`、`"variable"` |
| `enhanced_stereo_type` | `EnhancedStereoGroup` | `"Absolute"`、`"And"`、`"Or"` |
| `rectangle_type` | `RectangleStyle` | `"Plain"`、`"Filled"`、`"RoundEdge"`、`"Dashed"`、`"RoundEdge Dashed"`、`"Shadow Bold"`、`"RoundEdge Shaded"` 等 |
| `oval_type` | `OvalStyle` | `""`、`"Circle"`、`"Filled"`、`"Shaded"`、`"Circle Filled"`、`"Circle Shaded"` |

`OvalType=""` 读成 `OvalStyle.EMPTY`，缺失时返回 `None`。两者在布尔判断中都为假。
请用 `value is None` 判断缺失。

`CDXMLRoot.show_prime_labels` 来自 ChemDraw 文件，缺失时返回 `None`。
`PlasmidMarker.positioning_type` 和 `positioning_offset` 分别使用 `PositioningType` 和
`Point2D`。`ObjectTag`、`Marker` 和 `PlasmidMarker` 仍按 `TagType` 解释 `value`，
可通过只读的 `numeric_value` 取得数值。例如 `"025"` 用于显示时保留前导零，参与绘图计算时取 25。

`node.is_explicit(Node.element)` 可以区分默认的 6 和显式写入的 6。
对属性而言，空字符串也算存在。对文本而言，至少要有一个字符。该检查识别别名，
无须解析引用。只读访问不会重写原始数字或未知扩展。无法解码的已知属性仍随原文保留，
读取该字段时抛出 `CodecError`。给字段赋错类型会触发 `MutationError`，原值保持不变。
`font.charset` 的 `"2"` 与 `"iso-8859-1"` 均为编码标识，`ChemPropMolWt` 等属性保存
显示文案，这些开放文本字段继续使用 `str`。

## 分子着色区域

ChemDraw 在[图 S27](chemdraw-corpus.md#大型反应能量图)中写入 `ColoredMolecularArea`，
固定 DTD 使用 `coloredmoleculararea`。两种标签在 `MODEL_REGISTRY` 中指向同一个模型，
都能通过 `fragment.colored_molecular_areas` 访问。其他大小写组合和带命名空间的同名标签保持原样。

`area.basis_objects` 按原顺序返回 `BasisObjects` 引用的对象，
`area.bgcolor_resource` 返回填充颜色。修改键 ID 时，`doc.rename_id()` 会同步更新对应的引用。
着色区域仍在引用某条键时，`doc.delete()` 会拒绝删除该键。

**用 ChemDraw 打开旧文件前**，可先调用 `doc.normalize_chemdraw_tags()`，
再用 `doc.to_file("for-chemdraw.cdxml")` 另存副本。该方法在内存中将全小写的区域标签
改为 `ColoredMolecularArea`，返回改动的标签数。普通读写和字段编辑保留已有标签的拼写。
新建区域使用 `ColoredMolecularArea`。若下游工具严格按固定 DTD 校验 XML，需留意这一差异。

## 应用观察记录

| ChemDraw 原图 · B01 | CDXML-OM SVG |
| --- | --- |
| ![原图中指向 OH 的实心楔形键](../../tests/fixtures/svg/reference/B01.png) | ![渲染出的指向 OH 的实心楔形键](../assets/render/B01.svg) |

看 B01 时，先检查楔形键的宽端是否靠近 OH。要确认保存后构型仍然正确，还要[读回立体化学信息](stereochemistry.md)。

[样例复验](../../examples/render_samples/README.zh-CN.md)时，D04 九点曲线在 100% 缩放下显示平滑，
未再出现 “vector too long”。D06 只有空框，D07 显示折线和刻度。这一组只检查了显示。
另存重开的测试还发现，ChemDraw 会把部分文字改写为原子、调整反应角色、合并多个 XML 页面，
并在全部十个扩展探针中丢弃检测标记。具体输入和影响见[实验记录](experiment-01.md)。
