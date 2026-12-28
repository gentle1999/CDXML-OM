# ChemDraw 手工语料入库审查

审查日期：2026-10-07。原始文件首次收到日期：2026-10-06（上海时区）；这是获取日期，不是 ChemDraw 保存日期。

## 来源和登记状态

本目录收到 11 个用户亲自创建的 `.cdxml` 文件，均保留在原路径。贡献者确认文件由 ChemDraw 25.5.0.5789 在 Windows 上创建，并授权按项目 MIT 许可随项目分发；贡献者姓名未提供。所有文件根元素中的 `CreationProgram` 都与该版本声明逐字一致，但这只是文件内元数据加贡献者报告，不是独立的 ChemDraw 应用验证。

原始保存日期未知，manifest 将 `exported_on` 记为 `null`，不根据文件时间戳推断。获取日期记为 `2026-10-06`；manifest 中的来源置信状态为 `contributor-reported-export`，入库时的应用验证状态为 `not-verified`。

这 11 个文件已按路径登记到 [`../manifest.json`](../manifest.json)，ID 形式为 `v25-5-0-5789-windows-<case-id>`；清单和特性/版本索引都引用原文件，没有复制 fixture。入库时全库共登记 13 个来源文件（另有两个 RDKit 来源文件），当时应用证据为 0。
后续的[实验 01](../../../../docs/zh-CN/experiment-01.md) 为这 11 份文件各取得两项通过记录。

## 结构审查结果

11 个文件均成功解析。全部经过两轮“解析→序列化→重新解析”，比较包含 XML 树、DOCTYPE、DTD 标识、实体声明、根节点前后的注释和处理指令；结构指纹两轮都相同。对每个文件的第一个定位原子执行了 x 坐标加 1.0 的类型化编辑并重新加载；完整结构比较仅忽略该原子的 `n@p` 属性，其余结构、引用签名和验证结果均保持不变。原始文件 SHA-256 在读取和编辑后未变。

最终验证结果为 11/11 文件零错误、零警告。实现兼容性修正前，zwitterion 文件有 2 个 `represent@attribute="Charge"` 类型错误，salt 文件有 2 个相同的 `represent` 类型错误，以及 2 个 `LineHeight="auto"` 和 2 个 `LabelLineHeight="auto"` 类型错误；organic multi-fragment 文件有 6 个 `BondCircularOrdering` 的 `0` 占位符被误判为悬空引用。现在这些值都由运行时按其来源语义处理，原始 XML 值没有被改写。

11 个文件中的元素标签均有对应模型。初次审查时，根属性 `ShowPrimeLabels` 仅以原文保留。现在可用 `doc.root.show_prime_labels` 读取，11 份文件的值均为 `False`。无关编辑会保留原始拼写。每份文件的文档范围 ID 唯一；字体表中的本地 `font id="3"` 与文档 ID 使用不同作用域。反向索引共解析 220 个唯一的来源属性/目标 ID 引用关系（同一多值属性指向不同目标时分别计数），未发现悬空引用。

| Manifest ID | Case ID / 文件 | SHA-256 前 12 位 | 页面级 fragment / 嵌套 | Node / Bond | 实际 XML 观察 |
| --- | --- | --- | ---: | ---: | --- |
| `v25-5-0-5789-windows-mol-basic-branched` | `mol-basic-branched` | `093ce1dfdbb2` | 1 / 0 | 21 / 20 | 连接图中有 3 个度为 3 的节点；未显式给出 `Element` 的节点。 |
| `v25-5-0-5789-windows-mol-basic-linear` | `mol-basic-linear` | `68050e86dcc8` | 1 / 0 | 2 / 1 | 一个节点有 `Element="8"` 和 `NumHydrogens="1"`；有一个文本对象。 |
| `v25-5-0-5789-windows-mol-formal-charge-zwitterion` | `mol-formal-charge-zwitterion` | `ba1cb40ba75f` | 1 / 0 | 5 / 4 | 原子 `Charge="1"`、`Charge="-1"`；有 `Order="2"`、2 个 graphic、1 个 annotation、2 个 represent。 |
| `v25-5-0-5789-windows-mol-hydrogen-modes` | `mol-hydrogen-modes` | `c84a71ec7618` | 2 / 0 | 24 / 24 | 两个页面级 fragment；12 个原子记录 `Element="1"` 和 `NumHydrogens="0"`。未观察到 `ImplicitHydrogens` 属性。 |
| `v25-5-0-5789-windows-mol-isotope-13c` | `mol-isotope-13c` | `87bef14904be` | 1 / 0 | 6 / 6 | 一个原子记录 `Isotope="13"`。 |
| `v25-5-0-5789-windows-mol-nickname-ethyl` | `mol-nickname-ethyl` | `cbdfcd8cc0aa` | 2 / 1 | 14 / 11 | 一个节点为 `NodeType="Nickname"`，可见文本为 `Et`；该节点下有嵌套展开 fragment。 |
| `v25-5-0-5789-windows-mol-organic-multi-fragment` | `mol-organic-multi-fragment` | `506b8a3cd5ea` | 3 / 0 | 20 / 20 | 3 个页面级 fragment；3 个 `BondCircularOrdering` 值中含 `0` 占位符。 |
| `v25-5-0-5789-windows-mol-query-atom-element-list` | `mol-query-atom-element-list` | `095a70a9b83b` | 1 / 0 | 8 / 8 | 两个 `NodeType="ElementList"` 节点，值分别为 `7 8 16` 和 `NOT 7 8 16`。 |
| `v25-5-0-5789-windows-mol-query-atom-wildcard` | `mol-query-atom-wildcard` | `bd362eca34c9` | 1 / 0 | 8 / 8 | 有 `NodeType="GenericNickname"`，值为 `X`、`M`、`CYC`、`A`；不据此断言 wildcard-query 语义。 |
| `v25-5-0-5789-windows-mol-radical-methyl` | `mol-radical-methyl` | `c82b8ef602fe` | 1 / 0 | 4 / 3 | 一个节点记录 `Radical="Doublet"`；三个原子有 `Element="1"`。 |
| `v25-5-0-5789-windows-mol-salt-multi-fragment` | `mol-salt-multi-fragment` | `f18e1d99d31b` | 2 / 0 | 2 / 0 | 两个孤立原子记录 `Charge="1"` 和 `Charge="-1"`；有 2 个 graphic、2 个 represent。 |

哈希完整值、对象标签计数、属性值、ID 清单、验证问题、引用统计、结构往返和候选文件哈希见机器报告 [`build/chemdraw-manual-intake.json`](../../../../build/chemdraw-manual-intake.json)。该构建目录被 `.gitignore` 忽略。

## 重复项和特性边界

11 个 SHA-256 均不同，没有字节级重复。粗粒度图形签名（只比较片段中的节点数、键数、节点度数和显式 `Order` 值，不比较化学属性）提示 `mol-query-atom-element-list` 与 `mol-query-atom-wildcard` 具有相同的 8 节点/8 键连接形状；两者的查询/昵称 XML 属性不同，不能据此判断为重复。`mol-organic-multi-fragment` 中两个 6 节点/6 键页面片段也有相同的粗粒度签名，需结合 ChemDraw 画面判断是否为有意重复。

特性索引只记录实际 XML 锚点。`NumHydrogens` 不是 `ImplicitHydrogens` 的替代证据；文件名中的 “wildcard” 也不构成 query atom 证据。fragment 特性只计 page 的直接子 `fragment`，不会把 nickname 节点下的嵌套展开结构算作独立分子。计划中的 `mol-query-bond-order` 和 `mol-coordinate-ring-system` 尚未收到。

## ChemDraw 手工验证候选

11 个 fixture 都支持当前候选生成器使用的受控编辑入口：`pages[0].fragments[0].nodes[0].position`。零编辑和受控编辑候选已生成到忽略目录 `build/chemdraw-manual-candidates/<fixture-id>/`，每个 fixture 都有输入 CDXML 和 `.candidates.json` sidecar；候选可重新解析，验证结果为零错误。机器清单为 [`build/chemdraw-manual-candidate-preparation.json`](../../../../build/chemdraw-manual-candidate-preparation.json)。

该次入库审查只生成了候选输入。[实验 01](../../../../docs/zh-CN/experiment-01.md) 后续为 11 份文件均补齐了零编辑和受控编辑保存重开的通过记录。
