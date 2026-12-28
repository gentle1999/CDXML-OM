# 实验 01　ChemDraw 保存重开与兼容性

2026-12-23（Windows 本地日期），[实机任务包](skydive.md)的第 01–14 批共完成 106 项。M2 指定的三份文件、六次保存重开均通过。D04 在 100% 缩放下显示平滑曲线，未再出现 “vector too long”。本轮还发现一处标签重叠和若干会被应用改写的结构。

| 任务 | 数量 | 复核结果 |
| --- | ---: | --- |
| A、D 仅打开 | 20 | 已收到全部观察。无另存文件和截图 |
| B、C 成对保存重开 | 26 | 24 次通过，B13、C13 失败。13 份原件中 12 份通过两种场景 |
| E–H 扩展探针 | 60 | 60 份另存结果均能解析。按 XML 变化逐项复核，不计入成对验证 |
| N 从空白文档采集 | 49 | 此次回传未执行。后续采集见[实验 02](experiment-02.md) |

## 原始材料和版本

输入包为 `CDXML-OM-experiment-01.zip`。其 SHA-256 为 `0594451f3e6503780af2cc1109d687aec7ae248289a685f0827ba688e5dcc5b2`。
任务清单、106 份输入和 13 份配对清单与生成计划一致。[校验记录](../../tests/fixtures/chemdraw/experiments/01/checksums.json)包含归档、任务清单、14 张观察表及输入输出的摘要。

[原始观察表](../../tests/fixtures/chemdraw/experiments/01/observations/01-results.txt)填写 Windows 11 Pro 26H2、系统 build 26300.10075、ChemDraw 25.5.0.5709（64-bit）。
86 份另存文件的 `CreationProgram` 一致写为 `ChemDraw 25.5.0.5789`。同机安装的两个程序版本也为 25.5.0.5789。
[应用证据](../../tests/fixtures/chemdraw/application-evidence.json)按写出程序登记，同时保留 5709 的原始描述。仅凭这些文件不能确认第一轮实际进程的位数，也不能把 5789 追认为只读观察的界面版本。

## 成对验证

| 两性离子的正负电荷 | 相互独立的三个片段 |
| --- | --- |
| ![两性离子的正负电荷](../../tests/fixtures/svg/reference/mol-formal-charge-zwitterion.png) | ![相互独立的三个片段](../../tests/fixtures/svg/reference/mol-organic-multi-fragment.png) |

这是后续为 [SVG 对照](svg-coverage.md)导出的两份原图。下文的成对验证检查保存重开后的坐标和分子图，数据来自另存的 CDXML。

B 组由 CDXML-OM 读取原件并直接序列化。C 组在同一原件上把第一个节点的 x 坐标增加 1 个单位。两组各自经 ChemDraw 另存、关闭、从磁盘重开。对照[第 1 对清单](../../tests/fixtures/chemdraw/experiments/01/inputs/pair-01.candidates.json)和[输出](../../tests/fixtures/chemdraw/experiments/01/saved/C01.cdxml)可复核坐标和哈希。

- B01–C03 覆盖基本结构、两性离子和多个独立片段。B04–C12 另测支链、氢、同位素、缩写、查询、自由基、盐以及旧版 `atom-query`。
- 13 对文件都保留预期坐标差，原子、原有标签、电荷、键端点、键级及片段成员均保持。B07 的内层片段编号改变，不能只比较文件字节。
- [A13 观察](../../tests/fixtures/chemdraw/experiments/01/observations/03-results.txt)已指出 `mol1` 的 CH 和负号相互遮挡。[B13 和 C13](../../tests/fixtures/chemdraw/experiments/01/observations/05-results.txt)均重现问题。[另存文件](../../tests/fixtures/chemdraw/experiments/01/saved/B13.cdxml)的节点 26 还多出 `objecttag[@Name="query"]`，文本为 H。原子总数、`NumHydrogens="1"` 和 `Charge="-1"` 不变。保留两条失败记录。显示对照见[实验 02](experiment-02.md)。

## 视觉观察和扩展探针

[第 06 批](../../tests/fixtures/chemdraw/experiments/01/observations/06-results.txt)中 D01–03 的主体可见，D04 复验通过，D05 没有展开列表。缺少边界框和点间距的 D06 只有空框，补齐这两个字段的 D07 有折线和刻度。这一对同时改变了两个字段，不能单独判定某个字段是否必需。

| 组别 | 应用另存后的变化 |
| --- | --- |
| E01–20 | 预期元素、同位素、电荷与键编辑仍可找到。除 E08 外都有价态警告。显式 C、N、O 标签未补足氢数会影响应用的化学解释 |
| F01–15 | [H₂O](../../tests/fixtures/chemdraw/experiments/01/saved/F05.cdxml) 与 Ca²⁺ 从独立文字变成原子。F07 字体 ID 从 4 变为 20，字体名仍是 Times New Roman。F10 的蓝键和红氧保留。F13–14 由 `SupersededBy` 连接旧式图形和箭头 |
| G01–08 | [G02](../../tests/fixtures/chemdraw/experiments/01/saved/G02.cdxml) 保留四个片段，但反应角色由 2→2 变为 1→1。G03 由 2→1 变为 1→1，仍有加号图形，显式加号引用消失。G04 的上下方条件、G05 的两对映射、G06 的共享中间体保留。G05 另有一个不在 scheme 内的 step |
| G09–15 | 嵌套组保留。G13、G14、G15 的 2、3、2 个 XML 页面均被合成一个画布。原对象处在相同坐标范围，[观察表](../../tests/fixtures/chemdraw/experiments/01/observations/12-results.txt)记录了页码或结构重叠 |
| H01–10 | 10 个检测标记在 CDXML-OM 自身往返中保留，在 ChemDraw 另存后均消失。保留含扩展的原件，避免用应用另存件覆盖它 |

53 份输出含 149 个 `Warning` 属性，包括 129 条价态、19 条文字化学解释和 1 条加号归属警告。同一文件可有多条警告。未见弹窗的文件也可能带这些属性。

[补充试验](experiment-02-probes.md)使用独立副本复测同组 60 项，警告降至 2 条。另有 23 份变体用于核对键型、反应角色、加号、打印页与表格尺寸。

## 库修正和复核

19 份文件原先共触发 26 个解码错误。新增精确拼写 `CaptionLineHeight="variable"`、`RectangleType="Plain"`、`OvalType=""` 后，86 份输出均通过结构验证和两轮 XML 往返。空字符串与属性缺失保持可区分。上述应用警告原样保存。

```bash
python -m tools.chemdraw_corpus validate
python -m pytest tests/roundtrip/test_chemdraw_corpus.py tests/unit/tooling/test_skydive.py
```

若保留了解压回传目录，运行[核对命令](skydive.md)可重新生成逐路径差异。第一轮输出预期有 20 项 `recorded`、86 项 `review`、49 项 `pending`。版本差异也会触发 `review`，退出码 1 表示有项目需复核。
