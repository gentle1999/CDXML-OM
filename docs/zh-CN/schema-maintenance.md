# Schema 维护

[English](../schema-maintenance.md) | 简体中文

`schema/canonical/` 下的规范 YAML 文件是生成公共模型的事实来源。编译器和 API 差异命令通过
同一个 Schema IR 加载器和验证器读取这些文件。这两个工具均不属于已安装运行时包。

API 差异加载器只读取四个规范文件；`objects.yaml` 快照本身包含验证例外。它不会将仓库中的其他
Schema 证据或 override 文件作为额外 API 声明加载。

## 重新生成 Python 包

![DTD、SDK 和 CDXML 形成候选记录，人工审查后从规范定义编译生成 Python。](../assets/guide/zh/schema.svg)

修改规范或编译器后，在仓库根目录运行以下两条命令。

```sh
uv run --no-sync python -m tools.schema_compiler build
uv run --no-sync python -m tools.schema_compiler check
```

两条命令都会在临时目录生成完整的 Python 包。Ruff 第一遍整理导入语句并移除未使用的导入，
第二遍格式化整个目录。`check` 只比较生成结果和工作区文件。`build` 只写入有变化的文件，
并清理带有自动生成声明的过期 Python 文件。如果待清理的文件缺少这条声明，
`build` 会在改动工作区前停止。

编译器位于 `tools/schema_compiler/`。`generate.py` 负责构建流程和规范锁文件。
生成器和 API 差异工具共用 `index.py` 解析 ID 和字段类型。维护 `codegen/` 下的代码时，
可按修改目标选择入口。`layout.py` 规划模型与创建参数的模块和导入顺序，
`models.py` 生成描述符和注册表，`creation.py` 生成创建参数和集合签名。
`records.py` 生成元数据取值和出处引用，`metadata.py` 划分元数据模块。
[包入口](../../src/cdxml_om/__init__.py)列出公开的模型和枚举。
元数据类型和 `cite` 函数的固定定义放在 `codegen/templates/`。
编译器按文本读取这两份 Python 模板，因此首次构建无需已有的生成包。

## 比较 API 快照

规范文件采用版本 2。比较工具也能读取版本 1 的快照。它在内存中把单个 `owner` 转为
`owners` 列表，分别报告文件版本和 API 的变化。

`tools.schema_api_diff` 比较两个 Schema 快照，不会修改任一快照。输入可以是项目根目录、
`schema/` 目录，或直接包含四个规范 YAML 文件的目录。可将当前 Schema 与 Git 基线或另一工作树比较：

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/old-checkout/schema/canonical \
  schema/canonical
```

文本输出便于审阅；自动化场景可以使用 JSON：

```sh
uv run --no-sync python -m tools.schema_api_diff compare \
  /path/to/old-checkout schema --format json
```

报告具有确定性，包含 Schema 版本变化、类和字段增删、Python 类/字段/集合重命名、字段类型、必填性和
默认值变化、引用目标/多值属性变化，以及枚举或枚举成员变化。工具使用稳定 Schema ID 匹配声明；ID
改变会显示为删除和新增，因为工具无法推断两个无关 ID 实际上是重命名。新增项标为兼容性扩展，删除和
行为变化标为破坏性变化。引用空值哨兵的新增、删除或取值变化会单独列为破坏性变化，路径为
`properties/<property-id>/reference/null_sentinel`；有效字段类型也会标明列表项是否可为空。报告还包括已解析资源引用的新增、删除、重命名和解析规则变化，以及递归 DTD
内容模型变化。内容模型变化会保守地标为可能破坏兼容性，因为它可能改变可接受的子项结构或合法插入位置。
请结合上下文审阅报告，再判断变更对用户是否安全。

对象的 `xml_tag` 保留 DTD 名称。可选的 `chemdraw_tag` 记录来源文件中的精确拼写，
新建元素时优先使用这个名称。除更新规范定义外，还需在 `schema/overrides/full_schema.yaml`
中登记该名称、来源和位置。修改它会改变新建元素的输出标签，因此比较工具将
`chemdraw-tag-changed` 标为破坏性变化。

## 比较两个 wheel

同一份规范经不同版本的生成器处理，公开签名仍可能改变。发布前可直接检查两个构建产物。

```sh
uv run --no-sync python -m tools.schema_api_diff compare-wheels \
  /path/to/previous.whl /path/to/current.whl --format json
```

工具直接解析压缩包内的 Python 源码，检查公开导出、类与成员、创建记录及枚举，无需安装或导入被比较的包。
删除、已有声明变化和已有创建记录新增必填项都需要审阅。放宽可接受的输入类型也会触发提示。
两个比较命令都可加 `--fail-on-breaking`，发现潜在破坏性变化时返回退出码 2。
请结合类型测试和安装后的运行测试判断实际影响。静态比较无法检查动态生成的成员或方法的执行结果。

## 检查固定版本的上游 DTD

显式开发命令会获取配置的上游 DTD，并将其字节与 `schema/schema.lock.json` 中记录的摘要比较：

```sh
uv run --no-sync python -m tools.schema_api_diff check-upstream-dtd
```

该命令需要网络，仅在明确运行时访问网络；包导入、运行时解析、Schema 比较及普通测试均不会运行它。
该命令只检查上游字节是否仍与本地固定摘要匹配，不会更新 schema lock 或规范 Schema。审阅来源字节变化，
并通过常规证据与代码生成流程更新 Schema。完整工作区需要本地 DTD 副本时，请遵循[来源说明](../../schema/sources/README.md)
中的显式下载、摘要校验和安装步骤。日常开发和 CI 无需自动联网检查。
