# ChemDraw 语料与应用证据

[English](../chemdraw-corpus.md) | 简体中文

真实应用语料登记在
[`tests/fixtures/chemdraw/manifest.json`](../../tests/fixtures/chemdraw/manifest.json)。清单引用
`tests/fixtures/` 下各自原路径的文件，不重复保存副本。语料工具会检查仓库相对路径、SHA-256、来源记录、
再分发许可文件、应用元数据和生成索引。
本批已收到文件的只读检查结果见[人工采集审查报告](../../tests/fixtures/chemdraw/manual/intake-review.md)。

59 份语料中，11 份来自贡献者手工导出，39 份由 Windows ChemDraw 原生接口创建，7 份由 Skydive 回传。
这 57 份文件均已获准按项目 MIT 许可分发。手工导出批次的原始保存日期未知，`exported_on` 仍为 `null`。
另有 2 份固定版本的 RDKit 样例，文件内的 `CreationProgram` 指向 ChemDraw 6.0.1。
这两份旧文件单列，不计入 V0.2 的 50 份目标。

[实验 01](experiment-01.md) 在 13 份文件上执行 26 次成对检查，[实验 02](experiment-02.md) 新增 39 份文件和 78 次检查。
[实验 03](experiment-03.md)新增 7 份文件和 14 次检查。部分样例记录实际导出与目标语义的差异。
[118 条应用证据](../../tests/fixtures/chemdraw/application-evidence.json)中有 116 条通过。
58 份文件通过了零编辑和受控编辑两种场景。`mol1` 两次均有标签重叠和新增 H 查询标签，状态保留为 `partial`。

版本和特性索引从清单生成。编辑清单后先重新生成索引，再检查整个语料：

```bash
uv run --no-sync python -m tools.chemdraw_corpus index
uv run --no-sync python -m tools.chemdraw_corpus validate
```

`validate` 会检查哈希、来源字段、应用声明与 XML `CreationProgram` 值的一致性、许可文件路径、两个生成索引和
登记的应用证据。特性标签只说明 XML 文件实际包含的结构，不表示 CDXML-OM 已为其提供类型或化学解释。验证器会检查少量内置
结构探针的标签；新标签可通过 `feature_evidence` 记录匹配的 XML 标签或属性及来源观察，不受当前探针列表限制。

## 本机 ChemDraw 26 自带样例

macOS 版 26.1.0.6801 的样例目录是
`/Applications/ChemDraw.app/Contents/Resources/SpecialPurpose/Samples`。
其中 **36 份 CDXML** 共含 37,240 个页面元素，涉及 30 类 XML 标签，含 36 张图纸和 51 个表格单元页。
单份文件最多覆盖 15 类。如果只想看齐 30 类，可选下面这组最少的 7 份文件。

| 文件 | 可查看的内容 |
| --- | --- |
| `Constitutional Isomerism.cdxml` | 反应步骤、化学属性与对象关联 |
| `Human Insulin.cdxml` | 凝胶电泳板、泳道、条带和标记 |
| `JAK STAT Pathway.cdxml` | 生物图形与曲线 |
| `Shortcuts Cheat Sheet.cdxml` | 分子着色区域 |
| `Vasopressin Peptides.cdxml` | 表格、单元页与边框 |
| `b-Cypermethrin (stereochemistry).cdxml` | 括号组和附着关系 |
| `pBI Plasmid.cdxml` | 质粒图、区段与标记 |

**唯一的视觉参照是 ChemDraw 打开样例原件后直接导出的 PNG**。在 Mac 上装好开发依赖后，
从仓库根目录运行第一条命令。已有全套导出图时，第二条命令校验缓存并重跑对照。

```bash
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m tools.chemdraw_corpus samples --export-native --raster-width 1600
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m tools.chemdraw_corpus samples --raster-width 1600
```

仓库保存[输入清单](../../tests/roundtrip/chemdraw_samples.json)和
[原生参照数据](../../tests/roundtrip/chemdraw_samples_native.json)，固定原件及原生 PNG
的 SHA-256、应用版本、尺寸、裁切原点和每张图的差异上限。绘图和图像保留在本机。
`CHEMDRAW_SAMPLES` 或 `--samples-dir` 可指定样例位置，`--output-dir` 改变输出目录，
`--native-dir` 指定原生导出目录。CDXML 字节改变后需要重新导出。缺图、版本或哈希不符时
默认报错。显式指定 `--structure-only` 才会跳过原生对照，此模式下原生结果为空。

1. 用类型化参数在 `Canvas.from_template` 创建的空白画布上逐个添加
   [Canvas 组件](canvas.md)，另外用 `Canvas.from_string(...).rebuild()` 从可编辑句柄重建。
   两条路径都重新分配编号，检查层级、绘制顺序、文字、样式、坐标和 25,892 个引用位置的目标。
   有 8 份原件复用了编号，所有新文件均须在重开后通过校验。
2. 加上 `--export-native` 后，[AppleScript](../../tools/chemdraw_corpus/export.applescript)
   逐一用 `/Applications/ChemDraw.app` 打开 108 份临时副本，保存 PNG，仅关闭已核实的副本。
   `native/` 存放原件导出图，`native/created/` 和 `native/rebuilt/` 分别存放项目从空白创建、
   从逻辑重建的 CDXML 经 ChemDraw 独立打开后的导出图。每个目录的清单记录输入和输出哈希。
   每份项目文件的原生 PNG 都要与对应原件的原生 PNG 逐字节相同。
3. 两份新文件的 [SVG](svg.md) 采用原生导出的固定画幅和 300 dpi 尺寸。将 SVG 与原件原生图
   分别铺在白底上，统计任一 RGB 通道差值大于 32 的像素，并计算通道平均绝对误差。
   全图或 8 × 8 分区内的差异超限，命令都会失败。初次标定时在已知差异上增加了少量余量，
   全图为像素总数的 0.01%，每个分区为平均分区面积的 0.2%，通道平均绝对误差为 0.015。
   画幅原点和各项上限保存在原生参照数据中，重跑时保持固定。`report.json` 的
   `native` 逐份列出实测值和上限。通过回归仍可能看见字体、渐变和生物图形轮廓的差异。
4. 另行检查项目内部 SVG 一致性，覆盖保存前、重开后、页面和完整内容两种画幅。
   `--raster-width` 额外用 resvg 和本机字体检查固定宽度的页面图。28 份可严格渲染，
   其余 8 份原件中有 18 条曲线的控制点不足、3 条键的投影端点重合。

样例的页面、完整内容和原生画幅 SVG 统一使用 Mac Generic RGB，切换画幅时线条和填充用色保持一致。
直接打开 `build/chemdraw-samples/index.html` 即可离线对照。滑动分界线时左侧固定为原件的
ChemDraw 导出图。右侧可选空白创建或逻辑重建，再选择项目 SVG 或 ChemDraw 复开图，
双击要检查的边缘或点“1:1 像素”按原生尺寸查看。在同一样例的对齐视图间切换时会保留查看位置。
“实时差异”使用浏览器当前的渲染，黑色表示相同。“回归标记”将报告中计入差异的像素标红，
以原件的灰度图作底图。点“定位差异”可放大到 8 × 8 分区里差异像素最多的一格。
透明标记层保存在 `differences/`，使用与统计相同的 300 dpi 像素网格和阈值。
`compare.html` 打开时两侧都显示原生图，点“原生导出记录”查看三组哈希。
`single/` 提供内嵌两份新 CDXML 的独立单页，`all-files.html` 还内嵌所有样例生成的 CDXML
和可选的页面 PNG。顶层有 `report.json` 和逻辑重建的 CDXML、SVG，`created/` 存放空白创建的文件，
`content/` 存放完整内容 SVG，`aligned/` 和 `created/aligned/` 存放对齐原生画幅的 SVG。

可选的离线浏览器测试会把单页 HTML 单独复制到其他目录，断网检查图片解码、滑块、
生成方式切换和回归标记。它使用微型测试数据检查界面，不参与原生图的差异计算。

```bash
uv run --no-sync --with playwright==1.61.0 python -m playwright install --only-shell chromium
uv run --no-sync --with playwright==1.61.0 python -m pytest -q tests/roundtrip/test_sample_native.py -k standalone_viewer_offline
```

[独立示例](../../examples/chemdraw_samples/draw.py)可在没有 ChemDraw 的机器上从零创建包含全部
30 类标签的 `components.cdxml` 和 `components.svg`。只有默认目录不存在且未设置环境变量时，
pytest 才会跳过本机样例测试。命令行工具始终要求完整且匹配的 36 份文件。

```bash
uv run --no-sync python -m examples.chemdraw_samples.draw
uv run --no-sync pytest -q tests/roundtrip/test_chemdraw_samples.py tests/unit/svg/test_sample_components.py
```

运行下条命令还可单独对照这张覆盖 30 类标签的绘图。首次生成的文件与它的两份重建件分别交给
ChemDraw 导出，使用单独的[原生参照数据](../../tests/roundtrip/chemdraw_components_native.json)。
对照页位于 `build/chemdraw-samples/example/compare.html`，原生图在 `native/example/`，
和 36 份安装包样例分开统计。离线复查时将 `--export-native` 改为 `--compare-native`。

```bash
uv run --no-sync --with resvg-py==0.6.0 --with pillow python -m examples.chemdraw_samples.draw --export-native
```

## 大型反应能量图

| S27 · ChemDraw | S31 · ChemDraw |
| --- | --- |
| ![S27 反应自由能图](../../tests/fixtures/literature/feng-2026/FigS27.png) | ![S31 反应自由能图](../../tests/fixtures/literature/feng-2026/FigS31.png) |

两张参考 PNG 由 ChemDraw 导出。[Feng 等人的补充图 S27 和 S31](../../tests/fixtures/literature/feng-2026/README.md)，© 2026 原作者，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

[图 S27 和 S31](../../tests/fixtures/literature/feng-2026/README.md)来自 Feng 等人的论文补充材料。
这两份文件按 CC BY 4.0 单独署名，未计入上面的 59 份应用语料。
[回归测试](../../tests/roundtrip/test_feng_energy_diagrams.py)可以离线运行，无需安装 ChemDraw。

```bash
uv run --no-sync pytest -q tests/roundtrip/test_feng_energy_diagrams.py
```

测试对照原件检查两次读写及定点编辑后的完整 XML，核对 939 条键、18 个能量标签，
并从反应步骤经兼容图形追踪到对应的箭头。测试还会读取 S27 的两块 `ColoredMolecularArea`，
逐一核对 16 条键的正向和反向引用，验证键 ID 更新、删除保护和填充颜色修改。

在 Windows x64 上用 ChemDraw 25.5.0.5789 另存并重开 S27 副本时，原拼写的两块区域都保留了。
只改一处为全小写，另存后剩一块。两处都改为全小写，另存后两块都消失了。
[转换标签](compatibility.md#分子着色区域)后，两份副本都保留了两块区域、对应颜色和全部 16 条键引用。
ChemDraw 另存时可能重新分配区域 ID 或调整 `BasisObjects` 的顺序，
因此实机对照按区域所属片段、颜色和键集合核对。

## 添加来源文件

需要从真实 ChemDraw 人工创建新语料时，按[人工采集目录与创建清单](chemdraw-manual-checklist.md)逐项保存；该清单不是现有 fixture，也不会自动登记 manifest。

只添加来源可追踪的文件。记录 SHA-256、应用、版本、平台（未知时填 `null`）、特性标签、来源路径或贡献者、获取
日期和再分发状态。清单验证器支持以下来源形式：

- `upstream-repository` 要求固定提交、来源路径和 URL、获取日期；允许再分发时还要提供来源项目许可文件。
- `chemdraw-export` 记录贡献者、导出和获取日期以及来源说明。贡献者报告的导出日期未知时写 `null`；获取日期仍为必填。
  人工导出使用 `contributor-reported-export`。原生自动采集使用 `automated-export`，另附 `reopen_record`。
  检查器按输出名、哈希、版本和带时区的采集时间核对原始记录。采集时的首次重开不计入成对应用验证。
- `user-authored` 记录创作者、创作和获取日期、来源说明，以及已知的权利人和权利依据。未知创作日期可写 `null`。

未知值保持为 null；不要仅凭 XML 属性推断生成应用。已有文件保留原路径，并在清单中引用它们；不要复制到版本或特性
目录。`versions/index.json` 和 `features/index.json` 是生成索引，不是额外的 fixture 副本。

[60 项清单](chemdraw-manual-checklist.md)的采集进度如下。

| 类别 | 已收集 | 已观察的结构和余项 |
| --- | ---: | --- |
| 分子 | 13/13 | 电荷、同位素、查询键、稠合环、缩写、多片段 |
| 立体化学 | 9/9 | 实楔、虚楔、R/S、E/Z、交叉双键、增强立体组和未指定构型 |
| 键 | 4/8 | 已有单、双、三键组合及配位、波浪、交叉键。芳香、离子、氢键和三中心键仍待采集 |
| 反应 | 10/10 | 角色引用、加号、条件、映射、分支和多步反应 |
| 文档 | 14/15 | 多页布局、嵌套组、富文本、资源、曲线、注释、标签、交叉键及嵌入 PNG。仍需可读的表格 |
| 高级对象 | 0/5 | 聚合物括号、TLC、光谱、生物形状、质粒图均待采集 |

以上仅是 fixture 中观察到的结构，不代表类型化支持或兼容性声明。
特性索引中的 fragment 数量只统计 page 的直接子 `fragment` 元素；nickname 展开结构中的嵌套 fragment 不算作单独的页面片段，也不据此断言它是独立分子。
文件名为 `mol-query-atom-wildcard.cdxml` 的源文件实际记录了 `NodeType="GenericNickname"` 和包括 `X` 在内的 `GenericNickname` 值；manifest 只登记这些原始属性，不据此断言存在 wildcard-query 语义。同样，`NumHydrogens` 属性本身不能证明隐式氢行为。

## 准备 ChemDraw 候选文件

批量检查现有语料时，可使用 [ChemDraw 实机任务包](skydive.md)。其中 B、C 两组由下面的候选生成器生成，输入文件使用短文件名，配对清单同步记录该文件名和原始哈希。

为一个 fixture 准备无编辑序列化文件和一个受控类型化编辑文件：

```bash
uv run --no-sync python -m tools.chemdraw_corpus prepare-candidates \
  --fixture mol1 --output-dir /tmp/cdxml-om-mol1-candidates
```

默认的 `--edit auto` 将第一个有坐标的节点沿 x 正方向移动 1 个单位。没有合适节点时，依次尝试页面或组内文字、嵌入图片、现有颜色。
可指定 `node-x`、`text`、`font`、`image-x` 或 `color`，目标缺失时会报错。
`font` 将首个有字体的文本段改用表中另一种字体，`color` 选择色表中已有的不同非灰色条目。
命令会写出两个候选文件及 JSON sidecar，其中包含来源和
候选文件哈希。sidecar 会明确标记这些文件只是候选，不是应用证据。若目标文件已存在，命令会拒绝覆盖，除非指定
`--force`。

在 ChemDraw 中打开每个候选文件，另存为独立输出文件，关闭后重新打开保存的输出。对受控编辑文件，确认预期的坐标、文字或资源改动仍在
且文档可正常打开。将候选输入、ChemDraw 保存的输出、sidecar 和可选截图或导出证据放在仓库相对路径下，再登记应用证据。
验证器允许候选输入哈希不同于源 fixture 哈希；它分别检查来源链接、sidecar 候选记录、输入哈希和保存输出哈希。

[`application-evidence.json`](../../tests/fixtures/chemdraw/application-evidence.json) 中的记录必须包含 fixture ID、场景、
被测应用/版本/平台、日期、结果（`passed` 或 `failed`）、来源哈希、候选 sidecar 和输入哈希、ChemDraw 保存的输出路径/哈希、操作和观察结果。截图或其他
artifact 可选；若提供，则会检查其哈希。使用以下命令验证记录：

```bash
uv run --no-sync python -m tools.chemdraw_corpus validate-evidence
```

验证器会检查来源链接、哈希，并确认输入和输出都能解析为 CDXML。它无法观察 ChemDraw 的实际执行，也无法证明记录的观察
描述真实。只有在 `zero-edit-save-reopen` 和 `controlled-edit-save-reopen` 两种场景都有通过的记录、且清单证据 ID 完全匹配时，
才将状态设为 `chemdraw-verified`。失败运行可登记在 `partial` 状态中，但不能用于确认验证通过。在两种场景都通过前，保持
`not-verified` 或 `partial`。样例说明中的用户报告视觉观察缺少本语料要求的成对
保存/重开记录，因此不计入这里。

核对回传文件时可以离线运行验证器。复现实机操作需要 ChemDraw。
原始观察表的 build 为 5709，保存文件和已安装程序均为 5789。证据按写出版本登记，同时保留差异说明。
