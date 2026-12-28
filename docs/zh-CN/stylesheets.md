# 用 ChemDraw 样式表绘制分子和反应

[English](../stylesheets.md) | 简体中文

用 `Canvas.from_file("journal.cds")` 从 ChemDraw 样式表新建空白画布。添加页面后，分子、反应、箭头和文字都会继承 `board.stylesheet` 中的绘图设置。读取样式只需要基础包，无需安装 ChemDraw。

| 目的 | 入口 |
| --- | --- |
| 读取独立的二进制样式表 | `Canvas.from_file("journal.cds")` |
| 只取样式，忽略模板中的图元、页数和纸张尺寸 | `Canvas.from_stylesheet(path)`，可传 `.cds` 或 `.cdxml` 路径 |
| 打开原图并继续编辑 | `Canvas.from_file("drawing.cdxml")` |
| 复用或修改同一套设置 | `sheet = StyleSheet.from_file(path)`，再用 `Canvas(stylesheet=sheet)` |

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

## 按输入类型创建对象

安装 `cdxml-om[rdkit]` 后，可以在任何 `Page` 或 `Group` 上调用下表的方法。
在仓库中运行 `uv run --extra rdkit python examples/rdkit_drawing/draw.py`，
[完整示例](../../examples/rdkit_drawing/draw.py)会把同一组分子和反应用两套样式写入 `build/rdkit-drawing/`，每套都有 CDXML 和 SVG。
在命令末尾加上 `--stylesheet examples/rdkit_drawing/journal.cds`，即可用指定样式生成 `custom.cdxml` 和 `custom.svg`。

| 输入 | 方法 | 返回值 |
| --- | --- | --- |
| RDKit `Mol`，含可选的二维构象编号 | `molecule_from_rdkit(mol, at=…, conformer=…)` | `Molecule` |
| 单条分子 SMILES | `molecule_from_smiles(text, at=…)` | `Molecule` |
| 一段 V2000 或 V3000 MOL 文本 | `molecule_from_molblock(text, at=…)` | `Molecule` |
| 一条 InChI，需 RDKit 支持 InChI | `molecule_from_inchi(text, at=…)` | `Molecule` |
| RDKit `ChemicalReaction` | `reaction_from_rdkit(reaction, at=…)` | `Reaction` |
| 反应 SMILES，可包含试剂 | `reaction_from_smiles(text, at=…)` | `Reaction` |
| 一段 V2000 或 V3000 RXN 文本 | `reaction_from_rxnblock(text, at=…)` | `Reaction` |

接着上一段代码运行。文本方法接收完整的单条记录，调用方选择格式。完整 CDXML 文本用 `Canvas.from_string(text)` 打开。

```python
from rdkit import Chem
from rdkit.Chem import rdChemReactions

source = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
rxn = rdChemReactions.ReactionFromSmarts("[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]", useSmiles=True)
with board.transaction():
    aspirin = page.molecule_from_rdkit(source, at=(8, 2))
    ethanol = page.molecule_from_smiles("CCO", at=(12, 2))
    block = Chem.MolToMolBlock(Chem.MolFromSmiles("COC"))
    ether = page.molecule_from_molblock(block, at=(15, 2))
    equation = page.reaction_from_rdkit(rxn, at=(9, 6))
    equation.group.translate(0, 0.25)

carbon = equation.reactants[0].atoms[0]
assert (carbon.symbol, carbon.isotope, carbon.atom_map) == ("C", 13, 47)
assert [(a.atom_map, b.atom_map) for a, b in equation.atom_map] == [(8, 8), (47, 47)]
drawing = board.flush()
cdxml = drawing.to_cdxml()
exchange = drawing.to_cdxml(flatten_reactions=True)
svg = drawing.to_svg()
```

七个创建入口默认[自动整理](#自动整理与手动整理)新对象。打开 CDXML 时保留原图排版。

**分子**的 `at` 指原子坐标包围框的中心。程序在副本上重新生成二维坐标，将纵轴转为画布方向，
再把键长中位数缩放到样式表定义的长度。所有七个方法都可以用 `bond_length=…` 单独指定目标键长，单位跟随画布。
`Molecule.atoms` 按源原子顺序排列，可以继续编辑原子和键。原始 RDKit 对象保持不变。
生成二维坐标时，如果桥环的键过短或金属中心拥挤，程序会尝试其他布局。传入 `clean_up=False` 或用 `conformer` 选定二维构象，可保留原有方向和比例。

**反应**的 `at` 指第一行的水平中心和基线高度。反应物、箭头和产物依次排列，试剂在箭头下方。长反应式按页面宽度折行。
`equation.group` 支持平移、旋转和缩放，`reactants`、`products`、`agents`、`arrow` 和 `pluses` 可独立编辑。
`atom_map` 给出两侧匹配的原子对。CDXML 中的反应步骤用对象引用记录参与者、箭头和原子对应关系。
打开 CDXML 后，用 `page.reactions` 查找当前页可编辑的反应。若反应位于组内，也可用 `group.reaction` 访问。
程序能识别页面或组内的单步直箭头反应，包括 ChemDraw 另存时把 `scheme` 移到页面、绘图仍留在组内的情况。
`above` 和 `below` 分别保留箭头上、下的文字和分子。多步方案、多个箭头或参与者归属不明确时，
请通过[原生 OM](user-guide.md)读取原始步骤和引用。

### RDKit 与 ChemDraw 的表示差异

| RDKit 输入 | 处理方式 |
| --- | --- |
| 普通单键、双键和三键 | 写入相应键级。楔形、虚线等外观与键级分开处理。 |
| `DATIVE` 配位键 | 映射为 `BondKind.DATIVE` 和原生 [`Order="dative"`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Order.htm)。`B` 指向供体，`E` 指向受体。 |
| 芳香体系 | 在分子副本上进行 Kekulé 化，用交替单、双键绘制。 |
| 当前适配器无法保留语义的键或查询 | 例如 `DATIVEONE`、`ZERO` 和复杂 SMARTS 查询。导入会报错，画布保留之前的内容。 |

`N->[Cu+2]` 和 `[Cu+2]<-N` 都画成从氮指向铜的配位键。手绘可用 `molecule.bond(donor, acceptor, order="dative")`。
新建的图注按文字处理。反应物之间的 `+` 会带有 `InterpretChemically="no"`，避免 ChemDraw 把加号当作化学式解析并清除其他原子的电荷或自由基。

解析和绘制走同一套[画布事务](canvas.md)。`flush()` 提供当前草稿的快照。`begin_nested()` 可在外层事务中试画和回滚。
输入无效或表示不了时，方法会抛出异常。典型情况包括多条 MOL 记录、同侧重复的原子映射号、复杂 SMARTS 查询、缺少自旋信息的多自由基和不支持的键型。

### 立体化学与 ChemDraw 另存

需要保留金属中心的配体排列时，直接传入带标记的 RDKit 分子或 SMILES。
用 `Molecule.to_rdkit()` 从当前逻辑对象生成新的 RDKit 分子，包含当前二维坐标。
它也适用于反应中的单个参与物。读取不会提交画布事务。

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas()
page = board.add_page(width=12, height=7)
page.molecule_from_smiles("N->[Pt@SP1+2](<-N)(<-[Cl-])<-[Cl-]", at=(6, 3))
board.save("platinum.cdxml")

# 也可换成 ChemDraw 另存的文件
opened = Canvas.from_file("platinum.cdxml")
(drawing,) = opened.pages[0].find(Molecule)
pt = next(atom for atom in drawing.atoms if atom.symbol == "Pt")
assert pt.stereo_center.tag == "@SP1"
assert [a.symbol for a in pt.coordination_sites] == ["N", "N", "Cl", "Cl"]
mol = drawing.to_rdkit()
smiles = drawing.to_smiles()
```

| 构型 | 绘图与读回 |
| --- | --- |
| 平面四方 `@SP1–3`、三角双锥 `@TB1–20`、八面体 `@OH1–30` | 自动排布第一层配体。可用的普通单键用实楔和虚楔区分深度，配位箭头始终从供体指向受体。`atom.stereo_center.ligand_order` 给出各位置对应的局部键序号，空位或隐式氢记为 `None`。 |
| 阻旋单键 | 在 RDKit 中设置 `STEREOATROPCW` 或 `STEREOATROPCCW`，用轴旁的键画楔形。读回后检查 `bond.GetStereo()`。交换参照原子可能改变 CW/CCW 的写法。 |
| 联烯及较长的偶数累积双键 | `@AL1` 和 `@AL2` 用末端取代基的楔形方向区分。每个连接两条双键的碳都显示 `C`。检查 `atom.stereo_center.tag`，RDKit 的普通 SMILES 输出可能省略该标记。 |
| 四面体与烯烃 | 四面体使用有方向的楔形键和原生键序。已知 E/Z 由取代基的位置表达。未指定构型的立体双键画成交叉双键。相邻波浪线与已指定的 E/Z 冲突时，导入报错。 |

#### 如何比较配位构型

`atom.coordination_sites` 直接给出配体原子。平面四方按方形周边排列，对位相隔两项。
三角双锥和八面体的首尾两项是轴向配体，从第一项看向中心，其余配体按逆时针排列。
空位和括号内的氢都没有独立原子对象，用 `None` 表示。显式 `[H]` 有自己的原子对象。
`atom.coordination_hydrogen_sites` 列出括号氢所在的位置，从 0 开始计数。
例如，`F[Pt@SP1H]Cl` 和 `F[Pt@SP2H]Cl` 的前两个配体都是 F 和 Cl，后两项都是 `None`，
但氢分别在位置 3 和 2。

默认保留输入分子图。若接收方可能删除注释，用 `explicit_metal_hydrogens=True` 把金属上的括号氢画成独立的 H 和单键。
下面的铂有一个氢和一个空位，展开后只有空位是 `None`。

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=8)
drawing = page.molecule_from_smiles("F[Pt@SP1H]Cl", at=(6, 4), explicit_metal_hydrogens=True)
pt = drawing.atoms[1]
assert [a.symbol if a else None for a in pt.coordination_sites] == ["F", "Cl", None, "H"]
assert drawing.to_rdkit().GetNumAtoms() == 4
board.save("hydride.cdxml")
```

七个分子和反应绘制入口都接受该选项。反应物、试剂和产物分别处理。
只有已指定排列的 SP、TB、OH 金属中心会展开括号氢。配体上的氢、已有的 `[H]`、氘和原子映射号保持原样。
新增的 H 追加到原子列表末尾，没有映射号。`to_rdkit()` 和 `to_smiles()` 都保留这些原子。
选定二维构象或用 `clean_up=False` 保留原有排布时，程序在原配体之间匹配空出的方向。
若键角与支持的投影不符，会抛出 `ValueError`。

[RDKit 的排列编号](https://www.rdkit.org/docs/RDKit_Book.html#support-for-non-tetrahedral-atomic-stereochemistry)
取决于配体顺序。`molecule_from_smiles` 和 `reaction_from_smiles` 按原文中环号出现的位置记录邻接顺序，
再将括号氢和空位移到图的键序末尾，并换算排列编号。两者同时存在时，本库约定括号氢在前，空位在后。
等价空位或相同的括号氢可互换，氢与空位不能互换。

| 输入 SMILES | 按当前图的键序读回 | 编号变化的原因 |
| --- | --- | --- |
| `O[Mn@OH28](Cl)(C)(N)F` | `@OH10` | 空位从氧之后移到末尾 |
| `F[Pt@SP2]1(Cl)NCCN1` | `@SP3` | 环闭合键在图中排到末尾 |

比较两份文件时，先按原子身份或映射号对齐配体。`molecule_from_rdkit` 使用传入分子当前的键序和构型。
如果旧版解析器已经误读了环号或空位，请直接传入原始 SMILES。仅凭处理过的 Mol 无法确定原来的书写顺序。

`drawing.to_smiles()` 按 RDKit 写出的原子和环号顺序重新计算配位标记，也会补回 `@AL1` 或 `@AL2`。
用 `drawing.to_smiles(canonical=False)` 可以关闭规范排序。这两种写法都可能改变原文中的编号。
普通 SMILES 无法表达阻旋单键，遇到这种键时该方法会抛出 `ValueError`。请用 `to_rdkit()` 读出键的 `GetStereo()`。

#### 另存时保留了什么

ChemDraw 25.5 另存时可能删除金属中心的非四面体 `Geometry` 和 `BondOrdering`。
在带空位的三角双锥或八面体上，它有时还会写出 `Geometry="Tetrahedral"` 和四项键序。
重建文档时，本库保留这组原生引用。[四面体的四项键序](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_Geometry.htm)
不能直接当作三角双锥或八面体的配体顺序。
本库用不显示在图上的 `cdxml-om.stereo-center`、`cdxml-om.stereo-order` 和 `cdxml-om.atropisomer`
注释保留配位构型、局部顺序和阻旋方向。请保留这些注释。直接调用 `Chem.MolsFromCDXML` 可能丢失金属或联烯标记。

带构型的联烯使用原生 `Geometry="Tetrahedral"` 和 `BondOrdering`。四项引用指向轴两端的取代基键，
隐式氢用 `0` 占位。中心碳仍然只有两条双键。读取这类联烯不依赖项目注释。
只保存图像或先转成已丢失标记的二维 MOL，可能无法恢复原排列。当前不支持 RDKit 增强立体化学分组。

可运行[成对绘图示例](../../examples/rdkit_drawing/stereochemistry.py)，再读取
[ChemDraw 25.5 实际另存的对照文件](../../tests/fixtures/rdkit/stereochemistry.cdxml)、
[含有环闭合及空位的配合物](../../tests/fixtures/rdkit/Coord-check-33.cdxml)和
[同时带氢与空位的配合物](../../tests/fixtures/rdkit/Assay-Stage-Sites01.cdxml)。

```bash
python -m examples.rdkit_drawing.stereochemistry
python -m examples.rdkit_drawing.stereochemistry --read tests/fixtures/rdkit/stereochemistry.cdxml
```

#### 没有项目注释时怎样读取金属配位

用 `Canvas.from_file()` 打开 CDXML 后，可以直接读取 `atom.stereo_center`。
有明确标记时优先使用标记。没有标记时，逻辑层根据当前第一配位层的图形列出候选，
只有一个候选时才返回构型。移动配体后再次读取会重新判断。读取和重建都不会把推断结果写成项目注释。

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("complex.cdxml")
for drawing in board.pages[0].find(Molecule):
    for atom in drawing.atoms:
        if candidates := atom.coordination_candidates:
            print(atom.symbol, [c.tag for c in candidates])
            if atom.stereo_center is not None:
                print(atom.coordination_sites, atom.coordination_hydrogen_sites)
```

识别范围限于本库绘制的平面四方、三角双锥和八面体投影及其等价视图。程序按元素、氢计数、
键的连接关系和类型、相对键角及细端位于金属的楔形键进行匹配。固定角度模板的容差为 1°。
自动排版会倾斜缺少配体的平面四方，用轴向实楔和虚楔标明 T 形三角双锥的视角，
也会绕轴旋转部分八面体，避免不同构型画出相同的键角和楔形。若原生 `Geometry` 保留了配位类型，它能进一步限定候选。

#### 全部配位键都指向金属时，怎样选择视角

新建分子或反应时，如果分子只有一个已指定排列的立体配位中心，三角双锥或八面体的所有位点
都有实际供体，且每根配位箭头都指向金属，程序会自动选择观察方向。选定构象或传入 `clean_up=False` 会跳过视角搜索。
绘制下面的例子只需指定分子、位置和键长。`bond_length` 是画布单位下的中位键长，省略时使用样式表。

```python
from cdxml_om.canvas import Canvas

board = Canvas(unit="pt")
page = board.add_page(width=360, height=220)
complex_drawing = page.molecule_from_smiles(
    "[Co@OH4+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N",
    at=(180, 110),
    bond_length=26,
)
board.save("chelate.cdxml")
```

程序从多个方向投影理想多面体，优先让同一螯合配体的供体在金属周围相邻。它会按供体位置
重新安放配体，再在纸面上转动整幅图，比较键交叉、标签遮挡和键长变化。上例的两组供体均为顺式。
将环闭合写法中的 `@OH4` 换成 `@OH1` 后，第二组供体占据反式位点。两者和金属在空间中共线，
改变视角也会投影到金属两侧。程序可以让连接链绕到外侧，不能把这组供体改成顺式。
选角只在有限的候选中比较。小键长、大字号或多条反式连接链仍可能造成遮挡。

[配位箭头](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Order.htm)由供体 `B` 指向受体 `E`。
同一分子的其他单键可以用实楔或虚楔。对同一根配位键，ChemDraw 25.5.0.5789 显示箭头，
另存时会去掉楔形。把楔形放在 [`Display2`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Bond_Display2.htm)
也无效，该字段用于双键的第二条线。逻辑层新建这种组合时会报 `ValueError`。
读入已有文件时，程序保留原生显示字段，按箭头方向处理连接和 SVG 绘制。

**二维读回的条件。** 本库把等长的金属到供体方向投影到过金属的平面上，视点距金属为八个配位半径。
读取时，程序用键角反推空间方向，再用全部投影键长检验近远关系。各方向推得的比例尺相差须在 1% 以内。
因此即使去掉 `xyz`，相对长度仍可在这套投影约定内区分两个面。若把各键重新拉成等长，或移动单个供体，
这条线索可能消失。原生 [`xyz` 坐标](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/3DPosition.htm)
仍可为较早的等长图和部分占位的平面四方提供深度。缩放分子或组时，配位深度一起缩放。
这些方向只描述第一配位层。对于已知绝对手性的八面体，向读者表达手性还需遵循
[IUPAC 图示建议 ST-2.11](https://iupac.qmul.ac.uk/drawing/stereo.html)使用实楔和虚楔。
请保留项目注释，不宜假定 ChemDraw 或其他读图程序也会解读相对键长。

同一幅图可能对应不同配位类型，也可能无法区分镜像、氢和空位。
这时 `atom.stereo_center` 为 `None`，`to_rdkit()` 和 `to_smiles()` 不补写配位标记。
没有匹配的投影或氢计数不足以确定空位时，`atom.coordination_candidates` 为空。
任意手绘图可能超出这些约定。

#### ChemDraw 另存验证

同一批 490 个分子有 491 个金属中心，其中一个只写了 `@SP`，没有指定排列。
下表统计删除全部项目注释、用 ChemDraw 25.5.0.5789 另存后，能唯一确定原构型的中心数。

| 画法 | 平面四方 | 三角双锥 | 八面体 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| [原始对照](../../tests/fixtures/rdkit/native-coordination.zip) | 28 | 135 | 209 | 372 |
| [旧等长投影](../../tests/fixtures/rdkit/coordination-views.zip)，保留输入图，去掉 `xyz` | 46 | 141 | 216 | 403 |
| 旧等长投影，展开金属氢，去掉 `xyz` | 48 | 161 | 277 | 486 |
| [透视投影](../../tests/fixtures/rdkit/dative-perspective.zip)，保留输入图，去掉 `xyz` | 46 | 143 | 218 | 407 |
| 透视投影，展开金属氢，去掉 `xyz` | 48 | 163 | 279 | 490 |

透视组在打开文件前就去掉了 `xyz`、`Geometry`、`BondOrdering` 和项目注释。默认画法中，
58 个中心无法确定氢和空位的分布，另有 25 个中心连配位几何也有多种可能。
传入 `explicit_metal_hydrogens=True` 后，全部 490 个已指定排列的中心都能读回。
这里核对的是带原子身份的位点排列。相同配体互换后，排列号不同的两幅图可能代表同一化合物。
可按[逐中心参考表](../../tests/fixtures/rdkit/native-coordination.tsv)的 `neighbors` 和 `sites` 核对配体，
原子序号从 0 开始，`H` 表示原输入的括号氢，`-` 表示空位。
[另外 50 种全配位箭头排列](../../tests/fixtures/rdkit/dative-coordination.zip)也经过了 RDKit 三维识别验证。
同一压缩包还收录了 12 个部分占位的平面四方对照，默认画法能确定 8 个，展开氢后能确定 11 个。
透视组另有 50 种全箭头排列、同一双螯合骨架的 30 种排列和 104 个全顺式螯合样例。
双螯合骨架中，28 种能避开所有交叉，两种双反式排列的端点交替，各保留一次交叉。
这些补充对照都没有计入上表。

上表保留原生的 `NumHydrogens`。[CDXML 氢计数规则](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_NumHydrogens.htm)
规定省略该字段时须从价态推断氢数。再去掉它，原始对照能确定 101 个中心，展开氢并保留 `xyz` 的样例能确定 213 个。
其余样例中，未画出的位置仍可能有氢。

### 同位素和原子映射

上例产物把氧写在碳之前。程序按原始映射号确定配对，所以氧仍然对应氧，碳仍然对应碳。

| RDKit 输入 | 逻辑层 | CDXML 表示 |
| --- | --- | --- |
| `GetIsotope()` | `atom.isotope` 是质量数。天然丰度返回 `None`。 | `Element` 存原子序数，[`Isotope`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/properties/Atom_Isotope.htm) 存绝对质量数。`[2H]`、`[3H]` 都是氢，显示为 `D`、`T`。 |
| `GetAtomMapNum()` | `atom.atom_map` 返回原始正整数。未映射或输入值为 0 时返回 `None`。 | 新建时写入 `AtomID`，并用不显示的 `cdxml-om.atom-map` 注解保留原号。ChemDraw 可以重排 `AtomID`，因此导入时只从该注解恢复原号。 |
| 反应两侧共享的映射号 | `equation.atom_map` 是按映射号排序的原子对，每对依次为反应物原子和产物原子。 | [`ReactionStepAtomMap`](https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/ReactionStep.htm) 和 `ReactionStepAtomMapManual` 存每对原子的文档对象 `id`。重编对象编号会同步更新引用。 |

单侧出现的号和试剂上的号随原子保存，不参与配对。导入器遵循输入中明确给出的配对，不按元素或质量数猜测对应关系。
映射号不自动印在 SVG 上。替换带同位素的元素时会清除原质量数，改回原元素时会恢复。

**继续编辑时**，默认保存的 `cdxml` 会保留反应组合。**交给 ChemDraw 另存时**，建议用 `board.save("exchange.cdxml", flatten_reactions=True)`。
ChemDraw 25.5 另存嵌套反应时可能丢掉原子对应关系，选中整组时也可能无法执行 Clean Up Reaction。
交换模式在独立副本中把参与分子和步骤移到页面上，保留原始画布。
用 RDKit 2024.03.1 的 `Chem.MolsFromCDXML` 读取反应文件时也应使用交换模式，该版本会跳过组合内的分子。
外层组合混有其他对象，或解组会丢失自定义属性时，导出会报错。

读取交换文件时，遍历 `doc.reaction_schemes` 中各方案的 `reaction_steps`。本机 ChemDraw 25.5 另存带映射的反应后，
在 `scheme` 外的页面上还会写出一个只有 `id` 的空 `step`。统计整棵树的 `step` 会多算这个空节点。

RDKit 的 [CDXML 读取器](https://github.com/rdkit/rdkit/blob/master/Code/GraphMol/FileParsers/CDXMLParser.cpp) 可能按配对顺序把 8、47 重新编号为 1、2，单分子的 `AtomID` 也可能被忽略。需要原号时用 `Canvas.from_string(cdxml)`。
V2000 映射列只容纳三位数，大于 999 的编号应从源头使用 `forceV3000=True`。读取器拒绝会截断的字段、负映射号和超出 0 至 32767 的质量数。
若传入的 `Mol` 在创建时已经丢失原值，绘图层只能读取该对象当前的值。旧版 RDKit 还可能读不进配位键。

InChI 的[同位素层](https://www.inchi-trust.org/technical-faq/)用相对质量差表示标记。`InChI=1S/CH4/h1H4/i1+0` 中的 `+0` 明确指定 ¹²C，省略 `/i` 才表示天然丰度。
部分 RDKit 版本会丢掉 `+0` 或同一位置上的多种氢同位素。`molecule_from_inchi` 会核对回写的完整标识符，必要时恢复质量标记。
例如 `InChI=1S/H2O/h1H2/i1+2/hTD` 会得到 D、¹⁸O 和 T。无法复现原标识符时，导入会在修改画布之前报错。
InChI 不保存 RDKit 的映射号。需要保留映射号时，使用带映射的 SMILES、MOL 或 RXN 记录。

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

## 自动整理与手动整理

在页面或组上调用 `molecule_from_*`、`reaction_from_*` 和 `biopolymer_from_sequence` 时，
`clean_up` 默认为 `True`。即使在打开的 CDXML 里作图，也只整理这次新建的对象。
通过 `Canvas.from_file`、`from_string` 或 `from_document` 读取 CDXML 时，原有对象保留原排版。
查看对象、调用 `layout()` 和导出文件都不会触发自动整理。

| 对象 | 新建时的默认行为 | 手动整理已有对象 |
| --- | --- | --- |
| 分子 | 按分子图重新绘制并适配键长 | `canvas.clean_up_structure(mol, bond_length=…)` 保留原子包围框中心、对象身份和分子图。需要 RDKit。 |
| 反应 | 各参与者只绘制一次，再排列反应式并按需折行 | `canvas.clean_up_reaction(step, max_width=…)` 对齐页面或组内的单步直箭头反应，排列条件，补全缺失的分隔加号，保留各分子的内部画法。 |
| 用残基缩写绘制的生物聚合物 | 按组留白并折行 | `canvas.clean_up_biopolymer(chain, residues_per_line=…, residues_per_block=…)` 保留端基、交联键和已有的内部结构定义。 |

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

例如，`page.biopolymer_from_sequence("GlyAlaSer", kind="Peptide3", at=(4, 2))` 会画出三个相连的残基标签。
`DNA`、`RNA` 和 `Peptide1` 可直接输入单字母序列。自定义的 `Peptide` 或 `Biopolymer` 可传入标签列表。
新建标签不会推断原子级结构。每行和每组的残基数依次取自 `ResidueWrapCount` 和 `ResidueBlockCount`，
缺省值为 40 和 10。未传入 `residues_per_line` 时，程序还会按页面宽度和组的缩放比例提前折行。
各行都从左向右排列，较长的换行键沿行间空白折回。手动整理开链时，第一个残基或端基保持原位。
对已知核苷酸和氨基酸，显示标签与 ChemDraw 字典名分开保存，例如 DNA 中的 `C` 对应 `dC`。
原生另存后，即使 `SequenceType` 被省略，也可以从残基和有向骨架恢复序列，保留残基内嵌的结构定义。
环状骨架按正多边形排列。已展开为普通原子的骨架或有歧义的分支会被拒绝。

在仓库根目录运行 `uv run --extra rdkit python examples/rdkit_drawing/cleanup.py`。
[完整脚本](../../examples/rdkit_drawing/cleanup.py)会在 `build/cleanup/` 生成三组 CDXML 和 SVG。
`original` 保留输入构象并模拟手动编辑，`automatic` 使用默认创建方式，`manual` 打开原图后在副本上执行三条整理命令。

### ChemDraw 原生整理对照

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
uv run --extra dev --extra rdkit python -m pytest -q tests/roundtrip/test_native_cleanup.py tests/roundtrip/test_native_chains.py tests/roundtrip/test_native_reactions.py tests/unit/rdkit/test_native_structure_cleanup.py tests/unit/svg/test_native_cleanup_contacts.py
```

若要重新采集，在装有英文版 ChemDraw 25.5 的 Windows 桌面上运行下列 PowerShell 命令。
脚本用独立的 ChemDraw 进程处理副本，每次都需要新的输入和输出目录。

```powershell
$stage = "paired"
uv run --extra rdkit python -m tools.chemdraw_corpus.prepare_cleanup "build/cleanup-$stage" --stage $stage
.\tools\chemdraw_corpus\record_cleanup.ps1 -Source "build\cleanup-$stage" -Destination "build\cleanup-$stage-out" -Stage $stage
```

`paired` 比较原稿和项目稿。将 `$stage` 依次改为 `repeat`、`reproject`、`reclean` 或 `bare` 可单独复测后续阶段。
`repeat` 对已另存的项目稿执行原生命令。`reproject` 和 `reclean` 分别整理两轮原生稿，在配位样例中随后去掉注释。
`bare` 在整理前去掉注释。各阶段独立取用归档中的起始稿，避免前一次运行改变下一次的输入。
