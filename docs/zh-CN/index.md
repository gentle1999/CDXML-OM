# CDXML-OM 文档

[English](../index.md) | 简体中文

本文档介绍类型化 XML 对象模型、所覆盖的源规范范围，以及保守处理的兼容性边界。
这不代表完整 CDXML 文法验证，也不代表已验证 ChemDraw 互操作性。

## 用户指南

- [在画布上绘图](canvas.md)介绍单位、局部坐标、定位点，以及如何从空白页重绘 S31 或打开原图继续编辑。
- [ChemDraw 样式表](stylesheets.md)介绍如何复用文档默认值，用 RDKit 对象或文本绘制分子和反应。
- [组合和移动图形](geometry.md)演示临时多选、持久分组、平移、旋转、缩放和坐标换算。
- [编辑 OM 后的自动排版](layout.md)介绍标签和边界联动、单字段修改与 39 组受控编辑。
- [导出和对照 SVG](svg.md)介绍如何渲染单页、查看诊断和对照 ChemDraw 导出的 PNG。
- [SVG 渲染特性覆盖矩阵](svg-coverage.md)列出各项特性的样例、已知偏差和局部回归结果。

- [用户指南](user-guide.md)：打开、浏览、编辑、创建对象、文本、反应、验证和原始 XML 访问。
- [特性支持范围](feature-support.md)：支持的模型与 API、固定源范围及明确限制。
- [公共 API 命名](api-naming.md)：生成模型集合、字段、缩写和源拼写例外的 Python 名称。
- [兼容性与保留行为](compatibility.md)：解析、对象身份、混合内容、修改和验证。
- [XML 保真与编码](xml-fidelity.md)：接受的编码、保留结构，以及结构/词法保真边界。
- [运行时性能](performance.md)：可重现的 1k/10k/50k 索引查找基准方法和结果。
- [ChemDraw 语料与应用证据](chemdraw-corpus.md)：来源记录、结构往返、候选文件准备和应用验证。
- [交互式示例](examples.md)：三个双语 notebook 以及执行/更新命令。

## 开发者指南

- [项目现状与里程碑](roadmap.md)涵盖主线复现、API 迁移、ChemDraw 实机验证和首次预发布的验收条件。
- [实验 01](experiment-01.md)汇总 106 项实机检查、成对保存结果和兼容性问题。
- [实验 02](experiment-02.md)记录新增的 39 份真实语料、78 次回读及对照实验。
- [实验 03](experiment-03.md)记录 7 份回传文件、14 次独立验证和芳香键、表格的对照结果。
- [探针复测](experiment-02-probes.md)比较 60 份重测结果和 23 份变体，说明价态警告、反应角色、键型与多页布局的变化。
- [ChemDraw 实机任务包](skydive.md)介绍如何用 Skydive 分批操作、填写观察表和核对回传文件。
- [开发者指南](developer-guide.md)：以来源证据为先的 Schema/运行时修改、代码生成、测试和发布检查。
- [架构](architecture.md)从一次化学键编辑串起代码生成、文档读写、索引维护和回归测试。
- [Schema 与编译器](schema.md)：规范 schema、静态生成和来源标注。
- [Schema 维护](schema-maintenance.md)：离线 API 快照差异和显式固定来源摘要检查。
- [离线来源导入](ingestion.md)：安全地从本地来源生成待审候选。
- [规范证据基线](specification-baseline.md)：DTD/SDK 源事实及未解决的来源异常。
- [覆盖率计量方法](coverage.md)：分母、测试证据和生成新报告的命令。
- [可选 RDKit 差异检查](rdkit-differential.md)用于开发时对照分子图。
- [特性测试索引](feature-tests.md)：按 XML 所属标签分组的全部 762 组 DTD 属性测试。
- [发布流程](releasing.md)：版本标签、构建产物校验、PyPI Trusted Publishing 和 GitHub Release。
- [发行包审计](release-audit.md)：包内容、DTD 来源边界和维护者后续事项。

## 架构决策

- [ADR 0001：保守处理引用、ID 与混合内容](adr/0001-conservative-reference-and-content-boundaries.md)
- [ADR 0002：语义化静态元数据组织](adr/0002-semantic-static-metadata.md)

[仓库 README](../../README.zh-CN.md) 提供安装方法和可运行的快速示例。也可查看
[English 文档目录](../index.md)。
