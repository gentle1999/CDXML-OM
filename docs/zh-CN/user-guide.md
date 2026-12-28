# 编辑类型化 CDXML 字段

[English](../user-guide.md) | 简体中文

要检查具体属性、追踪引用或诊断文件，请使用 `CDXMLDocument`。文档保留 XML 组件，
对已知标签提供类型化的 Python 对象。几何接口使用点（pt）。
按厘米或毫米绘图、调整组合或从化学格式创建对象时，见[逻辑画布](canvas.md)和 [RDKit 输入](chemistry.md)。

前几段示例使用仓库里的[编辑前后对照样例](../../examples/render_samples/01_before_after.cdxml)，请从仓库根目录按顺序运行。
后文还会介绍怎么校验文档和访问原始 XML。

![样例文件原有的 BEFORE 和 AFTER 两个片段，右侧多一个氧原子并含一条双键。](../assets/render/01_before_after.svg)

两个片段原本就在同一页。接下来的代码会移动左图的第一个碳原子。

## 打开文档

将本地路径传给 `from_file()`。如果已有原始 XML 字节，传给 `from_string()`，以便 XML 解析器读取编码声明和 BOM：

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_file("examples/render_samples/01_before_after.cdxml")
# 或：document = CDXMLDocument.from_string(xml_bytes)
```

如果输入已经是 Python 字符串，`from_string(text)` 会按 UTF-8 解析，并修正 XML 声明中过时的编码标签。
这些方法只接受本地输入；不会获取 URL 或外部实体。字节编码、DTD 行为和保留细节见
[XML 保真与编码](xml-fidelity.md)。

## 浏览对象

![节点的 p 字段映射到节点集合中第一个对象的 Point2D，再修改其横坐标。](../assets/guide/zh/field.svg)

父对象的子集合会随编辑更新。`find()` 返回按 XML 顺序排列的列表，查询生成模型时只为匹配的元素创建对象。
`get()` 通过文档 ID 查找对象，还可以检查它是否属于指定类型。

```python
from cdxml_om import Bond, Node

page = document.pages[0]
fragment = page.fragments[0]
nodes = fragment.nodes.all()
carbon = document.get(Node, 6)
assert carbon is nodes[0] and carbon.element == 6
all_bonds = document.find(Bond)
```

找不到对应文档 ID 时，查找返回 `None`。重复的文档 ID 会引发歧义错误，不会任意选择一个元素。Font ID
限于 FontTable，不属于文档对象 ID。作用域和查找细节见[兼容性说明](compatibility.md)。

## 编辑字段

要在画布上移动原子或指定变换锚点，见[组合和移动图形](geometry.md)。
这里要核对的是输入文件中的 `p` 字段。给类型化属性赋值时，模型会校验坐标，并保留无关属性。

```python
carbon.position = (140, 276)
assert document.validate().is_valid
document.to_file("shifted.cdxml")
```

读取坐标时会得到 `Point2D`。`raw_attributes` 返回所有 XML 属性的只读快照，包括尚无类型化字段的属性。
字段名称和特殊拼写见[公共 API 命名指南](api-naming.md)。

### 切换到画布继续编辑

`from_document` 会创建独立副本。下面只给画布副本加一条标注，原文档和刚保存的
`shifted.cdxml` 保持不变。从两个入口[对照 SVG](svg.md)时，请对齐画幅、留白和严格模式。

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_document(document, unit="mm")
board.pages[0].text("Edited copy", at=(12, 15))
drawing = board.layout()
drawing.save("annotated.cdxml")
drawing.save("annotated.svg")
copy = drawing.to_document()
assert "Edited copy" in copy.to_string()
assert "Edited copy" not in document.to_string()
assert drawing.to_svg() == copy.to_svg(frame="page", padding=0, strict=True)
```

## 编辑文档中的集合

画新结构时，可以在[画布上放置原子并连键](geometry.md)，也可以[导入分子或反应](chemistry.md)。
要维护具体的 XML 记录，使用所属父对象的集合。例如 `page.texts` 属于某张页面，
`document.texts` 则用于跨页浏览。

### 批量创建

`create_many()` 接受一组字段映射，按顺序返回新对象。给已有片段添加两条不显示在图上的注释，
检查所属片段和 ID 查找结果。第二批故意重复使用编号，验证整批失败后文档仍与调用前一致。

```python
from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.creation import AnnotationValues

document = CDXMLDocument.from_string(
    '<CDXML><page><fragment id="5"><n id="6" p="10 20"/></fragment></page></CDXML>'
)
fragment = document.pages[0].fragments[0]
rows: list[AnnotationValues] = [
    {"keyword": "source", "content": "experiment"},
    {"keyword": "review", "content": "pending"},
]
source, review = fragment.annotations.create_many(rows)
assert source.parent is review.parent is fragment
assert document.get(review.id) is review

before = document.to_string()
try:
    fragment.annotations.create_many([{"keyword": "extra"}, {"id": source.id}])
except MutationError:
    assert document.to_string() == before
else:
    raise AssertionError("Duplicate ID accepted")
assert document.validate().is_valid
```

每次收到一条记录，`create_many()` 就复制该映射和字段里的列表。生成器可以复用同一份字典、坐标列表或引用列表，
每条记录保留当时的值。列表里的节点等对象仍指向原文档。读完输入后，方法检查字段、引用和父对象的 DTD 顺序。
显式 ID 优先，省略 ID 的记录自动取得空闲编号。
同一批对象会连续插入同一处。若无法保留既有节点顺序或必须改写混合文本，操作会失败。
每批独立提交。若第二批失败，第一批已经创建的对象仍然保留。

mypy 和 Pyright 能检查 `create()` 的关键字和 `create_many()` 的记录，包括 `Bond` 必填的 `begin` 和 `end`。
直接传入字典字面量即可。单独准备列表时，可从 `cdxml_om.creation` 导入 `NodeValues`、`BondValues` 等类型。
数值范围、ID 冲突、文档归属和 XML 顺序由运行时检查。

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

`TextRun.font_id` 和 `TextRun.color` 分别存放字体 ID 和颜色索引。通过 `font_resource` 和
`color_resource` 可以直接读写对应资源。节点使用 `label_font_resource` 和 `color_resource`。
如果资源缺失、无效或有歧义，读取会抛出 `ResourceResolutionError`，可通过 `reason` 区分原因。

`document.fonts` 和 `document.colors` 返回元组快照。以下示例为标签设置字体和颜色，
随后更换字体 ID、移动色行、删除未使用的蓝色。每步操作后，标签仍然引用原来的字体和颜色。

```python
from cdxml_om import BuiltinColor, CDXMLDocument, Color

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

document.rename_font_id(font, 7)
assert run.font_id == 7 and run.font_resource is font

blue = document.get_or_create_color(0.0, 0.0, 1.0)
assert isinstance(color, Color) and isinstance(blue, Color)
assert run.color == 4
document.move_color(color, 5)
assert run.color == 5 and run.color_resource is color
document.delete_resource(blue)
assert run.color == 4 and run.color_resource is color
assert document.validate().is_valid
```

内建索引 0 和 1 分别表示黑色和白色。没有 `ColorTable` 时，索引 2 和 3 分别表示白色和黑色。
`get_or_create_color()` 为自定义颜色建表时，会先写入这两行。若文档已经引用索引 2 或 3，
直接调用 `create_color_table()` 或 `root.color_tables.create()` 也会补入白、黑两行。
已有白色或黑色行精确匹配时，优先返回该行。带有额外属性或子元素的资源会单独保留。

自动分配字体 ID 时会跳过仍被引用的缺失编号。颜色按位置编号，无法跳号。
如果追加一行会让原本悬空的颜色引用意外指向它，创建会失败。请先修正相应的数字引用。

**移动色行时使用 CDXML 索引。** `document.colors[0]` 对应索引 2。示例中的自定义色从 4 移到 5，
删除前面的蓝色后又回到 4。调色板顺序变化时，`move_color()` 和 `delete_resource()` 会同步调整
已知的显式颜色引用。`rename_font_id()` 只更新字体表内的 ID 和对应引用，文档对象可以使用相同的数字。

直接给 `font.id` 赋值也会同步已知的字体引用。`delete_resource()` 会拒绝删除仍有引用的行或表中最后一行。
若行内的扩展含有已建模对象，来自行外的对象引用也会阻止删除。未知属性中的数字保持原样。
底层集合的 `remove()` 会跳过引用保护，可能使文本指向其他资源。

## 处理反应

要画反应，见[反应输入](chemistry.md)。核对已有反应时，查看 `ReactionStep` 的
`reactants`、`products` 和 `arrows`。这份[样例](../../examples/render_samples/02_reaction_and_resources.cdxml)
包含一个反应步骤。在仓库根目录运行下例，对照解析后的对象和文件中的 ID。

```python
from cdxml_om import CDXMLDocument, ReactionStep

document = CDXMLDocument.from_file("examples/render_samples/02_reaction_and_resources.cdxml")
(step,) = document.find(ReactionStep)
assert tuple(item.id for item in step.reactants) == step.raw_reference_ids("reactants")
assert tuple(item.id for item in step.products) == step.raw_reference_ids("products")
assert step.arrows[0].id == 9
```

修改参与物时传入同一文档内的对象。模型先编码完整的引用列表，再一次性更新 XML。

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

用 `item.raw_attributes` 只读查看当前坐标和扩展属性。需要直接修改 XML 时，
可通过 `item.raw_element` 或 `document.tree` 获取可写句柄。文档会先同步原树，
已有句柄也能看到后续的 OM 编辑。下面给原子加一个扩展属性。

```python
node.raw_element.set("VendorAttribute", "kept")
node.document.reindex()
```

直接修改 XML 后，先调用 `document.reindex()` 重建索引、恢复[按需布局](layout.md)，再读取集合、解析引用或继续编辑。
改动标签后，如果对应的模型类型变了，请重新获取该对象。通过类型化接口编辑时，库会自动更新索引。

`document.validate()` 检查投影后的 XML，不会替调用方刷新索引。详见[兼容性说明](compatibility.md)。

## 保留保证

CDXML 适配器把几何变更投影到原有 XML 结构。无关类型化编辑不会丢失未知标签、属性、注释、处理指令、CDATA 区段、命名空间和子项顺序。
保证范围是结构保留并尽量保守地保留词法内容；输出与原始字节并不完全相同。已测试编码和精确边界见
[XML 保真](xml-fidelity.md)。
