# SVG 渲染特性覆盖矩阵

[English](../svg-coverage.md) | 简体中文

每行描述一项能在图中检查的行为。先看“局部对照”定位偏差，再按特性编号查找输入和原图。
同一张大图可以检验多项特性。表中的数量只统计本页列出的行为，不代表整个 CDXML 格式的支持率。
[字段覆盖](coverage.md)和 [ChemDraw 保存重开](chemdraw-corpus.md)另行统计。

[自动排版回归](layout.md)分别从原始文件和 B 版另存文件重放 39 组编辑。
直接从 OM 渲染的 78 份结果均通过 C 版原图的 2 像素容差检查。这些实验复用下表已有的 PNG。

[496 次向外移动](layout.md#496-次向外移动)和 [3,381 次独立编辑](layout.md#3381-次独立编辑)
另行检查裁切与坐标复原。编辑后均未发现超出默认画幅 0.5 点以上的前景像素。
实验对照同一份编辑结果的两种画幅，原图数和矩阵特性数保持不变。

## 如何读表

| 状态 | 证据 | 下一步 |
| --- | --- | --- |
| 未实现 | 渲染器明确跳过对象或把键级近似成单线，检查会核对诊断的标签和对象 ID。 | 实现目标图形，替换原有的诊断断言。 |
| 已实现 | 输入特征和对应的 SVG 图元通过检查，尚无匹配的原生 PNG。 | 为同一份文档采集原图。 |
| 已对照 | 已检查 SVG，并与 ChemDraw 导出的整图做过像素对照。 | 选定局部区域，验证能否识别故意引入的错误。 |
| 存在偏差 | 选定区域未达到约定阈值，或已确认某个源对象没有对应图元。 | 先复现差异，再判断几何、样式、字体或画幅的影响。 |
| 回归通过 | 局部达标，且负对照能检出指定错误。 | 修改渲染器后重测同一区域。 |

整图和局部都比较前景。零容差 F1 要求像素坐标相同，2 px F1 允许横、纵各偏移 2 像素。
即使 2 px F1 为 100%，线条边缘、字形和颜色仍可能有差异。整图汇总还列出超容差的漏画和多画像素数。
“—”表示缺少该项测量。B 是零编辑版本，C 是受控编辑版本，
两版都经过 ChemDraw 保存和重开。分数顺序与文件顺序相同。局部结论只适用于列出的版本和区域。
例如，B01 的结论针对这一处实心楔形键，其他方向和端点仍需单独验证。

展开各组特性下的原图可以直接看 ChemDraw 的输出。成对展示的两列分别是未编辑和受控编辑后的原生导出。要与 SVG 叠加比较，请按[复核与更新](#复核与更新)中的命令生成对照页。

<!-- svg-coverage:start -->

85 项特性，107 份输入，107 张原生参考图。

| 未实现 | 已实现 | 已对照 | 存在偏差 | 回归通过 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 85 |

## 整图对照

107/107 张图的前景全部落在 2 像素容差内。零容差下完全重合的有 0/107 张。下表先汇总前景像素数，再计算 F1。每张参考图只计一次。

| 原图前景 | SVG 前景 | 重合 | 超容差漏画 | 超容差多画 | 零容差 F1 | 2 px F1 |
| --- | --- | --- | --- | --- | --- | --- |
| 4,026,950 | 4,008,633 | 3,883,383 | 0 | 0 | 96.65% | 100.00% |

## 局部对照

共 85 个局部区域。零容差下，7 个区域的前景完全重合。容差为 2 像素时，85 个区域的 F1 达到 100%。负对照中，83 项检查前景形状，2 项检查颜色。

Chromium `149.0.7827.55`

| 样例 | 检查范围 | 零容差 F1 | 2 px F1 | 负对照 | 负对照结果 |
| --- | --- | --- | --- | --- | --- |
| mol-basic-linear | 单键与末端 OH | 94.69% | 100.00% | 去掉 OH 中的 H | 68.01% |
| mol-basic-branched | 支链骨架的 20 条键线 | 100.00% | 100.00% | 隐藏下方支链 | 16.12% |
| mol-salt-multi-fragment | Na、Cl 与独立正负号 | 96.90% | 100.00% | 隐藏独立的正号 | 0.00% |
| mol-formal-charge-zwitterion | 两性离子的带圈正负号 | 92.58% | 100.00% | 隐藏带圈正号 | 0.00% |
| mol-isotope-13c | ¹³CH₂ 的上标与下标 | 86.15% | 100.00% | 将 13 移到基线 | 26.54% |
| mol-hydrogen-modes | 第二个环上的显式氢标签 | 95.92% | 100.00% | 隐藏右下角的 H | 15.19% |
| mol-nickname-ethyl | 显示 Et，隐藏内部片段 | 87.76% | 100.00% | Et 改为 Me | 53.01% |
| mol-organic-multi-fragment | 三个片段与三条双键 | 99.73% | 100.00% | 去掉苯环左边的内线 | 68.33% |
| mol-radical-methyl | 甲基自由基点 | 93.79% | 100.00% | 将自由基点移到基线 | 0.00% |
| mol-query-atom-element-list | 元素包含和排除列表 | 87.91% | 100.00% | 去掉排除列表中的 NOT | 41.81% |
| mol-query-atom-wildcard | X、M、CYC、A 查询标签 | 91.99% | 100.00% | CYC 改为 X | 20.88% |
| B13 | 单键或双键查询标签 S/D | 85.15% | 100.00% | S/D 改为 S | 60.08% |
| B14 | 稠环骨架的 11 条键线 | 95.24% | 100.00% | 漏画两环的共用边 | 0.00% |
| B01 | 实心楔形键 | 99.46% | 100.00% | 改成普通单键 | 83.79% |
| B02 | 虚线楔形键 | 98.70% | 100.00% | 改成普通单键 | 68.44% |
| B03 | 已保存的 (R) 与 (S) 标签 | 92.50% | 100.00% | 漏画保存的立体标签 | 82.17% |
| B04 | 双键的 (E) 与 (Z) 标签 | 94.15% | 100.00% | 漏画保存的立体标签 | 88.47% |
| B15 | 异侧布局的交叉双键 | 99.18% | 100.00% | 改成平行双键 | 41.02% |
| B16 | 绝对立体标记 abs | 94.65% | 100.00% | 漏画 abs | 58.85% |
| B17 | 两个 &1 立体组标签 | 94.60% | 100.00% | 两处 &1 都改为 or1 | 81.01% |
| B18 | 两个 or1 立体组标签 | 94.51% | 100.00% | 两处 or1 都改为 &1 | 80.94% |
| B19 | 未指定立体中心时保留普通键 | 100.00% | 100.00% | 误画实心楔形键 | 83.78% |
| B20 | 单键、双键、三键的笔画数 | 93.54% | 100.00% | 双键和三键都改为单键 | 28.53% |
| N21 | 六条芳香键均为双虚线 | 98.83% | 100.00% | 双虚线间隔减至 1.5 点 | 26.46% |
| A12 | 芳香环底边的内侧虚线 | 92.82% | 100.00% | 每条虚线多画一段 | 57.01% |
| A13 | 芳香环底边的双虚线 | 92.70% | 100.00% | 每条虚线多画一段 | 50.23% |
| B22 | 带箭头的配位键 | 96.61% | 100.00% | 把配位键画成普通单键 | 75.68% |
| E82 | 显式 ionic 键级，离子标签间为实线 | 99.63% | 100.00% | 改成虚线 | 74.83% |
| D82 | 显式 ionic 键级与 Dash，共七段 | 95.00% | 100.00% | 改成实线 | 75.32% |
| E83 | 未指定线型的 hydrogen 键级，画实线 | 99.74% | 100.00% | 改为 D83 的虚线 | 75.44% |
| H02 | 片段间的氢键点线样式 | 97.50% | 100.00% | 改成普通虚线 | 62.32% |
| E84 | 显式 threecenter 键级，两条 B–H 实线 | 98.26% | 100.00% | 隐藏右侧键 10 | 67.06% |
| D84 | 显式 threecenter 键级与 Dash，每条 B–H 键四段 | 97.67% | 100.00% | 两条键都改为实线 | 78.44% |
| N25 | 多中心连接点，B–B 键 39 的两处可见部分 | 88.46% | 100.00% | 隐藏键 39 | 0.00% |
| B26 | 波浪单键 | 98.91% | 100.00% | 改成普通单键 | 69.82% |
| B27 | 同侧布局的交叉双键 | 99.49% | 100.00% | 改成平行双键 | 56.02% |
| B05 | 两个片段之间的一支箭头 | 99.14% | 100.00% | 反转反应箭头 | 60.46% |
| B28 | 连续反应的两支箭头 | 99.06% | 100.00% | 只反转第二支箭头 | 57.80% |
| B06 | 两侧各一个居中的加号 | 97.13% | 100.00% | 漏画产物间的加号 | 0.00% |
| B29 | 普通箭头与平衡箭头，检查下方双箭头 | 99.90% | 100.00% | 杆间距增至线宽的 4.5 倍 | 53.39% |
| B29 | 平衡箭头 14638 的左下半箭头 | 99.62% | 100.00% | 将 ArrowheadWidth 减至 150 | 75.81% |
| B29 | 平衡箭头 14638 的右上半箭头 | 99.86% | 100.00% | 将 ArrowheadWidth 减至 150 | 75.77% |
| B30 | 箭头上方 A 与下方 B | 94.67% | 100.00% | 对调箭头上下的 A 和 B | 67.50% |
| B31 | 带映射的反应不额外显示编号 | 99.70% | 100.00% | 误显两个反应物原子的映射编号 | 87.09% |
| B07 | 居中加号与一支箭头 | 97.08% | 100.00% | 漏画反应物之间的加号 | 0.00% |
| B32 | 上下分支箭头 | 95.45% | 100.00% | 反转下方分支箭头 | 66.22% |
| B33 | 箭头两侧的实心与虚线楔形键 | 97.48% | 100.00% | 把产物的虚线楔形键画成实心 | 81.19% |
| B34 | 加号、双箭头与条件文字 | 95.46% | 100.00% | 漏画第二支箭头上下的 B 和 H2 | 45.41% |
| B08 | 一页跨三张打印纸 | 97.41% | 100.00% | 隐藏第三张纸上的椭圆 | 0.00% |
| B09 | 嵌套分组与外框上边缘 | 95.65% | 100.00% | 隐藏矩形 | 0.00% |
| B10 | 下标与粗斜体文字 | 95.59% | 100.00% | 去掉下标、粗体和斜体 | 63.67% |
| C11 | 首段从 Arial 改为 Times New Roman | 86.83% | 100.00% | 把 Alpha 改回 Arial | 62.24% |
| C12 | 蓝键改成红键 | 94.24% | 100.00% | 红键改回蓝色 | RGB 0 → 1022/1022 |
| B35 | 矩形与椭圆，检查矩形边框 | 99.97% | 100.00% | 隐藏矩形 | 0.00% |
| B36 | 两条多段三次贝塞尔曲线 | 98.65% | 100.00% | 将曲线 14629 的第一段拉直 | 61.99% |
| N37 | 2×2 表格各自定位 A–D，检查右下角 D | 96.27% | 100.00% | 将 D 右移 19 点 | 0.00% |
| N37 | 表格中心交点与共用边 | 94.47% | 100.00% | 格线改为 0.25 点 | 72.02% |
| B38 | 六元环不显示注释元数据 | 100.00% | 100.00% | 在环内误显注释 Ring A | 71.25% |
| B39 | 两个环不显示字符串标签 | 100.00% | 100.00% | 在六元环内误显字符串 ring6 | 75.82% |
| C40 | 嵌入 PNG 右移 1 点 | 99.96% | 100.00% | 只把图片左移 1 点 | 81.29% |
| B41 | 30° 旋转文字与水平文字 | 90.49% | 100.00% | 将 Tilt 的旋转角清零 | 15.63% |
| B42 | 交点下方的键线断开 | 97.66% | 100.00% | 接通 14638 下方的 14633 | 83.93% |
| B43 | 反应组合图与外框上边缘 | 100.00% | 100.00% | 隐藏矩形 | 0.00% |
| C44 | 一页跨两张纸，复用红色标签和蓝键 | 98.53% | 100.00% | 将蓝色六元环改为红色 | RGB 0 → 10704/10704 |
| N45 | SRU 重复单元的两侧括号与 n | 100.00% | 100.00% | 反转右方括号 | 69.00% |
| N46 | TLC 板两条泳道的斑点高度与 Rf 标注 | 98.72% | 100.00% | 对调两处斑点的 Rf | 0.71% |
| SDK | SDK 光谱探针的四个等间距采样点 | 98.71% | 100.00% | 对调中间两个采样值 | 44.19% |
| N48 | 通路箭头左侧的单底物酶轮廓 | 99.33% | 100.00% | 隐藏酶图形 | 0.00% |
| N48 | 通路箭头右侧的受体轮廓 | 98.42% | 100.00% | 隐藏受体图形 | 0.00% |
| N49 | 质粒圆环与 54° 空心区段箭头 | 98.91% | 100.00% | 将区段缩短至 18° | 63.39% |
| N49 | 圆环上方的 M1 标记与引线 | 97.10% | 100.00% | 去掉 M1 与引线 | 44.35% |
| FigS27 | ColoredMolecularArea 104198 填色轮廓 | 99.56% | 100.00% | 去掉填色 | 28.48% |
| FigS27 | 过渡态双剑号 ‡ 81927 | 93.70% | 100.00% | 隐藏双剑号 | 0.00% |
| FigS27 | 弧形箭头 104219 的方向 | 88.18% | 100.00% | 反转弧线的弯曲方向 | 43.92% |
| FigS27 | 箭头 104212 替代旧图形 104137 | 96.15% | 100.00% | 去掉替代箭头 104212 的尖端 | 76.37% |
| FigS27 | 环内双键 3112 的 2.43 点间距 | 94.97% | 100.00% | 双键间距减至 1.5 点 | 58.94% |
| FigS27 | 通向 Li 的键 81807 分成三段虚线 | 88.67% | 100.00% | 改成四段虚线 | 60.50% |
| FigS31 | 蓝线 82027 在红线 82173 下方断开 | 96.26% | 100.00% | 接通红线 82173 下方的蓝线 82027 | 86.51% |
| FigS31 | 虚线键 85948 从粗双键 85952 下方穿过 | 95.35% | 100.00% | 接通 85952 下方的虚线 85948 | 78.01% |
| FigS31 | 共轭环双键 86797 的内侧笔画 | 98.14% | 100.00% | 将内线移到环外 | 84.77% |
| FigS31 | 虚线圆角框 63929 的底边 | 96.14% | 100.00% | 框线间距增至 2.7 点 | 54.62% |
| FigS31 | 虚线圆角框 63929 的左边 | 97.86% | 100.00% | 框线间距增至 2.7 点 | 61.78% |
| FigS31 | 虚线圆角框 63929 的右边 | 100.00% | 100.00% | 框线间距增至 2.7 点 | 35.33% |
| FigS31 | 虚线圆角框 63929 的顶边 | 90.83% | 100.00% | 框线间距增至 2.7 点 | 70.38% |
| FigS31 | ΔG、kcal/mol 与希腊字母 | 91.91% | 100.00% | 将 Δ 误画成拉丁字母 D | 53.29% |

## 分子与标签

<details>
<summary>查看 15 张 ChemDraw 原图</summary>

| B · 零编辑 | C · 受控编辑 |
| --- | --- |
| `B13`<br>![B13 · 单键或双键查询标签 S/D](../../tests/fixtures/svg/reference/B13.png) | `C13`<br>![C13 · 单键或双键查询标签 S/D](../../tests/fixtures/svg/reference/C13.png) |
| `B14`<br>![B14 · 稠环骨架的 11 条键线](../../tests/fixtures/svg/reference/B14.png) | `C14`<br>![C14 · 稠环骨架的 11 条键线](../../tests/fixtures/svg/reference/C14.png) |

| `mol-basic-linear` | `mol-basic-branched` | `mol-salt-multi-fragment` |
| --- | --- | --- |
| ![mol-basic-linear · 单键与末端 OH](../../tests/fixtures/svg/reference/mol-basic-linear.png) | ![mol-basic-branched · 支链骨架的 20 条键线](../../tests/fixtures/svg/reference/mol-basic-branched.png) | ![mol-salt-multi-fragment · Na、Cl 与独立正负号](../../tests/fixtures/svg/reference/mol-salt-multi-fragment.png) |

| `mol-formal-charge-zwitterion` | `mol-isotope-13c` | `mol-hydrogen-modes` |
| --- | --- | --- |
| ![mol-formal-charge-zwitterion · 两性离子的带圈正负号](../../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | ![mol-isotope-13c · ¹³CH₂ 的上标与下标](../../tests/fixtures/svg/reference/mol-isotope-13c.png) | ![mol-hydrogen-modes · 第二个环上的显式氢标签](../../tests/fixtures/svg/reference/mol-hydrogen-modes.png) |

| `mol-nickname-ethyl` | `mol-organic-multi-fragment` | `mol-radical-methyl` |
| --- | --- | --- |
| ![mol-nickname-ethyl · 显示 Et，隐藏内部片段](../../tests/fixtures/svg/reference/mol-nickname-ethyl.png) | ![mol-organic-multi-fragment · 三个片段与三条双键](../../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) | ![mol-radical-methyl · 甲基自由基点](../../tests/fixtures/svg/reference/mol-radical-methyl.png) |

| `mol-query-atom-element-list` | `mol-query-atom-wildcard` |
| --- | --- |
| ![mol-query-atom-element-list · 元素包含和排除列表](../../tests/fixtures/svg/reference/mol-query-atom-element-list.png) | ![mol-query-atom-wildcard · X、M、CYC、A 查询标签](../../tests/fixtures/svg/reference/mol-query-atom-wildcard.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| 单键与末端 OH<br>`mol-basic-linear` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-basic-linear.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-basic-linear.png) | 回归通过 | 95.53% | 100.00% | mol-basic-linear 100.00% |
| 支链骨架的 20 条键线<br>`mol-basic-branched` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-basic-branched.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-basic-branched.png) | 回归通过 | 99.18% | 100.00% | mol-basic-branched 100.00% |
| Na、Cl 与独立正负号<br>`mol-salt-multi-fragment` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-salt-multi-fragment.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-salt-multi-fragment.png) | 回归通过 | 97.50% | 100.00% | mol-salt-multi-fragment 100.00% |
| 两性离子的带圈正负号<br>`mol-formal-charge-zwitterion` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-formal-charge-zwitterion.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | 回归通过 | 93.99% | 100.00% | mol-formal-charge-zwitterion 100.00% |
| ¹³CH₂ 的上标与下标<br>`mol-isotope-13c` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-isotope-13c.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-isotope-13c.png) | 回归通过 | 94.14% | 100.00% | mol-isotope-13c 100.00% |
| 第二个环上的显式氢标签<br>`mol-hydrogen-modes` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-hydrogen-modes.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-hydrogen-modes.png) | 回归通过 | 96.87% | 100.00% | mol-hydrogen-modes 100.00% |
| 显示 Et，隐藏内部片段<br>`mol-nickname-ethyl` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-nickname-ethyl.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-nickname-ethyl.png) | 回归通过 | 95.42% | 100.00% | mol-nickname-ethyl 100.00% |
| 三个片段与三条双键<br>`mol-organic-multi-fragment` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-organic-multi-fragment.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) | 回归通过 | 96.73% | 100.00% | mol-organic-multi-fragment 100.00% |
| 甲基自由基点<br>`mol-radical-methyl` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-radical-methyl.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-radical-methyl.png) | 回归通过 | 93.34% | 100.00% | mol-radical-methyl 100.00% |
| 元素包含和排除列表<br>`mol-query-atom-element-list` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-query-atom-element-list.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-query-atom-element-list.png) | 回归通过 | 93.41% | 100.00% | mol-query-atom-element-list 100.00% |
| X、M、CYC、A 查询标签<br>`mol-query-atom-wildcard` | [CDXML](../../tests/fixtures/chemdraw/manual/molecules/mol-query-atom-wildcard.cdxml) [PNG](../../tests/fixtures/svg/reference/mol-query-atom-wildcard.png) | 回归通过 | 96.36% | 100.00% | mol-query-atom-wildcard 100.00% |
| 单键或双键查询标签 S/D<br>`mol-query-bond-order` | [B13](../../tests/fixtures/chemdraw/experiments/02/saved/B13.cdxml) [PNG](../../tests/fixtures/svg/reference/B13.png) · [C13](../../tests/fixtures/chemdraw/experiments/02/saved/C13.cdxml) [PNG](../../tests/fixtures/svg/reference/C13.png) | 回归通过 | 95.00% / 95.60% | 100.00% / 100.00% | B13 100.00% |
| 稠环骨架的 11 条键线<br>`mol-coordinate-ring-system` | [B14](../../tests/fixtures/chemdraw/experiments/02/saved/B14.cdxml) [PNG](../../tests/fixtures/svg/reference/B14.png) · [C14](../../tests/fixtures/chemdraw/experiments/02/saved/C14.cdxml) [PNG](../../tests/fixtures/svg/reference/C14.png) | 回归通过 | 97.96% / 98.29% | 100.00% / 100.00% | B14 100.00% |

## 立体化学

<details>
<summary>查看 18 张 ChemDraw 原图</summary>

| B · 零编辑 | C · 受控编辑 |
| --- | --- |
| `B01`<br>![B01 · 实心楔形键](../../tests/fixtures/svg/reference/B01.png) | `C01`<br>![C01 · 实心楔形键](../../tests/fixtures/svg/reference/C01.png) |
| `B02`<br>![B02 · 虚线楔形键](../../tests/fixtures/svg/reference/B02.png) | `C02`<br>![C02 · 虚线楔形键](../../tests/fixtures/svg/reference/C02.png) |
| `B03`<br>![B03 · 已保存的 (R) 与 (S) 标签](../../tests/fixtures/svg/reference/B03.png) | `C03`<br>![C03 · 已保存的 (R) 与 (S) 标签](../../tests/fixtures/svg/reference/C03.png) |
| `B04`<br>![B04 · 双键的 (E) 与 (Z) 标签](../../tests/fixtures/svg/reference/B04.png) | `C04`<br>![C04 · 双键的 (E) 与 (Z) 标签](../../tests/fixtures/svg/reference/C04.png) |
| `B15`<br>![B15 · 异侧布局的交叉双键](../../tests/fixtures/svg/reference/B15.png) | `C15`<br>![C15 · 异侧布局的交叉双键](../../tests/fixtures/svg/reference/C15.png) |
| `B16`<br>![B16 · 绝对立体标记 abs](../../tests/fixtures/svg/reference/B16.png) | `C16`<br>![C16 · 绝对立体标记 abs](../../tests/fixtures/svg/reference/C16.png) |
| `B17`<br>![B17 · 两个 &1 立体组标签](../../tests/fixtures/svg/reference/B17.png) | `C17`<br>![C17 · 两个 &1 立体组标签](../../tests/fixtures/svg/reference/C17.png) |
| `B18`<br>![B18 · 两个 or1 立体组标签](../../tests/fixtures/svg/reference/B18.png) | `C18`<br>![C18 · 两个 or1 立体组标签](../../tests/fixtures/svg/reference/C18.png) |
| `B19`<br>![B19 · 未指定立体中心时保留普通键](../../tests/fixtures/svg/reference/B19.png) | `C19`<br>![C19 · 未指定立体中心时保留普通键](../../tests/fixtures/svg/reference/C19.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| 实心楔形键<br>`stereo-wedge-bond` | [B01](../../tests/fixtures/chemdraw/experiments/02/saved/B01.cdxml) [PNG](../../tests/fixtures/svg/reference/B01.png) · [C01](../../tests/fixtures/chemdraw/experiments/02/saved/C01.cdxml) [PNG](../../tests/fixtures/svg/reference/C01.png) | 回归通过 | 97.16% / 97.22% | 100.00% / 100.00% | B01 100.00% |
| 虚线楔形键<br>`stereo-hash-bond` | [B02](../../tests/fixtures/chemdraw/experiments/02/saved/B02.cdxml) [PNG](../../tests/fixtures/svg/reference/B02.png) · [C02](../../tests/fixtures/chemdraw/experiments/02/saved/C02.cdxml) [PNG](../../tests/fixtures/svg/reference/C02.png) | 回归通过 | 96.71% / 96.76% | 100.00% / 100.00% | B02 100.00% |
| 已保存的 (R) 与 (S) 标签<br>`stereo-rs-labels` | [B03](../../tests/fixtures/chemdraw/experiments/02/saved/B03.cdxml) [PNG](../../tests/fixtures/svg/reference/B03.png) · [C03](../../tests/fixtures/chemdraw/experiments/02/saved/C03.cdxml) [PNG](../../tests/fixtures/svg/reference/C03.png) | 回归通过 | 94.83% / 94.67% | 100.00% / 100.00% | B03 100.00% |
| 双键的 (E) 与 (Z) 标签<br>`stereo-ez-double-bonds` | [B04](../../tests/fixtures/chemdraw/experiments/02/saved/B04.cdxml) [PNG](../../tests/fixtures/svg/reference/B04.png) · [C04](../../tests/fixtures/chemdraw/experiments/02/saved/C04.cdxml) [PNG](../../tests/fixtures/svg/reference/C04.png) | 回归通过 | 95.28% / 97.02% | 100.00% / 100.00% | B04 100.00% |
| 异侧布局的交叉双键<br>`stereo-crossed-double-bond` | [B15](../../tests/fixtures/chemdraw/experiments/02/saved/B15.cdxml) [PNG](../../tests/fixtures/svg/reference/B15.png) · [C15](../../tests/fixtures/chemdraw/experiments/02/saved/C15.cdxml) [PNG](../../tests/fixtures/svg/reference/C15.png) | 回归通过 | 98.38% / 98.57% | 100.00% / 100.00% | B15 100.00% |
| 绝对立体标记 abs<br>`stereo-enhanced-abs` | [B16](../../tests/fixtures/chemdraw/experiments/02/saved/B16.cdxml) [PNG](../../tests/fixtures/svg/reference/B16.png) · [C16](../../tests/fixtures/chemdraw/experiments/02/saved/C16.cdxml) [PNG](../../tests/fixtures/svg/reference/C16.png) | 回归通过 | 96.57% / 96.49% | 100.00% / 100.00% | B16 100.00% |
| 两个 &1 立体组标签<br>`stereo-enhanced-and` | [B17](../../tests/fixtures/chemdraw/experiments/02/saved/B17.cdxml) [PNG](../../tests/fixtures/svg/reference/B17.png) · [C17](../../tests/fixtures/chemdraw/experiments/02/saved/C17.cdxml) [PNG](../../tests/fixtures/svg/reference/C17.png) | 回归通过 | 96.91% / 97.05% | 100.00% / 100.00% | B17 100.00% |
| 两个 or1 立体组标签<br>`stereo-enhanced-or` | [B18](../../tests/fixtures/chemdraw/experiments/02/saved/B18.cdxml) [PNG](../../tests/fixtures/svg/reference/B18.png) · [C18](../../tests/fixtures/chemdraw/experiments/02/saved/C18.cdxml) [PNG](../../tests/fixtures/svg/reference/C18.png) | 回归通过 | 96.89% / 96.73% | 100.00% / 100.00% | B18 100.00% |
| 未指定立体中心时保留普通键<br>`stereo-undefined-center` | [B19](../../tests/fixtures/chemdraw/experiments/02/saved/B19.cdxml) [PNG](../../tests/fixtures/svg/reference/B19.png) · [C19](../../tests/fixtures/chemdraw/experiments/02/saved/C19.cdxml) [PNG](../../tests/fixtures/svg/reference/C19.png) | 回归通过 | 96.98% / 96.33% | 100.00% / 100.00% | B19 100.00% |

## 化学键与连接点

<details>
<summary>查看 18 张 ChemDraw 原图</summary>

| B · 零编辑 | C · 受控编辑 |
| --- | --- |
| `B20`<br>![B20 · 单键、双键、三键的笔画数](../../tests/fixtures/svg/reference/B20.png) | `C20`<br>![C20 · 单键、双键、三键的笔画数](../../tests/fixtures/svg/reference/C20.png) |
| `B22`<br>![B22 · 带箭头的配位键](../../tests/fixtures/svg/reference/B22.png) | `C22`<br>![C22 · 带箭头的配位键](../../tests/fixtures/svg/reference/C22.png) |
| `B26`<br>![B26 · 波浪单键](../../tests/fixtures/svg/reference/B26.png) | `C26`<br>![C26 · 波浪单键](../../tests/fixtures/svg/reference/C26.png) |
| `B27`<br>![B27 · 同侧布局的交叉双键](../../tests/fixtures/svg/reference/B27.png) | `C27`<br>![C27 · 同侧布局的交叉双键](../../tests/fixtures/svg/reference/C27.png) |

| `N21` | `A12` | `A13` |
| --- | --- | --- |
| ![N21 · 六条芳香键均为双虚线](../../tests/fixtures/svg/reference/N21.png) | ![A12 · 芳香环底边的内侧虚线](../../tests/fixtures/svg/reference/A12.png) | ![A13 · 芳香环底边的双虚线](../../tests/fixtures/svg/reference/A13.png) |

| `E82` | `D82` | `E83` |
| --- | --- | --- |
| ![E82 · 显式 ionic 键级，离子标签间为实线](../../tests/fixtures/svg/reference/E82.png) | ![D82 · 显式 ionic 键级与 Dash，共七段](../../tests/fixtures/svg/reference/D82.png) | ![E83 · 未指定线型的 hydrogen 键级，画实线](../../tests/fixtures/svg/reference/E83.png) |

| `H02` | `E84` | `D84` |
| --- | --- | --- |
| ![H02 · 片段间的氢键点线样式](../../tests/fixtures/svg/reference/H02.png) | ![E84 · 显式 threecenter 键级，两条 B–H 实线](../../tests/fixtures/svg/reference/E84.png) | ![D84 · 显式 threecenter 键级与 Dash，每条 B–H 键四段](../../tests/fixtures/svg/reference/D84.png) |

| `N25` |
| --- |
| ![N25 · 多中心连接点，B–B 键 39 的两处可见部分](../../tests/fixtures/svg/reference/N25.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| 单键、双键、三键的笔画数<br>`bond-single-double-triple` | [B20](../../tests/fixtures/chemdraw/experiments/02/saved/B20.cdxml) [PNG](../../tests/fixtures/svg/reference/B20.png) · [C20](../../tests/fixtures/chemdraw/experiments/02/saved/C20.cdxml) [PNG](../../tests/fixtures/svg/reference/C20.png) | 回归通过 | 92.94% / 91.02% | 100.00% / 100.00% | B20 100.00% |
| 六条芳香键均为双虚线<br>`bond-aromatic` | [N21](../../tests/fixtures/chemdraw/experiments/03/collected/bond-aromatic.cdxml) [PNG](../../tests/fixtures/svg/reference/N21.png) | 回归通过 | 96.94% | 100.00% | N21 100.00% |
| 芳香环底边的内侧虚线<br>`bond-aromatic-inner` | [A12](../../tests/fixtures/chemdraw/experiments/03/controls/saved/A12.cdxml) [PNG](../../tests/fixtures/svg/reference/A12.png) | 回归通过 | 94.11% | 100.00% | A12 100.00% |
| 芳香环底边的双虚线<br>`bond-aromatic-both` | [A13](../../tests/fixtures/chemdraw/experiments/03/controls/saved/A13.cdxml) [PNG](../../tests/fixtures/svg/reference/A13.png) | 回归通过 | 93.69% | 100.00% | A13 100.00% |
| 带箭头的配位键<br>`bond-dative` | [B22](../../tests/fixtures/chemdraw/experiments/02/saved/B22.cdxml) [PNG](../../tests/fixtures/svg/reference/B22.png) · [C22](../../tests/fixtures/chemdraw/experiments/02/saved/C22.cdxml) [PNG](../../tests/fixtures/svg/reference/C22.png) | 回归通过 | 93.94% / 92.99% | 100.00% / 100.00% | B22 100.00% |
| 显式 ionic 键级，离子标签间为实线<br>`bond-ionic` | [E82](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E82.cdxml) [PNG](../../tests/fixtures/svg/reference/E82.png) | 回归通过 | 95.54% | 100.00% | E82 100.00% |
| 显式 ionic 键级与 Dash，共七段<br>`bond-ionic-dashed` | [D82](../../tests/fixtures/chemdraw/experiments/03/controls/inputs/D82.cdxml) [PNG](../../tests/fixtures/svg/reference/D82.png) | 回归通过 | 92.99% | 100.00% | D82 100.00% |
| 未指定线型的 hydrogen 键级，画实线<br>`bond-hydrogen` | [E83](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E83.cdxml) [PNG](../../tests/fixtures/svg/reference/E83.png) | 回归通过 | 93.47% | 100.00% | E83 100.00% |
| 片段间的氢键点线样式<br>`bond-dotted-hydrogen` | [H02](../../tests/fixtures/chemdraw/experiments/03/controls/saved/H02.cdxml) [PNG](../../tests/fixtures/svg/reference/H02.png) | 回归通过 | 95.81% | 100.00% | H02 100.00% |
| 显式 threecenter 键级，两条 B–H 实线<br>`bond-three-center` | [E84](../../tests/fixtures/chemdraw/experiments/02/probes/inputs/E84.cdxml) [PNG](../../tests/fixtures/svg/reference/E84.png) | 回归通过 | 93.39% | 100.00% | E84 100.00% |
| 显式 threecenter 键级与 Dash，每条 B–H 键四段<br>`bond-three-center-dashed` | [D84](../../tests/fixtures/chemdraw/experiments/03/controls/inputs/D84.cdxml) [PNG](../../tests/fixtures/svg/reference/D84.png) | 回归通过 | 91.93% | 100.00% | D84 100.00% |
| 多中心连接点，B–B 键 39 的两处可见部分<br>`bond-multi-attachment` | [N25](../../tests/fixtures/chemdraw/experiments/03/collected/bond-three-center.cdxml) [PNG](../../tests/fixtures/svg/reference/N25.png) | 回归通过 | 97.71% | 100.00% | N25 100.00% |
| 波浪单键<br>`bond-wavy` | [B26](../../tests/fixtures/chemdraw/experiments/02/saved/B26.cdxml) [PNG](../../tests/fixtures/svg/reference/B26.png) · [C26](../../tests/fixtures/chemdraw/experiments/02/saved/C26.cdxml) [PNG](../../tests/fixtures/svg/reference/C26.png) | 回归通过 | 96.96% / 96.97% | 100.00% / 100.00% | B26 100.00% |
| 同侧布局的交叉双键<br>`bond-crossed` | [B27](../../tests/fixtures/chemdraw/experiments/02/saved/B27.cdxml) [PNG](../../tests/fixtures/svg/reference/B27.png) · [C27](../../tests/fixtures/chemdraw/experiments/02/saved/C27.cdxml) [PNG](../../tests/fixtures/svg/reference/C27.png) | 回归通过 | 98.86% / 98.42% | 100.00% / 100.00% | B27 100.00% |

## 反应图

<details>
<summary>查看 20 张 ChemDraw 原图</summary>

| B · 零编辑 | C · 受控编辑 |
| --- | --- |
| `B05`<br>![B05 · 两个片段之间的一支箭头](../../tests/fixtures/svg/reference/B05.png) | `C05`<br>![C05 · 两个片段之间的一支箭头](../../tests/fixtures/svg/reference/C05.png) |
| `B28`<br>![B28 · 连续反应的两支箭头](../../tests/fixtures/svg/reference/B28.png) | `C28`<br>![C28 · 连续反应的两支箭头](../../tests/fixtures/svg/reference/C28.png) |
| `B06`<br>![B06 · 两侧各一个居中的加号](../../tests/fixtures/svg/reference/B06.png) | `C06`<br>![C06 · 两侧各一个居中的加号](../../tests/fixtures/svg/reference/C06.png) |
| `B29`<br>![B29 · 普通箭头与平衡箭头，检查下方双箭头](../../tests/fixtures/svg/reference/B29.png) | `C29`<br>![C29 · 普通箭头与平衡箭头，检查下方双箭头](../../tests/fixtures/svg/reference/C29.png) |
| `B30`<br>![B30 · 箭头上方 A 与下方 B](../../tests/fixtures/svg/reference/B30.png) | `C30`<br>![C30 · 箭头上方 A 与下方 B](../../tests/fixtures/svg/reference/C30.png) |
| `B31`<br>![B31 · 带映射的反应不额外显示编号](../../tests/fixtures/svg/reference/B31.png) | `C31`<br>![C31 · 带映射的反应不额外显示编号](../../tests/fixtures/svg/reference/C31.png) |
| `B07`<br>![B07 · 居中加号与一支箭头](../../tests/fixtures/svg/reference/B07.png) | `C07`<br>![C07 · 居中加号与一支箭头](../../tests/fixtures/svg/reference/C07.png) |
| `B32`<br>![B32 · 上下分支箭头](../../tests/fixtures/svg/reference/B32.png) | `C32`<br>![C32 · 上下分支箭头](../../tests/fixtures/svg/reference/C32.png) |
| `B33`<br>![B33 · 箭头两侧的实心与虚线楔形键](../../tests/fixtures/svg/reference/B33.png) | `C33`<br>![C33 · 箭头两侧的实心与虚线楔形键](../../tests/fixtures/svg/reference/C33.png) |
| `B34`<br>![B34 · 加号、双箭头与条件文字](../../tests/fixtures/svg/reference/B34.png) | `C34`<br>![C34 · 加号、双箭头与条件文字](../../tests/fixtures/svg/reference/C34.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| 两个片段之间的一支箭头<br>`reaction-single-step` | [B05](../../tests/fixtures/chemdraw/experiments/02/saved/B05.cdxml) [PNG](../../tests/fixtures/svg/reference/B05.png) · [C05](../../tests/fixtures/chemdraw/experiments/02/saved/C05.cdxml) [PNG](../../tests/fixtures/svg/reference/C05.png) | 回归通过 | 96.99% / 97.64% | 100.00% / 100.00% | B05 100.00% |
| 连续反应的两支箭头<br>`reaction-multistep` | [B28](../../tests/fixtures/chemdraw/experiments/02/saved/B28.cdxml) [PNG](../../tests/fixtures/svg/reference/B28.png) · [C28](../../tests/fixtures/chemdraw/experiments/02/saved/C28.cdxml) [PNG](../../tests/fixtures/svg/reference/C28.png) | 回归通过 | 97.00% / 97.33% | 100.00% / 100.00% | B28 100.00% |
| 两侧各一个居中的加号<br>`reaction-multiple-reactants-products` | [B06](../../tests/fixtures/chemdraw/experiments/02/saved/B06.cdxml) [PNG](../../tests/fixtures/svg/reference/B06.png) · [C06](../../tests/fixtures/chemdraw/experiments/02/saved/C06.cdxml) [PNG](../../tests/fixtures/svg/reference/C06.png) | 回归通过 | 97.22% / 96.23% | 100.00% / 100.00% | B06 100.00% |
| 普通箭头与平衡箭头，检查下方双箭头<br>`reaction-arrow-types` | [B29](../../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../../tests/fixtures/svg/reference/B29.png) · [C29](../../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../../tests/fixtures/svg/reference/C29.png) | 回归通过 | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| 平衡箭头 14638 的左下半箭头<br>`reaction-equilibrium-left` | [B29](../../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../../tests/fixtures/svg/reference/B29.png) · [C29](../../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../../tests/fixtures/svg/reference/C29.png) | 回归通过 | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| 平衡箭头 14638 的右上半箭头<br>`reaction-equilibrium-right` | [B29](../../tests/fixtures/chemdraw/experiments/02/saved/B29.cdxml) [PNG](../../tests/fixtures/svg/reference/B29.png) · [C29](../../tests/fixtures/chemdraw/experiments/02/saved/C29.cdxml) [PNG](../../tests/fixtures/svg/reference/C29.png) | 回归通过 | 99.71% / 99.71% | 100.00% / 100.00% | B29 100.00% |
| 箭头上方 A 与下方 B<br>`reaction-objects-above-below-arrow` | [B30](../../tests/fixtures/chemdraw/experiments/02/saved/B30.cdxml) [PNG](../../tests/fixtures/svg/reference/B30.png) · [C30](../../tests/fixtures/chemdraw/experiments/02/saved/C30.cdxml) [PNG](../../tests/fixtures/svg/reference/C30.png) | 回归通过 | 94.76% / 96.43% | 100.00% / 100.00% | B30 100.00% |
| 带映射的反应不额外显示编号<br>`reaction-atom-mapping` | [B31](../../tests/fixtures/chemdraw/experiments/02/saved/B31.cdxml) [PNG](../../tests/fixtures/svg/reference/B31.png) · [C31](../../tests/fixtures/chemdraw/experiments/02/saved/C31.cdxml) [PNG](../../tests/fixtures/svg/reference/C31.png) | 回归通过 | 96.93% / 97.42% | 100.00% / 100.00% | B31 100.00% |
| 居中加号与一支箭头<br>`reaction-pluses-and-arrows` | [B07](../../tests/fixtures/chemdraw/experiments/02/saved/B07.cdxml) [PNG](../../tests/fixtures/svg/reference/B07.png) · [C07](../../tests/fixtures/chemdraw/experiments/02/saved/C07.cdxml) [PNG](../../tests/fixtures/svg/reference/C07.png) | 回归通过 | 96.89% / 97.34% | 100.00% / 100.00% | B07 100.00% |
| 上下分支箭头<br>`reaction-branched-scheme` | [B32](../../tests/fixtures/chemdraw/experiments/02/saved/B32.cdxml) [PNG](../../tests/fixtures/svg/reference/B32.png) · [C32](../../tests/fixtures/chemdraw/experiments/02/saved/C32.cdxml) [PNG](../../tests/fixtures/svg/reference/C32.png) | 回归通过 | 96.33% / 96.58% | 100.00% / 100.00% | B32 100.00% |
| 箭头两侧的实心与虚线楔形键<br>`reaction-stereo-change` | [B33](../../tests/fixtures/chemdraw/experiments/02/saved/B33.cdxml) [PNG](../../tests/fixtures/svg/reference/B33.png) · [C33](../../tests/fixtures/chemdraw/experiments/02/saved/C33.cdxml) [PNG](../../tests/fixtures/svg/reference/C33.png) | 回归通过 | 96.22% / 96.76% | 100.00% / 100.00% | B33 100.00% |
| 加号、双箭头与条件文字<br>`reaction-integrated-document` | [B34](../../tests/fixtures/chemdraw/experiments/02/saved/B34.cdxml) [PNG](../../tests/fixtures/svg/reference/B34.png) · [C34](../../tests/fixtures/chemdraw/experiments/02/saved/C34.cdxml) [PNG](../../tests/fixtures/svg/reference/C34.png) | 回归通过 | 97.31% / 97.13% | 100.00% / 100.00% | B34 100.00% |

## 排版、图形与资源

<details>
<summary>查看 29 张 ChemDraw 原图</summary>

| B · 零编辑 | C · 受控编辑 |
| --- | --- |
| `B08`<br>![B08 · 一页跨三张打印纸](../../tests/fixtures/svg/reference/B08.png) | `C08`<br>![C08 · 一页跨三张打印纸](../../tests/fixtures/svg/reference/C08.png) |
| `B09`<br>![B09 · 嵌套分组与外框上边缘](../../tests/fixtures/svg/reference/B09.png) | `C09`<br>![C09 · 嵌套分组与外框上边缘](../../tests/fixtures/svg/reference/C09.png) |
| `B10`<br>![B10 · 下标与粗斜体文字](../../tests/fixtures/svg/reference/B10.png) | `C10`<br>![C10 · 下标与粗斜体文字](../../tests/fixtures/svg/reference/C10.png) |
| `B11`<br>![B11 · 首段从 Arial 改为 Times New Roman](../../tests/fixtures/svg/reference/B11.png) | `C11`<br>![C11 · 首段从 Arial 改为 Times New Roman](../../tests/fixtures/svg/reference/C11.png) |
| `B12`<br>![B12 · 蓝键改成红键](../../tests/fixtures/svg/reference/B12.png) | `C12`<br>![C12 · 蓝键改成红键](../../tests/fixtures/svg/reference/C12.png) |
| `B35`<br>![B35 · 矩形与椭圆，检查矩形边框](../../tests/fixtures/svg/reference/B35.png) | `C35`<br>![C35 · 矩形与椭圆，检查矩形边框](../../tests/fixtures/svg/reference/C35.png) |
| `B36`<br>![B36 · 两条多段三次贝塞尔曲线](../../tests/fixtures/svg/reference/B36.png) | `C36`<br>![C36 · 两条多段三次贝塞尔曲线](../../tests/fixtures/svg/reference/C36.png) |
| `B38`<br>![B38 · 六元环不显示注释元数据](../../tests/fixtures/svg/reference/B38.png) | `C38`<br>![C38 · 六元环不显示注释元数据](../../tests/fixtures/svg/reference/C38.png) |
| `B39`<br>![B39 · 两个环不显示字符串标签](../../tests/fixtures/svg/reference/B39.png) | `C39`<br>![C39 · 两个环不显示字符串标签](../../tests/fixtures/svg/reference/C39.png) |
| `B40`<br>![B40 · 嵌入 PNG 右移 1 点](../../tests/fixtures/svg/reference/B40.png) | `C40`<br>![C40 · 嵌入 PNG 右移 1 点](../../tests/fixtures/svg/reference/C40.png) |
| `B41`<br>![B41 · 30° 旋转文字与水平文字](../../tests/fixtures/svg/reference/B41.png) | `C41`<br>![C41 · 30° 旋转文字与水平文字](../../tests/fixtures/svg/reference/C41.png) |
| `B42`<br>![B42 · 交点下方的键线断开](../../tests/fixtures/svg/reference/B42.png) | `C42`<br>![C42 · 交点下方的键线断开](../../tests/fixtures/svg/reference/C42.png) |
| `B43`<br>![B43 · 反应组合图与外框上边缘](../../tests/fixtures/svg/reference/B43.png) | `C43`<br>![C43 · 反应组合图与外框上边缘](../../tests/fixtures/svg/reference/C43.png) |
| `B44`<br>![B44 · 一页跨两张纸，复用红色标签和蓝键](../../tests/fixtures/svg/reference/B44.png) | `C44`<br>![C44 · 一页跨两张纸，复用红色标签和蓝键](../../tests/fixtures/svg/reference/C44.png) |

| `N37` |
| --- |
| ![N37 · 2×2 表格各自定位 A–D，检查右下角 D](../../tests/fixtures/svg/reference/N37.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| 一页跨三张打印纸<br>`document-multiple-pages` | [B08](../../tests/fixtures/chemdraw/experiments/02/saved/B08.cdxml) [PNG](../../tests/fixtures/svg/reference/B08.png) · [C08](../../tests/fixtures/chemdraw/experiments/02/saved/C08.cdxml) [PNG](../../tests/fixtures/svg/reference/C08.png) | 回归通过 | 97.67% / 97.66% | 100.00% / 100.00% | B08 100.00% |
| 嵌套分组与外框上边缘<br>`document-nested-groups` | [B09](../../tests/fixtures/chemdraw/experiments/02/saved/B09.cdxml) [PNG](../../tests/fixtures/svg/reference/B09.png) · [C09](../../tests/fixtures/chemdraw/experiments/02/saved/C09.cdxml) [PNG](../../tests/fixtures/svg/reference/C09.png) | 回归通过 | 96.62% / 96.63% | 100.00% / 100.00% | B09 100.00% |
| 下标与粗斜体文字<br>`document-rich-text-runs` | [B10](../../tests/fixtures/chemdraw/experiments/02/saved/B10.cdxml) [PNG](../../tests/fixtures/svg/reference/B10.png) · [C10](../../tests/fixtures/chemdraw/experiments/02/saved/C10.cdxml) [PNG](../../tests/fixtures/svg/reference/C10.png) | 回归通过 | 95.59% / 93.75% | 100.00% / 100.00% | B10 100.00% |
| 首段从 Arial 改为 Times New Roman<br>`document-font-table` | [B11](../../tests/fixtures/chemdraw/experiments/02/saved/B11.cdxml) [PNG](../../tests/fixtures/svg/reference/B11.png) · [C11](../../tests/fixtures/chemdraw/experiments/02/saved/C11.cdxml) [PNG](../../tests/fixtures/svg/reference/C11.png) | 回归通过 | 91.26% / 87.30% | 100.00% / 100.00% | C11 100.00% |
| 蓝键改成红键<br>`document-color-table` | [B12](../../tests/fixtures/chemdraw/experiments/02/saved/B12.cdxml) [PNG](../../tests/fixtures/svg/reference/B12.png) · [C12](../../tests/fixtures/chemdraw/experiments/02/saved/C12.cdxml) [PNG](../../tests/fixtures/svg/reference/C12.png) | 回归通过 | 94.37% / 94.37% | 100.00% / 100.00% | C12 100.00% |
| 矩形与椭圆，检查矩形边框<br>`document-graphics` | [B35](../../tests/fixtures/chemdraw/experiments/02/saved/B35.cdxml) [PNG](../../tests/fixtures/svg/reference/B35.png) · [C35](../../tests/fixtures/chemdraw/experiments/02/saved/C35.cdxml) [PNG](../../tests/fixtures/svg/reference/C35.png) | 回归通过 | 99.30% / 99.30% | 100.00% / 100.00% | B35 100.00% |
| 两条多段三次贝塞尔曲线<br>`document-curves` | [B36](../../tests/fixtures/chemdraw/experiments/02/saved/B36.cdxml) [PNG](../../tests/fixtures/svg/reference/B36.png) · [C36](../../tests/fixtures/chemdraw/experiments/02/saved/C36.cdxml) [PNG](../../tests/fixtures/svg/reference/C36.png) | 回归通过 | 98.42% / 98.42% | 100.00% / 100.00% | B36 100.00% |
| 2×2 表格各自定位 A–D，检查右下角 D<br>`document-tables` | [N37](../../tests/fixtures/chemdraw/experiments/03/collected/document-tables.cdxml) [PNG](../../tests/fixtures/svg/reference/N37.png) | 回归通过 | 95.32% | 100.00% | N37 100.00% |
| 表格中心交点与共用边<br>`document-table-grid` | [N37](../../tests/fixtures/chemdraw/experiments/03/collected/document-tables.cdxml) [PNG](../../tests/fixtures/svg/reference/N37.png) | 回归通过 | 95.32% | 100.00% | N37 100.00% |
| 六元环不显示注释元数据<br>`document-annotations` | [B38](../../tests/fixtures/chemdraw/experiments/02/saved/B38.cdxml) [PNG](../../tests/fixtures/svg/reference/B38.png) · [C38](../../tests/fixtures/chemdraw/experiments/02/saved/C38.cdxml) [PNG](../../tests/fixtures/svg/reference/C38.png) | 回归通过 | 97.92% / 97.89% | 100.00% / 100.00% | B38 100.00% |
| 两个环不显示字符串标签<br>`document-object-tags` | [B39](../../tests/fixtures/chemdraw/experiments/02/saved/B39.cdxml) [PNG](../../tests/fixtures/svg/reference/B39.png) · [C39](../../tests/fixtures/chemdraw/experiments/02/saved/C39.cdxml) [PNG](../../tests/fixtures/svg/reference/C39.png) | 回归通过 | 97.96% / 97.93% | 100.00% / 100.00% | B39 100.00% |
| 嵌入 PNG 右移 1 点<br>`document-embedded-image` | [B40](../../tests/fixtures/chemdraw/experiments/02/saved/B40.cdxml) [PNG](../../tests/fixtures/svg/reference/B40.png) · [C40](../../tests/fixtures/chemdraw/experiments/02/saved/C40.cdxml) [PNG](../../tests/fixtures/svg/reference/C40.png) | 回归通过 | 99.99% / 99.99% | 100.00% / 100.00% | C40 100.00% |
| 30° 旋转文字与水平文字<br>`document-rotated-text` | [B41](../../tests/fixtures/chemdraw/experiments/02/saved/B41.cdxml) [PNG](../../tests/fixtures/svg/reference/B41.png) · [C41](../../tests/fixtures/chemdraw/experiments/02/saved/C41.cdxml) [PNG](../../tests/fixtures/svg/reference/C41.png) | 回归通过 | 93.41% / 93.87% | 100.00% / 100.00% | B41 100.00% |
| 交点下方的键线断开<br>`document-crossing-bonds` | [B42](../../tests/fixtures/chemdraw/experiments/02/saved/B42.cdxml) [PNG](../../tests/fixtures/svg/reference/B42.png) · [C42](../../tests/fixtures/chemdraw/experiments/02/saved/C42.cdxml) [PNG](../../tests/fixtures/svg/reference/C42.png) | 回归通过 | 95.75% / 95.95% | 100.00% / 100.00% | B42 100.00% |
| 反应组合图与外框上边缘<br>`document-molecule-reaction-integration` | [B43](../../tests/fixtures/chemdraw/experiments/02/saved/B43.cdxml) [PNG](../../tests/fixtures/svg/reference/B43.png) · [C43](../../tests/fixtures/chemdraw/experiments/02/saved/C43.cdxml) [PNG](../../tests/fixtures/svg/reference/C43.png) | 回归通过 | 98.94% / 99.14% | 100.00% / 100.00% | B43 100.00% |
| 一页跨两张纸，复用红色标签和蓝键<br>`document-multipage-resource-references` | [B44](../../tests/fixtures/chemdraw/experiments/02/saved/B44.cdxml) [PNG](../../tests/fixtures/svg/reference/B44.png) · [C44](../../tests/fixtures/chemdraw/experiments/02/saved/C44.cdxml) [PNG](../../tests/fixtures/svg/reference/C44.png) | 回归通过 | 96.30% / 96.26% | 100.00% / 100.00% | C44 100.00% |

## 高级对象

<details>
<summary>查看 5 张 ChemDraw 原图</summary>

| `N45` | `N46` | `SDK` |
| --- | --- | --- |
| ![N45 · SRU 重复单元的两侧括号与 n](../../tests/fixtures/svg/reference/N45.png) | ![N46 · TLC 板两条泳道的斑点高度与 Rf 标注](../../tests/fixtures/svg/reference/N46.png) | ![SDK · SDK 光谱探针的四个等间距采样点](../../tests/fixtures/svg/reference/SDK.png) |

| `N48` | `N49` |
| --- | --- |
| ![N48 · 通路箭头左侧的单底物酶轮廓](../../tests/fixtures/svg/reference/N48.png) | ![N49 · 质粒圆环与 54° 空心区段箭头](../../tests/fixtures/svg/reference/N49.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| SRU 重复单元的两侧括号与 n<br>`advanced-polymer-brackets` | [N45](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-polymer-brackets.cdxml) [PNG](../../tests/fixtures/svg/reference/N45.png) | 回归通过 | 98.32% | 100.00% | N45 100.00% |
| TLC 板两条泳道的斑点高度与 Rf 标注<br>`advanced-tlc-plate` | [N46](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-tlc-plate.cdxml) [PNG](../../tests/fixtures/svg/reference/N46.png) | 回归通过 | 97.29% | 100.00% | N46 100.00% |
| SDK 光谱探针的四个等间距采样点<br>`advanced-spectrum` | [SDK](../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml) [PNG](../../tests/fixtures/svg/reference/SDK.png) | 回归通过 | 95.52% | 100.00% | SDK 100.00% |
| 通路箭头左侧的单底物酶轮廓<br>`advanced-bio-shape-pathway` | [N48](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-bio-shape-pathway.cdxml) [PNG](../../tests/fixtures/svg/reference/N48.png) | 回归通过 | 97.83% | 100.00% | N48 100.00% |
| 通路箭头右侧的受体轮廓<br>`advanced-bio-receptor` | [N48](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-bio-shape-pathway.cdxml) [PNG](../../tests/fixtures/svg/reference/N48.png) | 回归通过 | 97.83% | 100.00% | N48 100.00% |
| 质粒圆环与 54° 空心区段箭头<br>`advanced-plasmid-map` | [N49](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml) [PNG](../../tests/fixtures/svg/reference/N49.png) | 回归通过 | 97.20% | 100.00% | N49 100.00% |
| 圆环上方的 M1 标记与引线<br>`advanced-plasmid-marker` | [N49](../../tests/fixtures/chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml) [PNG](../../tests/fixtures/svg/reference/N49.png) | 回归通过 | 97.20% | 100.00% | N49 100.00% |

## 势能面图

<details>
<summary>查看 2 张 ChemDraw 原图</summary>

Feng et al. · © 2026 The Authors · [CC BY 4.0 · 来源和许可](../../tests/fixtures/literature/feng-2026/README.md)

| `FigS27` | `FigS31` |
| --- | --- |
| ![FigS27 · ColoredMolecularArea 104198 填色轮廓](../../tests/fixtures/literature/feng-2026/FigS27.png) | ![FigS31 · 蓝线 82027 在红线 82173 下方断开](../../tests/fixtures/literature/feng-2026/FigS31.png) |

</details>

| 特性 | 输入与参考图 | 状态 | 整图零容差 F1 | 整图 2 px F1 | 局部 2 px F1 |
| --- | --- | --- | --- | --- | --- |
| ColoredMolecularArea 104198 填色轮廓<br>`energy-colored-area` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 过渡态双剑号 ‡ 81927<br>`energy-double-dagger` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 弧形箭头 104219 的方向<br>`energy-arc` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 箭头 104212 替代旧图形 104137<br>`energy-superseded` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 环内双键 3112 的 2.43 点间距<br>`energy-ring-spacing` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 通向 Li 的键 81807 分成三段虚线<br>`energy-dashed-bond` | [FigS27](../../tests/fixtures/literature/feng-2026/FigS27.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS27.png) | 回归通过 | 95.92% | 100.00% | FigS27 100.00% |
| 蓝线 82027 在红线 82173 下方断开<br>`energy-crossing` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 虚线键 85948 从粗双键 85952 下方穿过<br>`energy-dashed-crossing` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 共轭环双键 86797 的内侧笔画<br>`energy-conjugation` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 虚线圆角框 63929 的底边<br>`energy-dashed-frame` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 虚线圆角框 63929 的左边<br>`energy-dashed-frame-side` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 虚线圆角框 63929 的右边<br>`energy-dashed-frame-right` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| 虚线圆角框 63929 的顶边<br>`energy-dashed-frame-top` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |
| ΔG、kcal/mol 与希腊字母<br>`energy-labels` | [FigS31](../../tests/fixtures/literature/feng-2026/FigS31.cdxml) [PNG](../../tests/fixtures/literature/feng-2026/FigS31.png) | 回归通过 | 97.17% | 100.00% | FigS31 100.00% |

<!-- svg-coverage:end -->

## 偏差排查入口

| ChemDraw 原图 · N25 | CDXML-OM SVG |
| --- | --- |
| ![原图中两个硼标签与多中心连接点](../../tests/fixtures/svg/reference/N25.png) | ![渲染出的两个硼标签与多中心连接点](../assets/render/N25.svg) |

在 N25 中，从 H 伸出的键与 B–B 键交叉。放大两个 B 标签之间的区域，可以看到键 39 露出的两小块三角形。[交叉键实验](experiment-03.md#n25-的渲染复核)分别隐藏了这两条键。

从 38 张整图中定位的 8,498 个超容差像素包含 3,597 个漏画和 4,901 个多画。
其中 S27 有 4,311 个，S31 有 2,692 个。修复后用同一批 PNG、同一套前景算法和原有容差复测。
[整图与局部回归测试](../../tests/unit/tooling/test_svg_coverage.py)会逐张检查漏画和多画计数，
即使只有一个偏差像素，显示到小数点后两位的 F1 也可能仍为 100.00%。

复查时，先在对照页检查笔画和位置，再从下表的实现和单元测试入手。

| 样例 | 先检查什么 | 相关代码 |
| --- | --- | --- |
| B22、C22 | 氮原子移动后，配位箭头的尖端仍在硼标签前。箭杆止于箭头内凹处，头部随可用长度缩短。 | [配位键测试](../../tests/unit/svg/test_dative.py) |
| B03、B17、B18、B33 | 虚线楔形键有五段梯形短划。检查连接点旁的第一段，以及靠近末端标签的最后一段。 | [楔形键测试](../../tests/unit/svg/test_hashes.py) |
| B26、C26 | 波浪键按四分之一椭圆分段。检查起点切线和 OH 前的最后一个波峰。 | [波浪键测试](../../tests/unit/svg/test_chemistry.py) |
| B35、C35 | 按 600 和 800 dpi 的像素网格检查矩形上方两个角。普通矢量输出保留原矩形。 | [矩形与画幅测试](../../tests/unit/svg/test_raster_frame.py) |
| B10、B30、B41 | 检查下标 2 与粗斜体 Sample、箭头上下的 A 和 B，以及旋转文字 Tilt 旁的 Level。 | [文字基线测试](../../tests/unit/svg/test_labels.py) |
| B36、C36 | 两条曲线的极值共同决定画幅。B36 的负对照只拉直曲线 14629 的第一段，保留第二段的最高点和两条曲线的线宽。 | [曲线边界测试](../../tests/unit/svg/test_curves.py) |
| B42、C42、S31 | 斜交处的切口应平行于上层笔画。S31 中还要检查键 86797 的两条线是否在 N 旁对齐。 | [交点测试](../../tests/unit/svg/test_crossings.py) · [大图测试](../../tests/unit/svg/test_energy_diagrams.py) |
| S27、S31 | 检查弧线末端是否与箭头内凹处相接。另用 ChemDraw EPS 核对两图中六个箭头的接点。 | [弧形箭头测试](../../tests/unit/svg/test_arcs.py) |
| S27、S31 | 沿来键方向检查 N、O 旁的留白。S31 的粗线 49941 和 82229 在端部各接两条斜线，检查切面上的三个顶点。 | [键端测试](../../tests/unit/svg/test_contacts.py) · [连接处测试](../../tests/unit/svg/test_junctions.py) |
| S31 | 箭头 87241 决定画幅左界。按原图尺寸核对坐标轴和框 63929 的左右竖边，中心列从零起算分别为 30、104 和 930。框的四条直边分开检查，圆角不在取样范围内。 | [自动画幅](../../src/cdxml_om/svg/_frame.py) · [大图测试](../../tests/unit/svg/test_energy_diagrams.py) |
| S27、S31 | S27 的键 81807 在 Li 标签前结束，共三段。S31 的键 85948 穿过粗双键，交叉处前后沿用同一组虚线间距。 | [键线](../../src/cdxml_om/svg/structure/bonds.py) · [线型测试](../../tests/unit/svg/test_strokes.py) |
| A12、A13 | 键 10 的内侧均有四段。A12 外侧为实线，A13 外侧有五段。 | [键线](../../src/cdxml_om/svg/structure/bonds.py) · [虚线间距](../../src/cdxml_om/svg/_strokes.py) |
| H02 | 键 10 同时带有 `Display="Dash"` 和 `Display2="DottedHydrogen"`，应画成一排圆点。 | [线型测试](../../tests/unit/svg/test_strokes.py) |
| E83 | HO 和 OH₂ 之间有显式 H。放大 H 右侧的键 10，检查实线两端离标签的距离。负对照只加 `Display="Dash"`，得到的 SVG 与 D83 相同。 | [氢键与标签测试](../../tests/unit/svg/test_hydrogen.py) |
| 手工分子 | 甲基自由基点位于 C 的右上方，右侧的 C–H 键应当可见。¹³CH₂ 下方的键要接近 C。三个片段中，苯环内外线中心距为 3.25 点。 | [分子几何测试](../../tests/unit/svg/test_manual_molecules.py) |
| N21、N45 | N21 检查芳香环左边的两条虚线。N45 检查右方括号的上角，短边约长 1.678 点，反转端点会改变朝向。 | [实验 03](experiment-03.md) · [图形测试](../../tests/unit/svg/test_graphics.py) |
| B08、C44 | 在 B08 的第三张纸上找椭圆。在 C44 的第二张纸上核对蓝色六元环和红色 Ring 6。换色对照只改六条键。 | [跨纸张和颜色测试](../../tests/unit/tooling/test_svg_coverage.py) |
| E82、D82 | 核对电荷方向与标签留白。两张图检查同一段键 7，交换实线和虚线后应能分别复现对方的 SVG。 | [离子键测试](../../tests/unit/svg/test_ionic.py) |
| N37 | 右下格原点为 (253.77, 181.79)，D 的基线起点为格内的 (39, 25.5)。另查中心交点。 | [子页面](../../src/cdxml_om/svg/components/table.py) · [表格测试](../../tests/unit/svg/test_tables.py) |
| N46 | 从原点线向溶剂前沿量取 `Rf`。对调两个值后，位置和文字应一起改变。 | [TLC 测试](../../tests/unit/svg/test_tlc.py) |
| SDK | 检查四个等间距点，最后一段采样间隔留空。负对照只交换中间两个数值。 | [光谱测试](../../tests/unit/svg/test_spectrum.py) |
| N48 | 分开检查单底物酶和受体，两个检查区都避开箭杆。 | [轮廓测试](../../tests/unit/svg/test_bioshape.py) |
| N49 | 右下方的区段从 250000 延伸到 400000，占整周的 15%。上方的 M1 和引线单独检查。 | [圆环与引线测试](../../tests/unit/svg/test_plasmid.py) |
| E84、D84 | 键 9 和 10 各从一个 B 指向同一个 H。E84 是两条实线，D84 每边四段。两个 B 之间应当留空。 | [键线](../../src/cdxml_om/svg/structure/bonds.py) · [键端和线型测试](../../tests/unit/svg/test_three_center.py) |
| N25 | 放大两个 B 之间的空隙。键 39 在键 48 的端部露出两个分离的小三角形，连接点 40 没有标签。 | [交叉裁切](../../src/cdxml_om/geometry/structure/crossings.py) · [轮廓测试](../../tests/unit/svg/test_crossings.py) |
| B09、B35、B43 | B09 和 B43 检查外框上边缘，B35 检查椭圆左侧的矩形。三处负对照都隐藏矩形，检查原区域是否清空。 | [形状绘制](../../src/cdxml_om/svg/graphics/shapes.py) · [画幅测试](../../tests/unit/svg/test_raster_frame.py) |
| B29 | 下方平衡箭头 14638 的两条箭杆相距 3.9 点。左下、右上两个尖端分别伸出 1.95 点，横坐标为 118.05 和 206.95 点。分别放大两端，检查平直内缘和根部曲线。 | [平衡箭头](../../src/cdxml_om/geometry/graphics/equilibrium.py) · [几何测试](../../tests/unit/svg/test_equilibrium.py) |

## 样例边界

- [采集清单](chemdraw-manual-checklist.md)的 60 个编号用于追踪选题。另列 6 项连接点和键的表示、B29 的两个半箭头、
  N37 格线、N48 受体、N49 标记，以及 [Feng 等的 S27、S31](../../tests/fixtures/literature/feng-2026/README.md) 中的 14 项细节。
  文献图及预览遵循 CC BY 4.0。项目样例和参考图的来源见[文件说明](../../tests/fixtures/svg/README.md)。
- [实验 02](experiment-02.md) 的 39 对样例都检查了受控编辑，包括移动节点、文字、字体、颜色和图片的变化。
  B08/C08 的一个逻辑页跨三张纸，B44/C44 跨两张纸。四张原图均保留原打印布局，尺寸分别为
  9524 × 414 和 4799 × 605 像素。
- [E84](experiment-02-probes.md) 和 [D84](experiment-03.md) 的原始输入各有两条 `Order="threecenter"` 键。
  ChemDraw 25.5.0.5789 打开后读回的键级均为 1，另存时省略 `Order`。矩阵用另存前的输入和原生导出图
  核对笔画。通过检查只说明渲染与这两份图相符，无法据此判断 ChemDraw 是否保留三中心键的化学语义。
- N25 用键 39 连接两个硼原子，键 48 从氢原子连到 `MultiAttachment` 节点 40，单独检查。
  E82、D82 和 E83 使用带有原始键级的输入，PNG 在另存前直接导出。
  [E83](experiment-02-probes.md) 的 `Order="hydrogen"` 单独出现时画实线。
  H02 的点线来自 `Display2="DottedHydrogen"`。
- N23、N24、N47 仍缺手工原件。光谱行只验证了 [SDK 探针](../../examples/render_samples/probe_spectrum_sdk_required_fields.cdxml)
  中的数值序列。N48 只覆盖 `1SubstrateEnzyme` 和 `Receptor`。零项未实现仅适用于表中的具体行为。
- 反应映射、注释和标签行只检查可见内容及元数据是否被额外印出。立体标记沿用源文件，矩阵不检验化学推断。

## 判定方法

[浏览器对照工具](svg.md)和[批量测量](../../tools/svg_coverage/measure.js)使用同一套[前景算法](../../tools/svg_compare/metrics.js)。
对照页、批量测量和负对照都把原始 PNG 的宽高传给 [`raster_size`](svg.md#虚线和点线如何随尺寸变化)。
渲染器根据文档几何和输出尺寸确定自动画幅及虚线间距。对照工具按原始分辨率等比绘制 SVG，
不根据参考图内容平移或配准。每个[负对照](../../tools/svg_coverage/controls/)只修改内存中的文档副本，
在绘制前用 `frame=result.bounds, padding=0` 固定正常图的画幅。
这样改动外缘图形时，其他对象的位置、线宽和文字基线仍沿用原图的像素网格。
先截取[指定矩形](../../tools/svg_coverage/regions.py)，
再在区域内匹配前景。坐标原点在 PNG 左上角，包含左、上边界，排除右、下边界。
零容差只计完全重合的前景。2 像素容差分别计算两个方向的命中率，再取调和平均值。

N37 和 N46 的画布四角透明，格子和板面却有白底。若只按透明度比较，即使删掉文字和斑点，
白底仍会被计为前景。因此这两份样例在原图、SVG 和负对照中统一按白底合成后的颜色判断前景，
用 `on_white` 记录。其余样例继续按参考图左上角的透明度选择判定方式。

项目暂用 97% 作为局部 F1 下限。形状负对照还要低于 97%，并至少下降 10 个百分点。表中负对照结果为修改后的局部 F1。
颜色检查另看重叠前景，任一 RGB 通道相差超过 15 就计为差异。C12 将红键改回蓝色，C44 将蓝色六元环改为红色。
两项都要求原结果零差异，换色后所有重叠像素都要出现差异，前景计数仍须一致。
S27 的 `ColoredMolecularArea` 行检查填色轮廓，对照时只移除 104198。
这些阈值是本仓库的检查约定。整图高分、空诊断和通过其他区域的检查都不能使某项自动升级为“回归通过”。

E84 和 D84 的检查区避开了三个字母，覆盖两条斜键和两个 B 之间的空隙。E84 的负对照隐藏右侧键 10。
D84 的负对照只把两条虚线改回实线，得到的 SVG 与 E84 逐字节相同。
另用 [ChemDraw 矢量轮廓](../../tests/unit/svg/test_three_center.py)核对四个键端的位置。

N25 的检查区避开了两个硼标签和键 48。原图中键 39 的两块三角形分别占 3 和 22 个前景像素。
SVG 在同一区域有 27 个前景像素，其中 23 个与原图完全重合。只隐藏键 39 后，ChemDraw 和 SVG 的检查区都变为空白。
[轮廓测试](../../tests/unit/svg/test_crossings.py)还核对了 ChemDraw 导出的矢量顶点。
在受控编辑版 C25 中，硼原子 36 向右移动 1 点，只剩一块三角形。

B29 保留了下方整支平衡箭头的检查区，负对照增大杆间距。另设两个局部区域，分别检查左下和右上的半箭头。
这两处的负对照只减小 `ArrowheadWidth`。这样，长箭杆上的重合像素就不会掩盖端部的偏差。
C29 只改变上方普通箭头的颜色，两份文件共用同一组几何检查，局部像素得分取自 B29。

S31 的粗双键 85952 遮住了大部分虚线交点。检查框从 (4158, 2738) 到 (4178, 2754)，
只取粗线右下方露出的缺口。去掉键 85948 的 `CrossingBonds` 后，粗双键保持原样，缺口处多出
31 个超容差像素。[线型测试](../../tests/unit/svg/test_strokes.py)另行检查两段的间距和起始偏移。
另一个交点检查蓝线 82027 在红线 82173 下方的斜切口。

S31 的文字对照聚焦于 ΔG 中的 Δ。负对照将文字 51027 的首段从 Symbol 改为 Arial，
使 Δ 变成 D。`kcal/mol` 和 α、β、γ 由 SVG 文字检查覆盖，未单独测量字形。

S27 的旧图形 104137 与替代箭头 104212 的尖端重合。负对照保留 `SupersededBy`，
只去掉替代箭头的尖端，检查旧图形是否仍被隐藏。结构检查同时核对两者的对象 ID。

B31 的检查区含双键下方的笔画和留白。负对照依据反应映射在反应物旁加上 1、2。
B38 和 B39 分别在环内印出原本隐藏的 `Ring A` 和 `ring6`，环的笔画保持不变。
C40 的检查区沿着图片右边缘，只把内嵌图片左移 1 点，保留 C40 的画幅和图片内容。

## 复核与更新

在仓库根目录运行。`check` 在本机重新生成 SVG，检查每行的 CDXML 和 SVG 条件、受控编辑、诊断、
[测量记录](../../tests/fixtures/svg/measurements.json)中的文件与算法哈希、负对照及两种语言的表格。
它使用已保存的像素计数，不启动浏览器或 ChemDraw。已登记的偏差会保留在表中，检查成功表示证据与当前代码一致。
计算 SVG 的图形哈希时，仅排除经校验的 CDXML-OM 创建程序标记。浏览器实际渲染和下载的 SVG 均保留标记。

```bash
python -m tools.svg_coverage check
python -m tools.svg_coverage report > svg-features.json
python -m tools.svg_coverage compare --controls B22 B33 B36 B42 FigS27 FigS31 -o build/svg-controls.html
python -m tools.svg_coverage compare E82 D82 N37 N46 SDK N48 N49 -o build/svg-components.html
python -m tools.svg_coverage compare E83 H02 mol-radical-methyl mol-isotope-13c N21 N45 B08 C08 B44 C44 -o build/svg-labels.html
python -m tools.svg_coverage compare E84 D84 N25 B29 C29 FigS31 A12 A13 H02 FigS27 -o build/svg-review.html
```

用浏览器打开生成的 HTML，可并排、滑动或查看差异。省略样例编号可查看全部有原图的文档。
点击“局部 F1”旁的特性名称可让两张图同时定位到测量区域，再次点击恢复整图。
区域按钮显示当前浏览器算出的局部分数，图下方始终显示整图分数。
加上 `--controls` 后，选定局部即可点击“查看负对照”，在同一位置查看故意引入的错误。
点击“恢复正常 SVG”返回。负对照的下载文件名带有 `-negative-`，图中也保留了来源说明。
JSON 含稳定编号、两条 XPath、文件路径、诊断、整图和局部结果。`page_summary` 汇总去重后的整图计数，
`samples` 中的 `page` 列出各图的原始计数和两种 F1。SVG 条件中的 `s` 代表 SVG 命名空间。

修改渲染器期间，可以单独运行一行的结构测试和 `compare`，即使旧测量已经过期。将方括号内的编号换成要检查的特性即可。

```bash
python -m pytest -q 'tests/unit/tooling/test_svg_coverage.py::test_svg_feature[energy-dashed-frame]'
```

需要重测时，先准备 Playwright 和 Chromium。以下命令使用独立的开发依赖。首次安装可能需要网络。
测量期间浏览器离线。字体、浏览器版本和平台可能影响结果，请使用新的输出路径。

```bash
uv run --with playwright==1.61.0 python -m playwright install chromium
uv run --with playwright==1.61.0 python -m tools.svg_coverage measure -o build/svg-candidate.json
python -m tools.svg_coverage report --measurements build/svg-candidate.json > svg-review.json
git diff --no-index tests/fixtures/svg/measurements.json build/svg-candidate.json
```

新增特性时，在[检查目录](../../tools/svg_coverage/features/)中写清输入和输出条件，在[样例映射](../../tools/svg_coverage/samples.py)中登记文件。
新增局部对照时说明矩形和故意改错的操作。核对候选结果、差异图及[测试](../../tests/unit/tooling/test_svg_coverage.py)后，
如需更新基线，再用候选文件替换 `tests/fixtures/svg/measurements.json`，运行 `python -m tools.svg_coverage docs` 和 `python -m tools.svg_coverage check`。
