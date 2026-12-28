# 整理分子、反应和生物聚合物

[English](../cleanup.md) | 简体中文

## 何时会改变排版

在页面或组上调用 `molecule_from_*`、`reaction_from_*` 和 `biopolymer_from_sequence` 时，
`clean_up` 默认为 `True`。即使在打开的 CDXML 里作图，也只整理这次新建的对象。
通过 `Canvas.from_file`、`from_string` 或 `from_document` 读取 CDXML 时，原有对象保留原排版。
查看对象、调用 `layout()` 和导出文件都不会触发自动整理。

| 对象 | 新建时的默认行为 | 手动整理已有对象 |
| --- | --- | --- |
| 分子 | 按分子图重新绘制并适配键长 | `canvas.clean_up_structure(mol, bond_length=…)` 保留原子包围框中心、对象身份和分子图。需要 RDKit。 |
| 反应 | 各参与者只绘制一次，再排列反应式并按需折行 | `canvas.clean_up_reaction(step, max_width=…)` 对齐页面或组内的单步直箭头反应，排列条件，补全缺失的分隔加号，保留各分子的内部画法。 |
| 用残基缩写绘制的生物聚合物 | 按组留白并折行 | `canvas.clean_up_biopolymer(chain, residues_per_line=…, residues_per_block=…)` 保留端基、交联键和已有的内部结构定义。 |

[RDKit 创建方法](chemistry.md)和[样式表](stylesheets.md)共同决定初始布局。下面的命令适用于已有对象。

命令中的长度采用画布单位。默认键长取自样式表，反应式的默认行宽取自页面宽度。
单个分子和带条件的箭头会整体放置，自身过宽时可能超出行宽。手动整理反应和残基链无需 RDKit。
三条命令都支持事务。在已有事务里执行时，每条命令都有独立的保存点，失败只撤销本次整理。

对直接放在页面上的反应，整理时固定原箭头中点。对组内反应，第一行以组的局部原点为中心。
程序按标签、键和文字的可见边界计算间距。反应物和产物之间各自用加号分隔，箭头下的试剂之间默认留白。
ChemDraw 有时会删除 `ReactionStepPlusses`，只留下文字。导入时，程序会在相邻参与者之间查找唯一的加号。
`step.missing_pluses` 给出尚缺的个数，只有显式整理才会补画。遇到多个可能的加号时，原始方案仍保留在 OM 中。

传入 `clean_up=False` 会沿用输入的二维构象，仍按 `at` 定位并统一缩放。指定 `conformer=…` 时也优先保留该构象。
SMILES 等没有坐标的输入仍需生成坐标。关闭整理后，反应排成一行，新建残基链也只排一行，组间不额外留白。
默认保留金属上的计数氢。需要将其画成独立原子时，在创建时显式传入 `explicit_metal_hydrogens=True`。
手动整理时，若配位中心有多种可能的排列，程序会等比缩放原投影，保留全部候选。若立体信息会改变，整理会中止。
对于没有立体标记、只有一个受体且供体都在末端的配位结构，程序在二维平面内挑选遮挡较少的方向，保留未指定的构型。

## 绘制缩写序列

例如，`page.biopolymer_from_sequence("GlyAlaSer", kind="Peptide3", at=(4, 2))` 会画出三个相连的残基标签。
`DNA`、`RNA` 和 `Peptide1` 可直接输入单字母序列。自定义的 `Peptide` 或 `Biopolymer` 可传入标签列表。
新建标签不会推断原子级结构。每行和每组的残基数依次取自 `ResidueWrapCount` 和 `ResidueBlockCount`，
缺省值为 40 和 10。未传入 `residues_per_line` 时，程序还会按页面宽度和组的缩放比例提前折行。
各行都从左向右排列，较长的换行键沿行间空白折回。手动整理开链时，第一个残基或端基保持原位。
对已知核苷酸和氨基酸，显示标签与 ChemDraw 字典名分开保存，例如 DNA 中的 `C` 对应 `dC`。
原生另存后，即使 `SequenceType` 被省略，也可以从残基和有向骨架恢复序列，保留残基内嵌的结构定义。
环状骨架按正多边形排列。已展开为普通原子的骨架或有歧义的分支会被拒绝。

## 打开已有文档并整理副本

下面的样例有一个分子、一条反应和一条肽链。两张预览都由本项目的 SVG 渲染器生成。
右图从左图的 CDXML 重新打开，依次执行三条整理命令。

| 保留输入排版 | 显式整理后 |
| --- | --- |
| ![倾斜的苯环、错位的反应和单行肽链](../assets/original.svg) | ![重排的苯环、对齐的反应和两行肽链](../assets/manual.svg) |

在仓库根目录运行 `uv run --locked --extra rdkit python examples/rdkit_drawing/cleanup.py`。
[完整脚本](../../examples/rdkit_drawing/cleanup.py)会在 `build/cleanup/` 生成三组 CDXML 和 SVG。
`original` 保留输入构象并模拟手动编辑，`automatic` 使用默认创建方式，`manual` 打开原图后在副本上执行三条整理命令。

<details>
<summary>查看从输入直接新建时的默认排版</summary>

![新建时自动排布的结构、反应式与两行残基链](../assets/automatic.svg)

可以对比手动整理后苯环的朝向。新建时按输入分子图生成布局，显式整理则以重新打开的对象位置为基准。

</details>

运行脚本生成输入后，在仓库根目录执行以下代码。只有这份样例按这个顺序选取对象。
使用自己的文件时，请先查看 `page.children` 和 `page.reactions`。

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("build/cleanup/original.cdxml", unit="pt")
page = board.pages[0]
structure, chain = (item for item in page.children if isinstance(item, Molecule))
with board.transaction():
    board.clean_up_structure(structure, bond_length=28)
    board.clean_up_reaction(page.reactions[0])
    board.clean_up_biopolymer(chain, residues_per_line=4, residues_per_block=2)

board.save("tidy.cdxml")
board.save("tidy.svg", strict=True)
```

## ChemDraw 原生整理对照

用 ChemDraw 25.5.0.5789 实测了 36 份图。每份图分别直接另存、用原生命令整理后另存、用本项目整理后另存。
最后在项目稿上再执行一次原生命令，共执行 72 次。四条路径都重新打开文件，再另存一次。
从项目稿到第一次另存，原子、残基、箭头端点和反应文字定位点的最大偏移为 0.0068 pt。
连同配位和标签对照在内，共核对 206 对先后另存的文件。两次另存之间，原子、残基和箭头端点的位置不变，
部分文字基线和边界框的单个坐标分量有 0.01 pt 的舍入差异。下表另行比较两套整理算法，忽略对象 ID 重排。

| 原生命令 | 样本 | 实测结果 |
| --- | ---: | --- |
| Clean Up Structure | 19 | 保留注释时，分子图、同位素、原子映射和指定构型均能读回。原生整理可能旋转分子或改变键长，项目按样式表设置键长。 |
| Clean Up Reaction | 10 | 平移对齐箭头中点后，参与者、条件和箭头端点的最大偏差小于 0.13 pt。加号按可见框中心单独比较，偏差小于 0.02 pt。 |
| Clean Up Biopolymer | 7 | 5 条常规序列的残基中心与首次原生整理结果相差不超过 0.021 pt。另 2 条的末行只有一个残基，ChemDraw 把它移到了网格下方，项目保持等行距。 |

**配位构型需要保留足够的证据。** 对这 9 个金属中心，原生整理后立即删除非显示注释，只有 1 个仍能从二维图唯一确定。
另有 3 个各剩两种可能，5 个无法确定。若构型仍已知，先用 `clean_up_structure` 重新投影，再移除注释并交给 ChemDraw 另存，
两轮都能仅凭二维图读回全部 9 个构型。证据不足时，排版会保留原有的歧义。部分原生稿的标签完全遮住了一条配位箭头，
此时严格 SVG 渲染会报告空间不足。显式整理可重新留出箭头空间，打开文件本身保留原图。

通用残基样例再次执行原生命令时移动了约 1.01 pt。`Rpluses` 原稿已有两条化学解释警告，
首次原生整理给两个加号又加了警告。项目整理后另存和第二轮原生整理都只保留原有两条。
要将组合内的反应交给 ChemDraw 继续整理，可用 `board.save("exchange.cdxml", flatten_reactions=True)` 导出页面级反应副本。

回归测试直接读取[原始输入、另存文件和菜单执行记录](../../tests/fixtures/rdkit/native-cleanup.zip)，无需安装 ChemDraw。
在仓库根目录运行以下命令即可复测。

```sh
uv run --locked --extra dev --extra rdkit python -m pytest -q \
    tests/roundtrip/test_native_cleanup.py \
    tests/roundtrip/test_native_chains.py \
    tests/roundtrip/test_native_reactions.py \
    tests/unit/rdkit/test_native_structure_cleanup.py \
    tests/unit/svg/test_native_cleanup_contacts.py
```

若要重新采集，在装有英文版 ChemDraw 25.5 的 Windows 桌面上运行下列 PowerShell 命令。
脚本用独立的 ChemDraw 进程处理副本，每次都需要新的输入和输出目录。

```powershell
$stage = "paired"
uv run --locked --extra rdkit python -m tools.chemdraw_corpus.prepare_cleanup "build/cleanup-$stage" --stage $stage
.\tools\chemdraw_corpus\record_cleanup.ps1 -Source "build\cleanup-$stage" -Destination "build\cleanup-$stage-out" -Stage $stage
```

`paired` 比较原稿和项目稿。将 `$stage` 依次改为 `repeat`、`reproject`、`reclean` 或 `bare` 可单独复测后续阶段。
`repeat` 对已另存的项目稿执行原生命令。`reproject` 和 `reclean` 分别整理两轮原生稿，在配位样例中随后去掉注释。
`bare` 在整理前去掉注释。各阶段独立取用归档中的起始稿，避免前一次运行改变下一次的输入。
