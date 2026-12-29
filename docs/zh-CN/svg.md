# 导出和对照 SVG

[English](../svg.md) | 简体中文

已有 CDXML 文件时，可以直接把其中一页保存为独立的 SVG。渲染器按文档坐标绘制，使用标准库和
`lxml`，无需安装 ChemDraw、RDKit 或浏览器。原文档仍可继续编辑。

每份 SVG 都在 [`metadata` 元素](https://www.w3.org/TR/SVG11/metadata.html)中记录 CDXML-OM 和包版本。
`rdf:Description` 上的 `dc:creator` 和 `xmp:CreatorTool` 属性供程序读取，不占用绘图空间。详见[创建程序与导出](compatibility.md#创建程序与导出)。

[SVG 渲染特性覆盖矩阵](svg-coverage.md)列出了各项特性的参考图、已知偏差和复核命令。

## 对齐两个入口的画幅

两个接口都绘制求解后的 OM。画幅不同，同一组对象也可能看起来有位移或缩放。
两个入口的页号都从 1 开始。

| 调用 | 画幅 | 留白 | 诊断 |
| --- | --- | --- | --- |
| `canvas.to_svg()` 或 `drawing.to_svg()` | `"page"` | 0 pt | `strict=True` |
| `CDXMLDocument` 的 `doc.to_svg()` | `"auto"` | 2 pt | `strict=False` |

对照同一页时，用 `doc.to_svg(frame="page", padding=0, strict=True)` 对齐画布默认值。
有固定尺寸的参考位图时，还要为两边传入相同的 `raster_size=(width, height)`。
[字段编辑示例](user-guide.md#切换到画布继续编辑)用两个入口导出同一版结果。
渲染时不会重新排布分子。要调整分子排版，请调用[整理命令](cleanup.md)。

## 编辑后查看 SVG

先画一个羰基，再把氧原子向下移 16 pt。双键的两条线都会跟着转向。
渲染器直接读取内存里求解后的对象，第一次预览时无需先保存 CDXML。

```python
from cdxml_om.canvas import Canvas, StyleSheet

board = Canvas(unit="pt", stylesheet=StyleSheet(line_width=1.3, bond_spacing=18))
page = board.add_page(width=96, height=56)
molecule = page.molecule(at=(20, 20))
carbon = molecule.atom("C", at=(0, 0))
oxygen = molecule.atom("O", at=(40, 0))
molecule.bond(carbon, oxygen, order=2)
first = board.to_svg()

oxygen.page_position = (60, 36)
drawing = board.layout()
second = drawing.to_svg()
assert first != second
drawing.save("carbonyl.cdxml")
drawing.save("carbonyl.svg")
```

| 氧在 (60, 20) | 氧移至 (60, 36) |
| --- | --- |
| ![水平双键连到氧原子](../assets/carbonyl.svg) | ![移动后双键向右下方倾斜](../assets/carbonyl-moved.svg) |

`drawing.to_svg()` 和 `drawing.save("carbonyl.cdxml")` 使用同一份布局。
若要核对坐标，可用 `drawing.to_document()` 取得文档，通过 `Bond.begin` 和 `Bond.end` 找到两个节点。

OM 保留底层 XML 树。字段在读取时解码，编辑时写回对应的属性或文本。未编辑的数值拼写和
未知扩展可以随文档保留。SVG 使用单独的输出树。两种入口都只读取当前模型，
可参考[字段类型与迁移](compatibility.md#绘图字段的-python-类型)。

[自动排版](layout.md)在绘制前求出待处理的标签和边界。SVG、位置查询和 CDXML 导出复用同一版几何结果。
改变光栅尺寸只影响绘制。需要固定其他位置时，在编辑前设置
`doc.auto_layout = False`。
布局引擎和渲染器使用同一套[页面几何与分子连接图](architecture.md#布局和-svg-怎样共用坐标)。
修改独立箭头的 `head_3d` 后，原有外框会考虑箭头头部的实际范围。质粒图的引线可以由标记和
文字共同定位。用 [`resolve_page(page)`](layout.md#查看实际绘制位置) 查看这些端点的来源。隐式氧标签会计入
分子边界，无需在文档中添加文字对象。色谱斑点的自动标注按当前 Rf 绘制数值和位置，
需要沿用保存的基线时可设 `tracking=False` 或使用绝对定位。

## 导出单页

在仓库根目录运行以下命令，打开生成的 `reaction.svg` 即可查看结果。

```bash
python -m cdxml_om.svg examples/render_samples/02_reaction_and_resources.cdxml -o reaction.svg
```

![带黑红两种文字、单双键和资源表说明的反应页](../assets/render/02_reaction_and_resources.svg)

[反应样例](../../examples/render_samples/02_reaction_and_resources.cdxml)按图形内容取景的效果。

省略 `-o` 时，命令把 UTF-8 SVG 写到标准输出，诊断写到标准错误。`--page 2` 选择第二个
`<page>`。一张逻辑页面可以跨多张打印纸，`WidthPages` 和 `HeightPages` 不会拆分输出。
`--strict` 在遇到渲染诊断时返回非零状态，并保留已有的目标文件。

```python
from pathlib import Path

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

doc = CDXMLDocument.from_file("examples/render_samples/02_reaction_and_resources.cdxml")
svg = doc.to_svg(page=1, padding=2, strict=True)
Path("reaction.svg").write_text(svg, encoding="utf-8")

result = render_page(doc.pages[0])
assert result.svg == svg
print(result.bounds)
for issue in result.issues:
    print(issue.tag, issue.object_id, issue.message)
```

`doc.to_svg()` 的页码从 1 开始，`doc.pages[0]` 使用 Python 下标。每次调用都会读取当前内容。
`render_page` 返回 `SVGResult`，包含字符串 `svg`、画幅 `bounds` 和诊断元组 `issues`。
`strict=True` 时，`SVGRenderError.issues` 保留检测到的诊断。文档本身的解析和字段错误仍可抛出
`CDXMLError`。要检查 XML 约束和引用，请另行调用 `doc.validate()`。

坐标和留白的单位都是点，向右为 x 正方向，向下为 y 正方向。`padding` 默认为每边 2 点，必须是非负有限数。
Python 和命令行的 `--frame` 都支持下表中的三个名称。

| 取值 | 选择画幅的规则 |
| --- | --- |
| `auto` | 单页文档优先使用根元素的 `BoundingBox`。缺少该边界时，默认采用 `page`，指定输出尺寸后还会检查尺寸是否只与内容范围相符。 |
| `page` | 使用页面边界或宽高，缺失时按可见内容估算。 |
| `content` | 根据绘制对象估算范围。把对象移出原页面后可用此选项检查结果。 |

Python 还接受宽高为正且有限的 `BoundingBox`。要在同一画幅中比较两次编辑，可先用
`result = render_page(doc.pages[0], raster_size=size)` 保存第一次的结果，编辑后再调用
`doc.to_svg(frame=result.bounds, padding=0, raster_size=size)`。这里的 `size` 是原图像素宽高。
`result.bounds` 已含留白。固定画幅后，删除边缘图形也不会让其他对象随画幅移动。
当宽高都能精确对应同一个整数分辨率时，图形线宽仍按该像素网格取整。

要对齐 ChemDraw 的透明底 PNG，可向 `render_page` 或 `to_svg` 传入
`transparent_background=True`。此选项只去掉整页底色，保留图形内部使用的纸张颜色。
指定 `source_color_space="mac-generic-rgb"` 时，在混合渐变和淡化色之后将图形颜色从
Mac Generic RGB 转为 sRGB。默认值 `"srgb"` 保留原有 RGB 数值。嵌入的位图保持原色。
固定 300 dpi 画幅中，未旋转的位图覆盖整列像素，并从上边界下方的第一行开始绘制。
这只调整位图的位置和显示尺寸，内嵌的 PNG 和 JPEG 数据保持不变。
[本机样例对照](chemdraw-corpus.md)同时使用这两个选项和固定的 300 dpi 画幅，与 ChemDraw 导出的原件逐一对照。

## 填充、描边与高光

ChemDraw 可以将色块和轮廓保存为两个独立对象，各自具有颜色和图层顺序。
实心矩形、圆、斜椭圆和无箭头的实心曲线只填充到轮廓边界。轴线与页面平行的实心椭圆
保留描边。实心圆角矩形仍可用 `LineWidth` 计算圆角半径。改变 `raster_size` 时，
纯填充图形不会增加描边，极细轮廓按一个像素绘制。

固定 300 dpi 画幅下，矩形的角点和中心分开舍入时，渲染器按中心和轴端点计算正面和阴影的位置。
弧形细胞膜上，像素步长和方向都相同的连续线段可合并为一条弦，圆头沿共同的法线方向排列。
圆心仍保留原始精度。这两项调整不影响可编辑文档和普通矢量输出。

圆角矩形的高光由逐层缩小的圆角矩形组成。曲线高光分为 32 层，复用原始贝塞尔路径，
并裁剪到外轮廓以内。椭圆使用局部坐标下的径向渐变，旋转椭圆时保持页面上的光照方向。
方向相反的轨道瓣按整个轮廓的投影宽度计算高光，光照方向保持一致。
光斑位置根据轮廓估算，凹形边界附近仍可能存在偏差。Mac 颜色选项还会对图形用色和
淡化填充采用 ChemDraw 的通道取整方式。

## 上下标与化学式

`<s>` 的 `face` 是位标志。先解析这段文字的样式，再取 `face & 0x60`，这样可以同时保留粗体和斜体。

| 掩码结果（十进制） | 文字排版 |
| --- | --- |
| 0 | 保持正常基线与字号 |
| 32 | 整段下标，如 `<s face="32">2</s>` |
| 64 | 整段上标，如 `<s face="64">+</s>` |
| 96 | 自动化学格式，逐字符区分正文、计数和电荷 |

例如，`Alkenes.cdxml` 把 `1. OsO4` 放在同一段 `face="96"` 的文字里。步骤编号 1 留在基线上，
氧原子数 4 下沉。只有自动化学格式需要根据上下文判断。颜色或字体可以在化学式中途改变，
显式上、下标仍优先。指定了 `font` 而未写 `face` 的文本段使用常规字形。
两者都省略时，渲染器从相应的标签或图注样式继承。渲染不会改写原始文字或样式。

`Nucleophilic Substitution Sn2.cdxml` 中的 `PR'3 ( NR"3)` 也使用自动化学格式。
单引号和双引号表示取代基的撇号，两个 3 都是下标。旋转文字时，基线偏移随文字一起旋转。
对于保存了水平 `LabelAlignment` 的原子标签，节点明确指定的左右 `LabelDisplay` 优先。
例如 `Solid-phase Peptide Synthesis.cdxml` 里的氨基按 `NH₂` 显示。

上下标也会影响键端留白。`Creatine Synthesis.cdxml` 中，虚楔键从下方连到 `NH₂` 的 N。
下标 2 在右侧，键端只需避开 N，因此保留了原生图中的 8 条横线。
改用显式的 `<s face="32">2</s>` 同样得到这 8 条横线。
对于上下排列的 N 和 H，渲染器分别计算每行的边界。

## 哪些内容能画出来

- 分子沿用原子二维坐标和键的端点引用。支持常见单键、双键、三键、楔形键、虚线、波浪线、
  交叉双键和配位箭头。省略双键方向时，会参考相邻键与共轭环。相对间距过小时，
  多重键的线中心距至少为线宽的 2.5 倍。`BondSpacingAbs` 可直接指定绝对间距。
  平行笔画在同一原子标签前对齐。遇到保存了边界的 Arial CH₃、NH₃ 标签时，键端会考虑下标 3 的位置。
  对于带边界的常用 Arial 原子标签，渲染器沿键方向估算可见轮廓，保留 `MarginWidth` 指定的空隙。
  斜键可以靠近 O 的圆弧，也能避开 ¹³CH₂ 左上角的质量数。无法估算轮廓时，沿用文字边界估计。
  旋转单行原子标签时，键端的接触轮廓随字形旋转。`PAThr` 这样的居中 Arial 标签
  还会按字偶间距调整相连的键端。
- 普通实线或虚线单键过短时，几何层会尝试缩小从文档继承的留白，保留节点和键上显式指定的值。
  可绘长度不包括与相邻笔画的接缝重叠。标签之间仍无空间时，`resolve_page(page).issues` 和
  `render_page(page).issues` 都会指出这条键。严格模式会终止导出。
- 居中双键的两条线分别延伸到同侧支键。粗键和实心楔形键根据相邻笔画的方向确定端部切面。
  普通波浪键用三次贝塞尔曲线逐段绘制四分之一椭圆，波幅取 `BoldWidth` 的一半，末端可以停在波峰。
- `DoublePosition` 的方向依赖键的起点 `B` 和终点 `E`。例如 `Alcohol Metabolism` 的乙醛中，
  从 C 向上指向 O 的双键指定了 `Right`，第二条线的 x 坐标较小。仍锚定在原子中心的单字母标签
  会跟随两条线的中线，已有手动偏移的标签保持原位。
- 键级与显示线型分别解析。保存为 `Order="1.5"` 的键在省略 `Display2` 或指定
  `Display2="Solid"` 时只画一条线。`Display2="Dash"` 才明确要求第二条虚线。
  `Order="2.5"` 按双键绘制。CDXML 中保存的键级不变。
- 配位箭头以标签之间的可见距离为准，头部长最多为线宽的 10 倍，也不超过可见距离的三分之二。
  虚线楔形键沿两条斜边切出梯形短划，在每个没有标签的相连端预留一个 `HashSpacing` 的间距。
- `Order="ionic"` 使用一条键线，保留 `data-cdxml-order="ionic"`。在 [E82 和 D82](svg-coverage.md) 中，
  键 7 分别为实线和七段虚线。没有保存文字边界时，渲染器按相邻原子的方向摆放简单离子标签及其电荷。
- `Order="hydrogen"` 在 SVG 中保留为 `data-cdxml-order="hydrogen"`。
  [E83](svg-coverage.md) 没有指定线型，键 10 是实线。D83 加上 `Display="Dash"` 后为六段虚线。
  H02 另有 `Display2="DottedHydrogen"`，画成一排圆点。
- 每条 `Order="threecenter"` 键沿自身的 `B`、`E` 端点绘制，线型取自该键的显示属性。
  [E84 和 D84](svg-coverage.md) 都由两个 B 分别连向同一个 H，前者使用实线，后者指定 `Display="Dash"`。
  SVG 在键的 `g` 元素上保留 `data-cdxml-order="threecenter"`，并保留源文档中的键级。
  渲染器不会推断额外的键或连接点。
- `CrossingBonds` 指定的上层键按自身宽度、端点和留白裁切下层实线单键或粗单键。
  斜交时，切口与上层笔画平行。下层笔画可由一条 SVG `path` 中的多个封闭轮廓组成。
  [N25](svg-coverage.md) 中，两个硼标签之间的短键只露出两块三角形。单个正立 B 的圆弧按标签宽度估算。
  隐藏键 48 时，连接点 40 仍与氢原子相连。删除这条键后，孤立的 `MultiAttachment` 连接点显示为六臂星号。
- 缩写只显示标签，内部片段仍在 CDXML 中。`ColoredMolecularArea` 可按单个闭合键环着色。
  旧式图形引用可见的替代对象时，只绘制替代对象。
- 序列端基按 `ShowSequenceTermini` 显示或隐藏，节点上的设置优先于文档默认值。
  隐藏端基时，同时隐藏连接到它的键。在开启 `NumberResidueBlocks` 的同一生物聚合物片段内，
  各链重复的自动编号只绘制首个可见标记。其他片段和手动标注独立处理。
  没有独立 `Z` 值的立体标记跟随所属对象的图层。
  `ShowPerspective` 按三维坐标的深度淡化颜色，绘制顺序仍由图层决定。
- 使用 SVG 的 `text` 和 `tspan` 保留可选文字，支持多段字体与颜色、上下标、换行和旋转。
  标签缺失时可从元素、同位素、明确给出的氢数和电荷生成简单标签。
  单字母元素标签缺少文字边界且未旋转时，按原子位置居中。普通 Arial 字体的 B、H
  分别估算排版宽度和可见笔画范围，后者用于确定键端位置。
  末端 OH、OH₂ 标签缺少文字边界时，按相邻键的方向放置元素和氢数。
  化学格式中的自由基点 `•` 显示为上标。普通文字里的项目符号和水合物分隔符 `·` 保持原位。
- 支持常见直线、圆弧箭头、曲线、矩形、椭圆、括号和化学符号。内嵌的 PNG 和 JPEG 保留为数据 URI。
  椭圆弧箭头沿弧线确定接点，用接点到尖端的弦确定朝向。双头弧分别计算两端。
  保存了双轴的小于 90° 的弧按两端切线确定三次贝塞尔曲线的控制点。
  长弧在扣除箭头后按四分之一圈分段。两轴不垂直的椭圆保留原来的倾斜形状，
  例如两份快捷键表中的红色椭圆。
  三次贝塞尔曲线按路径上的极值确定边界，包含闭合曲段。
  方括号的端点顺序决定开口朝向，短边长度随长边变化。三条边在转角处分别收笔。
  渲染器不执行 OLE，也不从外部获取图片或字体。
- 两端同为 `HalfLeft` 或同为 `HalfRight` 的直线实心平衡箭头按 `ArrowShaftSpacing` 分开两杆。
  两杆等长时，尖端沿轴向各伸出杆间距的一半，半箭头内缘与箭杆内缘对齐。
  `ArrowEquilibriumRatio` 可缩短其中一杆。旧式 `ArrowType="Equilibrium"` 也使用这套几何规则。
- 在浏览器开发者工具中可用 `[data-cdxml-id="3112"]` 找到
  [S27](../../tests/fixtures/literature/feng-2026/README.md) 的一条双键。
  `data-cdxml-tag` 记录源标签。文件内没有 ID 的对象会省略 ID 属性。

### 表格和专用图形

| 样例 | 支持的内容 |
| --- | --- |
| N37 表格 | 每个子页面按 `BoundsInParent` 定位，缺失时使用子页面的 `BoundingBox`。格内沿用局部坐标，内容裁到格内。相邻格的同一条边只画一次。 |
| N46 TLC 板 | 用四角、原点线和溶剂前沿定位泳道。斑点位置和两位小数的标注随 `Rf` 更新。支持实心、空心、拖尾和侧刻度，嵌入图片的斑点会产生诊断。 |
| SDK 光谱 | 在给定绘图区内按 `XLow` 和 `XSpacing` 绘制等间距采样值、横轴刻度及可选的横轴标题。 |
| N48 通路图 | 支持 `1SubstrateEnzyme` 和 `Receptor`。主轴决定朝向，`EnzymeReceptorSize` 和 `NeckWidth` 分别控制开口和颈宽。 |
| [ChemDraw 26 自带样例](chemdraw-corpus.md) | 支持电泳泳道与条带、轨道、阴影和渐变。膜、螺旋与细胞器使用近似矢量轮廓。样例回归在页面和完整内容两种画幅下对照原件与两条 Canvas 创建路径。 |
| N49 质粒图 | 按中心、半径和总长度绘制圆环、起点、标记引线及区段弧形箭头。保留图内文字和页面上的独立图注。 |

[SDK 探针](../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml)中的 `400 0.2 500 0.5`
对应横坐标 0、1、2、3 上的四个纵坐标值。纵向按样本范围缩放，渲染不会改写 `Spectrum.data`。
目前只验证了以空白分隔的有限数值，至少需要两个值。其他编码、仪器专用坐标轴和完整的光谱导入流程仍待验证。
缺少绘图区、起点或非零间距时，该对象会产生诊断。
该探针的 ChemDraw 原图下边界经过横轴刻度数字。按原图尺寸对照时保留这一裁切，
用 `doc.to_svg(frame="content")` 可导出包含完整数字的图。

字体由查看器提供。替代字体、标签间距、双键方向、交叉留白和箭头形状都可能有差异。
渲染器不会推断缺失的分子布局，也不会给出化学正确性结论。无法绘制的页面对象会产生诊断，部分对象属性可能被忽略。
诊断为空只说明未发现已知问题。[字段覆盖情况](feature-support.md)和图形保真度分别评估。

## 虚线和点线如何随尺寸变化

| ChemDraw 原图 · D84 | CDXML-OM SVG |
| --- | --- |
| ![原图中两条虚线 B–H 键](../../tests/fixtures/svg/reference/D84.png) | ![渲染出的两条虚线 B–H 键](../assets/render/D84.svg) |

| ChemDraw 原图 · H02 | CDXML-OM SVG |
| --- | --- |
| ![原图中点线在水分子标签前终止](../../tests/fixtures/svg/reference/H02.png) | ![渲染出的点线在水分子标签前终止](../assets/render/H02.svg) |

普通虚线键按裁去标签留白后的长度分段，首尾都落在实线段上。环内侧的笔画较短，可能比外侧少一段。
交叉处的留白会遮住部分笔画，留白后的虚线延续原来的间距和位置。

默认导出使用文档中的点数。放大已有 SVG 时，线宽和间距一起缩放。ChemDraw 重新导出不同尺寸的
PNG 时，图形虚线和氢键点线会按像素取整。每段即使只差一小部分像素，重复多次后也会在长边上错开。

复现特定尺寸的 PNG 时，给 `doc.to_svg()` 或 `render_page()` 传入 `raster_size=(宽, 高)`。
例如，[S31](../../tests/fixtures/literature/feng-2026/README.md) 的参考图宽 5512 像素、高 3484 像素。

```bash
python -m cdxml_om.svg tests/fixtures/literature/feng-2026/FigS31.cdxml --raster-size 5512 3484 -o s31.svg
```

宽和高必须是正整数。渲染器按含留白的 `viewBox` 等比缩放，取宽、高两个缩放比例中的较小值，
把虚线段和氢键点线的间隔换算到像素网格。输出仍为 SVG，坐标单位仍是点。
普通虚线键按可见长度分段。键端靠近标签时，裁去的长度可能因导出方式而异。
例如 S31 的键 82517 在默认矢量图中有三段，按原图尺寸导出时有两段。
若原图经过裁剪或另加留白，请先核对两边的画幅。对照工具会自动读取 PNG 的像素宽高。

传入 `raster_size` 后，`frame="auto"` 还会逐边检查单页文档的 `BoundingBox`。
当水平或竖直的实心箭头、未旋转的矩形或椭圆、无箭头的三次贝塞尔曲线决定画幅边界时，ChemDraw 保存的边界可能比图形轮廓多出
约 0.5 点。渲染器在对应边上预留一个输出像素，另加以点为单位的 `padding`。
圆角框或多条曲线决定全部边界时，部分边的余量可能较小，详见[画幅测试](../../tests/unit/svg/test_raster_frame.py)
和[曲线测试](../../tests/unit/svg/test_curves.py)。
若四边各留出 1 点，只有在宽高指向唯一分辨率时才按同一规则换算。

如果宽高取整后只对应一种整数分辨率，渲染器还会按该分辨率确定画幅原点，并将矩形、椭圆、
普通实心箭头和无箭头曲线的线宽取整到像素。在 600 和 800 dpi 下，未旋转的普通矩形按边长和端点位置补画角部。
S31 的左界由箭头 87241 决定。按参考图尺寸推算出 600 dpi 后，
画幅左端从 172.24 点变为 172.56 点，圆角框两侧随之对齐。无法唯一确定分辨率时，渲染器沿用等比缩放和原线宽。
此时若缩略图中的半点余量已不足一个像素，渲染器会保留保存的边界。
省略 `raster_size` 或指定 `frame="page"`、`frame="content"` 时，画幅沿用原来的取值规则。

对于缺少根元素 `BoundingBox` 的单页输入，若只有内容范围能在取整误差内匹配目标宽高，
自动画幅会按内容裁图。整页也能匹配时优先保留整页。以 E84 为例，原生 PNG 为 590 × 312 像素，
用以下命令可以复现对照页的画幅。只需要紧凑的矢量图时，可改用 `--frame content`。

```bash
python -m cdxml_om.svg tests/fixtures/chemdraw/experiments/02/probes/inputs/E84.cdxml --raster-size 590 312 --strict -o e84.svg
```

若四条边都与已知图形轮廓吻合，渲染器还会用边界位置区分相邻的两种候选分辨率。
以 [B29](svg-coverage.md) 为例，601 dpi 至少需要 777 列，原图只有 776 列，因此选用 600 dpi。
在该画幅下，平衡箭头保留两条箭杆的原始宽度。平衡箭头的半箭头和带内凹曲边的实心反应箭头
会增加一个输出像素宽的轮廓线。配位键箭头只填充。

固定 300 dpi 画幅下，实心反应箭头只填充。水平箭头的上侧多覆盖一行像素，
竖直箭头的左侧多覆盖一列像素，尾端的箭头方向相反。实线箭杆与箭头凹口稍有重叠，
避免接缝透出背景。半箭头的直边与箭杆边缘对齐。对于斜向实线和实线箭杆，
ChemDraw 分别对笔宽在横、纵方向的投影取整。SVG 按相同的偏移量绘制实心四边形。
空心箭头和开放式箭头保留描边。

单页文档在自动画幅或固定画幅下与 300 dpi 导出尺寸相符时，渲染器按 ChemDraw 26 的导出网格
定位文字、调整上下标基线和部分字体的字距，并对表格边框与生物图形的笔宽取整。
当字号切换处的字符可能触发字偶距调整时，两段文字单独定位，仍然可以选取和复制。
圆角矩形的虚线从直边与圆角的切点开始。每个圆角细分成短贝塞尔曲线，减少虚线沿边框累积的偏移。
未提供目标像素尺寸时，独立 SVG 使用点坐标。

与 600 dpi 导出尺寸相符时，部分水平图注、原子标签及上下标
使用 ChemDraw 25.5 样例测得的基线偏移。旋转文字保留原来的基线。SVG 保留可选文字，
不嵌入字体。旧式 Symbol 中的希腊字母转成 Unicode。不同字体或查看器仍可能改变字形和位置。

下表来自 ChemDraw 25.5.0.5789 的同一张测试图。图幅为 200 × 478 点，每边另留 2 点，
`LineWidth="0.6"`，`HashSpacing="2.49"`。框线周期指一段虚线与随后的空隙之和。
[线型测试](../../tests/unit/svg/test_strokes.py)还检查了另一组线宽和间距。

| PNG 尺寸 | 框线周期 | 氢键圆点中心距 | 80 点长的虚线键 |
| --- | --- | --- | --- |
| 851 × 2010 | 20 像素 | 10 像素 | 13 段 |
| 1135 × 2679 | 28 像素 | 14 像素 | 13 段 |
| 1701 × 4018 | 42 像素 | 20 像素 | 13 段 |

因此，把第一张 PNG 放大一倍，框线周期会变成 40 像素。按接近两倍的尺寸重新导出第三张，
周期则为 42 像素。做像素对照时应使用实际导出尺寸。

## 与 ChemDraw 导出的 PNG 对照

| ChemDraw 原图 · B29 | CDXML-OM SVG |
| --- | --- |
| ![原图中普通箭头和两个反向半箭头](../../tests/fixtures/svg/reference/B29.png) | ![渲染出的普通箭头和两个反向半箭头](../assets/render/B29.svg) |

下面的平衡箭头有两条独立的线。用相同的缩放比例核对左下和右上的两个半箭头。

可以直接使用[矩阵收录的参考图](svg-coverage.md)生成 S27 和 S31 的对照页。HTML 内会保留文献署名。

```bash
python -m tools.svg_coverage compare FigS27 FigS31 -o build/energy.html
```

要对照自己的文件，请在本地准备同一份图的 CDXML 和 PNG。尽量使用相同的页面范围、边距和字体，保留原始分辨率。
在仓库根目录运行[对照工具](../../tools/svg_compare/)，用浏览器打开 `compare.html`。
重复 `--pair` 可把多组文件放进同一页。`--credit` 可添加署名，适用于本次命令中的所有图片。

```bash
python -m tools.svg_compare --pair drawing.cdxml reference.png -o compare.html
```

页面支持并排、滑动和差异三种视图。放大后可以同步拖动。橙色标记仅参考图出现的前景，蓝色标记
仅 SVG 出现的前景。HTML 内含参考文件和导出结果，分享前请核对分发许可。
使用 [Feng 等的 S27 和 S31](../../tests/fixtures/literature/feng-2026/README.md) 时请保留
作者、出处、CC BY 4.0 许可与转换说明。

浏览器按参考图的像素尺寸绘制两幅图，保留 SVG 宽高比。左上角完全透明的 PNG 使用
`α ≥ 128` 提取前景，其他图片按白底合成后最暗通道不超过 127 提取前景。
透明画布内有白色底板时，给 `python -m tools.svg_compare` 加上 `--on-white`。
这样只会比较底板上的可见笔画。覆盖矩阵对 N37、N46 自动启用此选项。
前景 F1 是两个方向命中率的调和平均值。零容差只计同一位置，2 像素容差会查找横纵各偏移
不超过 2 像素的邻域。空白背景不贡献分数，颜色和键的含义仍需人工核对。
浏览器只负责对照，导出 SVG 不需要参考图。
