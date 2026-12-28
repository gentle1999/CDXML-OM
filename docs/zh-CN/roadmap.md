# CDXML-OM 项目现状与里程碑

截至 2026-12-23（UTC+08），M1 已合入主线。M2 和 M3 的文件及实机验证已在本地完成。远端进度见 [GitHub 里程碑](https://github.com/gentle1999/CDXML-OM/milestones)。

| 阶段 | 结果 | 证据与限制 |
| --- | --- | --- |
| M1 | 已合并 | [主线提交 3849a3d](https://github.com/gentle1999/CDXML-OM/commit/3849a3d3213fac36a4d33f1659458972c1568d39) |
| M2 | 首批 6/6 通过，D04 复验通过 | [实验 01](experiment-01.md)保留版本号差异与扩展测试中 `mol1` 的两条失败记录 |
| M3 | 57 份真实导出，首批 20 份的 40 次保存重开通过 | [实验 03](experiment-03.md)增加 7 份样例，含部分满足目标的实例。N08 的三张纸共享一个 XML 画布，多个独立 `page` 的保持性仍未通过 |
| M4 | 尚未发布 | [发行包审计](release-audit.md)中的 DTD 再分发依据仍待核查 |

[原任务包](skydive.md)的 155 项均已有操作记录。最后 10 项中，6 项记录了重开，4 项受阻，其中 N45 的已有文件通过独立复开。N23、N24、N47 没有原件。含另列的 2 份旧版样例，应用验证共计 59 份文件、118 次保存重开，58 份通过两种场景。

原型阶段的七项目标已验收。最初的工程基线见
[原型快照](https://github.com/gentle1999/CDXML-OM/tree/5c6671d1fab21ce320051678bb9bc24291735ae2)。
当前的模块职责和验证范围分别见[架构说明](architecture.md)和[特性支持说明](feature-support.md)。

## 四个里程碑及验收条件

[语料指南](chemdraw-corpus.md)提出 V0.2 至少收集 50 份真实 ChemDraw 文档，[人工清单](chemdraw-manual-checklist.md)列出 60 个选题和首批 20 项。M3 复用 M2 的验证流程。M4 的来源审查可提前开始。

### [M1　工程基线与 API 稳定](https://github.com/gentle1999/CDXML-OM/milestone/1)

- 在干净检出中分别审阅 Schema 与生成物、运行时与回归测试、语料与文档。确认未跟踪的模块和 fixture 已纳入，重建后无差异。
- 复核[锁文件](../../uv.lock)中的镜像与 CI 下载策略。上次 3.11 和 3.12 均在下载 `mypy==2.4.0` 时连接中断，本地临时副本两次安装均成功。以同一候选提交的 Python 3.11–3.14 四项远端 CI 全通过为验收条件。
- 按 [Schema 差异指南](schema-maintenance.md)复核相对 `5c6671d` 的 200 项变化。工具将 137 项标为可能破坏兼容性，其中 67 处集合改名对应 30 组不同名称，53 项来自新增内容模型。逐类记录迁移办法或保留兼容性的理由，并同步[命名指南](api-naming.md)与[变更日志](../../CHANGELOG.md)。

### [M2　ChemDraw 实机验证](https://github.com/gentle1999/CDXML-OM/milestone/2)

- [语料测试](../../tests/roundtrip/test_chemdraw_corpus.py)已用独立空清单覆盖零证据场景。全库证据数与各文件关联的证据 ID 数量核对，仍要求应用验证有独立证据。
- 选用 `mol-basic-linear`、`mol-formal-charge-zwitterion`、`mol-organic-multi-fragment`，分别检查基本坐标、电荷标注和多片段的键连接。每份均在同一实机版本中执行零编辑与受控编辑两种保存重开操作。
- 在[证据清单](../../tests/fixtures/chemdraw/application-evidence.json)登记版本、平台、输入输出哈希和观察结果。验收要求 3 份文件共 6 条通过记录，且 `python -m tools.chemdraw_corpus validate` 通过。失败记录保留并关联复现文件。
- 另行复验新版[曲线样例](../../examples/render_samples/README.zh-CN.md)，记录旧版的 “vector too long” 错误是否仍会发生。

[实机任务包](skydive.md)将上述 6 项排在第 01 批，曲线复验排在第 06 批最后。第 01–14 批共 106 项，扩展检查单独统计。
文件通过验证后，只更新已观测到的结论。特性报告另行读取[特性目录](../../tests/coverage/feature_cases.json)中的证据，文件通过数不会自动转成已验证的元素或属性数。

### [M3　V0.2 真实语料扩充](https://github.com/gentle1999/CDXML-OM/milestone/3)

- [语料清单](../../tests/fixtures/chemdraw/manifest.json)登记 11 份贡献者手工导出、39 份本机 ChemDraw 原生导出和 7 份 Skydive 回传。三批均已获项目 MIT 分发授权，新增文件留有独立重开记录，均通过两轮结构往返。两个 RDKit 文件单列统计。
- 首批 20 份中，原有 8 份和新增 12 份分别通过两种场景。新增的 12 份覆盖立体化学 4 份、反应 3 份和文档对象 5 份。应用重开后能识别反应加号和多张纸，各自的 XML 表示见[实验 02](experiment-02.md)。
- [候选生成器](../../tools/chemdraw_corpus/candidates.py)支持节点位移、文本编辑、字体切换、颜色切换和图片位移。每份语料均从同一原件独立生成零编辑与受控编辑候选。

### [M4　首次公开预发布](https://github.com/gentle1999/CDXML-OM/milestone/4)

- 按[发行包审计](release-audit.md)处理仓库和 GitHub 源码归档中的供应商 DTD，记录再分发依据或采用经授权的来源获取方案。现有 wheel 和 sdist 已排除 DTD，源码归档仍含该文件。
- 按[发布流程](releasing.md)核对分支与标签保护、GitHub `pypi` 环境及 PyPI Trusted Publishing。更新单一版本源、锁文件和变更日志，明确列出实测应用版本、场景和仍有限制的功能。
- 完成 M1–M3 后，用同一候选提交生成特性证据，复测发行包。发布后核对 GitHub Release、PyPI 文件及校验和一致，并在干净环境运行 README 示例。
