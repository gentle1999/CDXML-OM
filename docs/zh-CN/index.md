# CDXML-OM 文档

[English](../index.md) | 简体中文 · [安装与第一张图](../../README.zh-CN.md) · [示例](examples.md) · [项目进展](roadmap.md)

要摆放对象、连接图形并导出图片，从 `Canvas` 开始。
要检查 CDXML 具体字段、编号引用或校验报告，用 `CDXMLDocument`。
两个入口都能打开已有 CDXML，也都能导出 SVG。

| [画自由能图](canvas.md) | [从 SMILES 画反应](chemistry.md) |
| --- | --- |
| ![经由过渡态连接 A 和 B 的三条能级线](../assets/profile.svg) | ![羧酸和醇生成酯和水](../assets/reaction.svg) |

## 选择起点

| 手头有什么 | 第一步 | 接下来 |
| --- | --- | --- |
| 空白画布 | `board = Canvas()`，再调用 `board.add_page(width=12, height=5)` | [画势能面图并继续编辑](canvas.md) |
| ChemDraw 样式表 | `Canvas.from_file("journal.cds")` | [继承或覆盖字体、颜色和键长](stylesheets.md) |
| 一份需要修改的 CDXML | `Canvas.from_file("drawing.cdxml", unit="mm")` | [平移、旋转、缩放对象或组合](geometry.md) |
| 一份只想复用样式的 CDXML | `Canvas.from_stylesheet("drawing.cdxml")` | [沿用样式，新建空白画布](stylesheets.md) |
| SMILES、InChI、MOL、RXN 或 RDKit 对象 | `page.molecule_from_smiles("CCO", at=(3, 2))` | [绘制分子和反应，检查同位素和原子映射](chemistry.md) |
| 待检查或修复的文档 | `CDXMLDocument.from_file("drawing.cdxml")` | [读写字段、解析引用并校验](user-guide.md) |

从 `cdxml_om.canvas` 导入 `Canvas`，从 `cdxml_om` 导入 `CDXMLDocument`。
画布默认以厘米为单位，左上角为原点。[示例集](examples.md)包含完整的 S31 重绘脚本、
分子和反应绘图示例，以及三份可执行的 notebook。

## 编辑与导出

- [逻辑画布](canvas.md)介绍如何继续编辑已有图纸，怎样使用事务、保存点和布局快照。
- [坐标空间与组合](geometry.md)说明如何指定变换锚点，以及父组变换怎样影响子对象。
- [编辑后的布局求解](layout.md)说明一次修改会影响哪些几何量，何时计算具体字段。
- [自动与手动整理](cleanup.md)介绍如何重绘所选分子、对齐反应式或为残基序列换行。直接打开文件会保留原排版。
- [立体化学](stereochemistry.md)介绍楔形键、E/Z、轴手性、配位投影和 ChemDraw 另存后的构型恢复。
- [导出 SVG](svg.md)包括命令行转换、选页、诊断和图片对照。

## 核实兼容性

| 想核实什么 | 查阅依据 |
| --- | --- |
| 保存后哪些信息会变 | [XML 结构和编码](xml-fidelity.md)、[创建者标记、对象身份和校验](compatibility.md) |
| 哪些字段可以直接编辑 | [类型化模型清单](feature-support.md)、[Python 命名规则](api-naming.md) |
| 渲染效果与原图相差多少 | [SVG 特性矩阵](svg-coverage.md)列出 85 项特性和 107 份原生参考图 |
| ChemDraw 能否重新打开 | [59 份文件的另存验证](chemdraw-corpus.md)、[36 份整理对照](cleanup.md#chemdraw-原生整理对照) |
| 比较 Canvas 创建的文件与原件 | [36 份自带样例的 ChemDraw 原生图与 SVG 滑动对照](chemdraw-corpus.md#本机-chemdraw-26-自带样例) |
| 如何找到对应测试 | [覆盖率计量方法](coverage.md)、[字段测试索引](feature-tests.md)、[RDKit 差异检查](rdkit-differential.md) |

## 开发与发布

- [开发指南](developer-guide.md)按改动类型列出实现位置和测试命令。[架构](architecture.md)解释四层职责、增量求解与事务提交。[性能基准](performance.md)测量索引操作。
- [Schema 与编译器](schema.md)、[维护流程](schema-maintenance.md)、[离线导入](ingestion.md)和[规范证据基线](specification-baseline.md)记录模型和字段的来源。
- [开发里程碑](roadmap.md)列出逻辑编辑、组件组合、自动排版和数据绘图的验收条件。
- [发布流程](releasing.md)、[发行包审计](release-audit.md)和[更新记录](../../CHANGELOG.md)记录发布条件和不兼容变更。

## 实机实验记录

[实机任务包](skydive.md)和[人工清单](chemdraw-manual-checklist.md)记录了采集方法。
[实验 01](experiment-01.md)、[实验 02](experiment-02.md)和[实验 03](experiment-03.md)分别保留了三批保存和重开的观察。
[探针复测](experiment-02-probes.md)单独比较价态警告、反应角色、键型和多页布局。

## 架构决策

- [ADR 0001 保守处理引用、编号和混合内容](adr/0001-conservative-reference-and-content-boundaries.md)
- [ADR 0002 按语义组织静态元数据](adr/0002-semantic-static-metadata.md)

**作者** Miao-jiong Tang · [mj_t@zju.edu.cn](mailto:mj_t@zju.edu.cn) · [MIT 许可](../../LICENSE)
