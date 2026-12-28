# 在画布上组合和移动图形

[English](../geometry.md) | 简体中文

把两个原子和一支箭头放进一组。一起平移后，绕第一个原子旋转和缩放，最后只延长箭头。
完成[基础安装](../../README.zh-CN.md#从源码安装)后，按顺序运行下列代码即可。

![绿色锚点保持在 (15, 30)，化学键旋转 90 度并放大 1.5 倍，最后将箭头再延长 15 pt。](../assets/guide/zh/geometry.svg)

三幅图使用同一比例，绿色方块标出锚点。为了方便核对图中坐标，这里选用点（`pt`）。
[画布](canvas.md)默认使用厘米。

## 1. 平移整组对象

```python
from math import dist
from cdxml_om.canvas import Canvas, Group, Stroke

board = Canvas(unit="pt")
page = board.add_page(width=130, height=200)
group = page.group(at=(5, 10))
molecule = group.molecule(at=(5, 10))
a = molecule.atom("C", at=(0, 0))
b = molecule.atom("C", at=(30, 0))
molecule.bond(a, b)
arrow = group.arrow((65, 10), (95, 10))

group.translate(5, 10)
assert dist(a.position, (0, 0)) < 1e-8
assert dist(a.page_position, (15, 30)) < 1e-8
assert dist(arrow.page_position, (75, 30)) < 1e-8
```

`a.position` 相对于分子原点。`a.page_position` 则计入分子的偏移和分组的变换。
原子起初位于页面上的 (10, 20)。整组向右移 5 pt、向下移 10 pt 后，原子到了 (15, 30)，
在分子内仍是 (0, 0)。这里用 `dist` 比较两点的距离，允许单位换算带来微小舍入误差。

## 2. 绕第一个原子旋转和缩放

```python
pivot = a.page_position
group.rotate(90, origin=pivot)
group.scale(1.5, origin=pivot)

assert dist(a.page_position, pivot) < 1e-8
assert dist(b.page_position, (15, 75)) < 1e-8
assert dist(group.to_page(arrow.end), (15, 165)) < 1e-8
```

正角度表示顺时针。省略 `origin` 会绕对象的局部原点变换。显式指定的 `origin` 使用**父级坐标系**。
这里分组的父级就是页面，所以可以直接用 `a.page_position`。如果分组嵌套在另一个组 `outer` 中，
就传入 `outer.from_page(a.page_position)`。

两个原子在页面上的间距从 30 pt 增至 45 pt。分子内部坐标保持不变，笔宽随整组缩放。

## 3. 用页面坐标指定箭头尖端

```python
arrow.end = group.from_page((15, 180))
assert dist(arrow.end, (105, 10)) < 1e-8
assert dist(group.to_page(arrow.end), (15, 180)) < 1e-8
assert dist(arrow.page_position, (15, 120)) < 1e-8
```

`arrow.end` 是分组内的坐标。尖端沿组内 x 轴移动 10 pt，经过 90° 旋转和 1.5 倍缩放，
对应页面上向下移动 15 pt。箭尾仍在 (15, 120)。

| 目标 | 操作 |
| --- | --- |
| 在父级内定位或移动 | 给 `obj.position` 赋值，或调用 `obj.translate(dx, dy)`。 |
| 将锚点放到页面上的指定位置 | 给 `obj.page_position` 赋值，画布会换算成父级坐标。 |
| 查看子对象端点的页面坐标 | 把组内端点传给 `group.to_page(point)`。 |
| 从页面位置反求局部端点 | 用 `group.from_page(point)` 换算后再赋值。 |

## 4. 保存并重开分组

```python
drawing = board.layout()
drawing.save("grouped.cdxml")
drawing.save("grouped.svg")

restored = Canvas.from_file("grouped.cdxml", unit="pt")
(saved_group,) = restored.find(Group)
(saved_arrow,) = restored.find(Stroke)
assert dist(saved_group.to_page(saved_arrow.end), (15, 180)) < 1e-8
assert dist(saved_arrow.end, (105, 10)) < 1e-8
```

打开 `grouped.svg` 查看结果，打开 `grouped.cdxml` 继续编辑。CDXML-OM 会记录分组坐标轴，
重开后还能沿同一局部方向移动对象。文件中的点已经换算到页面上，无需再次应用变换。
导入已有分组时如何恢复原点，见[画布与保存](canvas.md)。表格等特殊对象的限制见[布局求解](layout.md)。
