# ChemDraw 语料与应用证据

[English](../chemdraw-corpus.md) | 简体中文

真实应用语料登记在
[`tests/fixtures/chemdraw/manifest.json`](../../tests/fixtures/chemdraw/manifest.json)。清单引用
`tests/fixtures/` 下各自原路径的文件，不重复保存副本。语料工具会检查仓库相对路径、SHA-256、来源记录、
再分发许可文件、应用元数据和生成索引。
本批已收到文件的只读检查结果见[人工采集审查报告](../../tests/fixtures/chemdraw/manual/intake-review.md)。

当前语料有 13 个登记文件：两个固定版本的 RDKit 来源文件，以及
`tests/fixtures/chemdraw/manual/molecules/` 中 11 个贡献者报告的 ChemDraw 导出文件。RDKit 文件声明
`CreationProgram="ChemDraw 6.0.1"`；新文件声明 `CreationProgram="ChemDraw 25.5.0.5789"`，贡献者报告这些文件在
Windows 上创建。manifest 直接引用原文件，不复制文件。

贡献者确认这 11 个文件由本人创建，并授权按项目 MIT 许可随项目分发。原始保存日期未知，因此 manifest 将
`exported_on` 记录为 `null`，并将实际获取日期记录为 `acquired_on`。嵌入的 `CreationProgram` 仍只是源文件元数据，不是独立的
应用验证。目前没有 ChemDraw 应用证据记录；全部 13 个 fixture 仍为 `not-verified`。

版本和特性索引从清单生成。编辑清单后先重新生成索引，再检查整个语料：

```bash
uv run --no-sync python -m tools.chemdraw_corpus index
uv run --no-sync python -m tools.chemdraw_corpus validate
```

`validate` 会检查哈希、来源字段、应用声明与 XML `CreationProgram` 值的一致性、许可文件路径、两个生成索引和
登记的应用证据。特性标签只说明 XML 文件实际包含的结构，不表示 CDXML-OM 已为其提供类型或化学解释。验证器会检查少量内置
结构探针的标签；新标签可通过 `feature_evidence` 记录匹配的 XML 标签或属性及来源观察，不受当前探针列表限制。

## 添加来源文件

需要从真实 ChemDraw 人工创建新语料时，按[人工采集目录与创建清单](chemdraw-manual-checklist.md)逐项保存；该清单不是现有 fixture，也不会自动登记 manifest。

只添加来源可追踪的文件。记录 SHA-256、应用、版本、平台（未知时填 `null`）、特性标签、来源路径或贡献者、获取
日期和再分发状态。清单验证器支持以下来源形式：

- `upstream-repository` 要求固定提交、来源路径和 URL、获取日期；允许再分发时还要提供来源项目许可文件。
- `chemdraw-export` 记录贡献者、导出和获取日期以及来源说明。贡献者报告的导出日期未知时写 `null`；获取日期仍为必填。
  贡献者报告与独立 ChemDraw 验证仍是不同证据。
- `user-authored` 记录创作者、创作和获取日期、来源说明，以及已知的权利人和权利依据。未知创作日期可写 `null`。

未知值保持为 null；不要仅凭 XML 属性推断生成应用。已有文件保留原路径，并在清单中引用它们；不要复制到版本或特性
目录。`versions/index.json` 和 `features/index.json` 是生成索引，不是额外的 fixture 副本。

当前清单有 13 个文件，其中 11 个是贡献者报告的 ChemDraw 导出；这仍少于 V0.2 至少 50 个真实 ChemDraw 生成文档的目标。
剩余应用检查还需要在外部 ChemDraw 环境中执行。

清单中的结构特性标签反映了当前证据边界：

| 类别 | 源 fixture 中已有 | 此语料尚未覆盖 |
| --- | --- | --- |
| 分子 | 单链和支链拓扑、非零 `Charge`、一个 `Isotope`、一个 `Radical` 值、nickname node、元素列表 query、`GenericNickname` 值、多个 page-level fragment 元素、显式氢元素 | query-bond 语义、更多 query 形式、电荷/同位素/自由基和氢表示组合 |
| 立体化学 | 未识别到 | 楔形/虚线键、R/S、E/Z、交叉键、ABS/AND/OR、未定义立体化学 |
| 键 | `Order` 未显式给出以及 `Order="2"` 属性的键 | 三键、芳香键、配位键、离子键、氢键、三中心键、波浪键、交叉键、query bond |
| 反应 | 无 | 反应步骤、箭头、加号、原子映射、多步和多组分情形 |
| 文档 | 单页、富文本、字体/颜色表、部分文件中的 graphic、annotation/represent 对象 | 多页、组、曲线、表格、object tag、嵌入对象 |
| 高级对象 | 无 | 聚合物、TLC、光谱、生物和质粒对象 |

以上仅是 fixture 中观察到的结构，不代表类型化支持或兼容性声明。
特性索引中的 fragment 数量只统计 page 的直接子 `fragment` 元素；nickname 展开结构中的嵌套 fragment 不算作单独的页面片段，也不据此断言它是独立分子。
文件名为 `mol-query-atom-wildcard.cdxml` 的源文件实际记录了 `NodeType="GenericNickname"` 和包括 `X` 在内的 `GenericNickname` 值；manifest 只登记这些原始属性，不据此断言存在 wildcard-query 语义。同样，`NumHydrogens` 属性本身不能证明隐式氢行为。

## 准备 ChemDraw 候选文件

为一个 fixture 准备无编辑序列化文件和一个受控类型化编辑文件：

```bash
uv run --no-sync python -m tools.chemdraw_corpus prepare-candidates \
  --fixture mol1 --output-dir /tmp/cdxml-om-mol1-candidates
```

受控候选会将第一个节点沿 x 正方向移动 1.0 个 CDXML 坐标单位。命令会写出两个候选文件及 JSON sidecar，其中包含来源和
候选文件哈希。sidecar 会明确标记这些文件只是候选，不是应用证据。若目标文件已存在，命令会拒绝覆盖，除非指定
`--force`。

在 ChemDraw 中打开每个候选文件，另存为独立输出文件，关闭后重新打开保存的输出。对受控编辑文件，确认预期节点移动仍在
且文档可正常打开。将候选输入、ChemDraw 保存的输出、sidecar 和可选截图或导出证据放在仓库相对路径下，再登记应用证据。
验证器允许候选输入哈希不同于源 fixture 哈希；它分别检查来源链接、sidecar 候选记录、输入哈希和保存输出哈希。

[`application-evidence.json`](../../tests/fixtures/chemdraw/application-evidence.json) 中的记录必须包含 fixture ID、场景、
被测应用/版本/平台、日期、结果（`passed` 或 `failed`）、来源哈希、候选 sidecar 和输入哈希、ChemDraw 保存的输出路径/哈希、操作和观察结果。截图或其他
artifact 可选；若提供，则会检查其哈希。使用以下命令验证记录：

```bash
uv run --no-sync python -m tools.chemdraw_corpus validate-evidence
```

验证器会检查来源链接、哈希，并确认输入和输出都能解析为 CDXML。它无法观察 ChemDraw 的实际执行，也无法证明记录的观察
描述真实。只有在 `zero-edit-save-reopen` 和 `controlled-edit-save-reopen` 两种场景都有通过的记录、且清单证据 ID 完全匹配时，
才将状态设为 `chemdraw-verified`。失败运行可登记在 `partial` 状态中，但不能用于确认验证通过。在两种场景都通过前，保持
`not-verified` 或 `partial`。样例说明中的用户报告视觉观察缺少本语料要求的成对
保存/重开记录，因此不计入这里。

当前仓库环境没有 ChemDraw 应用。证据格式和检查工具已就绪；实际应用验证仍需在外部运行 ChemDraw。
