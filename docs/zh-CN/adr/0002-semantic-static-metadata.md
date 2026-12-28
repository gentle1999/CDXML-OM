# ADR 0002：语义化静态元数据组织

[English](../../adr/0002-semantic-static-metadata.md) | 简体中文

状态：已接受

## 背景

完整、基于来源的 schema 会生成数百项属性元数据、53 个元素模型、枚举、codec、子元素
路径和来源引用。将其全部放入单一模块难以维护，但按数字和文件大小切片又会使组织方式
任意。安装包的运行时还必须独立于构建期 YAML、DTD、SDK 目录和编译器。

## 决策

编译器在 `cdxml_om._generated._metadata/` 下生成静态 Python 模块。每个对象和枚举各有一个模块。
属性按所属对象分组，多个对象共用的属性只定义一次。冻结的元数据类型、数据类型定义和来源 URI
分别存放在独立模块中。

生成器把出处直接写在元数据定义里。例如，化学键的显示属性引用了
`cite("revvity_dtd", "b Display enumeration; default Solid")`。
`provenance.py` 中的私有函数 `cite` 根据来源 ID 查询 `sources.py` 中的只读映射 `SOURCE_URIS`，
再按 URI 和定位文字缓存 `ProvenanceMetadata`。同一来源的不同别名指向相同位置时，共用一条记录。

`_generated._metadata` 提供四张只读表。记录类型定义在 `_generated._metadata.types`。
Python 直接导入生成的模型类、注册表、枚举和元数据。
运行时无需解析 JSON 或 YAML 规范文件，也无需通过 `exec`、`eval` 或 JIT 构造模型。
编译器按固定规则排序导入语句并格式化输出。检查时会递归扫描生成目录并报告意外文件。
重新生成时只会清理带有自动生成声明的过期 Python 文件。

![从键对象的 Display 属性经 cite 查到来源 URI](../../assets/guide/zh/metadata.svg)

## 结果

审查者可以直接在定义旁看到来源 ID 和定位文字。编译器按 schema 中的顺序生成每组出处，
对 URI 和定位文字都相同的引用只保留第一次出现的写法。调用方可在元数据表中
查看记录，例如 `PROPERTY_METADATA["bond.display"].provenance`。

此布局是实现组织方式，不代表完整 DTD 文法或 ChemDraw 行为。覆盖率由独立的、绑定来源的
特性证据系统报告。
