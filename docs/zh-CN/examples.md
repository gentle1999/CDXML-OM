# 可运行的示例

[English](../examples.md) | 简体中文

在仓库根目录运行命令。下面的命令都将图纸写入 `build/`，也可以指定其他输出目录。
安装方法和短示例见 [README](../../README.zh-CN.md)。

| 目标 | 脚本 | 查看结果 |
| --- | --- | --- |
| 从空白页画 S31 | [draw.py](../../examples/feng_s31/draw.py) | `build/feng-s31/FigS31.vector.svg` |
| 移动一个能级和两处标注 | [edit.py](../../examples/feng_s31/edit.py) | 各输出目录内的 `FigS31.edited.cdxml` 和 `FigS31.edited.svg` |
| 比较同一张图在两种样式下的效果 | [draw.py](../../examples/rdkit_drawing/draw.py) | `build/rdkit-drawing/teal.svg` 和 `compact.svg` |
| 保存后读回立体构型 | [stereochemistry.py](../../examples/rdkit_drawing/stereochemistry.py) | `build/rdkit-stereo/stereochemistry.cdxml` 和终端打印的构型 |
| 比较原稿、自动整理和手动整理 | [cleanup.py](../../examples/rdkit_drawing/cleanup.py) | `build/cleanup/{original,automatic,manual}.svg` 及同名 CDXML |

## 从空白页重绘自由能图

[Feng 图 S31 示例](../../examples/feng_s31/README.md)用[画布坐标](canvas.md)从头绘制整页，
可单独运行 Python 脚本，生成 CDXML 和 SVG，并与 ChemDraw 原始 PNG 离线对照。
[编辑示例](../../examples/feng_s31/edit.py)用同一组操作编辑原图和重绘文件，移动一个能级和两处标注。

```bash
uv run --locked python examples/feng_s31/draw.py build/feng-s31
uv run --locked python examples/feng_s31/edit.py build/feng-s31/original
uv run --locked python examples/feng_s31/edit.py build/feng-s31/redraw --source build/feng-s31/FigS31.cdxml
```

以上脚本只需要基础安装。查看矢量图请打开 `FigS31.vector.svg`，按参考尺寸对照请打开 `FigS31.svg`。
编辑操作把能级向右移 2.54 mm，分子下方的同名标签留在原地。

## 分子、反应和序列

```bash
uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py
uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py --stylesheet examples/rdkit_drawing/journal.cds
uv run --locked --extra rdkit python examples/rdkit_drawing/stereochemistry.py
uv run --locked --extra rdkit python examples/rdkit_drawing/cleanup.py
```

第二条命令读取[二进制 ChemDraw 样式表](stylesheets.md)，输出 `custom.cdxml` 和 `custom.svg`。
对应 API 见[化学输入](chemistry.md)、[立体化学](stereochemistry.md)和[整理对照](cleanup.md)。

要复现预览图，请使用锁文件中的 RDKit 版本。其他版本可能改变分子朝向，让羟基从键右侧的
`OH` 变为左侧的 `HO`，或选用芳香环的另一组交替双键。

| 分子与反应样式 | 螯合配体投影 |
| --- | --- |
| ![青色样式的绘图示例](../assets/teal.svg) | ![两种钴配合物构型的配位投影](../assets/chelates.svg) |

## 复现文档配图

[预览图生成器](../../examples/documentation/__main__.py)用 CDXML-OM 绘制
[化学图和示例](../../examples/documentation/drawings.py)及[中英文示意图](../../examples/documentation/diagrams.py)。
预览用的 SVG 加了白底，方便在深色主题下看清线条。
第一条命令需要 RDKit，生成的配图写入独立目录。第二条命令只需基础安装。
打开 `build/comparison.html`，可以对照[归档的 ChemDraw 原图](../../tests/fixtures/svg/README.md)、
本次渲染的 SVG 和负对照。

```bash
uv run --locked --extra rdkit python -m examples.documentation --output build/docs-preview
uv run --locked python -m tools.svg_coverage compare --controls -o build/comparison.html
```

对照工具会保留已有报告。如果 `build/comparison.html` 已存在，请给 `-o` 指定新的文件名。

要更新 `docs/assets/` 中的 SVG，去掉第一条命令的 `--output build/docs-preview`。
要用已保存的测量数据重建[中英文原图和评分表](svg-coverage.md)，运行
`uv run --locked python -m tools.svg_coverage docs`。
两项操作都保留归档的 ChemDraw 原图。

[性能图](performance.md)使用两份历史计时报告。运行
`uv run --no-project --python 3.11 examples/documentation/benchmark.py` 可单独重绘这张图。
[绘图脚本](../../examples/documentation/benchmark.py)自行声明 Matplotlib 依赖。

## 交互式 notebook

三份 notebook 内嵌了五张 SVG，可以逐份运行，也可以直接打开感兴趣的一份。均无需 RDKit。

| Notebook | 可以看到什么 | 可以核对什么 |
| --- | --- | --- |
| [01 · 画布编辑](../../examples/notebooks/01_core_workflow.ipynb) | 丙酮分子和标题一起移动，外框固定。 | 预览、回滚、提交，重开后核对羰基双键的两端。 |
| [02 · 反应图与字段](../../examples/notebooks/02_document_features.ipynb) | 环己烯加氢图，以及单独的四点光谱。 | 检查反应参与物、字体、颜色、H₂ 的下标和光谱采样值。 |
| [03 · 校验与保留](../../examples/notebooks/03_validation_and_preservation.ipynb) | 修正电荷后的钠离子和氯离子。 | 在 XML 中核对扩展元素，查看校验结果和实体处理方式。 |

## 安装与运行

在仓库检出目录安装可选 notebook 工具：

```bash
uv sync --locked --extra notebooks
```

将已执行副本写入新目录，不修改仓库中的 notebook：

```bash
notebook_output="$(mktemp -d "${TMPDIR:-/tmp}/cdxml-om-notebooks.XXXXXX")"
uv run --no-sync python -m tools.run_notebooks --output-dir "$notebook_output"
```

在本地运行与 CI 相同的输出检查。比较内嵌 SVG 时，忽略来源编号和创建者标记中的包版本，
仍会核对文字、几何、颜色和 SVG 引用。保存的图片保留编号和完整的创建者标记。

```bash
uv run --no-sync python -m tools.run_notebooks --check
```

审查 notebook 修改后，可用 `uv run --no-sync python -m tools.run_notebooks --update`
刷新仓库中的执行输出。运行器会先执行全部 notebook，再开始更新源文件；每个文件通过
原子替换写入，但后续多文件写入若遇到文件系统错误，仍可能只完成部分更新。输出副本模式
不会覆盖已有路径。

运行器为当前 Python 解释器临时创建 kernel，并为每个 notebook 使用新的临时工作目录。
这可以避免相对路径产物写入检出目录，但不是 Python 代码的安全沙箱。请将 notebook
视为可信代码，不要因为文件位于仓库内就执行未经审查的 notebook。交互式运行时，在安装
`notebooks` extra 后，用支持 Jupyter 的编辑器打开文件并选择当前检出目录的 Python 环境。

## 手动检查

[七份视觉样例](../../examples/render_samples/README.zh-CN.md)已在 100% 缩放下复验。
新版曲线没有再出现 “vector too long”。两个光谱探针分别显示空框与带刻度的折线。
这组样例只检查了显示，保存重开结果见[实验 01](experiment-01.md)。
