# 实验 03　Skydive 导出与 ChemDraw 复核

2026-12-23（UTC+08），[十项补充任务](../../tests/fixtures/chemdraw/experiments/03/manifest.json)回传 7 份 CDXML。
Skydive 记录了 6 次重开和 4 项受阻。N45 的同名文件已经存在，操作员取消了另存。
项目所有者确认全部 7 份原件均为本项目新建，允许按 [MIT 许可](../../LICENSE)分发。
[观察表](../../tests/fixtures/chemdraw/experiments/03/observations)仍保留当时填写的来源、许可和状态。

## 逐项结果

| 编号 | 实际保存的对象 | 核对结果 |
| --- | --- | --- |
| [N21](../../tests/fixtures/chemdraw/experiments/03/collected/bond-aromatic.cdxml) | 六元环的 6 条键均有 `Order="1.5"` | 两个显示字段都是 `Dash`，复开后 6 条键的 COM 键级值均为 128 |
| N23、N24 | 未生成文件 | 键属性列表中未找到可确认的离子键或氢键入口 |
| [N25](../../tests/fixtures/chemdraw/experiments/03/collected/bond-three-center.cdxml) | 多中心连接点 40 引用两个硼原子 36 和 38，氢原子 43 以单键连接到 40 | 另有一条 B–B 单键，保留 3 条警告。未见 `Order="threecenter"` |
| [N37](../../tests/fixtures/chemdraw/experiments/03/collected/document-tables.cdxml) | 2×2 原生表格，每格的字母都是 `fragment/n/t` | A 是通用缩写，B、C、D 被解释为硼、碳和氘，后三格有价态警告 |
| [N45](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-polymer-brackets.cdxml) | SRU 重复单元包含两个原子，标签为 n。两个括号各自关联一条穿过边界的键 | [独立重开](../../tests/fixtures/chemdraw/experiments/03/reopen/N45.json)确认能打开已有原件，保留原任务的受阻记录 |
| [N46](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-tlc-plate.cdxml) | 两条泳道各一个斑点，Rf 分别为 0.589054、0.15 | 受控编辑将左侧斑点改为红色，两个 Rf 值均保留 |
| N47 | 未生成文件 | 只找到光谱文件导入入口，未找到按本轮任务直接输入五个数值的方式 |
| [N48](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-bio-shape-pathway.cdxml) | 两个内置形状与一条基于坐标的箭头 | 另存后箭头颜色和端点坐标保留，未见端点对形状的显式引用 |
| [N49](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml) | 空白示意图有一个标记 M1 和一个区段，R1 是图级注释 | 单独的 `Region R1` 文本带 XML 警告，COM 化学警告计数为 0。区段没有指向该文本的显式引用 |

## 核对方法

1. 对照[回传包摘要](../../tests/fixtures/chemdraw/experiments/03/checksums.json)、原任务清单和三份观察表，逐个检查原件。观察表记录 ChemDraw Professional 25.5.0.5709，原件的 `CreationProgram` 和本机 x64 可执行文件均为 25.5.0.5789，保留这个差异。
2. 在 Windows 11 Pro 26H2（26300.10075）上用独立的 `ChemDraw_x64.Application` 进程打开原件副本，关闭后再次打开。7 份[复开记录](../../tests/fixtures/chemdraw/experiments/03/reopen)中的输入和输出摘要相同。
3. 每份原件分别生成零编辑和受控编辑候选，另存、关闭并从磁盘重开。比对 COM 对象与保存后的 XML。14 项均保留了所检查的属性和预期编辑。N25、N37 的警告在编辑前已经存在。N37 的格内节点位置使用 XML 核对，COM 文档顶层的原子计数不含这些节点。
4. [成对证据](../../tests/fixtures/chemdraw/experiments/03/paired)只证明这些文件的读写表现。文件通过验证时，目标化学语义仍可能缺失。表格、括号等对象的内部 ID 可能由应用重建。

## 对照实验

| D84 · B–H–B 的两条虚线 | H02 · 两个片段之间的点线 |
| --- | --- |
| ![D84 · B–H–B 的两条虚线](../../tests/fixtures/svg/reference/D84.png) | ![H02 · 两个片段之间的点线](../../tests/fixtures/svg/reference/H02.png) |

- 在 N21 原环和[早期 E81](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E81.cdxml)上分别组合 `Display`、`Display2` 的缺省值和 `Dash`。每组四份。在本机版本中，两组都只有设置 `Display2="Dash"` 时才保留芳香键级。单独设置 `Display="Dash"` 的文件复开后为普通单键。库按输入保留各字段，不会自动改写用户的键级。
- D82–D84 给早期离子键、氢键和三中心键探针加上 `Display="Dash"`，实机仍读为普通单键。这些结果只覆盖测试过的写法。
- H00–H04 在 D83 的水分子模型上测试 `Display2="DottedHydrogen"`。H00 省略键级，H01 试写 `Order="hydrogen"`，H02 和 H03 把两个分子拆到同组的两个片段里，H03 和 H04 省略 `Display`。五份复开时都没有化学警告，XML 均保留 `Display="Dash"` 和 `Display2="DottedHydrogen"`，未保留 `Order="hydrogen"`。COM 仍返回键级 1、第二显示值 0。这个对照确认了点线样式，N24 的原始任务仍缺少手工导出。
- [H02 的 XML](../../tests/fixtures/chemdraw/experiments/03/controls/saved/H02.cdxml) 将连接两个片段的键 10 直接写在 `group` 下，[同一输入另存的 CDX](../../tests/fixtures/chemdraw/experiments/03/controls/binary/H02.cdx) 在字节偏移 1594 处把该键的属性 `0x0602` 写为 19。这个值用于 `BondDisplay.DOTTED_HYDROGEN`。仓库只包含项目自建的水分子对照。
- 用两块本项目绘制的色块检查能量图的填充效果。[R00](../../tests/fixtures/chemdraw/experiments/03/controls/saved/R00.cdxml) 中数值 `RectangleType="8"` 被另存为 `Plain`，[R01](../../tests/fixtures/chemdraw/experiments/03/controls/saved/R01.cdxml) 中字符串 `"Filled"` 保留了填充。仅对字符串新增支持，数值仍按整数往返。
- [R02](../../tests/fixtures/chemdraw/experiments/03/controls/saved/R02.cdxml) 使用项目独立创建的三个矩形和三条弧形箭头。另存后矩形保留了 `RoundEdge`、`Dashed` 和 `RoundEdge Dashed`。三个 `arrow` 的 `AngularSize` 分别为 62.5、−87.6、120，对应的兼容 `graphic` 则为 90、−90、120。读取箭头角度时按 `SupersededBy` 找到对应的 `arrow`。编辑其中一项不会同时改写另一项。
- [T37](../../tests/fixtures/chemdraw/experiments/03/controls/saved/T37.cdxml)将单元格内容改成直接放在格内页面上的 `t`，设置 `InterpretChemically="no"`。字母 A–D 均被保留，化学警告从 3 降到 0。[T49](../../tests/fixtures/chemdraw/experiments/03/controls/saved/T49.cdxml)对独立文本关闭化学解释，并清除原警告再保存，复开后未再写回该警告。

N49 提供了 `Graphic.oval_type` 接受 `"Circle"` 和 `PlasmidMarker.arrows` 的文件证据。
标记 2 的 `positioning_type` 为 `PositioningType.OFFSET`，`positioning_offset` 为
`Point2D(9.49, -150.82)`。这两个字段与标记到圆环的径向偏移 `marker_offset` 分开保存。
原件和对照均按[文件摘要](../../tools/schema_compiler/sources.py)登记。固定 DTD 保持原样。

## N21 和 N45 的渲染复核

| N21 · 内外两条虚线 | N45 · 括号短边朝内，右下角标 n |
| --- | --- |
| ![N21 · 内外两条虚线](../../tests/fixtures/svg/reference/N21.png) | ![N45 · 括号短边朝内，右下角标 n](../../tests/fixtures/svg/reference/N45.png) |

2026-12-24（UTC+08），两次独立的 ChemDraw 25.5.0.5789 会话打开原件副本，在另存前导出 PNG 和 EPS。
两次导出的 [N21](../../tests/fixtures/svg/reference/N21.png) 和
[N45](../../tests/fixtures/svg/reference/N45.png) 各自字节一致。

- N21 的六条芳香键都有内外两条虚线。局部检查左边的键 63，负对照缩短两条虚线的间隔。
- N45 的两个方括号高 22.87 点，朝内的短边约长 1.678 点。EPS 将每个括号分为三笔。
  在副本中改变端点距离，短边也随之改变。单独修改或省略 `LipSize` 后，应用仍将其另存为 60。
  [局部对照](svg-coverage.md)检查右方括号的上角，负对照反转括号方向。

## N25 的渲染复核

| ChemDraw 原图 · N25 | CDXML-OM SVG |
| --- | --- |
| ![原图中两个 B 标签之间的交叉键](../../tests/fixtures/svg/reference/N25.png) | ![渲染出的两个 B 标签之间的交叉键](../assets/render/N25.svg) |

2026-12-24（UTC+08），两次独立的 ChemDraw 25.5.0.5789 会话分别打开 N25 原件的副本，
在另存 CDXML 前导出了字节相同的 [PNG](../../tests/fixtures/svg/reference/N25.png)。
键 39 和键 48 通过 `CrossingBonds` 互相引用。键 48 的层级更高，在连接点 40 结束。
将键 39 单独改成红色，能在两个硼标签之间看到两块很小的三角形。隐藏键 39 后，这两处同时消失。

另用副本检查连接点的状态。隐藏键 48，键 39 恢复为连续的短线，连接点 40 仍无标记。
删除键 48 并清除键 39 对它的引用后，40 处才出现六臂星号。
[轮廓测试](../../tests/unit/svg/test_crossings.py)覆盖这两种编辑，
[覆盖矩阵](svg-coverage.md)的局部得分只取原件。

## 表格、TLC 板和示意图的渲染复核

| N37 · 四个单元格 | N46 · 两个泳道中的斑点和 Rf |
| --- | --- |
| ![N37 · 四个单元格](../../tests/fixtures/svg/reference/N37.png) | ![N46 · 两个泳道中的斑点和 Rf](../../tests/fixtures/svg/reference/N46.png) |

| N48 · 两个形状和一条箭头 | N49 · 带标记和区段的质粒图 |
| --- | --- |
| ![N48 · 两个形状和一条箭头](../../tests/fixtures/svg/reference/N48.png) | ![N49 · 带标记和区段的质粒图](../../tests/fixtures/svg/reference/N49.png) |

2026-12-24（UTC+08），两次独立会话在另存前导出 N37、N46、N48、N49 的
[原生 PNG](../../tests/fixtures/svg/README.md)。N46 两张图在文字边缘有 6 个像素的颜色不同，
按白底提取的前景完全相同。其余三对 PNG 各自字节一致。

- N37 的 A–D 使用单元格内的局部坐标。T37 的纯文字版本也能按相同的格子位置绘制。
- N46 两处斑点的 `Rf` 为 0.589054 和 0.15。修改数值后，斑点和标注一起移动。
- N48 的两个 `bioshape` 分别是单底物酶和受体。箭头 43 取代兼容图形 40，只绘制一次。
- N49 的 M1 有独立引线。区段覆盖 54° 圆弧，`Region R1` 是页上的独立文字。

[SVG 覆盖矩阵](svg-coverage.md)另用 [SDK 光谱探针](../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml)
核对数值曲线。N47 的手工采集结果保持不变。

## 离线复核

在仓库根目录执行以下命令。复核会重放已经记录的应用结果，无需本机安装 ChemDraw。

```bash
python -m tools.skydive check tests/fixtures/chemdraw/experiments/03
python -m tools.chemdraw_corpus validate
python -m pytest -q tests/roundtrip/test_chemdraw_experiment_03.py
```

第一条命令按原记录返回 `review=6` 和 `blocked=4`。许可确认和应用复验分别登记在[语料清单](../../tests/fixtures/chemdraw/manifest.json)和[应用证据](../../tests/fixtures/chemdraw/application-evidence.json)中，不会改变原观察表。
