# 兼容性与内容保留

[English](../compatibility.md) | 简体中文

解析器接受本地文件、Unicode 字符串和 XML 字节串，并由 libxml2 处理声明的编码。解析会
禁用外部实体解析、DTD 加载和网络访问。内部 DTD 声明和未展开实体引用保留在树中。根标签
不是精确的 `CDXML` 或 XML 格式错误时会抛出 `ParseError`；已知字段的错误值和未解析引用
会延后到类型化访问或显式验证时处理。

已知 XML 标签按精确名称（含命名空间）匹配。生成运行时覆盖固定 DTD 的全部 53 个声明，
包括类型化 `CDXMLRoot`；手写的 `CDXMLDocument` 仍是文档级 facade。父级集合支持类型化
创建/移除。文档级 `.groups`、`.texts`、`.graphics`、`.arrows` 和 `.reaction_schemes` 集合用于导航；
`.schemes` 仍是 `document.reaction_schemes` 的兼容别名；创建必须通过有效父集合进行。另有 20 个 SDK 文档记录但 DTD 未声明的 XML 属性，以及 3 个
大小写变体 Curve 属性，作为独立扩展集处理。未知标签和属性仍可通过通用 `CDXMLElement`
wrapper 导航。

对象 ID 查找仅包括 `document` 作用域对象。重复文档 ID 会使查找和引用解析失败，不会任选
一个目标。`document.get(id)` 和 `document.references_to(obj)` 使用持久索引；类型化 ID/引用
修改以及类型化子对象创建/移除会同步更新索引。Font ID 限于各自的 FontTable，不会由
`document.get(Font, id)` 查找；Color 行和
TextRun 的 ID 作用域为 `none`。根 FontTable/ColorTable ID、Font ID 及未知标签的 `id` 不
会视作文档级 ID。类型化分配器会保留加载或重建索引时观察到的文档 ID/原始引用 ID，以及
类型化修改产生的 ID，并维持其生命周期内单调分配；每次分配不会重新扫描整个树。Font 局部
ID 在每个表内单独分配和验证。

字体和颜色链接具有由模式生成的解析属性，同时保留原始整数/索引字段。例如，
`TextRun.font_id` 仍是整数，`TextRun.font_resource` 则通过 FontTable 局部 ID 在唯一根
FontTable 中解析。缺失、重复或存在歧义的表项会抛出 `ResourceResolutionError`；文档对象查找
不会包含字体 ID。`TextRun.color_resource` 等颜色属性会将索引 0 和 1 解析为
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
完全位于被删子树内的引用会随子树一起消失。由于字体和颜色资源链接属于不同作用域，安全删除目前
仅接受文档级对象；在能够检查资源引用前，字体/颜色资源及其表的删除会被拒绝。较低层的集合移除
和原始 XML 编辑仍是约束较少的逃生口。

ReactionStep 的 `reactants`、`products` 和 `arrows` 使用空白分隔的文档 ID 数组，类型化值
是通用 `CDXMLElement` wrapper 元组。目标可以是任意已建模文档对象，包括旧格式中以
`<graphic>` 表示的箭头。目标悬空或有歧义时仍可检查原始 ID。重新赋值会在修改 XML 前验证
所有引用。`document.rename_id` 会显式更新引用，`document.delete` 会拒绝存在外部引用的删除；
较低层的集合移除不会级联修改引用。

部分 XML 值保留各自来源中的词法形式。历史字段 `Represent.attribute_id` 会将
`Charge` 之类的符号属性名读取为字符串，将数字旧值读取为整数；符号名称不会被规范化。
`LineHeight`、`LabelLineHeight` 和 `CaptionLineHeight` 接受整数或精确字符串 `"auto"`，对象模型和
序列化 XML 都会保留这个字符串。`Bond.bond_circular_ordering` 中非零位置会解析为 `Bond`，零位置会
解析为 `None`，并保留元组中的原始位置顺序。零值仅在 `BondCircularOrdering` 中表示空位。普通文档引用
仍可指向对象 ID `0`；反向引用查询、重命名、删除和 ID 分配都会正常处理这些引用。

Text `<s>` 文本片段以 `.content` 暴露字符数据，以类型化字段暴露格式属性。只读不会重写
DOM，所以原始内容和 CDATA 表示得以保留。替换 `.content` 会修改该片段的字符数据；若其
含子节点则拒绝修改，以免删除不透明混合内容。其他片段的未知属性和格式不变。
`Text.plain_text` 为便利起见拼接后代文本片段。

`spectrum.data` 暴露 `spectrum` 元素直接拥有的词法字符数据：元素的 `.text` 加直接子节点
的 tails。嵌套于 `objecttag`、`annotation` 或其他子元素中的文本不属于 spectrum 数据；注释、
处理指令文本和未展开实体引用不作为样本解释。设置 `.data` 会修改这些直接字符数据，同时
保留子 wrapper 及顺序（并清空旧的子节点尾随文本）。存档 SDK 说明 CDXML 将光谱数据放入
PCDATA，但固定来源没有确定数字样本的分隔符/编码。该 API 是词法文本接口，不是光谱解析器，
也不会解析或抓取实体。

Curve 的规范 DTD 拼法是 `ArrowheadType`、`ArrowheadHead`、`ArrowheadTail`。SDK 的大小写
变体 `ArrowHeadType`、`ArrowHeadHead`、`ArrowHeadTail` 作为别名接受。读取和修改会保留输入
中已有的拼法；如果同一字段的两种拼法同时出现，类型化读取和验证会报告冲突，不会静默
丢弃其中之一。

序列化使用保留的完整 `lxml` 树，可保留 XML 结构、文档级处理指令/注释、CDATA 边界、内部
DTD/实体引用和未知内容，但不是逐字节还原：libxml2 可能规范化引号、声明细节及词法形式。
通过 `raw_element` 的修改仍保留在序列化树中，并会被验证看到，但会绕过类型检查和索引同步。
通过原始 XML 修改树结构、文档 ID 或引用属性后，应在索引查找、引用解析或反向引用查询前调用
`document.reindex()`。重建索引会保留分配器此前观察到的 ID；若某 ID 在两次重建之间通过原始
修改加入又删除，分配器无法跟踪它。

`document.validate()` 报告已知字段/值错误、必需字段、文档级及表内重复 ID、类型化对象和资源引用、
已知父子约束、子元素数量，以及已知直接子元素对完整有序 DTD 内容树的匹配情况。每条发现都带有 `category`（`schema`、`structure`、`references`、`resources` 或
`document`）和 `severity`（`error`、`warning` 或 `info`）；验证不会修复树。子元素最小数量由验证报告，
不由修改操作强制，因此移除必需子元素后可以得到一个中间无效树，之后再修复。如果生成元素位于未建模的父封装元素下，验证
会给出 warning，而不武断地认定源 XML 路由非法。内容匹配会忽略未声明扩展元素、命名空间扩展、注释和处理指令，
以保留不透明内容；重要直接文本作为 `#PCDATA` 参与匹配。它不是完整 XML DTD 验证、化学验证或应用互操作保证。

规范定义基于固定 Revvity DTD 和存档 CambridgeSoft SDK 文档。目前仓库中的语料有 13 个文件：两个
未修改的 RDKit 仓库样例，其嵌入元数据标记为 ChemDraw 6.0.1；以及 11 个贡献者报告称在 Windows
ChemDraw 25.5.0.5789 中创建的未修改导出文件。清单分别记录了它们的来源和再分发依据。
嵌入的应用元数据和贡献者报告都不是独立的 ChemDraw 验证；这 13 个文件的应用重新打开状态均为
`not-verified`。自动化解析和往返测试不会改变这一状态。下一节的应用观察对应另一组渲染样例文件。
运行时不支持二进制 CDX，也不包含化学适配器。核心包不依赖 RDKit。保守 ID、引用、混合内容和资源链接
边界详见 [ADR 0001](adr/0001-conservative-reference-and-content-boundaries.md)。

## 应用观察记录

用户报告称，除曲线探针外的六个当前文件在 Windows ChemDraw Professional 25.5.0.5789 中正常打开并渲染。
较早的两点 2D+3D 曲线载荷（SHA-256
`abb94c07688e56763deb6a73e57bccc69cc6f60d69758f9b54b60525ef39d28c`）出现 “vector too long”；之后曲线探针
已用有来源依据的 2D 候选重新生成，仍待复验。未提供截图或可独立复现的应用产物。文件哈希和来源说明见
[样例说明](../../examples/render_samples/README.zh-CN.md)。修改后的曲线尚未复验；这些报告不会改变绑定来源证据的
`ChemDrawVerified` 状态。
