# CDXML-OM 项目现状与里程碑

本次评估于 2026-12-22（UTC）完成，对比了 [`main@5c6671d`](https://github.com/gentle1999/CDXML-OM/commit/5c6671d1fab21ce320051678bb9bc24291735ae2) 和当时未提交的工作区。

各阶段的当前状态见 [GitHub 里程碑](https://github.com/gentle1999/CDXML-OM/milestones)。
固定来源中的字段已全部通过往返测试。下一步要确认用 Python 编辑过的文档能否在 ChemDraw 中保存、重开并保留预期改动。

## M1 开始前的基线

| 范围 | 已确认的结果 | 尚缺的证据 |
| --- | --- | --- |
| 主线与工作区 | [原型计划](../../CODEX_IMPLEMENTATION_PLAN.md)的七项目标已完成或验收。版本仍为 [`0.1.0.dev0`](../../src/cdxml_om/_version.py)。评估开始时有 167 个已修改文件和 64 个未跟踪文件 | 新增的内容模型、资源解析、引用索引、语料和测试尚未全部进入主线 |
| [固定来源特性](coverage.md) | 本次 1,587 个特性测试通过。往返覆盖 53/53 个元素、762/762 组元素与属性、2/2 项字符数据及 23/23 组 SDK 扩展 | 完整 DTD 文法、化学正确性和应用互操作性超出这组测试的证明范围 |
| [真实语料](chemdraw-corpus.md) | 13 份文件通过清单校验和两轮结构往返。其中 11 份为贡献者报告的 Windows ChemDraw 25.5 导出，另 2 份来自 RDKit | 全部 13 份均无成对的应用保存重开记录。已有 11 份导出集中在分子类 |
| [RDKit 差异检查](rdkit-differential.md) | 用 RDKit 2026.03.6 比较 13 份文档，6 份在可比较的分子图范围内匹配 | 另 7 份因查询、缩写、立体或自由基信息、映射枚举上限等原因无法判定 |
| 自动化测试 | Python 3.11 启用可选 RDKit 后，2,160 项测试全部通过，已包含上述特性测试。Python 3.12 另测了往返、兼容性、引用、资源和 XML 保真等 143 项，全部通过 | [主线 CI](https://github.com/gentle1999/CDXML-OM/actions/runs/37321612659) 仅 3.13、3.14 通过，当前工作区还没有远端结果 |
| 构建与发布 | 本地 Python 3.11 的 Ruff、Pyright、mypy、三个 notebook、wheel 和 sdist 隔离安装检查通过。临时副本重建的 230 个生成文件和 Schema 锁均无差异 | [GitHub Releases](https://github.com/gentle1999/CDXML-OM/releases) 暂无发行记录，仓库中的 DTD 来源审查仍待完成 |

## 四个里程碑及验收条件

[语料指南](chemdraw-corpus.md)提出 V0.2 至少收集 50 份真实 ChemDraw 文档，[人工清单](chemdraw-manual-checklist.md)列出 60 个选题和首批 20 项。M3 复用 M2 的验证流程。M4 的来源审查可提前开始。

### [M1　工程基线与 API 稳定](https://github.com/gentle1999/CDXML-OM/milestone/1)

- 在干净检出中分别审阅 Schema 与生成物、运行时与回归测试、语料与文档。确认未跟踪的模块和 fixture 已纳入，重建后无差异。
- 复核[锁文件](../../uv.lock)中的镜像与 CI 下载策略。上次 3.11 和 3.12 均在下载 `mypy==2.4.0` 时连接中断，本地临时副本两次安装均成功。以同一候选提交的 Python 3.11–3.14 四项远端 CI 全通过为验收条件。
- 按 [Schema 差异指南](schema-maintenance.md)复核相对 `5c6671d` 的 200 项变化。工具将 137 项标为可能破坏兼容性，其中 67 处集合改名对应 30 组不同名称，53 项来自新增内容模型。逐类记录迁移办法或保留兼容性的理由，并同步[命名指南](api-naming.md)与[变更日志](../../CHANGELOG.md)。

### [M2　ChemDraw 实机验证](https://github.com/gentle1999/CDXML-OM/milestone/2)

- 先调整[语料测试](../../tests/roundtrip/test_chemdraw_corpus.py)中对全库证据数 `== 0` 的断言。用独立空清单测试零证据场景，保留“仅凭文件元数据不能确认应用验证”的约束。
- 选用 `mol-basic-linear`、`mol-formal-charge-zwitterion`、`mol-organic-multi-fragment`，分别检查基本坐标、电荷标注和多片段的键连接。每份均在同一实机版本中执行零编辑与受控编辑两种保存重开操作。
- 在[证据清单](../../tests/fixtures/chemdraw/application-evidence.json)登记版本、平台、输入输出哈希和观察结果。验收要求 3 份文件共 6 条通过记录，且 `python -m tools.chemdraw_corpus validate` 通过。失败记录保留并关联复现文件。
- 另行复验新版[曲线样例](../../examples/render_samples/README.zh-CN.md)，记录旧版的 “vector too long” 错误是否仍会发生。

文件通过验证后，只更新已观测到的结论。特性报告另行读取[特性目录](../../tests/coverage/feature_cases.json)中的证据，文件通过数不会自动转成已验证的元素或属性数。

### [M3　V0.2 真实语料扩充](https://github.com/gentle1999/CDXML-OM/milestone/3)

- 以贡献者确认由 ChemDraw 导出为准，现有 11 份，尚需 39 份。两个 RDKit 文件的应用版本仅由文件内元数据提供，单列统计。60 项清单中已有 11 项，完成全部清单还差 49 项。
- 优先补齐首批 20 项中缺少的 12 项，分别为立体化学 4 项、反应 3 项、文档对象 5 项。逐一核对目标 XML 结构，记录来源、许可和哈希，全部新增文件通过两轮结构往返。
- 扩展[候选生成器](../../tools/chemdraw_corpus.py)的受控编辑操作。当前只移动首页首个片段的首个节点，无法直接验证纯文本或资源表编辑。为首批 20 项各取得两种场景的通过记录，共 40 条，含符合条件的 M2 记录。

### [M4　首次公开预发布](https://github.com/gentle1999/CDXML-OM/milestone/4)

- 按[发行包审计](release-audit.md)处理仓库和 GitHub 源码归档中的供应商 DTD，记录再分发依据或采用经授权的来源获取方案。现有 wheel 和 sdist 已排除 DTD，源码归档仍含该文件。
- 按[发布流程](releasing.md)核对分支与标签保护、GitHub `pypi` 环境及 PyPI Trusted Publishing。更新单一版本源、锁文件和变更日志，明确列出实测应用版本、场景和仍有限制的功能。
- 完成 M1–M3 后，用同一候选提交生成特性证据，复测发行包。发布后核对 GitHub Release、PyPI 文件及校验和一致，并在干净环境运行 README 示例。
