# 开发者指南

[English](../developer-guide.md) | 简体中文

CDXML-OM 由 schema 驱动。`schema/canonical/` 中的四个文件定义模型、字段、集合、枚举和引用事实。
Schema 编译器将其加载为经过验证的 IR，并在 `src/cdxml_om/_generated/` 下生成静态 Python 文件。
运行时不加载 YAML 或来源 DTD；生成物只能通过运行代码生成器修改。

## 从来源证据开始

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

安装锁定的开发依赖，检查 schema，然后生成并再次检查：

```sh
uv sync --locked --extra dev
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

局部修改可先运行 `uv run --no-sync pytest tests/unit/editing` 等针对性测试。
[`tests/unit/`](../../tests/unit/) 按运行时查询、编辑、编译器、开发工具和发布流程分为
`runtime/`、`editing/`、`compiler/`、`tooling/`、`distribution/`。
根目录的 [`test_architecture.py`](../../tests/unit/test_architecture.py) 检查运行时与工具的导入边界。
[`tests/roundtrip/`](../../tests/roundtrip/) 单独验证真实文档和受控编辑。

提交 Schema 或运行时改动前，运行 CI 使用的检查：

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pyright
uv run --no-sync mypy
uv run --no-sync pytest
uv run --no-sync python -m tools.schema_compiler check
uv run --no-sync python -m tools.run_notebooks --check
uv run --no-sync python tools/check_package.py
```

来源绑定的特性测试定义在 `tests/coverage/feature_cases.json` 和
`sdk_extension_cases.json`。新增已建模能力时，添加有意义的生命周期用例，并按编译器工作流刷新测试证据；不要在没有语义覆盖
的情况下增加计数。[覆盖率指南](coverage.md)区分已知、已实现、已测试、往返验证和 ChemDraw 验证。

## 发布

发布时只修改 `src/cdxml_om/_version.py`。按[发布指南](releasing.md)锁定依赖、审计并安装精确 wheel 和 sdist、校验其内容，再给已审查
并合入默认分支的提交打标签。分支保护仍由仓库维护者设置；检入的工作流不会修改 GitHub 设置。包内容审计也不会解决 DTD
再分发许可审查这一外部事项。
