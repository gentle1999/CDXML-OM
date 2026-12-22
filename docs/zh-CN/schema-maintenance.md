# Schema 维护

[English](../schema-maintenance.md) | 简体中文

`schema/canonical/` 下的规范 YAML 文件是生成公共模型的事实来源。编译器和 API 差异命令通过
同一个 Schema IR 加载器和验证器读取这些文件。这两个工具均不属于已安装运行时包。

API 差异加载器只读取四个规范文件；`objects.yaml` 快照本身包含验证例外。它不会将仓库中的其他
Schema 证据或 override 文件作为额外 API 声明加载。

## 比较 API 快照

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

## 检查固定版本的上游 DTD

显式开发命令会获取配置的上游 DTD，并将其字节与 `schema/schema.lock.json` 中记录的摘要比较：

```sh
uv run --no-sync python -m tools.schema_api_diff check-upstream-dtd
```

该命令需要网络，仅在明确运行时访问网络；包导入、运行时解析、Schema 比较及普通测试均不会运行它。
该命令只检查上游字节是否仍与本地固定摘要匹配，不会更新 schema lock 或规范 Schema。审阅来源字节变化，
并通过常规证据与代码生成流程更新 Schema。完整工作区需要本地 DTD 副本时，请遵循[来源说明](../../schema/sources/README.md)
中的显式下载、摘要校验和安装步骤。日常开发和 CI 无需自动联网检查。
