# 架构

[English](../architecture.md) | 简体中文

CDXML-OM 以 CDXML schema 为事实来源。规范证据先整理为不可变 schema IR，再由生成器
产生静态 Python 模型、枚举、注册表和验证元数据。运行时包装原始 `lxml` 树，使类型化
读取和修改不会丢弃未知元素、属性或顺序。

```text
规范证据 → 规范 schema → schema IR → 静态代码生成
                                      ↓
                            模型 / 枚举 / 注册表 / 元数据
                                      ↓
                   保留 XML 树的 wrapper → 文档 → 语义适配器
```

运行时保留完整 `lxml` 元素树，并在文档 facade 下实现安全 CDXML 输入/输出。生成字段会
从静态属性元数据中惰性读取值；精确 XML 标签映射到 53 个静态 DTD 模型，未声明标签使用
通用、可导航的 wrapper。生成的 `CDXMLRoot` 与手写的 `CDXMLDocument` facade 分离。相同
`lxml` 元素会复用同一 wrapper。只有文档级 ID 对象参与文档对象查找；局部资源 ID、根节点
和未声明元素的 ID 不会被当成同一命名空间。

加载和显式重建索引时，registry 会构建文档级 ID 映射、独立的重复 ID 映射，以及从目标 ID
到源引用字段的反向索引。`document.get(id)` 和 `document.references_to(obj)` 使用这些索引；
类型化 ID/引用修改以及类型化子树的添加/移除会增量维护索引。重复 ID 仍会产生歧义，不会
任选一个元素。

类型化 setter 和父对象所有的实时子元素集合会编码并修改已知属性。规范对象会在扁平集合元数据之外
保留递归 DTD 内容树（序列、选择和出现次数运算符）。验证器会用该树匹配直接来源已知子元素及重要
PCDATA。类型化创建会在修改 DOM 或保留 ID 前计算可表示的合法插入位置；不透明扩展会保留且不会为匹配而重排。
移除元素时会保留后续混合文本，不级联更新引用。文档级 ID 单调分配。分配器
在文档生命周期中保留加载或重建索引时观察到的不透明 `id` 和可解析引用 ID；类型化分配会
直接记录新 ID，不再重新扫描整个树。通过原始 XML 修改树结构、文档 ID 或引用属性后，需调用
`document.reindex()`，再进行索引查找或引用解析。重建索引不会忘记分配器此前观察到的 ID。
Font ID 有独立的表内分配器；Color 行和
富文本片段没有对象 ID。普通字段赋值不能修改文档级 ID；
`document.rename_id()` 会先验证新 ID，默认原子更新已索引的入向引用。显式设置
`update_references=False` 会保留原引用。`document.delete()` 会拒绝删除仍被子树外已索引引用指向的对象；
较低层的集合移除不检查引用。`validate()` 报告已知 schema 诊断而不拒绝
加载或修改树，包括已知直接子元素的完整 DTD 内容模型不匹配、子元素数量和非法父子路由。未声明扩展、命名空间、注释
和处理指令仍保持不透明，并从 DTD 匹配中排除；重要直接文本作为 `#PCDATA` 参与匹配。它不声称完整 XML DTD 验证或化学正确性。
核心依赖仅为 `lxml`，RDKit 不是核心依赖。

生成器产生并保存在源码树中的普通 Python 元数据位于
`cdxml_om._generated._metadata/`，按对象、枚举、逻辑属性所属方/共享属性和证据来源组织。
`schema_metadata` 是向后兼容的导出 facade。元数据是冻结/插槽类型，共享属性保持单一实例
身份。运行时无需导入 YAML、DTD、SDK 目录或编译器工具。该语义化静态布局记录在
[ADR 0002](adr/0002-semantic-static-metadata.md)。

后续来源协调的参考顺序为当前 Revvity CDXML DTD、存档 CambridgeSoft SDK 文档、W3C XML
要求、ChemDraw 生成文件和差分实现。PyCDXML 仅作为历史证据。导入的数据只是候选，不会
自动覆盖经审查的规范定义。
