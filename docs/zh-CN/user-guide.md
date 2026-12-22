# 用户指南

[English](../user-guide.md) | 简体中文

CDXML-OM 在原始 XML 文档之上提供类型化 Python 包装器。快速开始见
[README 示例](../../README.zh-CN.md)；本指南介绍常见文档操作，并链接到精确的[支持边界](feature-support.md)。

## 打开文档

将本地路径传给 `from_file()`。如果已有原始 XML 字节，传给 `from_string()`，以便 XML 解析器读取编码声明和 BOM：

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_file("drawing.cdxml")
# 或：document = CDXMLDocument.from_string(xml_bytes)
```

如果输入已经是 Python 字符串，`from_string(text)` 会按 UTF-8 解析，并修正 XML 声明中过时的编码标签。
这些方法只接受本地输入；不会获取 URL 或外部实体。字节编码、DTD 行为和保留细节见
[XML 保真与编码](xml-fidelity.md)。

## 浏览对象

父对象集合沿 CDXML 层级返回实时视图。已知父对象时使用这些集合。`find()` 按 XML 顺序扫描文档；
`get()` 使用文档对象 ID 索引，还可以校验预期包装器类型：

```python
from cdxml_om import Bond, Node

page = document.pages[0]
fragment = page.fragments[0]
nodes = fragment.nodes.all()
carbon = document.get(Node, 12)
all_bonds = document.find(Bond)
```

找不到对应文档 ID 时，查找返回 `None`。重复的文档 ID 会引发歧义错误，不会任意选择一个元素。Font ID
限于 FontTable，不属于文档对象 ID。作用域和查找细节见[兼容性说明](compatibility.md)。

## 编辑字段

生成属性会暴露类型化值。赋值时会验证并编码该字段，同时保留原树中的无关 XML 属性：

```python
carbon.charge = -1
carbon.position = (12.5, 8.0)
```

读取坐标时会得到 `Point2D`。`raw_attributes` 返回所有 XML 属性的只读快照，包括尚无类型化字段的属性。
字段名称和特殊拼写见[公共 API 命名指南](api-naming.md)。

## 创建对象

通过对应 XML 关系的父对象集合创建。插入前会检查必填字段。新文档对象会分配文档作用域 ID；引用字段接受
同一文档中的包装器：

```python
page = document.pages.create()
fragment = page.fragments.create()
carbon = fragment.nodes.create(element=6, position=(0.0, 0.0))
oxygen = fragment.nodes.create(element=8, position=(10.0, 0.0))
bond = fragment.bonds.create(begin=carbon, end=oxygen, order=1)
```

只有父作用域集合提供 `create()`。`document.find()` 等文档级集合用于导航；创建时要使用对象的父集合。创建操作会在
插入子元素前验证全部字段，因此失败时 XML 保持不变。父对象存在已知 DTD 内容模型时，`create()` 会选择合法插入位置，并保留现有节点和未知节点的原位置。
如果已有已识别子元素的顺序已使合法插入不可能，或插入会迫使其重写混合文本，则会引发 `MutationError`，不会移动现有内容。

## 安全维护 ID 和引用

通过常规赋值无法修改文档作用域的 `id` 属性：`node.id = 9` 会引发
`MutationError`。使用 `document.rename_id()` 校验新的唯一 ID，并将所有已知且可解析的入站单值或列表引用作为一次原子编辑重写：

```python
from cdxml_om import CDXMLDocument, Node

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="6"/>'
    '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
    "</fragment></page></CDXML>"
)
node = document.get(Node, 3)
assert node is not None
document.rename_id(node, 9)
assert document.get(Node, 9) is node
```

目标必须是此文档中当前有效且已挂接的包装器，并具有有效的文档作用域 ID。重复 ID 和此前已保留的 ID 都会被拒绝。
XML 修改前会先准备所有引用值，因此重命名失败时文档保持不变。传入 `update_references=False` 是显式的不安全选择：只改 ID，旧入站引用值会悬空。

`document.references_to(node)` 返回带有 `source`、`property_id` 和 `target_id` 的索引化 `ObjectReference` 记录。默认情况下，安全删除会拒绝仍有外部引用的对象，并以结构化形式报告这些引用：

```python
from cdxml_om import CDXMLDocument, Node, ObjectDeletionError

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="6"/>'
    '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
    "</fragment></page></CDXML>"
)
node = document.get(Node, 3)
assert node is not None
try:
    document.delete(node)
except ObjectDeletionError as error:
    print(error.target_id)
    for reference in error.references:
        print(reference.source, reference.property_id, reference.target_id)
```

当前 `document.delete(target, on_reference="error")` 适用于已挂接的文档作用域对象。它只检查指向目标子树内已建模文档对象的已知且可解析的外部引用；完全位于被删除子树内部的引用会随子树一起移除。未建模 XML 和格式错误但看似引用的值无法自动解释或保护，不过验证会报告已知引用字段中无法解析的值。较低层的 `collection.remove(obj)` 仍是未经引用检查的分离操作。它会保留后续混合文本，但不会保护入站引用。

## 编辑富文本

CDXML 文本由 `Text` 对象和实时 `runs` 集合表示。每个 `TextRun` 有 `content` 值及格式字段。`Text.plain_text`
会拼接后代 run 文本，便于显示：

```python
text = page.texts[0]
text.runs[0].content = "Updated label"
print(text.plain_text)
```

run 没有子节点时可以替换内容。如果其中包含嵌套或不透明 XML，setter 会拒绝修改，以免删除这些内容。未修改的 run、格式和
位置会保留在原树中。

## 字体和颜色

`TextRun.font_id` 和 `TextRun.color` 等原始值仍然可用。解析后的同级属性 `font_resource` 和 `color_resource`
用于读取或设置对应根表资源。节点也提供 `label_font_resource` 和 `label_color_resource`。资源 ID 和颜色索引具有各自的表作用域；
无法解析、无效或有歧义的值会引发独立于文档对象引用错误的 `ResourceResolutionError`。

`document.fonts` 和 `document.colors` 返回元组快照。辅助方法会复用完全匹配的普通表行；找不到时再创建：

```python
from cdxml_om import BuiltinColor, CDXMLDocument

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><t id="2"><s>Label</s></t></page></CDXML>'
)
run = document.texts[0].runs[0]

white = document.get_or_create_color(1.0, 1.0, 1.0)
assert white is BuiltinColor.WHITE
assert document.color_table is None

font = document.get_or_create_font("Arial")
color = document.get_or_create_color(0.25, 0.5, 0.75)
run.font_resource = font
run.color_resource = color
assert run.font_id == font.id
assert run.font_resource is font
assert run.color_resource is color
```

内建索引 0 和 1 分别表示黑色和白色。没有 `ColorTable` 时，原始索引 2 和 3 也分别解析为白色和黑色。需要新建表来保存自定义颜色时，
CDXML-OM 会先创建默认白色和黑色行，再追加请求的颜色。若存在完全匹配的白色/黑色表行，会优先返回该行；带有不透明额外 XML 的行不会参与去重。

## 处理反应

反应方案和步骤集合依赖父集合创建。`ReactionStep` 的 `reactants`、`products` 和 `arrows` 在原始文档 ID 可解析时会暴露
包装器元组。赋值时传入同一文档中的包装器；整个引用列表会先编码，再一次性更新 XML：

```python
scheme = page.reaction_schemes.create()
step = scheme.reaction_steps.create()
product_fragment = page.fragments.create()
step.reactants = (fragment,)
step.products = (product_fragment,)

raw_reactant_ids = step.raw_reference_ids("reactants")
```

引用悬空或有歧义时，仍可读取原始 ID。API 不推断化学反应角色，也不判断被引用片段在化学上是否合适；
`document.validate()` 会报告已知 schema、结构、引用和资源问题，以及已建模的子项内容约束。精确引用字段见[特性支持指南](feature-support.md)。

## 验证

验证会返回报告，不会修复或改写文档：

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><fragment id="2"><n id="3" Element="invalid"/></fragment></page></CDXML>'
)
report = document.validate()
if not report.is_valid:
    for issue in report.errors:
        subject = issue.element.xml_tag if issue.element is not None else issue.property_id
        print(issue.category, issue.severity, issue.code, subject, issue.message)
```

每个问题都带有类别（`schema`、`structure`、`references`、`resources` 或 `document`）和严重程度（`error`、`warning` 或 `info`）。
`report.errors`、`report.warnings` 和 `report.infos` 分别提供过滤视图；错误项决定 `is_valid`。报告覆盖已知字段 codec、必填值、ID 作用域、
类型化引用、资源、父子规则、基数，以及已识别直接子元素和重要文本的已知 DTD 内容模型。已知但未由来源内容模型声明的子元素也会参与检查。
未知扩展元素会保留原位，但不会作为元素 token 参与判断；它们周围重要的直接文本和尾部文本仍会按父内容模型检查。这不等同于完整 DTD
文法验证、化学验证，也不保证 ChemDraw 会接受或渲染文件。依赖兼容性声明前，请查看
[特性支持](feature-support.md)和
[ChemDraw 语料证据指南](chemdraw-corpus.md)。

## 使用原始 XML

每个包装器都提供 `raw_element`，文档提供完整的 `lxml` 树 `document.tree`。尚未纳入 schema 的扩展属性或 XML 可通过此接口处理：

```python
node.raw_element.set("VendorAttribute", "kept")
```

原始编辑会绕过类型化验证及 ID/引用索引的增量更新。原始修改树结构、文档 ID 或引用属性后，在使用索引查找、引用解析或反向查询前调用
`document.reindex()`。类型化字段和集合创建会同步索引。已建模内容优先使用类型化修改。

常规删除请使用上文所述的安全 `document.delete()`。原始修改树结构、ID 或引用后，必须调用 `document.reindex()`，再进行索引查找、引用解析或反向引用查询。
当前引用和修改语义见[兼容性说明](compatibility.md)。

## 保留保证

保留的 `lxml` 树是序列化来源。无关类型化编辑不会丢失未知标签、属性、注释、处理指令、CDATA 区段、命名空间和子项顺序。
保证范围是结构保留并尽量保守地保留词法内容；输出与原始字节并不完全相同。已测试编码和精确边界见
[XML 保真](xml-fidelity.md)。
