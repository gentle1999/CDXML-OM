# CDXML-OM

[English](README.md) | 简体中文 · [文档](docs/zh-CN/index.md) · [示例](docs/zh-CN/examples.md) · [更新记录](CHANGELOG.md)

[![Python ≥3.11](https://img.shields.io/badge/Python-%E2%89%A53.11-blue)](pyproject.toml) [![MIT License](https://img.shields.io/badge/License-MIT-blue)](LICENSE) [![Typed package](https://img.shields.io/badge/Typing-py.typed-blue)](src/cdxml_om/py.typed) [![Runtime dependencies](https://img.shields.io/badge/Runtime-lxml%20%2B%20optional%20RDKit-blue)](pyproject.toml)

用 Python 新建或修改 ChemDraw 图。你可以从空白画布、ChemDraw 样式表或已有 CDXML 文件开始，
把同一张图保存成可编辑的 `.cdxml` 和用于展示的 SVG。运行这些示例无需安装 ChemDraw。

![阿司匹林、乳酸、咖啡因和一条酯化反应](docs/assets/teal.svg)

[绘图脚本](examples/rdkit_drawing/draw.py)分别从 RDKit 分子、SMILES 和 MOL 文本创建上排的三种分子，下排是一条带原子映射的反应。
键长、颜色和字体来自[样式表](docs/zh-CN/stylesheets.md)。

## 从源码安装

在仓库根目录使用 Python 3.11 或更高版本。基础安装只依赖 `lxml`。
从化学格式创建分子和反应，或者重新整理分子结构时，再选带 RDKit 的安装方式。

| 环境 | 基础安装 | 包含 RDKit |
| --- | --- | --- |
| pip | `python -m pip install -e .` | `python -m pip install -e '.[rdkit]'` |
| uv | `uv sync --locked` | `uv sync --locked --extra rdkit` |

使用 uv 时，用 `uv run --no-sync python` 运行脚本。要生成上图，执行
`uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py`，
然后打开 `build/rdkit-drawing/teal.svg`。

## 画一张反应势能面图

这个例子只需基础安装。画布默认以厘米为单位，左上角为原点，向右和向下为正方向。
能量数值是示意标签，各能级的位置由脚本指定。

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=5)
profile = page.energy_profile(width=1.4)
start = profile.level(at=(1.5, 3))
peak = profile.level(at=(6, 1.2), color="#036e6e")
end = profile.level(at=(10.5, 4))
profile.path(start, peak, end)
for level, label in [(start, "A  0.0"), (peak, "TS  +18.0"), (end, "B  −10.0")]:
    level.text(label, at=(0, -0.3), align="center")

drawing = board.layout()
drawing.save("profile.cdxml")
drawing.save("profile.svg")
```

打开 `profile.svg` 查看结果。`layout()` 让两次导出使用同一份布局快照。
[完整 S31 示例](docs/zh-CN/canvas.md)还画出了分支、分子结构，并提供 ChemDraw 参考图。

## 编辑刚才保存的文件

换成毫米重新打开同一页，把过渡态向右移 5 mm。标签和两侧连线跟随它移动。

```python
from cdxml_om.canvas import Canvas, EnergyProfile

board = Canvas.from_file("profile.cdxml", unit="mm")
profile = board.find(EnergyProfile)[0]
peak = profile.paths[0].levels[1]
peak.translate(5, 0)
board.save("edited.cdxml")
board.save("edited.svg")
```

| 编辑前 · TS 横坐标为 60 mm | 右移后 · TS 横坐标为 65 mm |
| --- | --- |
| ![三个能级，过渡态位于中间](docs/assets/profile.svg) | ![只有过渡态、附属标签和连线移动](docs/assets/edited.svg) |

`Canvas.from_file` 打开已有图纸时会保留布局。用[组合与局部坐标](docs/zh-CN/geometry.md)一起变换多个对象，
或用[事务](docs/zh-CN/canvas.md)预览并回滚一批编辑。只想看图时，也可以[从命令行直接导出 SVG](docs/zh-CN/svg.md)。

## 从 ChemDraw 样式表画反应

装好 RDKit 后，在仓库根目录运行下例。打开 `.cds` 得到一张使用该样式的空画布。
创建反应时会自动绘制参与物、加号、箭头和试剂。

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_file("examples/rdkit_drawing/journal.cds")
page = board.add_page(width=18, height=5)
step = page.reaction_from_smiles("CC(=O)O.CCO>[H+]>CC(=O)OCC.O", at=(9, 2.5))
board.save("reaction.cdxml")
board.save("reaction.svg")
board.save("exchange.cdxml", flatten_reactions=True)
```

![乙酸和乙醇生成乙酸乙酯和水，试剂在箭头下方。](docs/assets/reaction.svg)

保留 `reaction.cdxml` 方便后续整组编辑。如果要在 ChemDraw 中另存，尤其是需要保留原子配对时，
使用 `exchange.cdxml`。这份副本把反应成员放在页面上。

| 想做什么 | 指南 |
| --- | --- |
| 从分子、反应、SMILES、InChI、MOL 或 RXN 开始 | [RDKit 输入、同位素和原子映射](docs/zh-CN/chemistry.md) |
| 检查另存后的立体中心或金属配合物 | [楔形键、E/Z、轴手性与配位构型](docs/zh-CN/stereochemistry.md) |
| 重排已有分子、反应或残基序列 | [整理命令与 36 份 ChemDraw 实机对照](docs/zh-CN/cleanup.md) |
| 修改 XML 字段、编号或保留未知扩展 | [类型化对象模型](docs/zh-CN/user-guide.md)和 [XML 保真范围](docs/zh-CN/xml-fidelity.md) |

## 兼容性与开发

- [ChemDraw 26 自带样例回归](docs/zh-CN/chemdraw-corpus.md#本机-chemdraw-26-自带样例)
  用两种 Canvas 创建方式重建 36 份样例，覆盖 30 类组件。滑动对照页可比较原件的
  ChemDraw 渲染、重建文件的 ChemDraw 复开图和项目 SVG。
- [ChemDraw 另存对照](docs/zh-CN/chemdraw-corpus.md)覆盖 59 份文件。58 份通过了两条保存路径，
  余下的 `mol1` 存在标签拥挤问题。
- [SVG 矩阵](docs/zh-CN/svg-coverage.md)记录了 85 项特性与 107 份参考图的对照。字体差异可能影响文字位置。
  可以用[手动样例](examples/render_samples/README.zh-CN.md)检查自己的环境。
- [字段覆盖率](docs/zh-CN/coverage.md)按固定版本的 DTD 统计。关于保留范围、创建者标记和校验边界，见[兼容性说明](docs/zh-CN/compatibility.md)。

开发前可查阅[架构](docs/zh-CN/architecture.md)、[开发指南](docs/zh-CN/developer-guide.md)、
[路线图](docs/zh-CN/roadmap.md)和[发布流程](docs/zh-CN/releasing.md)。

**作者** Miao-jiong Tang · [mj_t@zju.edu.cn](mailto:mj_t@zju.edu.cn) · [MIT 许可](LICENSE)

<details>
<summary>项目配置和测试范围</summary>

这些徽章反映静态配置和已记录的验证结果。各项统计范围见对应链接，最新 CI 状态以运行日志为准。

[![Single-source version](https://img.shields.io/badge/Version-single--source%20configuration-1f6feb)](src/cdxml_om/_version.py) [![Strict type checks](https://img.shields.io/badge/Types-Pyright%20%2B%20mypy%20strict-8a2be2)](pyproject.toml) [![Ruff lint and format](https://img.shields.io/badge/Ruff-lint%20%2B%20format%20configured-46a2f1)](pyproject.toml) [![Pytest suite](https://img.shields.io/badge/Tests-pytest%20configured-0a9edc)](tests/)

[![CI and releases configured](https://img.shields.io/badge/CI%20%2B%20release-GitHub%20Actions%20configured-lightgrey)](.github/workflows/release.yml) [![Generated static models](https://img.shields.io/badge/Models-53%20static%20wrappers-2ea44f)](docs/architecture.md) [![CDXML XML model](https://img.shields.io/badge/XML-lxml%20tree%20preservation-00599c)](docs/compatibility.md) [![Bilingual documentation](https://img.shields.io/badge/Docs-English%20%2B%20Simplified%20Chinese-blue)](docs/index.md)

[![Pinned DTD scope](https://img.shields.io/badge/Pinned%20DTD-53%20elements%20%2F%20762%20pairs-2ea44f)](docs/feature-support.md) [![PCDATA and SDK extension scope](https://img.shields.io/badge/PCDATA%20%2B%20SDK-2%2F2%20%2B%2023%2F23%20round--trip-2ea44f)](docs/feature-support.md) [![ChemDraw paired fixtures](https://img.shields.io/badge/ChemDraw%20paired%20fixtures-58%2F59-blue)](docs/chemdraw-corpus.md)

</details>
