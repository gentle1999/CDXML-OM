# CDXML-OM 项目现状与里程碑

[English](../roadmap.md) | 简体中文 · [文档](index.md) · [更新记录](../../CHANGELOG.md)

本页按 `main` 上的[提交 5e30963](https://github.com/gentle1999/CDXML-OM/commit/5e3096331bed9f11e6b4aeda12970b1bce65696e)核对功能和实测记录。
M1 已合并，M2、M3 的文件和验证记录已入库。M4 首次公开预发布仍有待办项。
现阶段请[从源码安装](../../README.zh-CN.md#从源码安装)。任务状态见 [GitHub 里程碑](https://github.com/gentle1999/CDXML-OM/milestones)。

## 现在可以做什么

| 方向 | 当前能力 | 如何核对 |
| --- | --- | --- |
| 绘图和编辑 | [逻辑画布](canvas.md)为新建页面和导入页面提供物理单位、局部坐标、组合变换、对象关联和事务。 | [从空白页重绘 S31](../../examples/feng_s31/README.md)，再对原图和重绘稿执行同一组编辑。 |
| 布局 | [组件适配和布局求解](architecture.md)把逻辑编辑映射到类型化字段。 | [布局回归](layout.md)包括 39 组受控编辑、496 次向外移动和 3,381 次独立编辑。39 组各有两种输入和独立的编辑后 ChemDraw 参考图。 |
| 渲染 | [SVG 渲染器](svg.md)读取求解后的页面。 | [85 项特性和 107 份参考图](svg-coverage.md)包含局部对照。替换字体仍可能影响字形和位置。 |
| 化学输入 | 结合[样式表](stylesheets.md)绘制[分子、反应](chemistry.md)和[缩写序列](cleanup.md)。 | [原生整理对照](cleanup.md#chemdraw-原生整理对照)覆盖 36 份图，分别比较整理效果和另存稳定性。 |
| 配位构型 | [立体化学](stereochemistry.md)包括配位投影选取和另存后的候选构型恢复。 | [490 个指定构型的金属中心](stereochemistry.md#chemdraw-另存验证)在去掉项目注释的投影实验中，保留原图结构时可唯一恢复 407 个，把计数氢画成显式原子后可恢复 490 个。 |

要访问具体字段和引用，仍可使用[类型化 OM](user-guide.md)。
[字段覆盖率](coverage.md)按固定来源逐项检查映射和往返。实机验证与视觉对照各有独立的样本和统计口径。

## 四个里程碑及验收条件

![M1 已合并，M2 首批 6 项通过，M3 收录 57 份导出文件，M4 预发布仍需审查 DTD 来源](../assets/guide/zh/milestones.svg)

### [M1　工程基线与 API 稳定](https://github.com/gentle1999/CDXML-OM/milestone/1)

工程基线和 API 迁移已合入[主线提交 3849a3d](https://github.com/gentle1999/CDXML-OM/commit/3849a3d3213fac36a4d33f1659458972c1568d39)。
从[原型快照](https://github.com/gentle1999/CDXML-OM/tree/5c6671d1fab21ce320051678bb9bc24291735ae2)迁移时，
先看[变更日志](../../CHANGELOG.md)和[命名指南](api-naming.md)。[Schema 差异指南](schema-maintenance.md)说明如何复核模型和集合名称。
当前的测试与生成检查见[开发指南](developer-guide.md)。

### [M2　ChemDraw 实机验证](https://github.com/gentle1999/CDXML-OM/milestone/2)

首批 3 份样例分别覆盖基本坐标、电荷标注和多片段连接。零编辑与受控编辑两条路径共 6 次保存重开，全部通过。
[实验 01](experiment-01.md)还记录了[新版曲线](../../examples/render_samples/README.zh-CN.md)复验及扩展检查中 `mol1` 的两次失败。
[证据清单](../../tests/fixtures/chemdraw/application-evidence.json)保留应用版本、输入输出哈希和观察结果。

### [M3　V0.2 真实语料扩充](https://github.com/gentle1999/CDXML-OM/milestone/3)

- [语料清单](../../tests/fixtures/chemdraw/manifest.json)包括贡献者手工导出的 11 份、本机自动导出的 39 份和 Skydive 回传的 7 份，合计 57 份，均有项目 MIT 分发授权。
- [首批 20 项](chemdraw-manual-checklist.md)共 40 次保存重开通过。[实验 02](experiment-02.md)和[实验 03](experiment-03.md)保留了部分满足目标的样例。N08 的三张纸共用一个 XML 画布，多个独立 `page` 的保持性仍有限制。
- [原任务包](skydive.md)的 155 项均有操作记录。N45 经过独立复开，N23、N24、N47 缺少原件。加上另列的 2 份旧版 RDKit 样例，[文件级验证](chemdraw-corpus.md)共 59 份、118 次保存重开，116 次通过，58 份通过两条路径。
- 另行收录的[大型势能面图 S27 和 S31](../../tests/fixtures/literature/feng-2026/)及[整理对照](../../tests/fixtures/rdkit/native-cleanup.zip)各有独立测试，不加入上述分母。

### [M4　首次公开预发布](https://github.com/gentle1999/CDXML-OM/milestone/4)

1. 按[发行包审计](release-audit.md)确认仓库和 GitHub 源码归档中的供应商 DTD 来源与分发安排。wheel 和 sdist 已排除该文件。
2. 按[发布流程](releasing.md)核对分支和标签规则、发布环境与 PyPI Trusted Publishing，更新版本、锁文件和变更日志。
3. 在同一候选提交上重新生成[字段覆盖证据](coverage.md)，跑完 CI 检查，在隔离环境中安装并验证两个发行包。
4. 发布后核对 GitHub Release、PyPI 文件及校验和，在干净环境运行 README 示例。
