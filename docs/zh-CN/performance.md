# 运行时性能基线

[English](../performance.md) | 简体中文

registry 基准使用确定性合成文档，包含精确的 1,000、10,000 和 50,000 个文档级对象。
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
