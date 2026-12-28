# 立体化学与金属配位构型

[English](../stereochemistry.md) | 简体中文

安装 [RDKit 扩展](chemistry.md)后，可以画出结构，再从文件中读回构型。
检查 ChemDraw 另存结果时，先比较**配体占据的位置**。邻居顺序变化会改变排列编号。
[另存验证](#chemdraw-另存验证)列出了保留和去除非显示注释后的恢复结果。

## 立体化学与 ChemDraw 另存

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

![八组构型对照，涵盖金属配位、联烯、阻旋、四面体中心和烯烃](../assets/stereochemistry.svg)

[成对绘图脚本](../../examples/rdkit_drawing/stereochemistry.py)在每一组内使用相同的配体顺序。第一行左侧用箭头表示配位方向，右侧用实楔和虚楔表示深度。

### 如何比较配位构型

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

![左侧氢计入铂的标签，右侧独立 H 原子通过虚楔相连](../assets/hydrogens.svg)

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

### 另存时保留了什么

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
uv run --locked --extra rdkit python -m examples.rdkit_drawing.stereochemistry
uv run --locked --extra rdkit python -m examples.rdkit_drawing.stereochemistry --read tests/fixtures/rdkit/stereochemistry.cdxml
```

### 没有项目注释时怎样读取金属配位

用 `Canvas.from_file()` 打开 CDXML 后，可以直接读取 `atom.stereo_center`。
有明确标记时优先使用标记。没有标记时，逻辑层根据当前第一配位层的图形列出候选，
只有一个候选时才返回构型。移动配体后再次读取会重新判断。读取和重建都不会把推断结果写成项目注释。

```python
from cdxml_om.canvas import Canvas, Molecule

board = Canvas.from_file("platinum.cdxml")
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

### 全部配位键都指向金属时，怎样选择视角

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

![相同螯合连接在 OH4 和 OH1 两种构型下的投影，配位箭头均指向钴。](../assets/chelates.svg)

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

### ChemDraw 另存验证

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
