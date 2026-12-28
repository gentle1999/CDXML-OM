# 规范 Schema 与编译器

[English](../schema.md) | 简体中文

规范文件位于 `schema/canonical/`；来源清单和注释位于 `schema/sources/`；经审查的兼容性
例外位于 `schema/overrides/`。编译器将 YAML 转换为冻结、带插槽的 Python IR 对象。运行时
包不加载 YAML。

![DTD、SDK 和 CDXML 形成候选记录，人工审查后从规范定义编译生成 Python。](../assets/guide/zh/schema.svg)

四个规范文件统一使用版本 2。`properties.yaml` 里的每个属性都用 `owners` 列出所属对象的规范 ID。
单个对象也用列表，例如 `owners: [node]`。导入器按规范 ID 合并列表，编译器核对它与对象声明是否一致。

规范 schema 为固定 DTD 中的全部 53 个声明生成静态模型，包括 `CDXMLRoot`、XML-only
结构以及 SDK 对象清单中缺失的 15 个声明。生成模型覆盖全部 762 组 DTD 元素/属性组合。
另外 20 组 SDK 文档中的 XML 属性和 3 个 Curve 大小写别名单独统计。来源引用和 schema
状态表示证据，不表示 ChemDraw 接受；运行时能力和测试覆盖见[覆盖率](coverage.md)。

每个对象还保留固定 DTD 的完整递归内容树，包括 `EMPTY`、`#PCDATA`、序列、选择和出现次数运算符。
编译器会将其保留为不可变运行时元数据，同时维持现有扁平子元素集合声明。验证会对已知直接子元素和重要
PCDATA 执行完整有序匹配。类型化子元素创建会依据同一来源模型选择可表示的合法插入位置，不会移动既有或不透明节点。
未知扩展元素会保留并从 DTD 匹配中排除。

每个对象都显式声明 ID 作用域：`document`、`local` 或 `none`。绘图/文档对象使用
`document`；Font ID 限于所属 FontTable；表、文本片段和颜色行不拥有对象 ID。共享二进制
属性只定义一次，并明确列出所属方。字符数据字段（`TextRun.content` 和直接词法形式的
`Spectrum.data`）声明为文本存储，不伪装成 XML 属性。若 SDK 未记录数值 CDX 值，字符串枚举
可以不提供数值映射。没有来源依据时，不会仅因 DTD 类型是 `CDATA` 就升级为更强的语义
类型；有明确来源的坐标、引用、枚举、列表和上下文相关 ObjectTag 值使用相应 codec。

[绘图字段的 Python 类型](compatibility.md#绘图字段的-python-类型)列出了从
ChemDraw 文件和绘图测试确认的数字与字节串。`alpha`、`bgalpha` 和
`ArrowEquilibriumRatio` 采用绘图时的有限浮点数约定。固定 DTD 对这三个属性只声明
`CDATA`。`ShowPrimeLabels` 与质粒标记的两个定位字段来自实机样例，单独记录证据，
不改变固定 DTD 的覆盖分母。

每个子元素集合也在规范对象 schema 中显式声明其 Python 名称。编译器原样生成该名称，不会根据
XML 标签或类名推测复数。XML 拼写与 Python 名称的对照见[公共 API 命名指南](api-naming.md)。

只有来源明确支持的 CDX 对象/属性 ID 才会写入 schema。XML `id` 属性并不自动意味着 CDX
对象 ID 或全局 ID 作用域。Schema lock 对规范输入取哈希；只有本地实际保存原始字节的
来源才记录外部来源内容摘要。

在仓库根目录运行 `python -m tools.schema_compiler check`、`build` 或 `coverage`。生成结果
是确定性的静态文件。更新 schema 时应同步提交 `src/cdxml_om/_generated/` 下的生成物。

`_generated/_metadata/` 下的每个对象和枚举各有一个模块。属性按所属对象分组，共享属性只定义一次。
生成器在定义中用私有函数 `cite(source_id, locator)` 标明出处。内部代码可以从 `cdxml_om._generated._metadata`
读取解析后的记录，例如 `PROPERTY_METADATA["bond.display"].provenance`。运行时只需导入生成的 Python 模块。

生成器使用 Ruff 排序导入语句并格式化代码，运行时无需安装 Ruff。
离线导入 DTD/SDK 证据和比较候选变更的方法见
[Schema 来源导入指南](ingestion.md)。
