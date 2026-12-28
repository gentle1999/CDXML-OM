# ChemDraw 手工采集记录

[完整人工创建清单](../../../../docs/zh-CN/chemdraw-manual-checklist.md)

`molecules/` 目录目前收到 11 个原始 CDXML 文件，自动采集样例见[实验 02](../../../../docs/zh-CN/experiment-02.md)。贡献者报告本人使用 ChemDraw 25.5.0.5789 在 Windows 上创建并保存这些文件；根元素中的 `CreationProgram` 与该版本声明一致，入库时尚无重开验证记录。
[实验 01](../../../../docs/zh-CN/experiment-01.md) 随后补齐这 11 份文件的 22 条通过记录。

这批文件首次收到日期为 2026-10-06（上海时区），该日期只作为获取日期，不表示 ChemDraw 保存日期。

原始保存日期没有提供，登记为未知；不要根据文件时间戳推断。若以后采集其他版本或平台，再按真实信息拆分目录，不要猜测或补造元数据。

## 计划分类数量

以下是清单的目标数量，不表示文件已创建或已登记：

| 类别目录 | 目标数量 |
| --- | ---: |
| `molecules/` | 13 |
| `stereo/` | 9 |
| `bonds/` | 8 |
| `reactions/` | 10 |
| `documents/` | 15 |
| `advanced/` | 5 |
| **合计** | **60** |

每个 `.cdxml` 文件保存一次，按人工清单中的 case ID 命名。这里只接收人工创建的真实 ChemDraw 文件；不要在未知字段上作推断，也不要手动编辑 XML 补造对象。本批贡献者已确认允许按项目 MIT 许可分发；其他来源的分享许可不明时如实记录为 `unknown`。

## 每个文件填写一条

复制以下模板，为每个实际创建的 CDXML 文件填写一份。未知值先留空；核实来源、特性和分享权之后，再按仓库语料验证器要求登记 manifest。

```text
文件相对路径：
Case ID / filebase：
ChemDraw 产品名：
ChemDraw 完整版本：
ChemDraw GUI build：
平台 / 操作系统版本：
创建者：
创建并保存日期：
文件 SHA-256：
观察到的 XML 特性 / 对象关系：
分享许可状态（permitted / restricted / unknown）：
许可或分享权依据：
未采集或版本不支持的项目：
备注：
```

若不同版本都采集同一 case，每个版本必须在对应 ChemDraw 中重新创建并保存，再分别记录路径和 SHA-256。不能复制一个文件并改名来增加数量。截图或 ChemDraw 原生 CDX 可作为附加来源材料，但不能替代 `.cdxml` 或应用证据。
