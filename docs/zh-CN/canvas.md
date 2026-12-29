# 在画布上绘图

[English](../canvas.md) | 简体中文

用 `from cdxml_om.canvas import Canvas` 导入画布。指定能级或组合的位置后，
布局引擎会计算线段、标签和附属对象在 CDXML 中的具体坐标。

| 调用 | 得到什么 |
| --- | --- |
| `Canvas()` | 空画布，先调用 `add_page` 添加页面。 |
| `Canvas.from_file("drawing.cdxml")` | 可编辑的原有页面，保留原排版和底层文档。 |
| `Canvas.from_file("journal.cds")` | 应用了[样式表](stylesheets.md)的空画布。 |
| `Canvas.from_stylesheet("figure.cdxml")` | 只复用绘图默认值，页面和图形都不复制。 |
| `Canvas.from_document(doc)` | [类型化文档](user-guide.md)的独立副本，包含待处理的修改。 |

上述入口默认以厘米为单位。要切换单位，可指定 `unit="mm"`、`"in"` 或 `"pt"`。
新建页面和导入页面使用同一套编辑操作。[分子和反应创建接口](chemistry.md)按需加载 RDKit。
新建的结构、反应和序列默认[自动整理](cleanup.md)。编辑导入文件时，用 `layout()` 或 `save()` 保留原文档中的扩展。
`rebuild()` 只用恢复出来的逻辑对象在空白文档中重建。

## 从三个能级开始

按顺序运行本页示例。第一段创建一张 12 cm × 6 cm 的页面，画出三个能级并连接它们。
过渡态标注相对能级中心向上偏移 0.25 cm。移动过渡态时，两条斜线和标注一起跟随。

```python
from cdxml_om.canvas import Canvas

canvas = Canvas()
page = canvas.add_page(width=12, height=6)
profile = page.energy_profile(width=1.2)

start = profile.level(at=(1.5, 4))
ts = profile.level(at=(6, 1.5), color="blue")
end = profile.level(at=(10.5, 4.5))
profile.path(start, ts, end, color="blue")
label = ts.text("22.4", at=(0, -0.25), align="center", bold=True, color="blue")

ts.move_to((6.5, 1.5))
assert label.page_position == (6.5, 1.25)
drawing = canvas.layout()
drawing.save("profile.cdxml")
drawing.save("profile.svg")
```

`profile.path(a, b, c)` 从前一条能级的局部右端连接到下一条的局部左端。
传给多条路径的同一个能级只画一次。后添加的路径在交叉处从上方经过。
能级的 `at` 决定图上的位置，文字可以显示能量值。程序不会根据数值推断图上的纵坐标。

## 重新打开并继续编辑

用刚才保存的文件演示。`find` 按逻辑类型查找对象，包含组合中的成员和还没有分配原生编号的新对象。
它只读取逻辑层，不会触发布局。

```python
from cdxml_om.canvas import EnergyProfile, Text

reopened = Canvas.from_file("profile.cdxml", unit="mm")
(profile_copy,) = reopened.find(EnergyProfile)
transition = profile_copy.paths[0].levels[1]
(energy,) = transition.children
assert isinstance(energy, Text) and energy.value == "22.4"

transition.translate(5, 0)
energy.value = "22.6"
edited = reopened.layout()
assert reopened.last_layout.pages == (1,)
assert reopened.last_layout.controls == 2
edited.save("edited.cdxml")
edited.save("edited.svg")
```

| 首次保存 · 横坐标 65 mm | 重开后编辑 · 横坐标 70 mm |
| --- | --- |
| ![两条蓝线连到标有 22.4 的能级](../assets/guide/peak-65.svg) | ![能级和两侧连线一起右移，标注更新为 22.6](../assets/guide/peak-70.svg) |

- `Canvas.from_string(xml)` 接收字符串或 XML 字节。`Canvas.from_document(doc)` 从当前 OM 的求解结果分支，包含尚未写回 XML 的编辑。两边可继续独立修改。
- `canvas.pages[0]` 是第一页。`page.find(Text)` 和 `group.find(Text)` 限定搜索范围。`text.value` 尽量保留原文字样式，`text.set_text("H", sub("2"), "O")` 可以显式重设文字分段。
- 已知对象编号时，`canvas.get(编号)` 返回对应的逻辑对象。一个能级的三个节点可以指向同一个对象。`canvas.object_id(item)` 返回主对象的编号，未分配时返回 `None`。
- 外部文件中的独立文字默认保持独立。`level.attach(label)` 可以将同一页面或同一组内的自由文字附到能级上。附着时页面位置保持不变，之后文字跟随能级变换。

新建和导入的图形都可以先预览再编辑。以从画布新建的分子为例，把氮改成碳后，即使中间调用过
`to_svg()`，碳仍按隐式碳绘制。导入的分子如果原来带有显式元素标签，修改时会保留这份标签。
新画图元按绘制命令的先后叠放，`level.attach()` 保留原文字的层序。

修改 `text.value` 时，适配器会匹配原有分段，包括直接使用 Unicode 和使用 Symbol 字体的文字。
可以只改数值，让两侧文字继续使用原字体和样式。清空带扩展属性的分段时，原分段会留在文档中。
若编辑需要删除无法识别的嵌套内容，求解会失败。恢复原样或只修改其他分段后即可重试。

## 用可复用组件创建绘图

`Canvas.part` 通过模型种类、子组件和 Python 字段名创建不可变组件。字体传入字体族名，
颜色传入名称或十六进制色值。点、边框和路径元组使用当前画布单位，标量设置保留模型单位，
例如线宽使用磅。用 `PartKey` 关联同页的目标，允许先建键、后建原子。

```python
from cdxml_om.canvas import Canvas, PartKey

board = Canvas(unit="pt")
a, b = PartKey(), PartKey()
chain = board.part(
    "fragment",
    board.part("bond", begin=a, end=b, color="#155860"),
    board.part("node", key=a, position=(12, 30)),
    board.part("node", key=b, position=(48, 12)),
)
sheet = board.add_page(width=64, height=42, parts=[chain], settings={"header": "A"})
assert sheet.parts == (chain,)
assert board.rebuild().to_svg(strict=True)
```

同一组组件可复用于另一页，编号会重新分配。可在同一页上继续添加可编辑句柄。
如果需要用常规 Canvas 工具编辑 `sheet.parts` 中的内容，可以用
`Canvas.from_string(board.to_cdxml())` 重开结果。
[独立示例](../../examples/chemdraw_samples/draw.py)演示了[本机样例](chemdraw-corpus.md)中的全部 30 类组件。

如需沿用原件的纸张、打印边距、绘图默认值和调色板精度，可调用
`Canvas.from_template(document, unit="pt")`。新画布没有页面、句柄或原件的对象编号。
只需与打印设置无关的绘图样式时可用 `Canvas.from_stylesheet`。
[本机样例回归](chemdraw-corpus.md)同时覆盖从零创建和导入句柄后重建。

## 逻辑坐标和长度

每一页都有自己的原点。左上角是 `(0, 0)`，向右为正 X，向下为正 Y。
页面边界由宽高固定。画到页外的对象仍在文档中，SVG 的页面不会自动变大。

| 输入或读数 | 约定 |
| --- | --- |
| `Canvas()` | 默认 `cm`。也可在创建时使用 `Canvas(unit="mm")`、`"in"` 或 `"pt"`。 |
| 位置、宽高、半径、箭头长度、间距和显式字号 | 使用当前单位。1 in = 2.54 cm = 25.4 mm = 72 pt。未指定字号时使用样式表的图注字号，默认为 10 pt。 |
| `position`、`move_to()`、`translate()` | 在父对象的坐标系中读写。直接放在页面上的对象使用页面坐标。 |
| `page_position` | 对象原点的页面坐标。赋值时会反算父坐标系内的位置。 |
| `to_page(point)`、`from_page(point)` | 在对象的局部坐标与页面坐标之间转换。输入和返回值均使用当前单位。 |
| `rotate(degrees)`、弧线的 `sweep` | 单位为度，顺时针为正。`scale(factor)` 使用正的无量纲倍率。 |
| `raster_size=(宽, 高)` | 目标位图的像素数，供 SVG 输出时调整虚线等设备相关细节。它不参与坐标换算。 |

切换 `canvas.unit` 只改变输入和读数。下例先切成毫米，再把过渡态右移 5 mm。
之前取得的 `drawing` 仍是第一次布局的结果。

```python
from math import isclose

canvas.unit = "mm"
assert page.size == (120, 60)
assert ts.position == (65, 15)
assert isclose(ts.width, 12)
ts.translate(5, 0)
canvas.unit = "cm"
assert ts.position == (7, 1.5)
assert label.page_position == (7, 1.25)
assert drawing.to_cdxml() != canvas.to_cdxml()
```

画布内部统一用厘米表示长度。布局时换成 CDXML 所需的点。底层 OM 的字段和 `obj.geometry` 继续使用点。
打开已有文档时，以有效页面框的左上角作为逻辑原点，写回时加回原偏移。页面框缺失时使用页面宽高，
缺失的宽或高分别按 21 cm 或 29.7 cm 处理。回退尺寸仅供画布使用，不会补写进源文件。
缩写结构中的内部原子拥有独立的局部坐标，移动外层分子时无需改写内部结构。

## 重开后调整线宽和字号

```python
from math import isclose
from cdxml_om.canvas import Canvas, Rectangle, Span, Text

sheet = Canvas(unit="mm")
surface = sheet.add_page(width=120, height=60)
frame = surface.rectangle(at=(8, 5), size=(40, 16), radius=2, filled=True)
frame.stroke_width = 0.25
surface.text("H", Span("2", size_ratio=0.7), "O", at=(55, 15), size=4)

copy = Canvas.from_string(sheet.to_cdxml(), unit="mm")
(box,) = copy.find(Rectangle)
(caption,) = copy.find(Text)
assert box.filled and isclose(box.stroke_width, 0.25)
assert isclose(caption.sizes[1], 2.8)
caption.size = 5
assert all(isclose(size, 5) for size in caption.sizes)
```

直线、圆弧、箭头、阶段分隔线和矩形都用 `stroke_width` 表示局部线宽。布局时再乘以对象和父级的倍率。
矩形的 `filled`、`dashed` 和 `radius` 分别控制填充、虚线和圆角。
CDXML 用线宽的整数百分比保存半径。若没有触及半径上限，换算时的舍入误差最多为线宽的 0.5%。
遇到含义不明的数字样式，画布保留原值。若修改与它不兼容，布局会抛出 `ValueError`，恢复该项后可以重试。

`Text.sizes` 按当前单位返回各段文字的局部字号。`Span` 的 `size_ratio` 默认为 1。
替换字符时，保留段沿用原来的字号。给 `Text.size` 赋值会统一整段字号，即使指定的值恰好等于首段字号。
导入的段落还可以有独立的默认值 `label_size_cm` 和 `caption_size_cm`。缩放只改变可见文字的实际字号，保留这两个默认值。

创建原子时，也可以指定标签基线相对于原子的偏移和字号。下面沿用上例的毫米画布。

```python
graph = surface.molecule(at=(30, 38))
oxygen = graph.atom("O", at=(0, 0), label_offset=(2, 1), label_size=3.5)
graph.rotate(30)
graph.scale(1.2)
assert isclose(oxygen.label_sizes[0], 3.5)
```

标签偏移随分子缩放，方向始终与页面坐标轴一致。新建和导入的原子都可以用 `label_offset` 和 `label_sizes`
读取局部偏移与字号。自动定位时偏移为 `None`，自动标注的字号元组可以为空。

## 局部原点、组合和锚点

| 对象 | 定位点 |
| --- | --- |
| `group`、`molecule`、`energy_profile` | 局部原点，初始位置由 `at` 给出。增删内容不会根据包围框重置原点。 |
| `level`、`equilibrium_arrow` | 新建时以两个端点的中点为原点。导入两臂不等长的能级时保留原中心锚点。长度指两端控制点之间的距离。 |
| `atom`、`text` | 原子中心、第一行文字基线上的对齐点。`align` 可取 `left`、`center`、`right`。 |
| `rectangle` | 未旋转时的左上角。`size` 给出局部宽和高。 |
| `line`、`arc`、`arrow`、`stage_divider` | 起点。反应阶段分隔线从起点向下延伸。 |

组合变换先缩放局部点，再顺时针旋转，最后加上对象在父坐标系中的位置。
父对象按同样的顺序逐级转换，直到页面。旋转和缩放默认以对象的局部原点为锚点，
传入 `origin=(x, y)` 时，锚点坐标属于父坐标系。
画布会按最终倍率换算局部笔宽。完整的固定锚点示例见[组合和移动图形](geometry.md)。

```python
group = page.group(at=(3, 3))
arrow = group.equilibrium_arrow(at=(1, 0), length=1.6)
arrow.label("25 °C", side="above", gap=0.2)
group.rotate(90)
group.scale(1.5, origin=(3, 3))
assert arrow.position == (1, 0)
assert arrow.page_position == (3, 4.5)

arrow.page_position = (3, 3.75)
x, y = group.from_page((3, 3.75))
assert isclose(x, 0.5) and isclose(y, 0, abs_tol=1e-12)
assert group.to_page(arrow.position) == arrow.page_position
```

`arrow.label()` 默认按页面方向放置水平文字，`side` 可取 `above`、`below`、`left`、`right`。
间距按测得的外框计算，同一侧的多条标注依次向外排列。
用 `arrow.label("cat.", at=(0.1, -0.3))` 将基线固定在箭头局部坐标系里，文字会随箭头旋转。
手动定位时不能再指定非零 `gap`。能级上的 `level.text()` 使用能级自己的局部坐标。

## 预览并提交一组编辑

![能级横坐标从 60 移至 65 mm，事务内先预览。提交保留 65，回滚恢复 60。](../assets/guide/zh/transaction.svg)

图示将 [README 的编辑](../../README.zh-CN.md)放入一笔事务，单位为毫米。下方代码使用自己的起点和单位。

把需要一起生效的操作放在 `with board.transaction()` 内。下面先移动能级和标注，
查看预览后再调整能级宽度。退出时两次修改合并为一个版本。第二次试移后调用
`rollback()`，原来的 `level` 仍指向同一个能级。

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=7)
profile = page.energy_profile(width=1)
level = profile.level(at=(3, 4))
level.text("TS", at=(0, -0.4))
before = board.layout()

with board.transaction() as tx:
    level.translate(1, -0.5)
    preview = tx.flush()
    assert preview.to_svg() != before.to_svg()
    assert board.last_layout.revision == before.revision
    level.width = 1.5
    with board.begin_nested() as trial:
        level.width = 2
        assert trial.flush().to_svg() != preview.to_svg()
        trial.rollback()
    assert level.width == 1.5

assert board.last_layout.revision == before.revision + 1
assert level.position == (4, 3.5)

tx = board.begin()
level.translate(2, 0)
tx.flush()
tx.rollback()
assert level.position == (4, 3.5)
```

| 操作 | 结果 |
| --- | --- |
| `board.transaction()` | 进入 `with` 时开始。正常退出时提交，有异常传出时回滚。 |
| `board.begin()` | 立即开始。用返回的 `tx` 或画布本身调用 `flush()`、`commit()` 和 `rollback()`。 |
| `board.begin_nested()` | 在活动事务内立即建立保存点。`trial.commit()` 把改动留给父层，`trial.rollback()` 只撤销本层。 |
| `tx.flush()` 或 `board.layout()` | 求解待处理的编辑，返回稳定的 `Drawing`。事务中可反复预览，尚未提交的版本不会改变 `last_layout`。 |
| `tx.commit()` | 求解剩余页面，一次发布整笔编辑。 |
| `tx.rollback()` | 恢复开始时的单位、对象、父子关系、引用和待处理编辑。事务内新增的组件退出画布，后续操作请重新创建。 |

在事务中可以直接读取刚修改的逻辑位置和文字。`flush()` 求出当前结果，后续编辑仍以逻辑输入为准。
例如，先移动能级并预览，再改宽度，与一次提交这两项编辑使用相同的能级位置。
旧的 `Drawing` 和已经返回的预览在提交或回滚之后仍可读取。`save()` 会立即写文件。
如果文件只能包含已经接受的结果，请在提交后保存。

同一份 `Drawing` 重复导出的结果稳定。若把相同的编辑分成不同次数的预览，
中间步骤会影响资源入表的顺序，分步旋转或缩放也可能让 CDXML 坐标的浮点末位不同。
比较两条编辑路径时，可以直接核对逻辑坐标和引用目标，再用相同的取景范围和尺寸对照绘图。

同一画布一次只允许一个写入者。事务由开启它的线程和 asyncio 任务持有。
其他线程或任务访问活动画布、逻辑对象或预先保存的编辑方法时会收到 `RuntimeError`。
需要交给其他读者时，传递 `Drawing`。需要独立编辑时，使用 `Canvas.from_document(board.to_document())`。
`board.in_transaction` 和 `tx.active` 可以查看状态。

`flush()` 或提交求解失败时，事务结束并恢复开始时的状态。在 `with` 内提前提交或回滚后，
请退出该代码块再读写画布。使用 `begin()` 时，结束后可以立即开始下一笔编辑。
[原生文档](layout.md#原生文档事务)也提供这组操作。

### 什么时候可以使用对象编号

- `board.object_id(item)` 查询主编号。尚未生成原生对象时可能返回 `None`，查询本身不会请求布局或分配编号。
- 在同一笔事务内，先预览第二页，再向第一页插入对象，已返回的主编号仍指向原对象。
  `board.get(number)` 也能通过有明确逻辑地址的部件编号找到所属对象，例如能级半段和分子键。
  这一保证覆盖仍存在且可识别的部件。要连续编辑同一对象，直接保留它的逻辑句柄。
- 回滚后，草稿中新分配的编号可以复用。独立重建、删除后重建和另一份文档有各自的编号空间。
  请在对应的版本中解释 SVG 的 `data-cdxml-id`。

对照 ChemDraw 另存的文件或独立重建的结果时，来源 ID 变化且图形一致，绘图对照通过。
[比较工具](../../tools/svg_compare/__init__.py)只忽略 SVG 分组上的 `data-cdxml-id`。
要检查对象关系，请同时核对引用实际指向的对象。重复编号和失效引用依旧由 `doc.validate()` 报告。

## 布局与导出

`canvas.layout()` 返回当前版本的 `Drawing`。后续编辑不会改变这份结果。
重复导出时复用已求解的 OM。对同一端点连续赋值 100 次，布局只接收最终值。
`canvas.last_layout` 记录最近一次发布的版本、页号、逻辑控制量数和新增绑定数。
显式事务只汇总最终保留的求解步骤涉及的页号。在已有图上试移、预览再复位，若没有其他改动，原版本保持不变。
一个控制量再次编辑后可再计一次，单纯重放已计入的输入不会重复计数。
新增绑定按保留下来的结果计数。这些统计描述输入范围，测量次数和运行时间需要另行检查。
一个控制量可影响多个节点、文字和边框。例如修改标题字号需要重新测量这段文字，
移动能级还会更新端点、连接线和已附着的标注。整页 SVG 仍要输出本页所有可见图元。
若要核实哪些图元实际重算，见 [S31 回归测试](../../tests/roundtrip/test_canvas_feng_s31.py)。

| 操作 | 范围 |
| --- | --- |
| `canvas.to_svg(page=2)`、`canvas.save("figure.svg", page=2)` | 求解第二页和它依赖的其他页控制量，页号从 1 开始。无关编辑继续保留。 |
| `canvas.layout()`、`canvas.to_cdxml()`、`canvas.save("figure.cdxml")` | 求解所有待处理页面。未开启事务时，失败会保留上次有效结果和当前输入，修正后可重试。 |
| `canvas.rebuild()` | 只用当前的逻辑对象在空白 OM 中重建所有页面。待处理的编辑仍可交给 `layout()`，最近一次布局统计保持不变。 |
| `canvas.to_document()`、`drawing.to_document()` | 返回独立的可编辑 OM。修改副本不改变画布。 |
| `drawing.to_svg()`、`drawing.to_cdxml()` | 从同一份已求解结果导出，忽略画布后续编辑。 |

可通过 `page.units.changes` 检查待处理的输入。`pending(page)` 给出本页已绑定对象尚未提交的改动快照，
`outstanding(page)` 给出下一次布局还需要处理的改动。两者都是只读映射。草稿中已求解的改动仍可回滚。

未开启显式事务时，`layout()` 和画布导出会在请求成功后发布所需的布局。
例如输出路径无效时，页面的改动和上次发布的版本都保留，可以更正路径后重试。
连续两次成功导出可以形成两个提交版本。
中间结果使用过的资源、局部变换标记、对象编号和坐标的小数写法可能保留下来。
如果中间版本仅供预览，请使用事务。比较两种编辑顺序时应同时核对几何、引用和图形。
未编辑源文件的往返保真度见 [XML 保真度](xml-fidelity.md)。

默认 SVG 使用固定页面范围。与 OM 的默认输出对照时使用 `frame="auto", padding=2, strict=False`。
`padding` 是 SVG 导出时的留白，单位为 pt。默认 `strict=True` 遇到未支持的绘制特性会报告错误。
详见 [SVG 导出](svg.md)。

## 文件能保留哪些编辑关系

需要在原文件上继续编辑时，用 `layout()`，保留范围见[原生文档的保真规则](xml-fidelity.md)。
要核对逻辑对象能否独立重建图形，用 `rebuild()`。下面两条路径都能读到刚刚提交给画布的位移。

```python
from cdxml_om import Point2D
from cdxml_om.canvas import Canvas

board = Canvas.from_string(
    '<CDXML><page id="1" BoundingBox="0 0 200 120">'
    '<t id="9" p="12 24" Vendor="keep"><s>TS</s></t>'
    "</page></CDXML>",
    unit="pt",
)
board.get(9).translate(6, 3)
fresh = board.rebuild()
saved = board.layout()

for drawing in (fresh, saved):
    label = drawing.to_document().pages[0].texts[0]
    assert label.position == Point2D(18, 27)
assert 'Vendor="keep"' in saved.to_cdxml()
assert 'Vendor="keep"' not in fresh.to_cdxml()
```

重建后，对象编号、资源索引和数值拼写可能变化。已知组件和连接关系可以重新生成，包括共享端点、附属文字、
隐藏的替代图元和表格单元格。未知扩展、未使用的资源行和文件历史可能省略。排查残缺文档或保留第三方数据时，请使用原文件。

能确定形状和连接关系时，适配器会还原能级、分子、箭头和文字等对象。其他可定位图元可以用 `Component` 表示，
其中的部件和坐标都有类型。页面设置、未定位的站点和附属部件可以保留在重建的图中，部分没有独立的操作手柄。
可用的变换取决于图元本身。表格和质粒图都可以平移和等比缩放。表格只能按 90° 的整数倍旋转，质粒图的碱基对原点固定，不支持旋转。

画布用非打印的 `annotation` 元素保存原生字段不能唯一表达的关系，关键字以 `cdxml-om.` 开头。
其中包含组合的局部原点、缩放倍率、分子或势能图的身份、路径分段、文字样式和标注归属。
例如一条六碳链即使恰好画成两段相连的粗线，重开后仍是分子。实际图形位置由原生字段决定。

`level-start` 标记决定旋转后哪一端仍是能级起点。若只有片段标为势能图，程序按页面坐标
从左到右判断缺少标记的起点。两端横坐标相同时取上端。调整 XML 中键的排列顺序不会改变路径方向。
首次需要固定方向的编辑会补全起点标记。

在 OM 上使用 `doc.rename_id()` 时，能级标注和显式随动标记的引用随目标更新。
文件中若有这两类标记引用的目标缺失，新对象自动分配编号时会跳过它们引用的编号。
单纯打开文件不会增加标记。若其他程序移除这些信息、重排连接或更改标注所引用的编号，
重开时可能只能恢复普通图形或独立文字。原来的输入单位由调用方在打开时指定。

### 让图元跟随同页对象

对导入的通用图元调用 `Component.follow(driver)`，可以保留当前相对位置。
移动、旋转或缩放驱动对象时，随动对象会一起变换。下面的椭圆在保存和重开后仍跟随原子。

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_string(
    '<CDXML><page id="1" BoundingBox="0 0 120 80">'
    '<fragment id="2"><n id="3" p="10 10"/></fragment>'
    '<graphic id="4" GraphicType="Oval" BoundingBox="20 10 30 20"/>'
    "</page></CDXML>",
    unit="pt",
)
with board.transaction():
    board.get(4).follow(board.get(3))
    board.get(3).translate(5, 2)

again = Canvas.from_string(board.to_cdxml(), unit="pt")
again.get(3).translate(1, 1)
x, y = again.get(4).page_position
assert abs(x - 31) < 1e-8 and abs(y - 18) < 1e-8
```

手动关系保存在非打印的 `cdxml-om.follow` 标记中。已有的原生电荷关系沿用 CDXML 原有的表示。
驱动对象必须位于同一页。不能形成环，也不能直接换掉已有驱动。原生文档会保留无法解析的标记，
重开画布时跳过缺失目标、重复标记和循环关系。外部工具如果删除标记，图形仍在，手动随动关系会丢失。

原生 OM 的手势按提交当时的关系移动随动项。只改一个放置控制量时，随动项跟随锚点位移。
例如移动键尾时，键头和只依赖键头的标记仍在原处。
参见[跨入口随动回归](../../tests/unit/integrity/native/test_follow_geometry.py)。

## 完整验收图

![从空白页重绘 S31，三条不同颜色的路径共用反应物和产物能级。](../assets/FigS31.svg)

根据 [Feng 等人的补充图 S31](../../examples/feng_s31/README.md) 用画布 API 重绘。© 2026 原作者，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

[重绘脚本](../../examples/feng_s31/draw.py) 从空白画布重画 Feng 等人的图 S31，包含 11 个能级、3 条选择性路径、反应物、产物、5 组配合物和文字标注。
脚本只导入标准库和画布 API，参考文件只在验收时读取。原图的自由能数值与排版位置分别录入，分子坐标相对各自的局部原点给出。

```bash
python examples/feng_s31/draw.py
python examples/feng_s31/edit.py
python -m pytest -q tests/unit/canvas/test_editing_contracts.py
python -m pytest -q tests/unit/canvas tests/roundtrip/test_canvas_feng_s31.py tests/roundtrip/test_canvas_import.py
```

也可以用脚本中的 `draw_on(page)` 直接在已有文档的指定页面上绘图。先将 `canvas.unit` 设为 `"cm"`。
[追加页面示例](../../examples/feng_s31/README.md)演示如何在原始 S27 后面新建一页绘制 S31。

[编辑脚本](../../examples/feng_s31/edit.py)读入原始 S31，将蓝色路径的中间能级连同“3.2”和“2-Kα”向右移动 2.54 mm。
加 `--source build/feng-s31/FigS31.cdxml` 可以对重绘文件执行同一操作。编辑结果使用 `.edited` 文件名，不覆盖原文件。

在仓库根目录运行，默认输出到 `build/feng-s31/`。
`FigS31.cdxml` 可用 OM 编辑。`FigS31.svg` 按原图 5512 × 3484 像素的 600 dpi 画幅校准。
`FigS31.vector.svg` 使用同样的物理尺寸，省略目标像素网格的修正。
[验收说明](../../examples/feng_s31/README.md)列出原图授权、离线对照命令和结果边界。
