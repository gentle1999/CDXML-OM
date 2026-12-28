# 从空白画布重绘 S31 / Draw Figure S31 on a blank canvas

[中文画布指南](../../docs/zh-CN/canvas.md) · [Canvas guide](../../docs/canvas.md) · [完整脚本](draw.py) · [ChemDraw PNG](../../tests/fixtures/literature/feng-2026/FigS31.png)

| ChemDraw 原图 / Native PNG | 画布重绘 / Canvas SVG |
| --- | --- |
| ![S31 exported from ChemDraw](../../tests/fixtures/literature/feng-2026/FigS31.png) | ![S31 recreated with the Python canvas](../../docs/assets/FigS31.svg) |

Feng et al., supporting Figure S31 · © 2026 The Authors · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [来源及重绘说明 / Attribution and changes](#attribution-and-changes)

从仓库根目录执行。绘图只需要已安装的 CDXML-OM 和标准库。
Run from a checkout with CDXML-OM installed. The recipe needs only the library and Python.

```bash
python examples/feng_s31/draw.py build/feng-s31
python -m pytest -q tests/unit/canvas tests/roundtrip/test_canvas_feng_s31.py tests/roundtrip/test_canvas_import.py
```

`draw.py` 从 `Canvas()` 和 `add_page()` 开始，位置以左上角为原点，单位为厘米。
图中有 11 个能级，三条路径共用同一组起止对象。分子和标注用局部坐标定义。
参考图中的位置和能量已经人工整理进脚本，重复配体和环使用共用画法。运行脚本无需原文件。
`FigS31.cdxml` 保存可编辑的原生对象，`FigS31.svg` 用于指定画幅对照，`FigS31.vector.svg` 用于一般矢量输出。

The source measurements are expressed as physical positions and local motifs in `draw.py`.
The drawing reads no reference files. It creates the shared levels, attachment relationships,
molecular graphs and captions, then solves once for the editable CDXML and both SVGs.

## 画到已打开的文档中 / Draw on an existing document

`draw_on(page)` 在指定页面上使用同一套厘米坐标。下面在 S27 后面追加一页，保留第一页的内容。
The recipe takes a page in centimetres. This example keeps the first sheet of S27 and adds a second sheet for S31.

```python
from cdxml_om.canvas import Canvas
from examples.feng_s31.draw import SIZE_CM, draw_on

book = Canvas.from_file("tests/fixtures/literature/feng-2026/FigS27.cdxml")
page = book.add_page(width=SIZE_CM[0], height=SIZE_CM[1])
draw_on(page)
book.save("two-pages.cdxml")
book.save("second-page.svg", page=2)
```

## 继续编辑 / Continue editing

```bash
python examples/feng_s31/edit.py build/feng-s31/original
python examples/feng_s31/edit.py build/feng-s31/redraw --source build/feng-s31/FigS31.cdxml
```

[编辑脚本](edit.py)用 `Canvas.from_file()` 打开原始文档或刚重绘的 CDXML。
它通过蓝色路径选中间能级，把相距 8 mm 以内的“3.2”和“2-Kα”附到能级上，再向右移动 2.54 mm。
两个版本的路径顺序不同，脚本均通过颜色查找。分子下方另一处“2-Kα”保持原位。
脚本在同一笔[事务](../../docs/zh-CN/canvas.md#预览并提交一组编辑)里附着两个标注、移动能级，再用 `tx.flush()` 生成预览。
正常退出 `with` 后，脚本把已提交的预览保存为 `FigS31.edited.cdxml` 和 `FigS31.edited.svg`。这次编辑只改变水平排版。

The same [script](edit.py) opens the original or the redraw. It selects the
blue path by color, attaches the “3.2” and “2-Kα” captions within 8 mm of the
middle level, then shifts the level 2.54 mm to the right. The second “2-Kα”
under a molecule stays in place. The two attachments and the move share a
transaction. The script previews the result with `tx.flush()` and saves both
files after the transaction commits. The [round-trip test](../../tests/roundtrip/test_canvas_import.py)
checks the three nodes and two labels, reopens the file and reverses the
horizontal move. The SVG then matches its own starting drawing.

## 重测 / Repeat the pixel comparison

使用和 [SVG 矩阵](../../docs/zh-CN/svg-coverage.md)相同的 Playwright 和 Chromium。
准备好本地浏览器后，对照在离线页面中执行。The browser uses the existing
[SVG matrix](../../docs/svg-coverage.md) metrics, PNG and crop definitions.

```bash
uv run --with playwright==1.61.0 python -m playwright install chromium
uv run --with playwright==1.61.0 python -m examples.feng_s31.verify --report build/feng-s31/compare.html
```

新测量默认写入 `build/feng-s31/measurements.json`。常规测试核对[保留的测量](measurements.json)与当前绘图、
参考 PNG、比较代码和局部范围的指纹。仅 `verify` 重新启动浏览器统计像素。
The default tests check the hashes and retained evidence. Only `verify` runs a new browser comparison.

| 验收项 / Check | 结果 / Result |
| --- | --- |
| 可见节点与原图配对 / Visible node matches | 239 / 239 within 0.03 pt |
| 可见键的端点、键级、楔形方向和交叉 / Visible bonds | 254 / 254 |
| 嵌套片段 / Expandable fragments | 31 |
| 600 dpi PNG / Native crop | 5512 × 3484 |
| 整图前景 F1 / Foreground F1 | 97.131190% exact, 100% at 2 px |
| 局部对照 / Local regions | 8 / 8 at 2 px, no missed or extra foreground |
| 负对照 / Shift the profile 0.15 cm right | 75.960411% at 2 px |

2 像素容差允许前景在水平和垂直方向各偏移 2 像素。比较基于前景掩膜，不能证明逐像素颜色相等。
重绘保留了可见内容和相应的结构，未复刻原文档的对象编号、应用警告、打印信息、旧版备用图形或自动识别的反应步骤。
未在 ChemDraw 中重新打开新文件，也未重新验证能量计算或化学结论。

The tolerance permits a foreground match up to two pixels away on each axis.
This measures foreground positions. It does not check exact RGB values.
The redraw omits the original IDs, application warnings, print metadata, legacy fallback graphics
and inferred reaction schemes. It has not been reopened in ChemDraw. The tests cover drawing
and editing, without assessing the underlying chemistry or energy calculations.

## Attribution and changes

Adapted from supporting Figure S31 by Bin Feng, Guorong Li, Yafei Gao, Nobuyuki Yamamoto,
Maren Pink, Qian Peng and Jeremy M. Smith, [Hydrogen Isotope Exchange in Pyridine Catalyzed
by an Iron(II) Imido Complex: Counterion‐Directed Regioselectivity](https://doi.org/10.1002/anie.4646822),
*Angewandte Chemie International Edition* **65** (2026), e4646822.
© 2026 The Authors. Published by Wiley-VCH GmbH.
The drawing, its measurements and adapted drawings are covered by
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep this attribution with outputs.
The repository [MIT license](../../LICENSE) applies separately to the code.

The [reference record](../../tests/fixtures/literature/feng-2026/README.md) documents CDX
extraction, path removal, ChemDraw 25.5.0.5789 conversion and its single-sheet PNG preview.
This version relocates the crop origin, uses centimetres and shared local motifs, and creates
fresh native objects. The supporting material supplies the reference positions and values.
