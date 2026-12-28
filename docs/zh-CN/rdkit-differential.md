# 可选的 RDKit 差异检查

[English](../rdkit-differential.md) | 简体中文

此工具供开发时交叉检查部分分子图语义，执行时才加载 RDKit。
要在画布上创建可编辑的分子和反应，请参阅[RDKit 绘图接口](chemistry.md)。

| 形式电荷 | 三个独立片段 |
| --- | --- |
| ![带正电的氮和带负电的氧位于同一个分子中](../../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | ![三个大小或键级不同的独立环](../../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) |

这两张 ChemDraw 原图展示了两项读图检查。两种解析器读出的逐原子电荷和连通分量个数应当一致。要比较实际画面，请看 [SVG 覆盖矩阵](svg-coverage.md)。

用锁定的 RDKit 扩展检查已登记的语料。

```bash
uv run --locked --extra rdkit python -m tools.rdkit_differential
```

可选择文件或保存 JSON 报告：

```bash
uv run --locked --extra rdkit python -m tools.rdkit_differential \
  --fixture mol1 --output /tmp/mol1-rdkit-differential.json
```

工具先通过 CDXML-OM 读取每个 CDXML 文件，再调用 RDKit 文档中的
`MolsFromCDXMLFile` 解析器，并关闭 sanitization 和氢移除。它比较原子序数、
形式电荷、同位素值、常见单键/双键/三键/芳香键、分子图拓扑、连通分量和
二维坐标形状。坐标形状通过原子间距离比较，因此平移、旋转、镜像和统一
缩放不会被视为差异。默认相对均方根距离容差为 1%，可用
`--coordinate-tolerance` 修改。

含多份同拓扑分子的绘图可能在两个解析器中产生不同的分子顺序。
[配对算法](../../tools/rdkit_differential/pairing.py)先找出拓扑相同的候选，再优先寻找一一配对且坐标形状相符的方案。
若找不到这样的方案，仍保留拓扑配对用于报告坐标问题。

页面上以及普通 `Group` 元素中的独立片段都会参与比较。`AltGroup` 候选项中的片段，
以及原子节点下的片段（例如缩写展开图）都不视为独立分子；工具会明确报告这些内容，
并将比较标记为“无法判定”，而不是静默地只比较部分结构。其他不支持的片段嵌套也会
以相同方式报告。

超过 128 个原子的分子图、自环和多重边会被标记为不支持/无法判定，不会用
简单图近似。高度对称图的同构枚举也有上限；触及上限时报告会包含无法判定提示。

查询原子、未知原子和不常见键级会生成结构化的“无法判定”记录，不会猜测
化学含义。如果发现立体化学或反应语义，报告也会给出提示；当前版本不比较
这些内容。隐式氢/价态行为和文档展示特性也不在比较范围内。报告中的
`investigation` 表示发现了差异，供人工检查。即使存在差异，命令仍会成功
退出并写出报告，因为单纯的解析器分歧无法说明哪一方正确。

[语料库](chemdraw-corpus.md)包含 11 份贡献者导出、39 份原生接口采集文件、7 份 Skydive 导出和两份来自 RDKit 的样例
`atom-query` 和 `mol1`。其中 `atom-query` 包含元素列表查询原子，
因此对普通元素子集的比较结果为“无法判定”。`mol1` 是一个带电小分子图的
示例。在 ChemDraw 实机验证中，`atom-query` 通过了两种保存重开检查，`mol1` 仍有标签问题。
独立运行 RDKit 2026.03.6 后，59 份文件中 24 份图匹配，35 份无法判定。手工编写的
[`synthetic-subset.cdxml`](../../tests/differential/fixtures/synthetic-subset.cdxml)
仅用于测试原子属性、图映射、坐标和多个片段；它不属于 ChemDraw 语料。

如果 RDKit 构建版本未包含可选的 ChemDraw 解析扩展，工具会报告该解析器不可用；
运行差异检查前应安装提供该扩展的构建版本。

RDKit 文档说明，其 CDXML 解析器只支持格式的一个子集，并不支持完整
CDXML：[RDKit `MolsFromCDXMLFile` 文档](https://www.rdkit.org/docs/source/rdkit.Chem.rdmolfiles.html)。
图比较结果仅供排查，不能重新定义 CDXML schema、证明 ChemDraw 兼容性，也
不会把 RDKit 变成事实来源。
