# ChemDraw 实机任务包

[实验 01](experiment-01.md)完成 106 项兼容性检查，[实验 02](experiment-02.md)经本机 ChemDraw 原生接口采集了 39 份文档。[实验 03](experiment-03.md)回传了 7 份原件。N23、N24、N47 没有文件。下方 `--remaining` 固定重建当时的十项补充包，便于重放原始记录和测试其他版本。

## 重现实验 03 补充采集

| N45 · SRU 重复单元 | N46 · 薄层色谱板 |
| --- | --- |
| ![N45 · SRU 重复单元](../../tests/fixtures/svg/reference/N45.png) | ![N46 · 薄层色谱板](../../tests/fixtures/svg/reference/N46.png) |

两张图取自已归档的 ChemDraw 文件，供辨认对象。复核时还要检查括号关联的键、泳道和斑点的 Rf 值，详见[实验 03](experiment-03.md#逐项结果)。

在仓库根目录用已安装开发依赖的 Python 运行以下命令。已有 ZIP 时可直接解压，跳过生成步骤。

```bash
python -m tools.skydive build --remaining
```

将 `build/CDXML-OM-experiment-03.zip` 完整解压到新的 Windows 可写目录。打开 `index.html` 和 `START.txt`。先核实当前版本和 build，避免沿用第一轮的表头。保留原编号和目标文件名，各批可单独执行。

| 建议顺序 | 编号 | 核对重点 |
| --- | --- | --- |
| 第 20 批 | N37 | 用 Table 工具创建可读的 2×2 表格，在 100% 下逐格核对四个字母 |
| 第 18 批 | N21、N23–25 | 核实芳香、离子、氢键和三中心键的真实类型 |
| 第 21 批 | N45–49 | 检查聚合物括号、薄层板、光谱、生物形状、质粒图的对象和关系 |

先用记事本打开 `batches\20.txt`，将 `START.txt` 中的 N37 指令交给 Skydive。保留 `observations\20-results.txt` 和 `collected` 下的原始导出，再处理其他批次。找不到工具时记录 `blocked` 和已尝试的步骤。压缩回传整个目录，核对时用实际的解压路径。

```bash
python -m tools.skydive check build/CDXML-OM-experiment-03 --report build/experiment-03.json
```

## 原版 155 项任务包

```bash
python -m tools.skydive build --output build/CDXML-Skydive-155
```

命令会生成同名目录和 ZIP。目标已存在时，请用 `--output` 指定新目录，保留之前的观察和输出。
任务包只包含文档、输入、素材和清单。实际操作需要 Windows 上的 ChemDraw，可由人执行或交给桌面版 Skydive 分批执行。

### 从第一对文件开始

1. 将 ZIP 完整解压到 Windows 本地可写目录。打开 `index.html` 浏览任务，打开 `START.txt` 查看可复制的指令。
2. 用记事本打开 `batches\01.txt`。在 Skydive 中粘贴第一段指令，先执行 B01、C01。确认 `saved` 下有两份独立的 CDXML，且 `observations\01-results.txt` 逐项记录了磁盘重开的情况。
3. 核对第一对结果后，继续 B02、C02、B03、C03。随后每次只执行一个批次。中途遇到异常，保留现场，核对已有输出和记录后再指定剩余编号。
4. 交回整个解压目录。不要改动输入、配对清单或 `manifest.json`。换版本、平台或独立重测时另用一份解压目录。

### 任务分布

每批 5–10 项。兼容性检查共 106 项，其中 20 项仅打开观察，86 项要另存并重开。另有 49 项从空白文档采集。

| 编号 | 数量 | 批次 | 操作和核对点 |
| --- | ---: | --- | --- |
| A | 13 | 02–03 | 直接打开原始语料，检查布局、标签和弹窗 |
| B | 13 | 01、04–05 | 打开零编辑序列化文件，另存到 `saved` 后关闭并重开 |
| C | 13 | 01、04–05 | 同源首个节点横坐标已增加 1，按 B 的步骤操作，不要再手动移动 |
| D | 7 | 06 | 仅打开[视觉样例和探针](../../examples/render_samples/README.zh-CN.md)，最后单独复验 D04 曲线 |
| E | 20 | 07–08 | 另存并重开，检查元素、电荷、同位素、键和拓扑 |
| F | 15 | 09–10 | 另存并重开，检查文本、字体、颜色和图形 |
| G | 15 | 11–12 | 另存并重开，检查反应角色、映射、片段、分组和页面 |
| H | 10 | 13–14 | 另存并重开，比较未知属性、扩展元素、注释和处理指令 |
| N | 49 | 15–21 | 按[人工清单](chemdraw-manual-checklist.md)创建，保存到 `collected` 后关闭并重开。前两批优先完成 12 项 |

A、B、C 中数字相同的任务来自同一份语料。B 和 C 使用[现有生成器](../../tools/chemdraw_corpus/candidates.py)，同一对共用 `inputs/pair-NN.candidates.json`。
E–H 的编辑已由[生成脚本](../../tools/skydive/probes.py)完成。所有候选的操作和来源见 `tasks.csv`。N 组另附[逐项画例](../../tools/skydive/drawings.txt)。N40 使用包内的 `assets/tile.png`，无需下载图片。

## 核对回传

观察表用 UTF-8 保存。表头填写实际日期、产品、完整版本、build 和平台。采集批次还要保留创建者及再分发信息，未知值按模板填写。
每行用两个竖线分隔编号、状态和单行观察。未开始用 `pending`，只读观察用 `opened`，完成保存、关闭和重开用 `reopened`。失败用 `failed`，无法继续用 `blocked`。原始报错和具体步骤写在观察栏，避免使用竖线。

将下面的目录换成实际回传目录。可只检查第一批，也可检查全部。每次报告使用新文件名。

```bash
python -m tools.skydive check build/CDXML-Skydive-155 --batch 1 --report build/first-pair.json
python -m tools.skydive check build/CDXML-Skydive-155 --report build/review.json
```

检查器从仓库重建两种计划，按清单完整内容匹配版本。文件路径取自仓库计划。原版另核对输入和配对信息。两版都检查输出哈希和观察表。
报告中 `xml.changes` 按 XML 路径列出输入值和输出值，包含对象属性、文本及引用。对象重排、编号变化和数字格式调整也可能产生差异。
若输入和输出能按唯一键 ID 及有序端点匹配，`xml.bond_changes` 会列出键级和线型的取值变化。省略的单键或实线按默认值比较。[探针复测](experiment-02-probes.md)中的 E72、E73 在没有警告的情况下丢失了线型。
B、C 仅在输出中能按原 ID 唯一定位节点时计算坐标差，H 另查扩展标记。N 检查两轮序列化往返，并按[目标表](../../tools/skydive/targets.py)查找 XML 线索。N37 若单元格尺寸小于文字框，会给出 `table_cell_smaller_than_text` 和对应路径。即使找到目标元素，仍要核对具体取值、引用关系和实机观察。

| 报告状态 | 处理方式 |
| --- | --- |
| `pending` | 保持待执行 |
| `recorded` | 记录和文件齐备，逐项复核 |
| `review` | 复核相同字节、重复输出、结构变化、目标缺失或来源许可等提示 |
| `failed` / `blocked` | 留存失败步骤和原始弹窗，单独复现 |
| `invalid` | 排查改动过的输入、缺失输出、无法解析的 CDXML 或不完整记录 |

退出码 0 表示本次检查只有待执行或已记录项，1 表示有需处理的项或意外文件，2 表示无法完成检查或写入报告。全新空包的退出码也为 0。

## 登记证据

检查器不修改仓库语料或证据。按[里程碑](roadmap.md)复核首批三对输出，在同一实机版本中取得六项通过记录后，再按[语料指南](chemdraw-corpus.md)登记 B、C 的实际操作和观察。D04 单独记录曲线是否显示以及有无 `vector too long`。N 的实机采集检查与库生成候选的保存重开分开登记。许可未确认的文件保留在本地。
