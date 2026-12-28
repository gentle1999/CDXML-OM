# CDXML-OM

[English](README.md) | 简体中文

[![Python ≥3.11](https://img.shields.io/badge/Python-%E2%89%A53.11-blue)](pyproject.toml) [![MIT License](https://img.shields.io/badge/License-MIT-blue)](LICENSE) [![Single-source version](https://img.shields.io/badge/Version-single--source%20configuration-1f6feb)](src/cdxml_om/_version.py) [![Typed package](https://img.shields.io/badge/Typing-py.typed-blue)](src/cdxml_om/py.typed) [![Strict type checks](https://img.shields.io/badge/Types-Pyright%20%2B%20mypy%20strict-8a2be2)](pyproject.toml)

[![Ruff lint and format](https://img.shields.io/badge/Ruff-lint%20%2B%20format%20configured-46a2f1)](pyproject.toml) [![Pytest suite](https://img.shields.io/badge/Tests-pytest%20configured-0a9edc)](tests/) [![CI and releases configured](https://img.shields.io/badge/CI%20%2B%20release-GitHub%20Actions%20configured-lightgrey)](.github/workflows/release.yml) [![Generated static models](https://img.shields.io/badge/Models-53%20static%20wrappers-2ea44f)](docs/architecture.md) [![CDXML XML model](https://img.shields.io/badge/XML-lxml%20tree%20preservation-00599c)](docs/compatibility.md)

[![Pinned DTD scope](https://img.shields.io/badge/Pinned%20DTD-53%20elements%20%2F%20762%20pairs-2ea44f)](docs/feature-support.md) [![PCDATA and SDK extension scope](https://img.shields.io/badge/PCDATA%20%2B%20SDK-2%2F2%20%2B%2023%2F23%20round--trip-2ea44f)](docs/feature-support.md) [![Bilingual documentation](https://img.shields.io/badge/Docs-English%20%2B%20Simplified%20Chinese-blue)](docs/index.md) [![Runtime dependencies](https://img.shields.io/badge/Runtime-lxml%20%2B%20optional%20RDKit-blue)](pyproject.toml) [![ChemDraw paired fixtures](https://img.shields.io/badge/ChemDraw%20paired%20fixtures-58%2F59-blue)](docs/chemdraw-corpus.md)

这 15 个徽章描述静态配置和已测来源范围，不代表实时 CI 状态、包索引发布状态或下载统计。固定来源范围内的测试计数
不代表完整 DTD 文法符合性，也不代表通过了 ChemDraw 应用验证。

CDXML-OM 是用于读取、编辑、验证和写出 ChemDraw CDXML 文档的类型化、schema
驱动 Python 对象模型。生成的运行时覆盖固定版本 Revvity DTD 中的全部 53
种元素和 762 组“元素/属性”定义，并单独报告 SDK 文档记录的 XML 扩展。

## 功能

- 从空白[画布](docs/zh-CN/canvas.md)开始，或用 `Canvas.from_file()` 打开 CDXML。按厘米调整能级、分子和箭头，从同一份布局导出 CDXML 和 SVG。`canvas.layout()` 保留源文件扩展，`canvas.rebuild()` 从逻辑对象重建绘图。参见[重绘 S31](examples/feng_s31/draw.py)和[移动能级与标注](examples/feng_s31/edit.py)。
- 用 `Canvas.from_file("journal.cds")` 从 [ChemDraw 样式表](docs/zh-CN/stylesheets.md)创建空白画布，也可以复用 CDXML 模板中的设置。装好可选的 RDKit 后，可以用 RDKit 对象、SMILES、MolBlock、InChI 或 RXN 文本创建可编辑的分子和反应。[绘图示例](examples/rdkit_drawing/draw.py)用两套样式绘制同一张图。
- 新建分子、反应和缩写形式的生物聚合物时默认[自动整理](docs/zh-CN/stylesheets.md#自动整理与手动整理)。打开 CDXML 保留原排版。新建时传入 `clean_up=False` 可沿用已有的二维构象。可查看[与 ChemDraw 原生整理的对照结果](docs/zh-CN/stylesheets.md#chemdraw-原生整理对照)。
- 用[画布事务](docs/zh-CN/canvas.md#预览并提交一组编辑)或[文档事务](docs/zh-CN/layout.md#原生文档事务)一次提交多处修改。事务中可用 `tx.flush()` 预览，正常退出时提交，有异常传出时回滚。
- 根据经过审查的规范 schema 生成类型化模型、字段、枚举和实时子元素集合。
- 保留完整 `lxml` 树，包括未知标签、属性及顺序；每个底层 XML 元素对应稳定的
  Python wrapper 身份。
- 安全解析本地 XML，不联网，也不加载外部实体。
- 用 `obj.geometry` 编辑位置和端点，用 `doc.geometry(*items)` 一起平移、旋转或缩放。
  [组合和移动图形](docs/zh-CN/geometry.md)演示如何沿分组的局部坐标轴编辑、换算绝对和相对坐标，以及保存分组。
  局部原点确定后，移动组内成员不会改变它。默认旋转中心随内容变化。
- [自动排版](docs/zh-CN/layout.md)按查询和导出所需的依赖关系求解，同一页上的独立组件也可以稍后计算。
  在 `cdxml_om.geometry` 中，用 `coordinates_of(obj)` 查看当前坐标字段，用 [`resolve_page(page)`](docs/zh-CN/layout.md#查看实际绘制位置)
  查询实际位置、连接关系和诊断。
  用 `doc.update_atom()` 同时修改元素和氢数。只改指定字段时可设置 `doc.auto_layout = False`。
- [导出 SVG](docs/zh-CN/svg.md) 时沿用图中的坐标、标签、键和图形，无需安装额外依赖。
- 保留递归 DTD 内容规则；验证会检查已知子元素顺序和选择，类型化创建会在可能时插入到合法位置。
- 特性测试覆盖类型化读写、修改和序列化往返。文件级应用验证单独统计。

[实验 01](docs/zh-CN/experiment-01.md)、[实验 02](docs/zh-CN/experiment-02.md) 和[实验 03](docs/zh-CN/experiment-03.md) 共验证了 59 份语料。
其中 **58 份**在 Windows ChemDraw 25.5.0.5789 中通过零编辑和受控编辑两轮保存重开。
原版 `mol1` 存在标签重叠和多出的 H 查询标签。[新版曲线](examples/render_samples/README.zh-CN.md)在
100% 缩放下显示平滑，未再出现 “vector too long”。特性目录仍为 `ChemDrawVerified=0`。

## 从源码检出目录安装

仓库当前版本是开发版；以下命令从检出目录安装，不假定包索引上已有正式发行版。

```bash
# 在仓库根目录运行；安装项目和运行时依赖。
uv sync

# 或在仓库根目录用 pip 安装可编辑包：
python -m pip install -e .
```

需要 Python 3.11 或更新版本。唯一必需的运行时依赖是 `lxml`。
在仓库根目录执行 `uv run --extra rdkit python examples/rdkit_drawing/draw.py` 可运行分子和反应绘制示例。
用 pip 安装可选依赖时，执行 `python -m pip install -e '.[rdkit]'`。

## 版本与发布

唯一版本来源是 `src/cdxml_om/_version.py`。Hatchling 直接读取其中的
`__version__` 赋值，不导入运行时包；`cdxml_om.__version__` 和构建产物元数据都取自该值。
发布时只修改这一处，然后运行 `uv lock`、`uv sync` 和
`uv run python tools/check_package.py`，再构建或发布。uv 缓存键包含版本文件，修改版本后
会刷新 editable 安装元数据。不要在 `pyproject.toml` 或 `__init__.py` 中另设版本字面值。
按标签触发的构建与发布流程见[发布指南](docs/zh-CN/releasing.md)。

## 示例

此示例从空文档构造并修改一个小型结构，执行验证、写出、重新加载，并检查键的
端点引用指向重新加载后的节点 wrapper：

```python
from cdxml_om import CDXMLDocument

document = CDXMLDocument.from_string("<CDXML/>")
page = document.pages.create()
fragment = page.fragments.create()
carbon = fragment.nodes.create(element=6, position=(0.0, 0.0))
oxygen = fragment.nodes.create(element=8, position=(10.0, 0.0))
bond = fragment.bonds.create(begin=carbon, end=oxygen, order=1)

bond.order = 2
oxygen.charge = -1
report = document.validate()
assert report.is_valid, report.errors

document.to_file("example.cdxml")
reloaded = CDXMLDocument.from_file("example.cdxml")
reloaded_fragment = reloaded.pages[0].fragments[0]
reloaded_bond = reloaded_fragment.bonds[0]
assert reloaded_bond.begin is reloaded_fragment.nodes[0]
assert reloaded_bond.end is reloaded_fragment.nodes[1]
assert reloaded.validate().is_valid
```

同时创建多个节点或多条键时，可调用父集合的 [`create_many()`](docs/zh-CN/user-guide.md#批量创建)。
库会先检查所有记录，再一次性写入整批对象。

字体和颜色链接提供解析属性，同时保留原始数值字段：`run.font_id` 仍是表内局部 ID，
`run.font_resource` 返回对应的 `Font` 行。`run.color_resource` 返回 `Color` 行，或者表示
保留/默认颜色的 `BuiltinColor` 值。`document.get_or_create_font(...)` 和
`document.get_or_create_color(...)` 复用属性完全匹配的普通行，并保留厂商扩展内容。

验证器会检查已知 schema 约束和已建模的直接 DTD 内容，不负责化学正确性，也不等同于完整 XML DTD 验证。
未知扩展仍作为不透明内容保留，并从内容匹配中忽略。移除对象不会级联删除或改写它的引用。精确支持范围见
[特性支持说明](docs/zh-CN/feature-support.md)。可用
`document.references_to(node)` 查找指向对象的已建模字段。通过 `raw_element` 修改树结构、ID
或引用后，先调用 `document.reindex()`，再读取集合、按 ID 查找、解析引用或继续编辑。
更换字体 ID、移动色行或删除资源时，使用 [`rename_font_id()`、`move_color()` 和
`delete_resource()`](docs/zh-CN/user-guide.md#字体和颜色)同步更新已知引用。

## 导出 SVG

调用 `document.to_svg()` 可直接渲染当前文档。也可以在仓库根目录转换一份[人工样例](examples/render_samples/README.zh-CN.md)。

```bash
python -m cdxml_om.svg examples/render_samples/02_reaction_and_resources.cdxml -o reaction.svg
```

[SVG 指南](docs/zh-CN/svg.md)介绍了选页、查看诊断、已知限制和与 ChemDraw 导出 PNG 离线对照的方法。
[渲染特性覆盖矩阵](docs/zh-CN/svg-coverage.md)列出了各项特性的样例、对照结果和已知偏差。

## 交互式 notebook

使用 `uv sync --extra notebooks` 安装可选 notebook 工具。[notebook 指南](docs/zh-CN/examples.md)
链接了三个双语示例，覆盖核心编辑、更多文档特性、验证和内容保留。用以下命令执行并检查
已保存输出：

```bash
uv run --no-sync python -m tools.run_notebooks --check
```

运行器使用临时 kernel 和工作目录，但不是安全沙箱；只执行已审查且可信的 notebook。

## 开发

安装开发工具并运行 schema、代码风格、类型和测试检查：

```bash
uv sync --extra dev
uv run python -m tools.schema_compiler check
uv run python -m tools.schema_compiler build
uv run python -m tools.schema_compiler coverage
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run mypy
uv run pytest
uv run --no-sync python -m tools.run_notebooks --check
```

文档导航见[文档目录](docs/zh-CN/index.md)。项目采用
[MIT License](LICENSE)。

[公共 API 命名指南](docs/zh-CN/api-naming.md)列出了子元素的集合名和常用字段对应的 XML 拼写。
