# 运行时性能基线

[English](../performance.md) | 简体中文

## 编辑后的几何计算量

在开发环境中运行[几何计算量测试](../../tests/unit/geometry/test_sparse_geometry.py)。测试统计读取结果时触发的工作，运行时间不参与判定。

```sh
python -m pytest -q tests/unit/geometry/test_sparse_geometry.py
```

- 平移含 1、100 或 500 个双原子片段的分组。读取一个点时只需一个父级变换，无需为每个原子单独保存坐标规则。
  若已保存组框，更新文档裁框也无需访问其余片段。
- 在第一页积压 1,000 条移动操作，再绘制独立的第二页。绘制过程不会扫描或执行这些操作。
- 测量 S27 和 S31，平移一个原子 `(5, 2)` 点后读取其位置。测试禁止整表遍历或复制已有的分子图、图元及边界缓存。
  初次测量和输出完整 SVG 的工作另计。

需要扩大计算范围的操作见[自动排版](layout.md)。

## 集合和资源基准

运行[基准脚本](../../tools/benchmark_registry.py)时加上 `--include-runtime`，
即可测量集合读取、单条和批量创建、字体引用解析及资源验证的开销。JSON 报告的 `runtime` 部分记录三次运行的中位数，
单位为秒。构造样例和解析 XML 的时间不计入结果。

```sh
uv run --no-sync python -m tools.benchmark_registry \
  --sizes 1000 10000 50000 --include-runtime
```

| 指标 | 测量内容 |
| --- | --- |
| `indexed_node_reads_seconds` | 从新文档中按下标逐一读取 500、1,000 或 2,000 个 `fragment.nodes[i]`，核对首尾对象与 ID 查找结果是否为同一实例。 |
| `create_node_seconds` | 在同一个片段中逐个创建 400、800 或 1,600 个碳节点。 |
| `create_many_nodes_seconds` | 使用预先准备的记录，一次创建相同数量的节点。计时结束后核对 XML 顺序、对象身份和验证结果。 |
| `read_1000_font_links_seconds_by_rows` | 读取 1,000 个富文本片段的字体引用，字体表分别有 1、16、128 和 256 个不同的 ID。 |
| `validation_seconds_by_text_runs` | 验证 1,000 或 4,000 个富文本片段。每个片段引用 128 种字体之一和 128 行颜色之一。 |

集合读取计入首次扫描成员的时间。后续读取共享同一份成员列表，直到该集合的成员变化或调用 `reindex()`。
连续追加时可以复用父元素上一次匹配成功的状态。批量创建时，整批记录共用一个插入位置。
字体引用通过表内 ID 索引解析。验证每次都重新检查当前文档的 ID 和资源表。
[生命周期测试](../../tests/unit/runtime/test_runtime_lifecycle.py)还会检查取长度时是否创建模型、删除子树后能否回收对象。
[批量编辑测试](../../tests/unit/editing/test_batch_edits.py)检查连续追加时扫描父元素内容的次数，以及无关集合能否保留缓存。
这些测试不设耗时阈值。

## 早期注册表基准

![原始索引实验中，使用索引后，加载耗时增加，编号查询与化学键引用解析耗时下降。](../assets/guide/registry.svg)

两轴均为对数刻度，纵轴越低表示耗时越少。红色圆点为引入索引前，青色方块为引入索引后。[绘图脚本](../../examples/documentation/benchmark.py)读取下方两份历史报告。

注册表基准使用确定性合成文档，包含精确的 1,000、10,000 和 50,000 个文档级对象。
每份文档包含一个 Page、一个 Fragment，以及数量近似相等的 Node 和 Bond；每个 Bond 引用
相邻的两个 Node。样例构造时间不计入操作耗时。每项操作只测一次，不设通过/失败阈值。
`get(id)` 对 50 个 Node 采样，引用解析对 25 个 Bond（50 次端点访问）采样，
`references_to()` 每份文档调用一次。索引前的全量引用解析耗时过长，因此只记录索引后的全量
端点解析时间。索引后 `index_build` 测量 `document.reindex()`，包括保留 ID 刷新。导入耗时在
新的 Python 子进程中测量，包含解释器启动。

前后两次运行使用 Python 3.11.13、Linux WSL2
（`Linux-6.6.114.1-microsoft-standard-WSL2-x86_64-with-glibc2.35`）和 checkout 基线
`5c6671d1fab21ce320051678bb9bc24291735ae2`。报告见
[`registry-before.json`](../benchmarks/registry-before.json) 与
[`registry-after.json`](../benchmarks/registry-after.json)。数据为单次运行，适用于观察规模变化，
不构成跨机器性能承诺。

| 文档对象数 | `get(id)` 50 次，前 → 后 | 解析 25 个 Bond，前 → 后 | 单次 `references_to()`，前 → 后 | 加载，前 → 后 | 索引后重建 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 48.1 ms → 0.025 ms | 50.1 ms → 0.223 ms | 1.20 ms → 0.016 ms | 2.14 ms → 7.85 ms | 6.61 ms |
| 10,000 | 487 ms → 0.020 ms | 501 ms → 0.098 ms | 11.9 ms → 0.021 ms | 20.7 ms → 74.8 ms | 73.7 ms |
| 50,000 | 2.57 s → 0.023 ms | 2.45 s → 0.103 ms | 58.4 ms → 0.023 ms | 115 ms → 404 ms | 372 ms |

50,000 个对象时，索引后的全量解析覆盖 24,999 个 Bond（49,998 个端点），耗时 81.5 ms。
验证耗时 1.22 s，序列化耗时 8.21 ms；新进程导入 `cdxml_om` 耗时 54.6 ms。加载时间包含
持久 ID 和反向引用索引的构建。常规 ID 查找和反向引用查询现在使用索引，不再扫描完整 XML 树。

重现基准：

```sh
uv run --no-sync python -m tools.benchmark_registry \
  --sizes 1000 10000 50000
```
