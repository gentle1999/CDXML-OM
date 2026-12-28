# 实验 02　原生语料采集与保存重开

2026-12-23（UTC+08），使用 Windows 11 Pro 26H2 上的 ChemDraw 25.5.0.5789 x64 采集 39 份新文档。它们和贡献者此前的 11 份导出合计 **50 份**，达到 M3 的数量目标。[首批 20 项](chemdraw-manual-checklist.md)均通过两种保存重开检查，合计 40 条通过记录。

| 范围 | 来源文件 | 通过两种场景 | 通过的单次检查 |
| --- | ---: | ---: | ---: |
| [实验 01](experiment-01.md) 中的手工原件 | 11 | 11 | 22/22 |
| 本轮新增原件 | 39 | 39 | 78/78 |
| 另列的 RDKit 原件 | 2 | 1 | 2/4 |
| 合计 | 52 | 51 | 102/104 |

## 采集与验证分开记录

1. 通过 `ChemDraw_x64.Application` 在专用实例中创建文档。N40 由 ChemDraw 导入任务包的本地 PNG，其余从空白文档绘制。N03、N04 由应用对选中的结构执行 Show Stereochemistry。没有以改写 XML 的方式补造原件。每项保存为 CDXML，关闭并从磁盘重开，记录实际对象和警告数。
2. 原始文件按清单文件名归档，保留内部的 `Name="Nxx.cdxml"` 和原始字节。[原生采集记录](../../tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/acquisition-notes.md)说明版本、来源和项目所有者授予的 MIT 再分发许可。采集和[成对应用证据](../../tests/fixtures/chemdraw/application-evidence.json)分开登记。
3. 从每个原件独立生成 B、C 候选。B 只序列化。C 分别测试 31 次节点横移、2 次文字追加、1 次字体切换、4 次颜色切换和 1 次图片横移。每项另存后关掉文档，从磁盘打开新的副本。原件保留不动。
4. 逐项核对[输入配对清单](../../tests/fixtures/chemdraw/experiments/02/inputs/pair-03.candidates.json)、[应用重开记录](../../tests/fixtures/chemdraw/experiments/02/observations/C03.json)和[实际输出](../../tests/fixtures/chemdraw/experiments/02/saved/C03.cdxml)。78 次均读回预期改动，应用报告的化学警告均为 0。验证范围限于记录中的属性、关联和显示检查，未进行全部页面的像素级比较。

## 哪些差异会影响使用

| B10 · 下标和粗斜体 | C10 · 仅在末尾追加感叹号 |
| --- | --- |
| ![B10 · 下标和粗斜体](../../tests/fixtures/svg/reference/B10.png) | ![C10 · 仅在末尾追加感叹号](../../tests/fixtures/svg/reference/C10.png) |

| B12 · 蓝键和红字 | C12 · 只把键改成红色 |
| --- | --- |
| ![B12 · 蓝键和红字](../../tests/fixtures/svg/reference/B12.png) | ![C12 · 只把键改成红色](../../tests/fixtures/svg/reference/C12.png) |

两组均为后来导出的 ChemDraw 原图。对照 B10 和 C10 时看末段文字，对照 B12 和 C12 时看键的颜色。

- **立体化学。** N01、N02 中 `BondOrdering` 用三个键 ID 和一个零值表示四个位置。库把零位解析成 `None`，不再报悬空引用。N03、N04 的 R/S、E/Z 标签分别指向对应的原子、双键。N16–18 保留 `Absolute`、`And`、`Or`。N15 和 N27 分别从异侧、同侧取代基布局创建，均输出交叉双键 `Order="2" Display="Wavy"`。两者使用同一种表示。
- **反应。** N06 在应用重开后仍是两个反应物和两个产物。N07 把加号保存为 Symbol 图形，XML 中没有 `ReactionStepPlusses`，但重开时该 step 返回一个加号。部分箭头的 ID 会被重新分配，需要沿 `ReactionStepArrows` 和 `SupersededBy` 解析。N07、N34 的 H₂ 内部片段多出 HH 文本，外层标签和反应角色保持。N34 的第一步把氢气列作反应物，第二步将氢气放在箭头下方。
- **页面与资源。** [N08](../../tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/documents/document-multiple-pages.cdxml) 用一个 XML 页面和 `WidthPages="3"` 表示三张纸，横向每张宽 540 个坐标单位。N44 的两张纸复用字体和色表。C11 把 Alpha 切换为 Times New Roman，C12 把蓝键改为红色，两个受控输出都刻意减少了实际使用的资源种类。
- **文字、图形和图片。** N10 的 H、下标 2、O 和粗斜体 Sample 分成四段。C10 只在最后一段追加感叹号。N36 是开放 S 形和首尾重合的多段曲线，不依赖闭合标志。C40 把图片的左右边界各右移 1，嵌入的 PNG 数据不变。

## 第一轮问题的对照实验

另存了 [8 组对照](../../tests/fixtures/chemdraw/experiments/02/controls/checksums.json)。这 16 次操作与后续[83 份探针复测及变体](experiment-02-probes.md)均不计入上表。每种修改都只应用于副本，库不会默认修改显示策略或推断氢数。

| 编号 | 观察 |
| --- | --- |
| B90–C91 | 对原版和移动版 `mol1` 的节点 26 设置 `show_atom_query = False` 可去掉新增的 H 查询标签，原有 CH 仍与负号相撞 |
| B96–C97 | 只将负号图形 32 沿 x 轴左移 11 单位可解除重叠，仍保留查询提示。若明确希望隐藏该节点的查询提示，再关闭该节点的查询显示。[C96 输出](../../tests/fixtures/chemdraw/experiments/02/controls/C96.cdxml)保留电荷、原子数和氢计数，原版两项失败仍保留 |
| B92、C92 与 B95、C95 | 分别给甲胺与甲醇补齐显式氢数及对应标签，两组价态警告各由 2 条降为 0。H01 扩展标记两次仍被丢弃 |
| B93–C94 | H₂O 和 Ca²⁺ 两个独立文字对象默认会被应用解释成原子。只在这些文字上设置 `interpret_chemically = False` 后，另存重开仍是原来的文本段 |

## 余下 10 项

[采集清单](chemdraw-manual-checklist.md)的 60 项中已收录 50 项。N21、N23–25 的芳香、离子、氢键和三中心键通过本次接口设置后恢复为单键。N37 有 2×2 的表格结构，但导出预览不可读。N45 聚合物括号接口报告错误，N46 和 N49 未能添加必需的子对象。N47 光谱、N48 生物形状缺少已验证的创建路径。这些限制仅描述此次操作。

用[任务包](skydive.md)继续核对上述十项。安装开发依赖后可离线重放已收录文件的核对。

```bash
python -m tools.chemdraw_corpus validate
python -m pytest tests/roundtrip/test_chemdraw_automation.py tests/unit/runtime/test_chemdraw_25_compatibility.py
```
