# 用 ChemDraw 样式表绘制分子和反应

[English](../stylesheets.md) | 简体中文

用 `Canvas.from_file("journal.cds")` 从 ChemDraw 样式表新建空白画布。添加页面后，分子、反应、箭头和文字都会继承 `board.stylesheet` 中的绘图设置。读取样式只需要基础包，无需安装 ChemDraw。

| 目的 | 入口 |
| --- | --- |
| 读取独立的二进制样式表 | `Canvas.from_file("journal.cds")` |
| 只取样式，忽略模板中的图元、页数和纸张尺寸 | `Canvas.from_stylesheet(path)`，可传 `.cds` 或 `.cdxml` 路径 |
| 打开原图并继续编辑 | `Canvas.from_file("drawing.cdxml")` |
| 复用或修改同一套设置 | `sheet = StyleSheet.from_file(path)`，再用 `Canvas(stylesheet=sheet)` |

| `teal.cdxml` · 18 pt | `StyleSheet()` · 14.4 pt |
| --- | --- |
| ![长键和青色原子标签](../assets/teal.svg) | ![较短的键和黑色标签](../assets/compact.svg) |

[同一个绘图脚本](../../examples/rdkit_drawing/draw.py)在两张 18 × 9 cm 的页面上应用不同的样式。可对比阿司匹林苯环的大小和氧原子标签的颜色。

## 从模板新建空白画布

下面的代码读取仓库中的[示例模板](../../examples/rdkit_drawing/teal.cdxml)。在仓库根目录运行即可。
换成自己的 `.cds` 文件时，只需修改 `template` 路径。

```python
from dataclasses import replace
from pathlib import Path

from cdxml_om.canvas import Canvas, StyleSheet

template = Path("examples/rdkit_drawing/teal.cdxml")
sheet = StyleSheet.from_file(template)
board = Canvas(stylesheet=sheet)
page = board.add_page(width=18, height=9)

step = sheet.bond_length_in(board.unit)
molecule = page.molecule(at=(2, 2))
a = molecule.atom("C", at=(0, 0))
b = molecule.atom("O", at=(step, 0))
molecule.bond(a, b)
page.text("Methanol", at=(2, 3))
page.line((1, 4), (17, 4))

compact = replace(sheet, bond_length=14.4, caption_size=9)
other = Canvas(stylesheet=compact)
```

`StyleSheet` 是不可变的快照。可以直接写 `StyleSheet(bond_length=18, line_width=0.95)`，
也可以把二进制 `.cds` 字节或 CDXML 内容传给 `StyleSheet.from_string`，把已打开的 `CDXMLDocument` 传给 `StyleSheet.from_document`。
模板里的图元、对象编号、页数和纸张大小留在原文档。新文档按字体名称和颜色值创建自己的资源表。
模板显式引用了缺失的字体或颜色时，提取会报告错误。

画布坐标以页面左上角为原点，向右和向下为正，默认单位是 cm，也可选 `mm`、`in` 或 `pt`。
组内的 `at` 是相对父组的局部坐标。样式表里的长度和字号始终以 pt 表示。
示例中手工给出的两个原子位置相距 18 pt。直接给定坐标的键保留该距离，自动布置的分子从样式表取得目标键长。

## 从样式表绘制配位反应

将项目自制的 [journal.cds](../../examples/rdkit_drawing/journal.cds) 复制到工作目录，或直接填入自己的
[ChemDraw 样式表](https://support.revvitysignals.com/hc/en-us/articles/4408239561236-ChemDraw-How-to-create-Style-sheets-in-ChemDraw-for-Windows)路径。这个例子使用可选的 `cdxml-om[rdkit]`，创建可编辑的反应物、产物和箭头。

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_file("journal.cds")
page = board.add_page(width=18, height=8)
equation = page.reaction_from_smiles("N.[Cu+2]>>N->[Cu+2]", at=(9, 4))
board.save("coordination.cdxml")
board.save("coordination.svg")
```

![氨与铜离子反应，长箭头连接反应两侧，产物中的短箭头从氮指向铜](../assets/coordination.svg)

这张预览用 `board.to_svg(frame="content", padding=10)` 收去页面留白。
长箭头分隔反应物和产物，产物中的短箭头从提供电子对的氮指向铜离子。

## 样式如何生效

| 设置 | 绘制行为 |
| --- | --- |
| `bond_length`、`bond_spacing`、`bond_spacing_abs` | 双键间距默认按实际键长的百分比计算。指定绝对间距后使用 pt。 |
| `line_width`、`bold_width`、`hash_spacing`、`margin_width` | 设置普通线宽、粗线宽、楔形键的排线间距以及键和标签之间的留白。 |
| `label_font`、`label_size`、`label_face`、`label_color` | 原子标签使用这一组设置。`FontFace` 可以组合粗体、斜体、下划线和化学式标志。 |
| `caption_font`、`caption_size`、`caption_face`、`caption_color` | 独立文字和图注使用这一组设置。显式传入的字号、颜色等优先。 |
| `foreground`、`background` | 文档的前景和背景颜色。 |
| `show_terminal_carbon_labels`、`show_non_terminal_carbon_labels`、`hide_implicit_hydrogens` | 控制碳标签和隐式氢的显示。 |
| `chain_angle` | 整理仅由普通单键组成的无支链开链时采用的链角。环系和指定保留的构象沿用各自的几何。 |
| `residue_wrap_count`、`residue_block_count` | 生物聚合物每行和每组的残基数。可在 `StyleSheet` 中指定，也可从 CDXML 模板继承。 |

样式要求显示碳时，新建分子和反应参与者都会写入可编辑的碳标签。隐藏隐式氢只改变显示，原子的 `NumHydrogens` 仍然保留。

已有 CDXML 的根设置和对象级覆盖具有不同作用域，详见 [Revvity 文档设置说明](https://support.revvitysignals.com/hc/en-us/articles/4408239581204-ChemDraw-Document-and-Object-Settings-of-a-ChemDraw-Document)。
独立运行下面的示例。A 继承根字号，B 的文字段明确设置了 15 pt。把文档默认字号调到 18 pt 后，再添加 C。
A 和 C 都显示为 18 pt，B 保持 15 pt。新建的 C 在导出时会写入已解析的字号。

```python
from math import isclose

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Text

doc = CDXMLDocument.from_string(
    '<CDXML CaptionSize="15" LineWidth="1.2">'
    '<page id="1" BoundingBox="0 0 180 90">'
    '<t id="2" p="10 25"><s>A</s></t>'
    '<t id="3" p="60 25"><s size="15">B</s></t>'
    "</page></CDXML>"
)
with doc.transaction():
    doc.root.caption_size = 18
    doc.root.line_width = 1.6

board = Canvas.from_document(doc, unit="pt")
a, b = board.find(Text)
assert isclose(a.size, 18) and isclose(b.size, 15)
page = board.pages[0]
page.text("C", at=(110, 25))
page.line((10, 50), (150, 50))
svg = board.to_svg()
cdxml = board.to_cdxml()
```

二进制 `.cds` 按 [CDX 记录结构](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/IntroCDX.htm)读取上述文档级设置。键距百分比和链角都可以带小数。固定键距在逻辑层使用正的 pt 数值，导出时自动转换为 ChemDraw 的负号标记。
读取器保留样式记录中显式指定的标签色和标题色。在一份自制的双色样式表上，ChemDraw 25.5 另存 CDXML 时会省略这两个覆盖值。
目前支持导出 CDXML 和 SVG，两者都带[创建程序标记](compatibility.md#创建程序与导出)。读取样式不会复制打印机设置，也不支持写回 `.cds` 或批量修改已有选区的样式。

## 按输入类型创建对象

在[分子和反应绘制指南](chemistry.md)中按 SMILES、MOL、RXN、InChI 或 RDKit 对象选择方法。
运行[双样式示例](../../examples/rdkit_drawing/draw.py)，对比 `teal.svg` 和 `compact.svg`，可以看到同一组分子在两种样式下的区别。

### 同位素和原子映射

样式表决定标签的外观。[质量数和原子配对](chemistry.md#同位素和原子映射)保存在分子图里。
需要在 ChemDraw 中继续另存时，可以用 `flatten_reactions=True` 导出页面级反应副本。

### 立体化学与 ChemDraw 另存

[从另存文件读回构型](stereochemistry.md)，了解哪些信息依赖非显示注释。

## 自动整理与手动整理

新建结构默认使用样式表的键长。要重新排布已有的分子、反应或缩写序列，请[显式调用整理命令](cleanup.md)。

### ChemDraw 原生整理对照

[36 份实测样例](cleanup.md#chemdraw-原生整理对照)分别记录了排版差异和另存带来的变化。
