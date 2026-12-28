# XML 保真与编码

[English](../xml-fidelity.md) | 简体中文

要按原有文档结构往返，使用 `CDXMLDocument.from_file` 打开，再用 `to_file` 写出。
按逻辑对象编辑时，请用[画布](canvas.md)的常规 `save` 方法。画布会在副本上记录[导出程序](compatibility.md#创建程序与导出)。
`from_stylesheet` 和 `rebuild` 都从空白文档开始，不适合保留来源不明的扩展。

CDXML-OM 保留解析后的 `lxml` 树和未建模的扩展。[自动排版](layout.md)把几何编辑保存在 OM 中。
保存或校验时，CDXML 适配器在输出副本上更新相关属性。输出属性与原树一致时直接使用原树。
文件记录展开后的坐标。只在原生编辑器中设定的坐标轴和额外的留白约束保留在当前会话中，清空几何缓存也会保留。[画布分组](geometry.md)还可以把坐标轴写入 CDXML 注释，便于重开后继续使用。

![未知扩展样例的标题与碳氧片段](../assets/render/03_unknown_preservation.svg)

这份[扩展保留样例](../../examples/render_samples/03_unknown_preservation.cdxml)还有一条带命名空间的备注。预览只显示已支持的对象。备注应在另存的 XML 中核对，严格导出 SVG 时会报告这个未支持的页面对象。

若只想修改指定字段，在赋值前设置 `doc.auto_layout = False`。关闭自动排版、获取 `doc.tree`
或 `item.raw_element`、调用 `doc.reindex()` 都会先同步坐标，再以展开后的字段为基准。
原会话的坐标轴和手工留白约束随之清除，丢失这些信息时 `doc.geometry_version` 会变化。
只需查看属性时用 `item.raw_attributes`，可保留当前会话。

## 选择输入方式

有原始 XML 字节时，使用 `CDXMLDocument.from_file(path)` 或将字节传给
`CDXMLDocument.from_string(data)`。解析器会遵循 XML 字节顺序标记或编码声明。运行时测试覆盖
UTF-8、带 BOM 的 UTF-8、UTF-16LE 和 UTF-16BE。

输入已经是 Python Unicode 字符串时，使用 `CDXMLDocument.from_string(text)`。解析前会将字符串
编码为 UTF-8。如果字符串中含有其他编码标签的 XML 声明，CDXML-OM 会将标签改为 UTF-8；它不会
按旧标签重新解释已经解码的字符。

默认序列化为 UTF-8 Unicode 文本。`to_file()` 按指定的具体编码写入字节，并写出匹配的声明。
`from_file()` 接受本地路径，不会获取 URL。

使用旧编码时，普通文本和属性中无法表示的字符可以写成 XML 数字字符引用。
CDATA、注释和处理指令会逐字保留这类引用，重读时内容就会改变。
如果编码会改变文档，`to_string()` 和 `to_file()` 会引发 `ValueError`。
编码检查在打开输出文件前完成，已有文件保持原样。此时请改用 UTF-8。

`CDXMLDocument(tree)` 复制调用方传入的 XML 树，包括根元素前后的节点。修改外部树不会改到文档。
使用 `doc.copy()`、`copy.copy(doc)` 或 `copy.deepcopy(doc)` 可以获得独立文档及其编号注册表。
活动元素、集合、几何编辑器和事务句柄都绑定到原会话，不能直接复制。要单独编辑某个元素，
先复制文档，再从副本取得对应对象。参见[外部树与副本测试](../../tests/unit/integrity/ids/test_document_tree_ownership.py)。

## 保留的 XML

解析器不会加载外部 DTD 子集，不会解析外部实体，也不会访问网络。内部 DTD 声明和未解析实体引用可以
继续保留在文档树中。注释、处理指令、CDATA 区段、命名空间、未知元素和属性、混合文本以及子项
顺序都可以保留并再次序列化。若命名空间展开名与已建模的 CDXML 元素不同，该元素仍是不透明节点；
例如 `{urn:vendor}n` 不会作为无命名空间的 `n` 模型处理。

## 编辑后如何查看 XML

`item.raw_attributes` 返回当前属性的只读快照，包含投影后的坐标和未知属性。
读取快照、保存文档和渲染 SVG 都不会改写原树的坐标字符串。
变换时保留原有的分隔符和未改动坐标的写法。对于改动的坐标，只要数值能精确表达，
原生 OM 就会沿用原来的小数位数。画布也会保留 `1.250` 这样的显式补零。
若原值已经是最短写法，画布不固定其小数位数，以免[中途预览](../../tests/unit/integrity/session/test_drag_controls.py)决定后续输出格式。
例如将 `1.25` 平移 `0.25`，原生 OM 写为 `1.50`，画布写为 `1.5`。
保存并重新打开时，新文件的写法会成为下次编辑的依据。

`doc.tree`、`doc.objects.tree` 和 `item.raw_element` 返回可写的原始节点。
获取句柄会先把待处理的编辑同步到原树。此后通过 OM 编辑时，已有句柄也能看到变化。
为避免读到过期位置，文档在此期间暂停复用几何缓存。直接改 XML 会绕过自动排版。
改完后请先调用 `doc.reindex()` 重建索引、恢复按需布局，再按 ID 查找、读取集合或继续编辑。
下次直接改 XML 前，重新获取句柄。

通过注册表取得原始节点也会触发同步，包括 `doc.objects.elements_by_id()`、`candidates()`、
`reference_elements()` 和 `reference_targets()`。惰性迭代器在交出节点时检查文档状态。
日常查找和编辑可使用 `doc.get()`、`doc.find()` 或类型化的子项集合，保留按需布局的能力。
见[原始节点回归](../../tests/unit/editing/test_raw_registry.py)。

画布导入现有文档时会建立独立分支。`canvas.to_document()` 也会导出一份可以单独修改的文档。
两种操作都包含待输出的坐标，分支和源文档各自管理后续编辑。
见[分支隔离测试](../../tests/unit/editing/test_branch_ownership.py)。

## 保留保证

CDXML-OM 的目标是**结构无损**：解析和序列化后，XML 元素树、属性、子项顺序、文档级注释和处理
指令、命名空间及不透明节点都会保留。保真测试会在类型化编辑后执行解析—序列化—重新解析，并比较
这些结构。

对于未修改内容，写入器会**谨慎保留词法内容**，包括无法识别的属性和未解析实体引用。类型化编辑
会规范化其写入的字段值；`lxml` 也可能在序列化时规范化 XML 语法。

输出**不保证与输入字节完全相同**。属性引号、编码、XML 声明写法、空白及其他词法细节都可能变化。
若这些差异很重要，请检查保留的文档树和原始属性值；不要用序列化后的字节相等来衡量保真度。
