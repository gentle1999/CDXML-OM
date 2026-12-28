# 实验 02 补充试验　ChemDraw 如何重写探针

在 Windows ChemDraw 25.5.0.5789 x64 中复测[实验 01](experiment-01.md)的 60 份 E–H 探针。55 份调整输入，5 份保持原样。应用写入的 `Warning` 从 149 条降至 2 条，涉及文件从 53 份降至 1 份。余下两条都在 E17。**无警告也可能丢失数据**，例如首轮 F05 的文字属性、补充试验 E72 的键线型及复测时 H 组的未知扩展。

另外 23 份[变体](../../tests/fixtures/chemdraw/experiments/02/probes/variants.json)用于区分样式、布局、映射与纸张设置的影响。83 份输入各自在独立目录另存、关闭并从磁盘重开。[重开记录](../../tests/fixtures/chemdraw/experiments/02/probes/observations.json)按编号保存前后计数、程序版本、时间和输入输出摘要。两次读数一致只说明应用在首次读入后保持了记录中的对象计数，首次打开时已经发生的转换还需要对照 XML。

这 83 项另行统计。它们不计入 [52 份原件和 104 条成对应用证据](chemdraw-corpus.md)，也不替代[实验 02](experiment-02.md)中创建的原生样例。

## 文字与氢数

- E、F10、G、H 中，按各个已知示例的预期结构给中性的 C、N、O 补入氢数和标签。单键末端写成 CH₃、NH₂、OH。双键、三键、支链和环分别使用各自的氢数。保留已有的电荷和同位素。[E01 输入](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E01.cdxml)重开后没有价态警告。
- 给独立说明文字设置 `interpret_chemically = False`。F05 的 H₂O 和 F06 的 Ca²⁺ 保持为文字框及文本段。[F05 另存件](../../tests/fixtures/chemdraw/experiments/02/probes/saved/F05.cdxml)保留三个文本段，未变成原子。E76–78 给带电原子标签增加 `face=96`，应用显示了上下标。
- E08 与 F11–14 作为重复测量，输入与第一轮逐字节相同。H01–10 的价态警告全部消失，十个未知标记仍全部丢失。需要保留扩展时应另存到新路径，保留原件。

以下代码只处理清单中结构和键级已知的甲胺与说明文字。库不会自动推断氢数。

```python
from pathlib import Path

from cdxml_om import CDXMLDocument
from tools.skydive.probes import probes

samples = Path("tests/fixtures/chemdraw/experiments/02/probes/inputs")
originals = {key: data for key, _, data in probes()}
doc = CDXMLDocument.from_string(originals["E01"])
carbon, nitrogen = doc.pages[0].fragments[0].nodes
for atom, hydrogens, label in ((carbon, 3, "CH3"), (nitrogen, 2, "NH2")):
    atom.num_hydrogens = hydrogens
    run = atom.texts[0].runs[0]
    run.content = label
    run.face = 96
assert not doc.validate().issues
assert doc.to_string(pretty_print=True).encode() == (samples / "E01.cdxml").read_bytes()

caption = CDXMLDocument.from_string(originals["F05"])
caption.pages[0].texts[0].interpret_chemically = False
assert caption.pages[0].texts[0].plain_text == "H2O"
assert caption.to_string(pretty_print=True).encode() == (samples / "F05.cdxml").read_bytes()
```

## 键型变化

| E83 · 试写 hydrogen 后的实线 | E84 · 试写 threecenter 后的实线 |
| --- | --- |
| ![E83 · 试写 hydrogen 后的实线](../../tests/fixtures/svg/reference/E83.png) | ![E84 · 试写 threecenter 后的实线](../../tests/fixtures/svg/reference/E84.png) |

这里显示的是后来导出的 ChemDraw 原图。另存后实际保留的键级见下表。对照加了虚线或点线的版本，见[实验 03](experiment-03.md#对照实验)。

| 试样 | 输入 | ChemDraw 另存后 |
| --- | --- | --- |
| E17、E71 | 同一对 CH₃ 标签，分别指定 Dash、Solid | Dash 仍为虚线，两端各有一条价态警告。Solid 为实线，无警告 |
| E72、E73 | 仅把 E17 的 Display 分别改为 Dot、DashDot | 两者均变为普通实线，均无警告 |
| E81 | 六元环的六条键均为 `1.5` | 六条都省略 Order，按默认单键读取。六处警告 |
| E82–84 | 分别试写 `ionic`、`hydrogen` 和 `threecenter` | 目标键都变为默认单键，分别有 2、2、3 条警告 |

这些结果只覆盖该版本对上述输入的处理。[实验 03](experiment-03.md) 补充了 N21 和 N25，
其中 N25 保存为多中心连接点。N23、N24 仍缺少手工导出。
[检查器](skydive.md)用键 ID 和有序端点匹配输入输出，对省略的单键和实线使用默认值。
ID 重排或端点反转时仍需逐项复核。

2026-12-24（UTC+08）复核了 [E84](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E84.cdxml)
和 [D84](../../tests/fixtures/chemdraw/experiments/03/controls/inputs/D84.cdxml) 的原生导出图。
两份输入都用 `Order="threecenter"` 将两个 B 分别连到同一个 H。导出前读取 COM 属性，两条键的
`BondOrder` 均为 1。E84 的 `BondDisplay` 为 0，D84 为 1。分别将键级改为 1 或省略后，
同一线型的 PNG 字节保持一致。两组对照的键端和虚线段数见 [SVG 覆盖矩阵](svg-coverage.md)。

同日按相同步骤检查 [E82](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E82.cdxml)
和 [D82](../../tests/fixtures/chemdraw/experiments/03/controls/inputs/D82.cdxml)。
两份文件的键 7 都写作 `Order="ionic"`。导出前 COM 返回的键级都是 1，显示值分别为 0、1。
两次独立导出的 [E82 实线图](../../tests/fixtures/svg/reference/E82.png) 和
[D82 虚线图](../../tests/fixtures/svg/reference/D82.png) 各自字节一致。把键级改为 1 或省略，
同一线型的图片仍完全相同。渲染器保留原始键级，显式 `Display="Dash"` 的键线分为七段。

[E83](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E83.cdxml)
和 [D83](../../tests/fixtures/chemdraw/experiments/03/controls/inputs/D83.cdxml) 的键 10
都写作 `Order="hydrogen"`。ChemDraw 打开两个文件后，COM 都返回 `BondOrder=1`，
两份文件的 `BondDisplay` 分别为 0 和 1。另存前导出的 [E83 原图](../../tests/fixtures/svg/reference/E83.png)
中，键 10 是实线。D83 显式指定 `Display="Dash"`，同一位置有六段虚线。
将两份输入的键级改成 1 或省略后，各自的 PNG 字节保持一致。
原图还显示左侧的 OH 排成 HO，右侧的 OH₂ 保留下标。
[线型与键端测试](../../tests/unit/svg/test_hydrogen.py)使用原始输入，保留其中的键级。

## 反应角色与加号

G02、G03 将各片段沿箭头方向横向排开，给相邻反应物或产物添加加号，保留步骤引用。G72、G73 保留相同排版和图形，删除显式加号引用。G74、G75 再移去加号图形。G76–78 则保留原先的上下排版。

| 编号 | 重开的反应物数 → 产物数 | 应用读回的加号数 |
| --- | --- | --- |
| G02、G72 | 2 → 2 | 2 |
| G03、G73 | 2 → 1 | 1 |
| G74、G75 | 分别为 2 → 2、2 → 1 | 0 |
| G76、G77、G78 | 全部为 1 → 1 | 0 |

[G02 另存件](../../tests/fixtures/chemdraw/experiments/02/probes/saved/G02.cdxml)保留四个角色和加号图形，未写出 `ReactionStepPlusses`。对这组样例，横向布局可以在没有加号时保留角色，显式加号引用无法挽救上下布局。G05、G79、G80 分别测试普通映射、普通加手工映射、单独手工映射。三个文件均保留两对映射，并多出一个不在 scheme 内的空 step。

## 打印页、画布与表格

G13–15 使用单个 `page`，按 540 个坐标单位的纸宽平移各页对象，分别设置 `WidthPages` 为 2、3、2。另存后各张打印纸的页签和分子均在对应范围内。

- G81、G82 分别对三份独立 `page` 平移内容、平移内容及页面边界。另存后均合并为一个三张纸宽的画布，页签的横坐标为 190、730、1270。
- G83 在单画布上只设置三张纸，将三份内容放回相同位置。重开仍报告三张纸，但三个页签都在横坐标 190。单看纸张数无法发现重叠。
- [N37 原始试作](../../tests/fixtures/chemdraw/experiments/02/probes/table-draft.cdxml)中每个单元格宽高约为 0.05。G84 在副本上调整表格边界与各单元格的 `BoundingBox`、`BoundsInParent`，设为 72×36。[应用重开后的表格](../../tests/fixtures/chemdraw/experiments/02/probes/saved/G84.cdxml)保留四个可读字母。此副本调整过 XML，N37 的原生采集仍待完成。

从仓库根目录运行以下命令，离线复核输入输出摘要、两次 XML 往返和关键属性。

```bash
python -m pytest tests/roundtrip/test_chemdraw_probe_controls.py
```
