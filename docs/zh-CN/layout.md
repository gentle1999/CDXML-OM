# 编辑后的布局求解

[English](../layout.md) | 简体中文

[画布](canvas.md)按对象的局部坐标记录编辑。布局引擎把变化的控制量映射到类型化 OM 字段，
并更新依赖它们的位置。导出 SVG 时求解所选页和它需要的依赖，导出 CDXML 时求解全部待处理页面。
[事务](canvas.md#预览并提交一组编辑)内的预览在提交前只对本次事务可见。
`canvas.last_layout` 描述最近一次已发布的结果。即使只更新一个控制量，导出时仍要写出所请求的全部图形。

要重新选取分子投影、重排反应式或让残基序列重新换行，请用[整理命令](cleanup.md)。
修改一个标签或移动端点不会触发这类重绘。

直接编辑原生 OM 时，`doc.auto_layout` 默认开启。移动原子后，编辑会保存在对象模型（OM）中。
读取 `text.position` 或 `fragment.bounding_box` 可以查看跟着变化的标签和边界。
先保存 CDXML 或先[渲染 SVG](svg.md)，结果相同。未编辑的文档保留原排版。

在画布上指定锚点并调整多个对象，见[组合和移动图形](geometry.md)。下表说明类型化文档如何处理这些变化。

![移动能级后更新标注与连线，再求解原生坐标，从同一快照导出 CDXML 和 SVG。](../assets/guide/zh/layout.svg)

## 何时计算布局

| 操作 | 发生的变化 |
| --- | --- |
| 设置位置、移动分组或调整线宽 | 文档按顺序记录类型化的输入。`doc.layout_pending` 表示是否还有待求解的编辑。 |
| 按 ID 查找对象、沿引用访问对象或读取刚指定的线宽 | 这些信息可以直接读取。 |
| 读取原子位置等控制量 | 布局沿所选对象、容器和引用关系求解。同页其他独立片段的操作可以继续等待。 |
| 调用 `resolve_page()` 或单独导出一页 SVG | 求解这张图纸、内部单元格及有关联的页面。无关页面的操作可以继续等待。 |
| 修改键的颜色 | 颜色立即生效，待处理的移动可以继续等待。修改文字颜色时，可能需要刷新对应标签的字形缓存。 |
| 保存 CDXML 或校验文档 | 求解文档内所有剩余的编辑。 |
| 调整组合关系、修改引用或资源索引、同步化学标签文字 | 编辑器先求出此前的几何状态，再在同一事务内对比新旧关系。 |
| 调用 `doc.clear_geometry_cache()` | 清除实际坐标、页面几何、快照和 XML 输出副本。已经提交的编辑和待求解的操作都保留。 |

`doc.geometry_version` 记录几何编辑和会话内定位依据的变化。
首次设置相对位置可以固定导入分组的原点。
重设原点或丢弃已有坐标轴也会改变版本号。读取局部或页面坐标、导出或清空缓存不会改变它。

布局先去掉重复选择，再查找写入所需控制量的操作。例如读取原子的绘图位置时，
独立的三维坐标赋值可以继续等待。一次移动若同时修改这两组坐标，就要合并两边的依赖。
即使箭头带共同外框，读取一个显式端点时也可以让另一端继续等待。
测量外框时，布局按顺序处理依赖并复用已取得的端点值。若端点由原生有向框表示，则可能需要读取框的角点。
`doc.layout_pending` 可查看是否还有待求解的操作。

多选中心取决于每个成员当前的外框。改字号后立刻执行 `selection.position = selection.position`，
会沿字号、字形和文字外框的依赖取值，所选文字保持原位。把 `GraphicType` 从线改成矩形后，
`item.geometry.head` 会立即返回 `None`，即使保留的 XML 里仍有旧的端点属性。

在已有页面几何缓存时，局部编辑沿依赖更新相应图元。修改一个表格单元中的标题时，
其他单元可以继续使用原来的测量结果。修改原子标签还可能影响邻键的裁切。
首次读取、修改全局资源或改变连接关系可能需要重新构建更大的范围。
完整输出 SVG 需要访问整页的可见图元，缓存则让未变化的图元免于重新测量。

求解失败时，被拒绝的操作回滚。若仍有独立编辑生效，布局会分配新的版本，先前创建的 `Layout`
也能读到最新位置。相关测试见[控制量读取](../../tests/unit/geometry/test_demand.py)
和[读取顺序与回滚](../../tests/unit/geometry/test_publication.py)。

独立分组可以继承平移、旋转和等比缩放。例如指定旋转中心后，旋转一组只有普通碳碳键的片段，
读取一个原子只需换算这个点，无需遍历同组成员。自动确定旋转中心、保持标签正立或调整共同外框时，
还需要测量相关轮廓。首次测量可能需要建立整页分子连接图。遇到可能溢出的数值，布局会在提交前检查实际投影。

连续同向平移一个独立分组时，布局可以合并操作。若锚点、旋转后的坐标轴或标注位置会影响结果，
布局会保留必要的中间步骤。相对位置按这一步执行时的父级坐标系换算。

缩放比例无效、表格旋转角度不受支持等输入错误会在调用时报告。
未显式开启事务时，求解失败只撤销与失败操作相互依赖的修改。即使整页读取同时选中了其他操作，
独立的修改仍会按原有顺序保留。若多处编辑必须同时生效，请显式开启事务。

每个[几何绑定](../../src/cdxml_om/geometry/coordinates/bindings.py)声明字段可能由谁改变。
组件可以按上下文收窄范围。读取仅允许直接赋值的字段时，可以取最新的排队输入。
坐标还可能被手势改变，此时需查找对应端点或父级变换。读取派生外框时还要考虑排版结果。
例如没有自定义裁切框的外层纸张可以独立改宽度，表格单元格仍要考虑所属表格的变化。
参见[页面读取测试](../../tests/unit/integrity/native/test_sheet_reads.py)。

同一父组中，部分成员可能已经保存局部坐标系，其他成员的原点要靠几何范围推算。
如果多个动作共用一个推算原点，布局按编辑顺序换算并保存相关标记。
新增或删除兄弟项时，布局会保留存续成员已确立的局部原点。独立分支的首次测量可以只访问本组。
[混合坐标系测试](../../tests/unit/integrity/origins/test_mixed_frames.py)覆盖交错读取、结构变化、回滚和跨组引用。

### 原生文档事务

在 `with doc.transaction()` 中预览移动和改号的结果。第一次调用 `rollback()` 撤销两项操作，
保留原子的对象身份。第二次正常退出，提交位移。原生坐标以 pt 为单位。

```python
from cdxml_om import CDXMLDocument, Node, Point2D

doc = CDXMLDocument.from_string(
    '<CDXML><page><fragment><n id="7" p="10 20"/></fragment></page></CDXML>'
)
atom = doc.get(Node, 7)
assert atom is not None
original = doc.to_string()

with doc.transaction() as tx:
    atom.geometry.translate(5, 2)
    doc.rename_id(atom, 9)
    tx.flush()
    assert doc.get(9) is atom
    assert atom.position == Point2D(15, 22)
    tx.rollback()

assert doc.get(7) is atom and doc.get(9) is None
assert doc.to_string() == original

with doc.transaction():
    atom.geometry.translate(5, 2)
assert not doc.layout_pending
assert atom.position == Point2D(15, 22)
```

`doc.begin()` 立即开启事务，返回的 `tx` 和文档都提供 `flush()`、`commit()`、`rollback()`。
`doc.in_transaction` 和 `tx.active` 表示事务是否开启。`doc.flush()` 求解所有待处理操作，返回 `None`。
可以按需读取单个坐标，也可以用 `doc.to_string()`、`doc.to_svg()` 或 `doc.copy()` 查看当前结果。
`doc.geometry_version` 是几何缓存的版本号。事务内编辑也会改变它，回滚会恢复原值。

活动事务中可用 `with doc.begin_nested() as trial:` 建立保存点。
`trial.nested` 和 `doc.in_nested_transaction` 标记子层。只有最内层能提交或回滚。
正常退出子层时改动留在父层，无需强制求解。子层异常退出或 `trial.rollback()` 时回到该层的入口。
若手动事务的持有者已经退出，用 `doc.rollback()` 丢弃遗留事务。

最外层提交会求出全部剩余操作，也包括开启事务前已排队的编辑。读取某个坐标只需处理相关依赖。
例如，先移动两处互不相关的节点，查看其中一个端点后，另一处仍可能处于待处理状态。
`layout_pending` 可以因此变化。读取结果不应改变后续手势采用的控制量、父级坐标系或交叉关系。

正常退出时提交，异常传出时回滚。显式 `flush()` 失败会自动回滚。若读取坐标或导出触发的求解失败，
即使捕获了异常，仍需回滚这笔事务。强行提交会再次报错并回滚。开始前已有的待处理操作会恢复。
已写入磁盘的文件和独立副本不受回滚影响。

同一文档只支持一个活动事务，由开启它的线程和 asyncio 任务独占。
其他线程或任务不能通过预先取得的对象、集合或编号分配器访问这笔事务。
若在 `with` 中提前提交或回滚，请先离开代码块。需要交给另一位编辑者时使用 `doc.copy()`。
事务内不能取得可写 XML、执行 `reindex()` 或切换 `auto_layout`。
若已直接操作 XML，请先完成修改并调用 `doc.reindex()`，随后通过类型化接口编辑。
[画布事务](canvas.md#预览并提交一组编辑)还会维护逻辑对象、页面和绘图版本。

### 一次修改会重新计算哪些内容

`last_layout` 统计画布提交的输入数。一个控制量可能影响多个原生对象。
例如改能级宽度时，两个端点一起移动，相关的键随之更新，其他独立能级保留原结果。
此时读取另一页可以让该编辑继续等待。跨页引用只带入所需的输入。
例如，另一页的标注依赖这里的端点时，需要更新影响位置的控制量，同一原子的独立改色仍可等待。

[局部读取测试](../../tests/unit/observation/native/test_native_pending_work.py)检查相交查询的实际开销。
同一版本可以复用尚未提交的轮廓预测。控制量改变后，原来判定为不相交的记录也要失效。
[交错赋值测试](../../tests/unit/observation/native/test_independent_overwrites.py)检查两个独立端点
轮流改动时能否分别合并赋值。

独立且没有显式外框的文字，连续设置同一字号或基线位置可以合并求解。
原子只有一个独立的二维锚点时，连续写入 `atom.geometry.position` 也可以合并。
[位置回归](../../tests/unit/geometry/test_position_replacements.py)检查了连续写入 100 次后只求解一次，
以及中途读取后分两次求解的情况。若还要维护三维坐标、附属标注或外框，布局会保留必要的中间步骤。
多次平移得到的坐标与逐次计算完全一致时，也能合并。
直接读取已存的坐标点可以使用导入时的输入表。首次测量轮廓可能需要建立分子连接图。缓存就绪后，追加一条独立直线只测量新图元。
追加未被使用的色表项不影响已有几何。输出 SVG 仍需绘制所选页，生成独立 XML 快照也可能需要复制整棵树。
[工作量回归](../../tests/unit/canvas/test_projection_costs.py)分别检查求解结果的发布次数和图元测量次数。

[输入测试](../../tests/unit/geometry/test_input_authority.py)单独检查导入与测量的时机。
读取坐标时，求解器沿目标控制量所需的操作和引用查找前序工作。共同锚点、标签或相连端点可能扩大范围。
单独改色时可复用位置测量。输出整份 XML 时需要求出全部待处理的值。

两条键的四个端点相对位置发生变化时，布局会更新交叉引用。共同的分组变换保留已有引用方向、重复项和显式空列表。
即使中途改过键的编号，反向移动仍能恢复原先的引用。
[交叉键测试](../../tests/unit/geometry/test_crossing_hints.py)也覆盖了发布过程中断的情况。

## 移动双键端点

在画布上把双键左端的碳原子向右移动 1 pt。双键缩短 1 pt，按 18% 的间距设置，
两条线之间的距离缩小 0.18 pt，上下边界各向内收 0.09 pt。纸张大小保持不变。
用 `measure_fragment` 分别测量两次布局后的图形范围。

```python
from cdxml_om import BoundingBox
from cdxml_om.canvas import Canvas, StyleSheet
from cdxml_om.geometry import Role, coordinates_of
from cdxml_om.layout import measure_fragment

board = Canvas(unit="pt", stylesheet=StyleSheet(line_width=1.3, bond_spacing=18))
canvas_page = board.add_page(width=200, height=180)
molecule = canvas_page.molecule(at=(110, 120))
left = molecule.atom("C", at=(0, 0))
right = molecule.atom("C", at=(20, 0))
molecule.bond(left, right, order=2)

initial = board.to_document().pages[0].fragments[0]
assert measure_fragment(initial) == BoundingBox(110, 117.55, 130, 122.45)

left.translate(1, 0)
drawing = board.layout()
drawing.save("edited.cdxml")
page = drawing.to_document().pages[0]
fragment = page.fragments[0]
a, b = fragment.nodes
assert measure_fragment(fragment) == BoundingBox(111, 117.64, 130, 122.36)

coords = {c.name: c for c in coordinates_of(a)}
assert coords["position"].role is Role.ANCHOR
assert coords["position"].value == a.position
assert coords["xyz"].value is None
assert Canvas.from_file("edited.cdxml").to_svg() == drawing.to_svg()
```

`measure_fragment(fragment)` 返回已定位的分子边界，`measure_text(text)` 按文字基线估算外框。
两者都只读取 OM，结果为 `BoundingBox`。内容不足以测量时返回 `None`。

## 怎样判断坐标的用途

`coordinates_of(obj)` 返回该对象在读取时的坐标快照。每项给出 Python 字段名 `name`、
用途 `role` 和类型化的值 `value`。未填写的坐标也会列出。编辑后可再次调用它查看新位置。
用 `node.geometry.position = (111, 120)` 设置绘图位置。若只需修改底层的 `p` 字段，
可直接给 `node.position` 赋值。两种编辑都会按 `auto_layout` 设置更新派生坐标。

给键的 `geometry.head` 或 `geometry.tail` 赋值，会分别移动终点或起点原子。
这两个入口和 `atom.geometry.position` 共用原子的位置映射。
原子只有 `xyz` 时，位置查询、键端接触点、选区中心和 SVG 都使用 X 和 Y。
只读查询和绘制保留缺省的 `p`。通过几何编辑器移动原子时会补上 `p`，同时更新 X、Y 并保留 Z。
两套坐标都存在时，移动后保留它们在绘图平面上的原有差值。直接给 `atom.position` 赋值会保留 `xyz` 原值。

| 用途 | 示例 | 排版规则 |
| --- | --- | --- |
| 定位和控制 | 原子锚点、箭头端点、曲线控制点、主副轴、板的四角 | 从这些值计算可见范围。三维控制点投影到绘图平面时保留原始 Z 值。 |
| 相对位置 | 文字基线、跟踪标注的偏移量、表格单元格的 `bounds_in_parent` | 需要跟随的文字一起平移。单元格内的对象使用本页坐标。 |
| 派生边界 | 分子、分组、文档和部分绘图对象的 `bounding_box` | 从内到外更新已有边界。 |
| 控制柄和定位框 | 旧式箭头、括号、椭圆、位图、谱图 | 保留端点方向和定位依据。椭圆可以用一对坐标记录主轴端点和圆心。 |
| 纸张与设置 | `Page.bounding_box`、窗口位置、打印边距 | 自动排版保留这些值。 |

同一字段的用途取决于对象和现有控制点。例如色谱板提供完整四角时，可以从四角和斑点标注
重算外框。只有定位框时，绘图要靠这个框确定板的位置。详见[坐标定义](../../src/cdxml_om/geometry/coordinates/)。

### 变换与约束

在画布上编辑时使用[局部坐标与页面坐标](geometry.md)。对于导入的对象，适配器还要遵循原生格式的限制。

- 单元格原点为 (100, 50) 时，格内 (18, 27) 的原子位于外层页面的 (118, 77)。
  表格平移 (10, −5) 后，原子到达 (128, 72)，格内位置不变。嵌套单元格的原点逐层累加。
- 表格旋转角度须为 90° 的整数倍。光谱和质粒图支持平移和等比缩放。
  请求无法表示的旋转会引发 `MutationError`。
- 自动跟随的 Rf 标注随 TLC 斑点移动，绝对定位的标注可以留在原位。
  需要一起提交或一起撤销的操作可放进同一个[事务](canvas.md)。
- 在原生文档中，`doc.geometry(*items)` 选区的共享顶点只移动一次。
  移动分组时可用 `include_external_vertices=False` 保留组外顶点的位置。
  原生缩放可用 `scale_strokes=True` 明确要求缩放笔宽。参见[组件测试](../../tests/unit/editing/test_component_geometry.py)
  和[变换测试](../../tests/roundtrip/test_geometry_transforms.py)。

## 查看实际绘制位置

继续使用上面的双键。调用 `resolve_page(page)` 可以在导出前查看本页的连接关系和有效坐标。

```python
from cdxml_om.geometry import resolve_page

view = resolve_page(page)
bond = fragment.bonds[0]
assert view.connections[bond] == (a, b)
assert view[bond].container is fragment
assert view[a].anchor == a.position
assert view.bounds == measure_fragment(fragment)
assert not view.issues
```

`view.items` 以 OM 对象为键，未分配 ID 的文字也能查询。坐标以当前页的点为单位。
`view.bounds` 汇总布局使用的内容范围，保留子容器已有的边界和留白。纸张范围见
`page.bounding_box`，导出画幅见 `render_page(page).bounds`。表格子页用 `view.cells[cell]` 单独查询。

- `view[obj].container` 给出汇总边界的直属容器。`frame` 是计算得到的范围，部分文字和键还提供
  用于判断接触的 `ink`。原子、文字等对象提供 `anchor`，箭头可以查询 `head` 和 `tail`。
- `controlled_by` 指明控制位置的对象，`text_source` 和 `tail_source` 分别指明显示文字和尾端的位置来源。
  例如直接给 N49 质粒图的 `position` 字段赋值时，圆环和中央文字按新圆心绘制，它们保存的备用坐标保持原值。
  标记 M1 使用相对定位，布局会同步移动它的文字基线，引线两端随之更新。把 N46 斑点的
  `rf` 改为 0.75 时，`view[text].text` 为 `Rf = 0.75`，`text.plain_text` 仍为 `Rf = 0.59`。
- `connections` 记录能连接的键。两端的标签挤占整段空间时，键可能有连接记录却没有图元。
  读取 `view.issues` 中的 `source` 和 `message` 定位原因。需要完整图形时使用严格渲染。

快照中的数值和映射只读，来源对象仍指向当前 OM。编辑后再次调用 `resolve_page(page)` 查看新位置。
同一页未发生变化时，重复调用会复用快照。局部移动或调整笔宽后，布局可以复用未受影响的分子连接图。
单元格变化时，包含它的外层页面也会更新。单独检查隐藏对象时，其诊断只影响本次查询。
参见[页面测试](../../tests/unit/geometry/test_page.py)和[增量测试](../../tests/unit/geometry/test_incremental.py)。

## 哪些内容跟着改变

| 编辑 | 自动更新 |
| --- | --- |
| 移动 `Node.position` | 平移原子标签和跟随标注，按键的中点和方向放置键标注，更新分子轮廓。自动立体标注按相邻键之间的夹角调整。 |
| 改变键端点、键级、线宽或间距 | 根据键端、平行线和相邻键的连接处重算受影响的分子边界。 |
| 编辑 `TextRun` 的内容、字号、字形或字体引用 | 合并继承样式和不同文字片段，按已有换行、上下标、对齐方式和旋转角度重新测量。 |
| 修改文档默认字号、线宽、键距或字体表中的名称 | 重算依赖这些值的边界，保留对象单独指定的样式。 |
| 移动标注或改变跟随偏移量 | 基线和已有文字框一起移动。修改基线也会同步当前生效的偏移量。 |
| 旋转文字或嵌入图片 | 按旋转后的范围更新外层边界。保留图片旋转前的定位框和嵌入数据。 |
| 移动箭头端点、调整图形轴或曲线控制点 | 重新计算箭头、曲线极值和描边范围，更新已有的派生边界。 |
| 调整表格、色谱板、质粒图、生物图形或谱图 | 根据单元格、斑点、环、轮廓或刻度更新受影响的外框。 |
| 增删节点、键、文字片段和有边界的图形 | 从内到外更新已有的分子、分组和文档边界，同时考虑未移动的同级对象。 |
| 只改颜色 | 保留几何坐标。 |

[编辑对照](../../tests/unit/editing/test_geometry_consistency.py)中，移动 N45 的括号会带动重复标记，
移动 N49 的质粒标注会更新它相对圆心的偏移量。选择 `PositioningType="offset"` 并开启跟随后，
偏移量才生效。首次启用时，第一条文字基线移到指定锚点，其他文字保留相对间距。
父对象移动时，绝对定位或已关闭跟随的标注留在原位。

同时选中图元和所在组的跟随标注时，布局先测量变换后的主体，只计算一次最终偏移量。
如果标注固定，给容器的 `geometry.position` 赋值时会计入固定边界，求解后逐轴检查锚点误差是否在 0.005 点以内。
要让图元移动指定距离，用 `geometry.translate()`。此时整个外框的中心可能只移动一部分距离。

例如在 N46 色谱板中，斑点半径包含一半线宽。修改文档线宽时，使用默认线宽的板会同步调整
自动 Rf 标注的位置。单独指定线宽的板保留原位。将标注切换到绝对定位时，外框会纳入保存的标注位置。

已有边界与重测值之间常有细小差距，例如外侧半个笔宽或坐标舍入。布局分别将四条边的位移
加到已存值上，保留这类差距。较大的手工留白可以容纳新增笔画，内容越过留白时边界向外扩展。
移动整个分组时，原始框也跟着移动。把越界的成员移回组内，可以在新的位置恢复原有留白。手动给边界赋值、关闭自动排版、调用 `reindex()`
或重新打开文件后，以当时的边界为准。

布局计算使用点作为单位，和导出 PNG 的像素尺寸无关。
缺少外框的草稿可以直接绘制，也可以像上例一样保存测量结果。

带 `NeedsClean` 的单字母化学标签可能在同一反应步骤内重新居中。
引擎需要已有的二维坐标，尚不能从分子连接关系生成一套坐标、挪动整条反应路线以避让重叠，
或精确复现所有字体和自定义标注。缺少必要坐标或引用无法解析时，可以继续修复原字段，
本次依赖这些数据的排版可能跳过。

## 同时编辑元素与氢数

`doc.update_atom(node, element=7, num_hydrogens=2)` 一次提交两个字段。`None` 清除显式氢数。
以 B01 的 14637 号原子为例，原来显示 OH，编辑后保存的文字和 SVG 都显示 NH₂。
单独给 `node.element` 和 `node.num_hydrogens` 赋值也会尝试同步，每次赋值单独提交。

- 没有显式文字时，测量和绘制都使用自动生成的元素标签，保存时保留原有结构。
- 对 `NeedsClean="yes"` 的普通元素，只有可见的单段化学文字与旧元素、氢数及电荷匹配时才自动改写。
  自定义文字、混合样式、同位素或不明扩展可能使标签无法安全同步。
- 开启排版时，`update_atom` 对无法安全同步的显式标签抛出 `MutationError`，原子保持原样。
  直接给字段赋值会保留这类文字。关闭排版时，`update_atom` 只更新给定的两个字段。

## 只修改指定字段

设置 `doc.auto_layout = False` 时，文档先把此前的编辑同步到保留的 XML 树。
之后的字段赋值只修改指定字段。重新开启自动排版只影响后续编辑。
几何操作仍可能需要改动多个控制量，例如移动一条键需要移动两端的原子。

只读查看属性可用 `item.raw_attributes`。获取[可写 XML 句柄](xml-fidelity.md)时会同步原树。
直接修改 XML 会绕过自动排版，改完后调用 `doc.reindex()`。

## 验证编辑规则

[109 项回归检查](../../tests/unit/geometry/test_geometry_contract.py)比较编辑过程中插入或省略预览后的结果，
还检查多选定位、同页回滚、隐藏或空容器的外框，以及 S27 和 S31 的裁框留白。
[控制量测试](../../tests/unit/geometry/test_control_dependencies.py)统计一次查询实际执行的命令和投影次数。
这些用例补充了原有的[39 项选择和边界检查](../../tests/unit/geometry/test_selection_constraints.py)。
[17 项编辑契约](../../tests/unit/canvas/test_editing_contracts.py)覆盖多选中心、图形类型切换、
预览前后编辑、分子身份、能级引用和 S27、S31 的局部坐标。
[增量读取](../../tests/unit/geometry/test_dependency_reads.py)、
[操作顺序](../../tests/unit/geometry/test_dependency_publication.py)、
[节点和键](../../tests/unit/geometry/test_reuse_controls.py)及
[嵌套表格](../../tests/unit/geometry/test_reuse_cells.py)测试检查读值和重算范围。
下面与 ChemDraw 对照的 39 组受控编辑使用另一套样例。

## 39 组受控编辑

| B12 · 零编辑 | C12 · 修改键色 |
| --- | --- |
| ![蓝色化学键和红字 Red](../../tests/fixtures/svg/reference/B12.png) | ![化学键变为红色](../../tests/fixtures/svg/reference/C12.png) |

这组 ChemDraw 原图用于检查颜色。前后两张图的图形位置相同，只比较前景区域会漏掉蓝色到红色的变化。

[实验 02](../../tests/fixtures/chemdraw/experiments/02/)中有 31 组移动原子、2 组追加字符、
1 组切换字体、4 组改颜色和 1 组移动图片。每个操作分别从原始文件和 ChemDraw 零编辑另存的 B 版开始。
C 版是 ChemDraw 执行保存和重开后的目标。布局计算只读取编辑中的 OM。对照时按 C 版 PNG 的宽高
渲染，使用与[渲染特性矩阵](svg-coverage.md)相同的前景比较方法。

| 起点 | 关闭自动排版时通过 | 开启后通过 | 超差像素合计，关闭 → 开启 | 开启后的零容差 F1 |
| --- | ---: | ---: | ---: | ---: |
| 原始文件 | 14/39 | 39/39 | 66,667 → 0 | 97.04% |
| B 版另存文件 | 15/39 | 39/39 | 56,026 → 0 | 97.12% |

通过要求整图横纵各 2 像素容差外漏绘和多绘都为零。颜色编辑还要求共同前景的 RGB 各通道差值
均不超过 15。零容差 F1 按该起点所有图的前景像素汇总，反映字形和笔画边缘仍有的差异。
[写盘测试](../../tests/roundtrip/test_layout_edits.py)要求重读后的 SVG 与内存结果完全相同，
再与 C 版 CDXML 核对已有文字的位置和边界，以及分子、分组、文档边界，逐坐标允许 0.02 点误差。
这些结果只覆盖上述操作。新写出的文件尚未逐份交给 ChemDraw 再次打开。

在仓库根目录运行以下命令。`check` 重放编辑并核对[测量记录](../../tests/fixtures/svg/layout.json)
中的哈希和像素数据。对照页可离线打开，省略 C 编号可生成全部 78 次重放。

```bash
python -m pytest -q tests/roundtrip/test_layout_edits.py tests/unit/layout tests/unit/tooling/test_layout_coverage.py
python -m tools.svg_coverage check
python -m tools.svg_coverage compare --layout --controls C06 C10 C42 -o build/layout-examples.html
```

需要重新测量像素时，按[矩阵说明](svg-coverage.md)安装 Playwright 和 Chromium。
先写入新的候选文件，再核对差异。

```bash
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --layout -o build/layout-candidate.json
git diff --no-index tests/fixtures/svg/layout.json build/layout-candidate.json
```

## 496 次向外移动

[移动测试](../../tests/roundtrip/test_layout_movements.py)从 31 份 B 版文件分别选取左、上、右、下
最外侧的可见原子，位置并列时取文档顺序中的第一个。每个方向从原文件独立移动 1、10、20、40 点。
逐例检查保存再读取后的原子、文字、分子和文档边界，以及默认画幅和内容画幅的 SVG。
随后分别在原文档和重读的文档中把原子移回起点。两条路径都要求所有类型化坐标和 SVG
与原稿一致。再从外移位置改到中点，比较连续编辑、重读后编辑、关闭再开启自动排版这三种路径。
496 次中点编辑的坐标和 SVG 均一致。常规回归对每个方向测试 1 和 40 点，在 B03、B16、B17、B18 和 B43
上也测试 10 和 20 点。加 `--exhaustive` 可重放全部 496 次移动。

B03、B16、B17 和 B18 包含跟随相邻键转动的立体标注。
[标注定位](../../src/cdxml_om/layout/followers/anchors.py)按两条相邻键的角平分线和文字尺寸计算参考位置，
分别将移动前后的位置舍入到 0.01 点，再把两者之差加到原坐标上。这样能保留手动偏移，
也无需记录第一次转动的方向。

浏览器按每点 4 像素绘制内容画幅，将前景像素中心映射回文档坐标，再检查是否超出默认画幅
0.5 点以上。修复前有 14 次越界，包括原子中心仍在画幅内、CH₃ 标签被裁切的 B43。
修复后 496 次均无越界。两种画幅复用同一组笔画，这项检查无法发现两者共同漏绘的内容。
这批移动没有新增 ChemDraw 原图。

`check` 会重放移动并核对[记录](../../tests/fixtures/svg/movements.json)。以下命令可单独运行
回归测试，并用 Chromium 重新测量。

```bash
python -m pytest -q --exhaustive tests/roundtrip/test_layout_movements.py tests/roundtrip/test_edited_geometry.py
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --movements -o build/movements-candidate.json
git diff --no-index tests/fixtures/svg/movements.json build/movements-candidate.json
```

## 3381 次独立编辑

[扩展回归](../../tests/roundtrip/test_layout_sweep.py)固定了 107 份原稿中的目标对象、字段和新值。
每次从原稿独立开始。S27 和 S31 分别贡献 964 次和 789 次编辑。

| 操作 | 次数 |
| --- | ---: |
| 平移原子 | 1,070 |
| 修改单条键的线宽 | 983 |
| 平移文字、修改首段字号 | 各 510 |
| 修改文档线宽 | 107 |
| 移动箭头头端、尾端 | 各 80 |
| 平移图形、修改主轴、平移曲线 | 26、11、4 |

每次检查文档校验结果、严格渲染和保存重读后的字段及 SVG。随后在原文档与重读文档中分别把主字段
设回原值，逐项核对坐标的用途、数值和完整 SVG。这里验证指定的反向赋值，未实现通用撤销。

[测量记录](../../tests/fixtures/svg/sweep.json)包括 107 份原稿和 3,381 次编辑。内容画幅向外扩展
16 点，使用前述每点 4 像素、容差 0.5 点的检查方法。所有记录均有前景，超出容差的像素为零。
这项检查只比较同一绘图的两种画幅。ChemDraw 独立原图对照见上面的 39 组受控编辑。

其中 1,770 项还对照几何编辑入口，共用字段编辑产生的 XML 和 SVG 作为预期结果。
1,754 项可用几何编辑器独立完成，逐一比较两种写法产生的坐标和 SVG。
另外 16 个文字位置由原子、色谱斑点或质粒图控制，测试要求拒绝单独移动且文档保持原样。

`check` 核对用例清单、测量环境和记录格式。常规回归保留每份原稿中每种操作的首尾对象、
全部受控文字和全部图形及曲线编辑。加 `--exhaustive` 可重放全部编辑，核对源文件、编辑后的
CDXML 和两种 SVG 的组合摘要。使用 `-k FigS31` 可只重放 S31 的用例。

```bash
python -m tools.svg_coverage check
python -m pytest -q --exhaustive tests/roundtrip/test_layout_sweep.py
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure --sweep -o build/sweep-candidate.json
git diff --no-index tests/fixtures/svg/sweep.json build/sweep-candidate.json
```
