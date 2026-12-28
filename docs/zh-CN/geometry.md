# 组合和移动图形

[English](../geometry.md) | 简体中文

装好 CDXML-OM 后，按顺序运行下面的 Python 代码。你会得到一个包含分子和箭头的分组、
一份 `grouped.cdxml` 和一份 `grouped.svg`。示例会核对保存前后的图形。

## 1. 一次移动多个对象

`obj.geometry` 返回一个可重复使用的编辑器。用 `doc.geometry(*items)` 临时多选，
对象保留原来的父级。距离的单位是点，X 向右、Y 向下。设置坐标时可传
`(x, y)` 或 `Point2D`。

```python
from pathlib import Path
from cdxml_om import CDXMLDocument, Point2D

doc = CDXMLDocument.new()
page = doc.pages.create()
fragment = page.fragments.create()
a = fragment.nodes.create(position=(10, 20))
b = fragment.nodes.create(position=(40, 20))
bond = fragment.bonds.create(begin=a, end=b)
arrow = page.arrows.create(head_3d=(100, 20, 0), tail_3d=(70, 20, 0))

doc.geometry(fragment, arrow).translate(5, 10)
assert a.geometry.position == Point2D(15, 30)
assert fragment.parent is arrow.parent is page
```

选中分子后再选其中的原子，原子也只移动一次。移动键会移动两端原子。
例如把跨片段的氢键单独编组后，移动这个组也会移动两个片段中对应的原子。
移动分子着色区域或它所在的组时，定义区域的顶点即使属于另一片段也会跟着移动。
共享顶点只移动一次，邻接的其他原子留在原位。

如果组外的顶点应留在原位，使用 `doc.geometry(group, include_external_vertices=False)`。
画布移动含有跨片段键的组时采用这个选项，键仍引用原来的原子。
直接选择键或着色区域时，两种设置都会选中它的顶点。

## 2. 保存分组并绕原子旋转

`doc.group(*items)` 将同一个 `Page` 或 `Group` 下允许组合的成员放进一个新分组。
分组排在树中第一个成员的位置，组内保持原来的文档顺序。选中不相邻的成员时，
它们会在树中移到一起。成员的坐标、ID 和引用保持不变。

```python
group = doc.group(fragment, arrow)
pivot = a.geometry.position
assert pivot is not None
group.geometry.rotate(90, origin=pivot)
group.geometry.scale(1.5, origin=pivot)
revision = doc.geometry_version
assert doc.layout_pending
assert bond.geometry.tail == Point2D(15, 30)
assert not doc.layout_pending
assert doc.geometry_version == revision
assert bond.geometry.head == Point2D(15, 75)
assert group.bounding_box == group.geometry.bounds
```

正角度表示顺时针。缩放比例必须大于零，两个方向使用同一比例。省略 `origin` 时，
编辑器使用对象的定位点，例如原子锚点、文字基线、箭头中点或分组中心。
同时选中若干原子或键时，中心由原子坐标的范围决定。整页操作移动页面内容，纸张和打印设置保持原样。

这两步编辑按顺序保留。上例第一次读取 `bond.geometry.tail` 时才计算结果。
也可以直接保存 CDXML 或导出 SVG。不对称的分组旋转后，外框中心可能改变。若两次都省略 `origin`，
缩放会采用**旋转后的中心**。要固定锚点，可以像上例一样先保存一次坐标，也可以两次都传
`origin=(120, 80)`。使用 `in_space(space)` 后，显式锚点按该坐标系解释。
要绕这个坐标系的原点旋转，传入 `origin=(0, 0)`。

若只关心最终位置，可以把上例的两步合成 `group.geometry.transform(degrees=90, factor=1.5, origin=pivot)`。
加上 `offset=(3, -2)` 时，编辑器先绕锚点旋转和缩放，再按当前坐标系的方向和比例平移。
标注和外框只跟随这一次变换。

## 3. 以原子为原点修改箭头

`local_space` 记住取值时的原点。下面以原子 `a` 为原点，把箭头尖端放在它正下方 150 点。
`in_space()` 返回的编辑器仍指向原对象。两个编辑器随时能读到对方刚写入的结果。

```python
reference = a.geometry.local_space
relative = arrow.geometry.in_space(reference)
assert relative.head == Point2D(0, 135)
relative.head = (0, 150)
assert arrow.geometry.head == Point2D(15, 180)
assert arrow.geometry.tail == Point2D(15, 120)
assert arrow.geometry.position_in(reference) == Point2D(0, 120)
```

| 要做什么 | 使用的接口 |
| --- | --- |
| 在所在页或单元格内定位 | 读写 `obj.geometry.position`。普通分组和分子片段沿用所在页坐标。 |
| 在最外层页面定位 | 读写 `absolute_position`，或用 `in_space(page_space.absolute)` 编辑所有控制点。 |
| 相对父对象定位 | 读写 `relative_position`。临时多选取最近的共同定位父级。找不到时以所在页为准。 |
| 连续使用同一个原点 | 保存 `local_space` 或 `parent_space`，传给 `in_space(space)`。单次定位可用 `set_position_in(space, point)`。 |
| 修改端点或曲线 | 读写 `head`、`tail` 或 `points`。曲线按控制柄、锚点、控制柄三点一组排列，已有的 Z 值保持不变。 |
| 检查边界和来源 | `bounds` 使用当前编辑器的坐标系，`absolute_bounds` 使用外层页面。`coordinates` 给出当前坐标字段的只读快照。 |

`relative_position` 以这一步执行时的父级坐标系为准。以原子为参考点时，坐标轴与页面平行。
分组和分子片段的坐标轴会随上级的旋转和缩放而变化。传给 `in_space()` 的参考系保留取值时的原点、方向和比例。

## 4. 导出并核对结果

```python
doc.to_file("grouped.cdxml")
svg = doc.to_svg(strict=True)
Path("grouped.svg").write_text(svg, encoding="utf-8")
restored = CDXMLDocument.from_file("grouped.cdxml")
assert restored.to_svg(strict=True) == svg
assert restored.groups[0].arrows[0].geometry.head == Point2D(15, 180)

assert doc.ungroup(group) == (fragment, arrow)
assert bond.begin is a and bond.end is b
assert arrow.geometry.head == Point2D(15, 180)
```

解组会移除分组本身及其属性，把成员提升到原来的父级。其他对象仍引用该组时，
先调整引用再解组。成员之间的引用无需改动。如果直接改了 XML 中的编号或引用，请在解组前
调用 `doc.reindex()`。上面的保存发生在解组之前，文件中仍有该组。

CDXML 文件保存已展开的位置和分组关系。普通分组没有字段记录此前的变换原点或外框扩张前的留白。
若[画布分组](canvas.md#局部原点组合和锚点)保存了局部轴，画布与原生编辑器会读取同一组原点、角度和倍率。
这些轴用于把局部操作换算到页面坐标。文件里的点已经处于页面坐标中，不能再对它们应用一遍变换。

## 移动成员时保留局部原点

开启自动排版时，`doc.group()` 在创建分组时就确定局部原点。对于没有记录局部轴的导入分组或分子片段，
读取 `local_space`、`parent_space` 或 `relative_position` 只返回当时的值，不会固定原点。
保存取得的坐标系，再传给 `in_space()` 或 `set_position_in()`，可以继续按当时的坐标系定位。

首次给 `relative_position` 赋值时，以父级当前的锚点为原点，即使写回的值与刚读到的值相同。
如果先旋转或缩放父级，布局会在变换前确定坐标系。要在移动成员前固定原点，
请显式调用 `parent.geometry.set_local_origin()`。此后移动成员可以改变内容中心，局部原点保持不动。

```python
drawing = (
    '<CDXML><page><group id="1">'
    '<graphic id="2" GraphicType="Line" BoundingBox="0 0 40 0"/>'
    "</group></page></CDXML>"
)
example = CDXMLDocument.from_string(drawing)
parent, child = example.get(1), example.get(2)
child.geometry.relative_position = (15, 4)
assert child.geometry.relative_position == Point2D(15, 4)
assert child.geometry.position == Point2D(35, 4)
assert parent.geometry.local_space.origin == Point2D(20, 0)

parent.geometry.rotate(90)
assert child.geometry.position == Point2D(35, 4)
assert child.geometry.relative_position == Point2D(15, 4)
assert parent.geometry.local_space.origin == Point2D(39, -11)
```

第一次赋值把线段放到原中心右侧 15 点、下方 4 点。旋转时没有指定 `origin`，所以旋转中心是移动后的
`(35, 4)`。分组坐标轴也绕该点旋转。要绕局部原点旋转，可用
`parent.geometry.in_space(parent.geometry.local_space).rotate(90, origin=(0, 0))`。

### 重设原点并保持图形不动

开启自动排版时，对单个分组或分子片段调用 `set_local_origin(point)`。
可以传入当前编辑坐标系中的 `Point2D` 或 `(x, y)`，省略参数则采用当前锚点。
方法返回新的 `CoordinateSpace`，保留原来的朝向和比例。
下面把原点设在线段中心。此后沿局部 x 轴移动 10 点，线段在页面上向下移动 10 点。

```python
before = example.to_string()
axes = parent.geometry.set_local_origin((35, 4))
assert axes.degrees == 90
assert child.geometry.relative_position == Point2D(0, 0)
assert example.to_string() == before

child.geometry.relative_position = (10, 0)
assert child.geometry.position == Point2D(35, 14)
assert parent.geometry.set_local_origin().origin == Point2D(35, 14)
```

`set_local_origin()` 只在当前编辑会话内设置参考点。清理几何缓存会保留该设置，
复制文档或保存重开时则从文件中的图形恢复。需要跨文件保留原点时，可使用[画布分组](canvas.md#局部原点组合和锚点)。

之前取得的坐标系仍保留原值。重设原点后，使用返回的坐标系或重新读取。
取得可写 XML 句柄会结束当前逻辑编辑会话。直接修改 XML 后，先调用
`doc.reindex()` 重建索引，再设置新原点。

## 在旋转后的分组内编辑

这条线的两个端点最初各距中心 20 点。分组旋转、缩放后，端点在组内的坐标保持不变。
父级变换后，再次读取 `parent_space` 就能取得新的参考系。

```python
sample = CDXMLDocument.from_string(drawing)
host, line = sample.get(1), sample.get(2)
fixed = host.geometry.local_space
host.geometry.rotate(90, origin=(20, 0))
host.geometry.scale(1.5, origin=(20, 0))

axes = line.geometry.parent_space
assert (axes.degrees, axes.factor) == (90, 1.5)
assert line.geometry.head == Point2D(20, -30)
assert line.geometry.in_space(fixed).head == Point2D(0, -30)
local = line.geometry.in_space(axes)
assert local.head == Point2D(-20, 0)
local.translate(2, 3)
assert local.head == Point2D(-18, 3)
assert line.geometry.head == Point2D(15.5, -27)

xml = sample.to_string()
sample.clear_geometry_cache()
assert local.head == Point2D(-18, 3)
assert sample.to_string() == xml
```

沿组内坐标轴平移 `(2, 3)`，对应页面上的位移是 `(-4.5, 3)`。
直接指定页面坐标时，编辑器通过逆变换更新局部控制点。
局部编辑器的 `origin` 使用同一套局部坐标。CDXML 的跟随标注偏移量仍按所在页的坐标轴解释。

## 表格单元格里的绝对坐标

单元格在外层页面的原点为 `(100, 50)`。将原子放到绝对位置 `(118, 77)` 后，它在单元格内的位置是 `(18, 27)`。
平移表格只改变单元格在父页面上的位置。

```python
sheet = CDXMLDocument.from_string(
    '<CDXML><page><table><page BoundsInParent="100 50 180 110">'
    '<fragment><n p="5 10"/></fragment></page></table></page></CDXML>'
)
table = sheet.pages[0].tables[0]
atom = table.pages[0].fragments[0].nodes[0]
atom.geometry.absolute_position = (118, 77)
assert atom.geometry.position == Point2D(18, 27)
table.geometry.translate(10, -5)
assert atom.geometry.position == Point2D(18, 27)
assert atom.geometry.absolute_position == Point2D(128, 72)
```

嵌套表格逐层累加单元格原点。临时多选可以跨单元格，使用最近的共同页面。
不同顶层页面、缩写内部的分子定义各有独立坐标系，需分别编辑。

## 处理受限的编辑

- 在 N45 中用 `geometry.translate()` 平移聚合物括号时，重复单元标注 `n` 会一起移动。
  开启自动排版时，给 `bounding_box` 的两端加上相同的位移也会得到相同的结果。
- 若位置由其他组件计算，先查看 `obj.geometry.controlled_by`。例如自动 Rf 标注的位置由斑点决定。
  编辑斑点的 `rf` 可同时更新标注和图形。跟随标注的偏移量按向量变换，绝对定位的标注在父对象移动时保持原位。
- 给分组、分子片段、页面或多选对象的 `position` 赋值，指定的是最终测得的锚点位置。
  `absolute_position` 和 `relative_position` 也遵循这条规则。
  一侧有固定标注时，可移动的成员可能需要走得更远。要指定成员移动多少，用 `translate(dx, dy)`。
  若固定约束使目标无法到达，读取相关结果时会抛出 `MutationError`。默认只撤销相互依赖的修改。
  要让多项操作一起回滚，请使用[文档事务](layout.md#原生文档事务)。
- 旋转表格时使用 90° 的整数倍。谱图和质粒图支持平移与等比缩放。请求无法表达的旋转会引发
  `MutationError`，整个选择保持原样。化学标签保持正立。
- 原生 `geometry.scale()` 和 `geometry.transform()` 默认只对带有有效局部轴标记的组及分子片段同步缩放笔宽。
  若要让选区中键、箭头和图形的笔宽随尺寸一起变化，请用 `scale_strokes=True`。指定 `False` 可保留笔宽。
  [单件缩放测试](../../tests/unit/canvas/test_native_pose_roundtrip.py)对比了这项设置与画布变换的结果。
- `doc.auto_layout` 默认开启。关闭后只写入选中组件需要的控制字段，已有外框和跟随标签可能需要手动更新。
  [组件测试](../../tests/unit/editing/test_component_geometry.py)和[整页变换测试](../../tests/roundtrip/test_geometry_transforms.py)
  会检查 CDXML 重读与 SVG 输出。新变换尚未逐项与 ChemDraw 实机输出对照。
- 原子构型使用 `node.node_geometry`，创建时传 `node_geometry=`。文件中的属性仍是 `Geometry`。
  详见[字段和枚举](api-naming.md#字段和枚举)。
