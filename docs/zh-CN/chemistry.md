# 从 RDKit 和文本绘制分子与反应

[English](../chemistry.md) | 简体中文

在 `Page` 或 `Group` 上调用创建方法即可得到可编辑的分子或反应。请先[安装 RDKit 扩展](../../README.zh-CN.md#从源码安装)。
已有 CDXML 可以[直接打开](canvas.md)并保留原图排版。要画缩写残基序列，请看[生物聚合物整理](cleanup.md)。

## 按输入类型创建对象

在仓库中运行 `uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py`，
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

## 在同一页画三个分子和一条带原子映射的反应

在仓库根目录运行。下面先读取[模板的样式](stylesheets.md)，再创建空白页面。
若已有 `board` 和 `page`，可以跳过这一段。

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_stylesheet("examples/rdkit_drawing/teal.cdxml")
page = board.add_page(width=18, height=9)
```

接着执行。每个文本方法只接收一条完整记录。整份 CDXML 文本用 `Canvas.from_string(text)` 打开。

```python
from rdkit import Chem
from rdkit.Chem import rdChemReactions

source = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
rxn = rdChemReactions.ReactionFromSmarts("[13CH3:47][18OH:8]>>[18O:8]=[13CH2:47]", useSmiles=True)
with board.transaction():
    aspirin = page.molecule_from_rdkit(source, at=(6, 2))
    ethanol = page.molecule_from_smiles("CCO", at=(11, 2))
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

![三个分子和一条映射反应，箭头两侧均显示同位素。](../assets/chemistry.svg)

下排显示质量数 13 和 18。映射号 47 和 8 可通过脚本读回，图面上不显示。

七个创建入口默认[自动整理](cleanup.md)新对象。打开 CDXML 时保留原图排版。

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

## RDKit 与 ChemDraw 的表示差异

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

## 同位素和原子映射

| ChemDraw 原图 · mol-isotope-13c | CDXML-OM SVG |
| --- | --- |
| ![原图中六元环上的碳-13 标签](../../tests/fixtures/svg/reference/mol-isotope-13c.png) | ![渲染出的六元环上的碳-13 标签](../assets/render/mol-isotope-13c.svg) |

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

楔形键方向、E/Z、联烯、阻旋和金属中心的处理见[立体化学和配位构型](stereochemistry.md)。
