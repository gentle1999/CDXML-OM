# 开发者指南

[English](../developer-guide.md) | 简体中文

先按改动类型确定实现位置和测试范围。[架构指南](architecture.md)说明一个对象怎样从源 XML
进入逻辑画布，以及编辑之后如何写回。以下命令均在仓库根目录执行。

## 准备开发环境

```sh
uv sync --locked --extra dev
uv run --no-sync pytest -q
```

测试 RDKit 输入、结构整理和全部绘图示例时，用 `uv sync --locked --extra dev --extra rdkit`。
之后的 `uv run` 命令保留 `--no-sync`，继续使用已经安装的依赖。

## 选择测试范围

| 在 `uv run --no-sync` 后执行 | 范围 |
| --- | --- |
| `pytest` | 快速检查解析、画布、编辑、布局、SVG 和保存重读 |
| `pytest tests/unit/svg` | 指定目录、文件或用例 ID 时，只运行指定范围 |
| `python -m tests.ci HEAD^` | 按最近一次提交的差异复现自动选测 |
| `pytest tests` | 运行所有测试组，对逐对象编辑、移动距离和 SVG 画幅组合选取代表用例 |
| `pytest tests --exhaustive` | 运行所有测试组，并重放所有登记的编辑和渲染组合 |

[CI 工作流](../../.github/workflows/ci.yml)每次都并行测试 Python 3.11、3.12、3.13 和 3.14。
版本矩阵应与 [`pyproject.toml`](../../pyproject.toml) 中的 Python 版本声明一致。提交 pull request
或推送到 `main` 时，[选测脚本](../../tests/ci.py)按改动文件决定范围。改文档时，四个版本都检查双语指南和徽章，
3.12 还会用 RDKit 验证绘图示例。改代码时，四个版本都运行核心用例、相关模块、改过的单元测试及安装包检查。
混合提交也会检查文档。

Ruff 统一在 3.12 上运行，涉及代码时还会在该版本检查类型、Notebook、ChemDraw 与 SVG 证据和生成文件。
用 `gh workflow run ci.yml --ref main` 可在四个版本上手动运行 `pytest tests`。
[发布流程](../../.github/workflows/release.yml)在 3.11 上运行穷举测试，并在所有支持版本上验证两种发行包。
36 份 ChemDraw 安装样例仍需[本地样例目录](chemdraw-corpus.md)。

## 定位代码与测试

![CDXML、XML 组件、类型化 OM 与逻辑画布之间的双向映射，求解后的页面几何用于导出 SVG。](../assets/guide/zh/architecture.svg)

| 改动 | 实现入口 | `tests/` 下的针对性测试 |
| --- | --- | --- |
| 画布、组合、模板和样式表 | [canvas](../../src/cdxml_om/canvas/) 和 [CDS](../../src/cdxml_om/io/cds.py) | `unit/canvas`、`roundtrip/test_canvas_import.py` |
| 分子、反应和立体化学 | [输入适配器](../../src/cdxml_om/canvas/importers/)和[整理命令](../../src/cdxml_om/canvas/cleanup/) | `unit/rdkit`、[原生整理回放](cleanup.md#chemdraw-原生整理对照) |
| 逻辑控制量与具体字段 | [组件适配器](../../src/cdxml_om/canvas/adapters/)和[布局](../../src/cdxml_om/layout/) | `unit/authority`、`unit/layout`、`unit/unification`、`unit/incremental` |
| 提交、回滚、身份与编号 | [核心对象](../../src/cdxml_om/core/)和[编号注册表](../../src/cdxml_om/core/ids/) | `unit/editing`、`unit/integrity`、`unit/observation`、`unit/runtime` |
| 页面几何与渲染 | [几何](../../src/cdxml_om/geometry/)和 [SVG](../../src/cdxml_om/svg/) | `unit/geometry`、`unit/svg`、[受控编辑](layout.md#39-组受控编辑) |
| 字段、编解码和生成模型 | [规范 Schema](../../schema/canonical/) 和[编译器](../../tools/schema_compiler/) | `unit/compiler`、`coverage`、`typecheck` |
| 文档、示例与安装包 | [示例](../../examples/)、[工具](../../tools/)和[包配置](../../pyproject.toml) | `unit/tooling`、`unit/rdkit/test_drawing_guides.py`、`unit/distribution` |

运行 pytest 时给表中的测试路径加上 `tests/` 前缀。例如
`uv run --no-sync pytest -q tests/unit/incremental tests/unit/observation`
覆盖依赖失效和读取隔离。改动公共行为时，还要检查[导入边界](../../tests/unit/test_architecture.py)
和[往返测试](../../tests/roundtrip/)。

更新面向用户的指南时，同步修改两个语言版本，把新页面加入两份[目录](index.md)和
[test_documentation.py](../../tests/unit/tooling/test_documentation.py) 的页面配对表。
预览图与 notebook 的更新方法见[示例页](examples.md)。

## 从来源证据开始

`schema/canonical/` 下的四个文件定义模型、字段、集合、枚举和引用。
编译器把这些定义生成到 `src/cdxml_om/_generated/`。运行时无需加载 YAML 或来源 DTD。

修改 Schema 事实前，先阅读[架构](architecture.md)、[Schema 指南](schema.md)、
[规范基线](specification-baseline.md)和[来源说明](../../schema/sources/README.md)。离线导入器可以把本地 DTD
或归档 SDK 页面转换成待审候选，但不会将候选应用到规范文件。按[导入指南](ingestion.md)审阅并确认来源信息后再提升。

检入的 DTD 按摘要固定，用于完整工作区的 schema 生成。当前来源证据没有确立其再分发许可；请查看
[发布审计](release-audit.md)。不要把来源覆盖或往返测试描述为 ChemDraw 应用兼容性证据。

## 修改规范 Schema

编辑规范 YAML，不要直接修改 `_generated/` 下的文件。使用稳定 Schema ID，并为外部来源事实提供来源依据。

### 添加对象

在 `schema/canonical/objects.yaml` 中添加 XML 标签、公共类名、类别、ID 作用域和允许的父类。在此声明父对象子集合的显式
Python 名称；不要依赖自动复数推断。将有来源依据的属性加入 `schema/canonical/properties.yaml`，并列出所属对象 ID。
文档根、表格局部 ID 和无 ID 对象使用不同作用域。命名规则见[API 命名](api-naming.md)。

添加生命周期测试：通过合法父集合创建对象，读写已建模值，序列化、重新解析并检查包装器身份。新模型周围的未知子元素和属性
应继续保留。

### 添加属性或枚举

在 `properties.yaml` 中定义一条属性记录，包括稳定 ID、所属对象、Python 名称、XML 拼写、存储方式、数据类型、必填性/默认值、
状态和来源依据。只有来源支持时才设置显式引用目标或枚举；不要仅凭 XML 名称推断 CDX ID、引用语义或词法含义。字符数据属性
必须声明 text storage。

枚举应在 `enums.yaml` 中新增条目，只列出来源支持的 Python 成员、XML 值、数字 CDX 值和表示类型。在规范 Schema 中将属性关联到该
枚举。删除枚举成员或更改数字值都会影响 API 兼容性；使用 Schema API 差异工具审阅。

### 添加 codec

先查[已有编解码器](../../src/cdxml_om/core/codecs/)是否支持目标 XML 拼写。添加新类型时，按以下步骤操作。

1. 在[编译器的类型表](../../tools/schema_compiler/codec_specs.py)中声明数据种类、读取类型和可接受的其他输入。
   编译器据此检查规范并推导读取、赋值和创建签名。枚举和引用还需要属性级元数据。
2. 在对应的 `core/codecs/` 模块中实现 [`Codec`](../../src/cdxml_om/core/codecs/base.py) 协议，在
   [`_CODECS`](../../src/cdxml_om/core/codecs/__init__.py) 注册。保持编译器可以独立启动，运行时只依赖标准库和 `lxml`。
3. 覆盖正常值、无效值、边界和往返序列化。若新的赋值类型与读取类型不同，在 [`tests/typecheck/`](../../tests/typecheck/)
   同时检查允许的赋值、赋值后的读取和错误参数。

### 记录兼容性例外

有依据时优先写入精确的规范声明，例如 XML 别名、显式引用目标或 ID 作用域。验证器例外记录在规范 `objects.yaml` 的 exception
列表中，必须包含受支持的 rule、精确 target、理由和来源信息。`schema_compiler check` 会拒绝未使用或不完整的例外。不要只为消除
验证错误而添加例外。离线候选导入器和来源审查文件用于证据管理，不是运行时的替代 Schema 输入。

## 生成并验证

在开发环境中先校验 Schema，生成代码后再次校验。

```sh
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.schema_compiler build
uv run --no-sync python -m tools.schema_compiler check
```

项目使用公开 PyPI 作为 uv 的默认索引。更新锁文件时，检查版本、哈希和下载域名。
若本地镜像改变了锁文件中的来源，在仓库根目录运行 `uv lock --no-config`，提交前再核对差异。
需要复现已锁定的环境时使用 `uv sync --locked`。

同时审阅规范 YAML、lock 和生成文件。发布前使用基线运行 Schema/API 差异工具：

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/base/schema/canonical schema/canonical
```

显式 `check-upstream-dtd` 命令会下载固定版本的上游字节并比较摘要。它不是运行时联网功能，也不会由 CI 自动联网运行。
本地 DTD 获取和摘要校验步骤见[来源说明](../../schema/sources/README.md)。Schema/API 工具详见
[Schema 维护指南](schema-maintenance.md)。

## 运行检查

在开发环境中执行以下检查。要覆盖全部化学输入用例，请在 pytest 前同时安装 `dev` 和 `rdkit`。
语料与 SVG 检查会验证已有文件和哈希，无需启动 ChemDraw。

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pyright
uv run --no-sync mypy
uv run --no-sync pytest tests
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.run_notebooks --check
uv run --no-sync python -m tools.chemdraw_corpus validate
uv run --no-sync python -m tools.svg_coverage check
uv run --no-sync python tools/check_package.py
```

来源绑定的特性测试定义在 `tests/coverage/feature_cases.json` 和
`sdk_extension_cases.json`。新增已建模能力时，添加有意义的生命周期用例，并按编译器工作流刷新测试证据；不要在没有语义覆盖
的情况下增加计数。[覆盖率指南](coverage.md)区分已知、已实现、已测试、往返验证和 ChemDraw 验证。

## 发布

发布时只修改 `src/cdxml_om/_version.py`。按[发布指南](releasing.md)锁定依赖、审计并安装精确 wheel 和 sdist、校验其内容，再给已审查
并合入默认分支的提交打标签。分支保护仍由仓库维护者设置；检入的工作流不会修改 GitHub 设置。包内容审计也不会解决 DTD
再分发许可审查这一外部事项。
