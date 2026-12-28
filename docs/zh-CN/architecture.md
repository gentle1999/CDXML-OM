# 架构

[English](../architecture.md) | 简体中文

CDXML-OM 保留每份文档的 `lxml` 树，由生成的 Python 类提供类型化字段。
文档还持有一份可编辑的逻辑几何模型。几何查询、SVG 渲染和 CDXML 序列化读取同一版求解结果。
未识别的扩展随原树保留。

```text
构建时    DTD、SDK 与样例 → 候选与人工审查 → schema/canonical/
                                                ↓
                                      tools/schema_compiler
                                                ↓
                                     _generated/ 静态 Python
                                                ↓
运行时    原始 CDXML ⇄ 保留的 XML 组件 ⇄ 类型化 OM ⇄ 逻辑画布
                                           │
                                  共用的页面几何 → SVG
```

图中箭头表示数据流。应用从 [`cdxml_om`](../../src/cdxml_om/__init__.py) 导入公开 API。
[发布包](../../pyproject.toml)包含 `src/cdxml_om/` 下的手写和生成代码。`schema/`、`tools/` 和 `tests/` 留在仓库中。
基础运行时只依赖标准库和 `lxml`，无需读取 YAML、DTD 或 SDK。
[分子和反应创建接口](stylesheets.md)按需加载 RDKit，在副本上生成二维结构，再创建普通的画布原子、键、组和箭头。
随后编辑、求解、保存事务快照和导出都无需 RDKit。

## 四层数据与布局方向

用[画布接口](canvas.md)新建页面，或用 `Canvas.from_file()`、`from_string()`、`from_document()` 继续编辑。
例如移动能级时，应用只需指定它的中心。布局从逻辑对象求出原生节点、连接端点和附属标注的位置，
将它们交给类型化 OM。CDXML 和 SVG 读取同一版本的结果。

| 层 | 维护的内容 | 读写边界 |
| --- | --- | --- |
| 原始 CDXML | 输入的字节、编码与序列化结果 | 打开和保存。保真范围见 [XML 保留规则](xml-fidelity.md)。 |
| XML 组件 | 元素顺序、原始属性拼写、混合内容、注释和未知扩展 | 文档保留同一棵 XML 树。 |
| 类型化 OM | 具体字段、缺省值、显式存在性、ID、引用和资源 | 包装已有元素或创建原生对象，提供组件级读写。 |
| 逻辑层 | 物理页面、局部控制量、父子变换、分子拓扑、路径和标注关系 | 在 `Canvas` 上按当前单位定义、查找和编辑对象。 |

```text
新建页面 ──────────────────────┐
                              ↓
打开文件 → XML 组件 → 类型化 OM → 恢复逻辑对象 → Canvas
                         ↑                     │
                         └─ 组件适配与增量布局 ←┘
                         ├─ XML 组件 → CDXML
                         └─ 页面几何 → SVG
```

在画布上，组件的 OM 坐标是**从逻辑输入求出的派生值**。
以矩形为例，画布记录局部角点、尺寸和姿态。改尺寸时，一次求出中心、两根轴的端点和有方向的外框。
重开时优先从轴恢复逻辑尺寸。适配器单独记住角点顺序，写回时保留原来的深度。

导入时，[文档索引](../../src/cdxml_om/core/editing/importer.py)把已声明的几何输入和布局参数解码到
[类型化输入表](../../src/cdxml_om/geometry/coordinates/inputs.py)。输入表区分显式值与继承值，无法解码的字段仍可由校验器报告。
打开文件无需测量文字、计算分子轮廓或生成 SVG。XML 组件保留原始拼写和未知扩展。
[导入测试](../../tests/unit/integrity/native/test_native_geometry_inventory.py)按对象类型分别检查 69 处空间字段、
24 处尺寸字段和 5 处模式字段。绑定覆盖与图元功能分开验收。通用部件能保留字段，
专用的编辑操作和严格 SVG 输出还要看[图元支持范围](feature-support.md)。

直接使用 `CDXMLDocument.from_file()` 可以读写具体字段。自动布局开启时，
[逻辑场景](../../src/cdxml_om/layout/scene/store.py)把初始输入与后续控制量、约束合并。清空测量缓存会保留这些输入。
`Canvas.from_file()` 还会还原可编辑的对象、局部坐标系、笔宽和标注归属。
如果显式设置 `doc.auto_layout = False`，底层接口会直接写入指定的原生字段。

### 从逻辑对象到原生组件

[逻辑对象](../../src/cdxml_om/canvas/drawing.py)保存位置、样式、绘制次序和关系。即使还没有 OM，也能读取逻辑位置。
每类对象通过一份 [`define` 声明](../../src/cdxml_om/canvas/adapters/protocol.py)指定原生身份、双向转换和编辑依赖。
会话据此建立分派索引。

| 声明 | 职责 |
| --- | --- |
| `sources`、`create` | 从原生表示恢复对象，并从逻辑值创建原生表示。明确角色优先于形状推断。通用 `Component` 也能用自身保存的类型化部件重建。 |
| `primary`、`owner`、`values` | 指定主绑定的 OM 类型、负责创建子对象的组合对象，以及不可变值所属的输入。例如分子负责创建原子和键。 |
| `derive` | 为新建和修订计算类型化目标字段。计算期间禁止写入投影。 |
| `depends` | 声明动作读写的字段、子项类型和关系，以及动作会影响的布局结果。 |
| `distribute` | 将同一类输入分配给多个已绑定的部件。接收方声明是移动锚点，还是共用一次字段求解。 |
| `on`、`motion` | 根据局部输入、继承的旋转或缩放执行路径追加、标签替换、着色等操作。单独改色不改变祖先坐标系。 |
| `frame`、`anchor` | 指定哪些局部坐标信息需要保存。导入没有局部轴的组后，首次改变内容范围时保留原有的局部原点。 |
| `moves`、`follows` | 指定共同移动的原生对象，以及父级旋转或缩放后还需调整的子对象。 |
| `pens` | 指定哪些局部笔宽要按最终倍率换算。由自身或最近的缩放祖先在一次变换中提交位置和笔宽。 |

[编译后的规则](../../src/cdxml_om/canvas/adapters/program.py)根据[依赖声明](../../src/cdxml_om/canvas/adapters/dependencies.py)
安排已选动作的执行次序。写入字段、成员或关系的动作先执行，依赖新值的动作随后执行。
若需读取修改前的值，规则单独声明。写入时还要核对目标实例。例如允许修改一条线的笔宽，
不会同时允许修改同页其他线的笔宽。组合对象可将子项的创建交给子项自己的适配器。
[绑定检查](../../src/cdxml_om/canvas/adapters/targets.py)限制动作能访问哪些实例。
[规则测试](../../tests/unit/observation/components/test_adapter_dependency_reads.py)覆盖读取旧值、引用关系和子集合。
[原生读取检查](../../tests/unit/integrity/components/test_native_input_scope.py)同样适用于提前取得的 OM 对象和集合。
在组件规则执行期间，[文档级操作](../../tests/unit/integrity/components/test_document_input_scope.py)受同一作用域约束，
例如只声明自身字段的动作不能重写整棵树的标签。

[适配会话](../../src/cdxml_om/canvas/adapters/session.py)持有私有 OM 及对象与组件的对应关系。
新页面先建立页面节点，再从第一个子项开始创建内容。首次绘制、追加图形和修改已有对象共用
[同一提交过程](../../src/cdxml_om/canvas/adapters/edits.py)。[编辑记录](../../src/cdxml_om/canvas/changes.py)按页合并同一控制量的重复输入。
单页预览可以先创建保持页序所需的页面节点，其他页面的内容仍可延后绘制。

新画布从 [`StyleSheet`](stylesheets.md) 取得物理尺寸、字体和颜色。
[二进制读取器](../../src/cdxml_om/io/cds.py)把 `.cds` 的文档设置、字体表和颜色表解码为临时组件树。
临时组件树和 CDXML 文档共用 OM 的资源解析和[样式适配器](../../src/cdxml_om/canvas/adapters/stylesheet.py)。
对象编号、资源索引和页面设置随原文档保留。
[分子与反应输入](../../src/cdxml_om/canvas/importers/)先在副本上解析化学结构，得到按源索引排列的原子、键和二维坐标。
创建器按画布单位换算键长，调用普通的分子、分组和箭头接口。求解器和渲染器只接收已有组件。
[反应适配器](../../src/cdxml_om/canvas/adapters/reactions.py)在参与者取得身份后写入反应步骤和原子映射，重开时再用引用恢复角色。

[导入器](../../src/cdxml_om/canvas/adapters/recovery.py)先给各页对象分配逻辑身份，再解析引用。
目标可以是完整对象、组成能级的第二段键，或[组合图元](../../src/cdxml_om/canvas/parts.py)中的一个部件。
重建时，[装配器](../../src/cdxml_om/canvas/adapters/illustrations/assembly.py)先创建必需的目标，再填写可选引用。
这套顺序允许前向引用和循环引用，也能保留重复目标和格式允许的空位。表格单元格保留自己的局部坐标系。
分子的键序列表、连接顺序和附着关系共用[部件地址](../../src/cdxml_om/canvas/adapters/illustrations/members.py)。
[交叉引用](../../tests/unit/canvas/test_reference_rows.py)分别记录原先的方向、顺序以及当前几何算出的交点。

[逻辑求解器](../../src/cdxml_om/canvas/solve.py)按父子顺序访问受影响的对象。
[编译后的规则](../../src/cdxml_om/canvas/adapters/program.py)将同一目标的多个输入合并计算。
改变能级宽度时，两个端点共用一次分子图求解。修改整段字号时，所有可见文字段共用一次文字求解。
追加时只核对新键、路径段和标注的归属。若其他对象仍引用即将删除的缩写内部结构，替换会失败并回滚。

[联合求解测试](../../tests/unit/incremental/canvas/test_joint_gestures.py)对每条键、端点、祖先框和实际字段写入分别计数。
同一批可以独立确定的位移和尺寸共享一次求解。修改成员、引用或需要先测量旋转中心时，保留必要的先后次序。
调整预览过的控制量时，[编辑历史](../../src/cdxml_om/core/editing/history.py)只让相关祖先框的派生值失效，保留其他输入。
紧贴内容的边框跟随内容移动。手动画框以原始留白为准，根据当前内容计算超出部分，避免把一次预览的临时外框变成永久边界。

会话先换算父级变换，再提交子对象的局部改动。一次姿态变化把旋转、缩放和平移合成[一次变换](../../tests/unit/canvas/test_similarity.py)。
自由文字和手动定位的标注共用角度换算，矩形根据变换后的两根轴直接求出角点。
即使父子缩放相互抵消，也会保存子项的局部倍率。
新画图元的叠放次序取决于绘制命令的先后。将现有文字挂到能级时，文字保留原来的层序。
完整的新子树可以批量创建。若父级变换仍影响新成员的坐标，或祖先的局部原点还需测量，插入时会按顺序换算。

[能级适配器](../../src/cdxml_om/canvas/adapters/graph/profile.py)将一条能级映射为三个节点和两段粗线，
多条路径共享端点。移动能级时，明确附着的文字跟随中心。导入时形状和连接不足以说明归属的文字保持独立。
[非打印标记](../../src/cdxml_om/canvas/adapters/roles.py)记录原生字段无法表达的局部轴、路径分段和标注归属。
反向适配仍以当前原生坐标和连接为准。无法识别的扩展随 XML 保留。

[来源索引](../../src/cdxml_om/core/editing/sources.py)根据组件声明识别非打印元数据。
追加倍率标记时沿用已有的片段索引，文档仍会单独登记标注引用。
[测量次数测试](../../tests/unit/canvas/test_projection_costs.py)验证了在同一片段中再加 128 个独立能级后，
缩放一个带标注的能级仍只测量三个节点、两条键和一个标注。

### 事务与旧版绘图

[画布](canvas.md#预览并提交一组编辑)与[原生文档](layout.md#原生文档事务)共用
[事务接口](../../src/cdxml_om/core/transactions.py)。显式事务保留每次 `flush()` 的撤销记录。
画布[检查点](../../src/cdxml_om/canvas/checkpoint.py)记录对象的首次改动、集合追加的起点和改过的键。
同一笔事务由开启它的线程和 asyncio 任务持有。`begin()` 立即取得写权限，`transaction()` 在进入上下文时取得。
其他线程和任务可以读取已交付的 [`Drawing`](../../src/cdxml_om/canvas/adapters/revisions.py)，也可以编辑独立副本。
同一活动编辑器一次只接受一位写入者。

`begin_nested()` 在现有事务中立即建立保存点。子层提交把改动并入父层，外层提交才发布。
回滚子层恢复该层入口的输入、编号、索引和预览。只读保存点复用当前绑定。
若手动开启事务的线程或任务已经结束，另一调用方可用编辑器的 `rollback()` 丢弃整份遗留草稿。
[事务回归](../../tests/unit/incremental/transactions)覆盖嵌套、跨任务隔离与中断恢复。

显式事务外，画布在布局或导出成功后发布所需页面。若求解、编码或写文件失败，
画布保留上一版本和待处理的逻辑输入。原生求解失败时，独立的请求仍按原有顺序保留。
事务只维护内存中的编辑状态，不能撤销已经写入文件的字节。

显式事务把编辑、预览和发布分开管理。

1. [编辑记录](../../src/cdxml_om/canvas/changes.py)按页保存各[控制量](../../src/cdxml_om/canvas/controls.py)的原始值。
   `page.units.changes` 提供只读查询。[预览记录](../../src/cdxml_om/canvas/observations.py)单独跟踪已求解的输入。
   已处理完的页面和已撤销的编辑会退出待求解列表。
2. [组件规则](../../src/cdxml_om/canvas/adapters/program.py)指定读取的控制量、写入范围和依赖。
   [投影](../../src/cdxml_om/canvas/adapters/edits.py)合并嵌套手势、局部端点和跟随标注。
   原图缺少部分轴或含有高精度控制量时，保留原输入并施加相对变换。
   撤销一项输入时，[记录的原值](../../src/cdxml_om/canvas/adapters/history.py)只恢复相应绑定，
   其余已求解的控制量继续有效。相互依赖的原生操作若依赖中途的中心或范围，仍按原顺序处理。
3. 提交求出其余输入。只有完整的候选结果才能替换已发布版本，清除已接受的改动。
   回滚恢复原有对象、未求解请求、绑定、编号和索引。已交给调用者的预览可以继续使用。

`canvas.layout()` 返回稳定的 `Drawing`。若仍持有旧图，下一次编辑会保留对应的
[控制规则](../../src/cdxml_om/core/revisions.py)与 [XML 版本](../../src/cdxml_om/core/registry/versions.py)。
局部移动只记录受影响的条目，组合中随父级移动的子项仍可延后展开。读取已分离的旧图时才为它建立索引，
并把规则绑定到相应的对象。回滚时记录受影响的属性、文字和撤下的子树，旧预览仍可读取。
移动已有 XML 子树、调整顺序或开放可写的原始 XML 时，可能需要一份单独的副本。
`to_document()` 始终返回可独立编辑的文档。[版本回归](../../tests/unit/canvas/test_drawing_revisions.py)
检查了乱序读取旧图和释放最后一个旧版本的行为。

[70 项逻辑几何验收](../../tests/unit/authority/README.md)和
[63 项跨层验收](../../tests/unit/unification/README.md)覆盖两种编辑入口、独立重建、依赖开销、失败重试、混合选择和发布中断。

读操作可以填入测量缓存、收窄待求解列表，或单独建立旧版预览的索引。验证读取是否影响数据时，
比较相同编辑序列的最终坐标、引用、CDXML 和绘图，也比较下一次分配与回滚结果。
显式事务里的普通读取和 `flush()` 都不结束事务。未开启显式事务时，画布布局和导出会发布所需的编辑。
获取可写 XML 句柄会[同步原树](xml-fidelity.md#编辑后如何查看-xml)，同时结束本轮逻辑几何会话。

一次写入从参数换算开始就占用编辑器。复合查询在返回前保持占用，标量读取会核对期间是否有其他调用者取得编辑权。
写入冲突和转换回调中的重入提交都会被拒绝。跨任务使用独立文档或已交付的绘图，不能在同一编辑器里并行开启两个写事务。
参见[读写交错测试](../../tests/unit/integrity/transactions/test_read_windows.py)和[取消恢复测试](../../tests/unit/integrity/transactions/test_abort_recovery.py)。

### 编号与引用

一份文档共用一张 [`IdRegistry`](../../src/cdxml_om/core/ids/registry.py)，入口为 `doc.objects.ids`。
页面、分子、图元、标注以及导入和新建流程共用该表。不同文档可使用相同编号。
编号引擎维护占用历史、当前绑定和草稿计划。[对象注册表](../../src/cdxml_om/core/registry/objects.py)
用这些绑定解析 OM 对象，维护入向引用和资源索引。组件提供逻辑身份和目标关系，编号交给注册表处理。

| 模块 | 职责 |
| --- | --- |
| [数值分配](../../src/cdxml_om/core/ids/allocator.py) | 在一个作用域中查询、批量规划和预留编号。先处理显式请求，再填补空位。查询下一个可用编号不会占用它。 |
| [绑定索引](../../src/cdxml_om/core/ids/index.py) | 登记或移除当前文档与表内的绑定。文档内有重复编号时保留歧义。字体编号以字体表为作用域，颜色用表内位置寻址。 |
| [导入规则](../../src/cdxml_om/core/ids/source.py) | 为未知元素、可解析的引用和未找到目标的能级标注预留编号。开放可写 XML 后，还要核对原树中的编号和引用。 |
| [批量计划](../../src/cdxml_om/core/ids/batch.py) | 识别 CDXML 中的编号属性，在离线构建的元素上准备编号。整个批次同 XML 和索引共用保存点。失败时释放本批预留的编号，并恢复分配游标。 |

文档编号、表内编号和颜色位置各有作用域。`fonttable.xml_id` 与 `colortable.xml_id` 是表本身的 XML 属性。
注册表保留这些属性占用的数值，不把表当作 `doc.get()` 的目标。重名编号、悬空引用和扩展节点中可辨认的编号
都会影响后续分配。`doc.rename_id()` 会同步更新有效的能级标签与随动标记。
[标记引用测试](../../tests/unit/integrity/ids/test_marker_links.py)还检查了未绑定的厂商注释、删除保护和回滚。

[画布适配器](../../src/cdxml_om/canvas/adapters/context.py)提供主体和有明确角色的成员地址。
[引用编辑器](../../src/cdxml_om/core/editing/references.py)在改号时同步更新入向引用。
能级标注先关联目标节点，再由[关系适配器](../../src/cdxml_om/canvas/adapters/roles.py)写入最终编号。
同一事务中，存续对象和可寻址成员已经取得的编号保持有效。过期的分配计划不能在重建索引或事务结束后提交。

独立重建或经 ChemDraw 另存后，只有来源编号变化且画面相同的结果通过绘图对照。
[比较工具](../../tools/svg_compare/__init__.py)按 XML 结构只去掉 SVG 分组上的 `data-cdxml-id`，
保留正文、图层顺序、图元属性、SVG 自身的 `id` 与引用。输入保真、同版快照和引用完整性各自验收。

[读取与提交回归](../../tests/unit/observation/README.md)覆盖交错预览、分组和跨页依赖、取消与重试、
编号冲突和撤销编号时发生的中断。[一致性测试](../../tests/unit/integrity/README.md)
还会核对提前取得的对象、已签发编号、局部坐标和中断后的发布状态。

### 独立重建

`canvas.rebuild()` 从空白 OM 开始，用当前逻辑输入重建整份图，不消耗待处理的编辑。
[字段样例](../../tests/roundtrip/logical_cases.py)逐一检查每个组件上已声明的坐标、尺寸和模式。
[导入回归测试](../../tests/roundtrip/test_canvas_import.py)在不同取景范围和栅格尺寸下比较两条路径的输出。
需要保留源文件时使用 `layout()`。重建会重新分配对象和资源编号，跳过未知 XML 扩展和与绘图无关的文档元数据。

[分子适配器](../../src/cdxml_om/canvas/adapters/graph/atoms.py)用同一个原子定义创建和修改节点。
把自动标注的氮改成隐式碳时，OM 在一笔事务中更新元素、氢数和标签，只需测量最终的节点及其相邻键。
如果外部编辑器为标签添加了扩展属性，或者其他对象引用它，适配器会保留原标签。
[文字适配器](../../src/cdxml_om/canvas/adapters/runs.py)根据原生分段匹配逻辑文字。
同一段 Unicode 文字可以保存在一个分段里，也可以对应多段不同字体的文字。

## 模块边界

| 职责 | 模块 | 依赖和状态 |
| --- | --- | --- |
| 定义和放置图形 | [`canvas/`](../../src/cdxml_om/canvas/) | 逻辑对象记录局部控制量。适配器按需生成类型化 OM，调用共用的弧线和文字几何计算。 |
| 声明对象和字段 | [基础模型](../../src/cdxml_om/core/models.py)、[描述符](../../src/cdxml_om/core/fields.py)、[生成模型](../../src/cdxml_om/_generated/models/) | 先加载手写基础类型，再加载静态类。描述符通过文档接口读写。 |
| 解释 XML | [`core/codecs/`](../../src/cdxml_om/core/codecs/) 和 [`core/schema/`](../../src/cdxml_om/core/schema/) | 按元数据转换取值、匹配标签和子元素、解释资源编号。编辑和验证共用这些规则。 |
| 查询当前文档 | [`core/registry/`](../../src/cdxml_om/core/registry/) | 每份文档各自维护对象缓存、集合成员、ID 和反向引用索引。 |
| 提交修改 | [`core/editing/`](../../src/cdxml_om/core/editing/) | 预检后统一提交 XML 和索引改动。注册表无需导入编辑器。 |
| 检查实际内容 | [`validation/`](../../src/cdxml_om/validation/) | 从当前树重新收集 ID、资源表和引用，独立于编辑器及其索引。 |
| 解析页面几何 | [`geometry/`](../../src/cdxml_om/geometry/) | 按页面选择可见对象、构建连接图，从类型化 OM 和继承样式计算路径、标签、键端和边界。 |
| 编辑后排版 | [`layout/`](../../src/cdxml_om/layout/) | [布局引擎](layout.md)跟踪受影响的对象，调用几何计算并给出坐标变更。独立于渲染器和 XML 写入器。 |
| 渲染页面 | [`svg/`](../../src/cdxml_om/svg/) | [SVG 渲染器](svg.md)按层次绘制测量好的图形，针对输出设备调整细节并创建独立的 SVG 树。每次调用单独保存渲染状态。 |
| 组织一次操作 | [`core/document.py`](../../src/cdxml_om/core/document.py) | 组合上述组件和 [XML 输入输出](../../src/cdxml_om/io/)，向应用提供 `CDXMLDocument`。 |

[依赖测试](../../tests/unit/test_architecture.py)检查运行时的静态导入方向和循环依赖。
编译器可以在生成包尚不存在时启动。只有运行覆盖率命令时，编译器入口才加载依赖运行时的特性检查工具。

### 布局模块的职责

[`logical.py`](../../src/cdxml_om/layout/logical.py) 协调文档的编辑会话。
例如移动原子后读取键端点时，调度器先选出与端点有关的操作，求解器再按顺序试算。
[`plan.py`](../../src/cdxml_om/layout/plan.py) 中的 `Layout` 只保存本轮候选值。校验通过后，会话才提交变更。

| 子包 | 负责的工作 | 何时修改这里 |
| --- | --- | --- |
| [`scene/`](../../src/cdxml_om/layout/scene/) | 维护局部控制量、派生规则、原点和父子关系 | 改变组合、解组或手动框留白的保留方式 |
| [`schedule/`](../../src/cdxml_om/layout/schedule/) | 根据控制量的读写历史和对象间的引用选择操作 | 调整读取一个端点时需要先执行哪些编辑 |
| [`engine/`](../../src/cdxml_om/layout/engine/) | 计算候选位置和祖先边界，校验位置约束，准备提交结果 | 修改定位误差的补偿或失败处理 |
| [`followers/`](../../src/cdxml_om/layout/followers/) | 计算受影响的分子邻域，更新标签、附件和图表标注 | 改变某类标注跟随宿主移动的方式 |

调度器只依赖逻辑场景。求解器通过子包入口使用场景和联动规则。
两者都从[组件适配器](../../src/cdxml_om/geometry/operations/controls/)读取控制量的语义和依赖。
应用仍可从 [`cdxml_om.layout`](../../src/cdxml_om/layout/__init__.py) 导入 `Layout`、`measure_fragment` 和 `measure_text`。

## 布局和 SVG 怎样共用坐标

[字段绑定](../../src/cdxml_om/geometry/coordinates/bindings.py)把几何控制量关联到生成的 OM 字段。
公开的坐标快照列出 24 个空间字段，包含打印和窗口设置。
[完整性测试](../../tests/unit/geometry/test_coordinates.py)核对这些字段在各对象上的 69 处绑定。
内部模型还保存七个尺寸或角度字段，以及边框方向、定位模式和跟随开关。

[组件适配器](../../src/cdxml_om/geometry/operations/controls/)负责解释这些值。
例如直线已有两个端点时，`bounding_box` 是派生外框。旧式直线可能直接用这个框存两个有方向的端点。
直线适配器根据当前控制点判断字段用途，读取端点，再按原约定写回。
各适配器也声明哪些样式、内容和引用变化会影响测量。

[几何编辑器](../../src/cdxml_om/core/editing/geometry.py)记录[几何操作](../../src/cdxml_om/geometry/operations/gestures.py)、字段赋值和样式修改。
[逻辑模型](../../src/cdxml_om/layout/logical.py)将输入和计算结果分开管理。

| 数据 | 文档如何维护 |
| --- | --- |
| 导入的控制量 | [输入表](../../src/cdxml_om/geometry/coordinates/inputs.py)保存文档建索引时取得的类型化输入。组件用独立的键标识，只有原生适配器维护它们与 XML 元素的对应关系。 |
| 已提交的编辑 | [逻辑模型](../../src/cdxml_om/layout/scene/store.py)保存局部控制点、[父子变换](../../src/cdxml_om/geometry/operations/poses.py)、样式覆盖和[约束](../../src/cdxml_om/layout/scene/constraints.py)，包括标注偏移和边框留白。 |
| 待求解的操作 | [调度器](../../src/cdxml_om/layout/schedule/queue.py)根据页面归属、引用关系和共同选择确定依赖。旋转可能改变下一步缩放的中心，这两步需要依次求解。 |
| 可重新计算的结果 | `doc.clear_geometry_cache()` 清除[实际坐标](../../src/cdxml_om/geometry/coordinates/state.py)、[页面几何](../../src/cdxml_om/geometry/page/drawing.py)和输出副本。下次读取时按需重建，无需重放已完成的操作。 |

[组件声明](../../src/cdxml_om/geometry/operations/controls/dependencies.py)指定每个控制量的坐标系、操作手柄依赖的点、
测量对象以及可继承变换的条件。例如，化学键的端点由两端原子提供，现代箭头则有自己的端点字段。
[文档索引](../../src/cdxml_om/core/editing/sources.py)按这些声明分类，建索引时无需测量图元。
索引分别记录连通分量和变换条件。一个标签可能需要测量，同片段中与它无连接的其他分子仍能独立求解。

[编辑器](../../src/cdxml_om/core/editing/geometry.py)先去掉重复项和已由祖先覆盖的成员，再查找依赖。
相对定位入队、求解和读取都用[同一套规则](../../src/cdxml_om/geometry/operations/reference.py)寻找最近的共同定位父级。
首次指定局部位置时，排在前面的同级移动会影响原点。原点确定后，再移动成员就不必重新确定坐标系。
继承旋转或缩放时，分组先记录变换前的坐标系。[原点解析器](../../src/cdxml_om/layout/scene/axes.py)
在首次需要中心时测量，若有相关输入先发生变化，则在修改前完成测量。

[控制量的读写记录](../../src/cdxml_om/layout/schedule/history.py)把每次写入关联到前一个写入同一字段的操作。
读取独立端点时只沿它的输入链求值。若更早的操作影响共同的边框或标签，布局先保存本次控制量的投影，
等到读取测量或导出时，再按原顺序处理受影响的派生量。控制量的投影可以复用，未提交的值不会进入共享页面缓存。
祖先变换、联合选择和跨页引用仍可能[扩大求解范围](../../src/cdxml_om/layout/schedule/topology.py)。

旧页面和候选页面对[缓存](../../src/cdxml_om/geometry/cache.py)的后续写入彼此隔离。
[位置检查](../../src/cdxml_om/layout/engine/position.py)使用最终投影和取整后的边框。
只有完整撤销最后一段操作时，几何版本才能回到先前状态。若后续独立编辑已生效，则分配新的版本。
相关回归见[读取、定位和回滚](../../tests/unit/geometry/test_publication.py)及[按控制量求解](../../tests/unit/geometry/test_demand.py)。

[输入规则](../../src/cdxml_om/layout/scene/rules.py)保存局部控制量和样式修改。派生规则记录相对关系、手动框引用、
引用暂时失效时相对导入值的偏移，或省略字段的指令。
[手动框](../../src/cdxml_om/layout/scene/bounds.py)保留局部矩形、朝向和各边留白。
空组连续旋转两次时，两次都从原始四角计算包围框。
[组合和解组](../../src/cdxml_om/layout/scene/membership.py)时，成员切换到新父级的坐标系，页面位置保持不变。

独立分组可以继承平移、旋转和等比缩放。读取某个点时，缓存会核对该点的源值和父级合成变换。
再次移动父级时，无需先清除所有成员的投影。遇到需要单独调整的共享顶点或标签，
[组合逻辑](../../src/cdxml_om/geometry/operations/compose.py)使每个控制对象在同一次操作中只移动一次。
表格内的点还要加上单元格在外层页面上的偏移。可运行的示例见[组合和移动图形](geometry.md)。

[`Reflow`](../../src/cdxml_om/layout/engine/reflow.py) 在独立的 [`GeometryModel`](../../src/cdxml_om/geometry/coordinates/model.py) 中测量候选值。
[求解器](../../src/cdxml_om/layout/engine/solver.py)核对最终锚点，计入固定标注的影响。
若边界取整使位置超出容差，求解器可从原始输入补偿一次。[重试测试](../../tests/unit/layout/test_solver.py)
检查每次试算都独立记录外框。只有通过校验的结果才会提交。失败时，求解器撤销相互依赖的命令、定位依据和外框更新。
[显式事务](layout.md#原生文档事务)还会将事务中的独立修改纳入同一次回滚。

移动原子时，[页面求解器](../../src/cdxml_om/geometry/page/resolve.py)复用[分子连接关系](../../src/cdxml_om/geometry/structure/connectivity.py)，
更新相邻键、接触的标签和受影响的图元，包括环上远处的双键、交叉键和彩色分子区域。
[空间索引](../../src/cdxml_om/geometry/structure/spatial.py)记录可能相交的键。画布编辑只检查候选键及原交叉引用，
精确判断仍取同一分子图中的坐标。跨度很大的键进入公共候选集。
[边界缓存](../../src/cdxml_om/geometry/page/extents.py)用二叉树合并各成员的边界，更新一个叶节点时只需沿路径重算到根。
[缓存改动](../../src/cdxml_om/geometry/cache.py)随求解结果一起提交。可见性、成员关系、全局默认值、嵌套单元格或已有诊断可能要求重新计算页面。

[增量测试](../../tests/unit/geometry/test_incremental.py)统计 S27 和 S31 的图元重算次数。
[计算量测试](../../tests/unit/geometry/test_sparse_geometry.py)还会检查求解器是否遍历整张缓存表。
[缓存测试](../../tests/unit/geometry/test_scene.py)核对清空缓存后的下一次编辑。
[查询测试](../../tests/unit/geometry/test_logical_drawing.py)覆盖几何查询、保存 CDXML、导出 SVG 的六种顺序。

1. [页面对象选择](../../src/cdxml_om/geometry/page/selection.py)记录可见对象、附属文字和直属容器，
   统一处理隐藏与替代关系。每个表格子页使用独立坐标和连接图。缩写内部的分子定义与外层页面隔离。
2. [分子连接图](../../src/cdxml_om/geometry/structure/network.py)先收集本页节点，再按引用连接键。
   解算键端前先定位两端的标签。彩色分子区域也从这张图提取闭合轮廓。
   [边界汇总](../../src/cdxml_om/geometry/page/measure.py)按容器归属进行。例如 H02 中的 10 号氢键连接
   两个片段，笔画计入 11 号分组和文档框，两个片段仍各自保留自己的范围。
3. [布局](../../src/cdxml_om/layout/followers/neighborhood.py)根据受影响的连接和祖先确定需要更新的边界。
   [变更清单](../../src/cdxml_om/layout/plan.py)叠加尚未提交的坐标，测量祖先时可见子对象的新位置。
   [CDXML 投影](../../src/cdxml_om/core/editing/projection.py)将求解结果展开为原生字段。
   只有输出属性发生变化时才复制整棵树。编辑节点和校验诊断按需映射到原有 OM 对象。
4. [SVG](../../src/cdxml_om/svg/_page.py)使用同一份页面几何，处理层次、画幅和编码。
   像素对齐、虚线节距、接缝及字形补偿只影响导出。调用
   [`resolve_page(page)`](layout.md#查看实际绘制位置) 可以只读查询设备补偿前的计算结果与来源。
   `Layout.issues` 仅包含本次按需解析时遇到的问题，页面快照提供整页几何诊断。

直接调用布局模块时，`Layout.graph(fragment)` 现在返回片段所属页的连接图。
只测量片段时使用 `measure_fragment(fragment)`。标注偏移可以从当前 OM 计算，
`Layout` 和 `Reflow.__call__` 已移除 `tag_origin` 参数，同时移除 `TagOrigin.matches`。

[依赖检查](../../tests/unit/test_architecture.py)保证布局与 SVG 互不导入，几何层和布局层都不导入
`lxml`。[边界测试](../../tests/unit/geometry/test_boundaries.py)检查几何求解入口。
[页面对照](../../tests/roundtrip/test_page_geometry.py)逐项比较 107 份文档在不同入口和输出尺寸下的节点、连接、标签和图元。
[整页变换](../../tests/roundtrip/test_geometry_transforms.py)覆盖相同文档的平移、缩放和四个角度的旋转。
[3,381 次编辑](../../tests/roundtrip/test_layout_sweep.py)和
[496 次移动](../../tests/roundtrip/test_layout_movements.py)检查裁切与重读后继续编辑的结果。
[39 组受控编辑](../../tests/roundtrip/test_layout_edits.py)另有 ChemDraw 原图对照。

## 从规范到 Python 类

1. **审查来源。** [导入工具](../../tools/schema_importer/)从[固定来源](../../schema/sources/)提取候选并比较差异。
   审查时依次参考 Revvity DTD、存档 SDK、W3C XML 要求、ChemDraw 样例和差分实现。
   PyCDXML 只提供历史线索。兼容性例外见 [`schema/overrides/`](../../schema/overrides/)，导入候选不会自动覆盖规范。
2. **编译定义。** [编译器](../../tools/schema_compiler/)的 `loader/` 将[规范 YAML](../../schema/canonical/)
   读成 `ir.py` 中的不可变 `Schema`。[校验规则](../../tools/schema_compiler/validation/)分别检查对象、字段、
   引用、内容模型与命名冲突。`validate.py` 按固定顺序执行这些规则。校验、代码生成和
   [API 差异检查](../../tools/schema_api_diff/)共用 `SchemaIndex` 查找定义。
3. **输出静态代码。** [`generate.py`](../../tools/schema_compiler/generate.py) 调用
   [`codegen/`](../../tools/schema_compiler/codegen/) 中的渲染器，生成并格式化
   [`_generated/`](../../src/cdxml_om/_generated/) 下的模型、创建参数、枚举、注册表和元数据，
   同时生成 [`schema.lock.json`](../../schema/schema.lock.json)。`build` 写入变更，`check` 重新计算并比对结果。
   修改规范或生成器后，随变更提交受影响的生成物。

生成模型继承手写的 [`CDXMLElement`](../../src/cdxml_om/core/models.py)，字段使用通用
[描述符](../../src/cdxml_om/core/fields.py)。文档和验证器直接读取生成的[模型映射](../../src/cdxml_om/_generated/schema_registry.py)
和[只读元数据表](../../src/cdxml_om/_generated/_metadata/__init__.py)。
[公共包入口](../../src/cdxml_om/__init__.py)导出模型和枚举。
内部的 `cite(source, locator)` 先查来源 URI，
再按 URI 和定位文字复用同一条不可变引用。详见 [ADR 0002](adr/0002-semantic-static-metadata.md)。

[模块规划器](../../tools/schema_compiler/codegen/layout.py)把模型和[创建参数](../../src/cdxml_om/_generated/creation/)
按文档、结构、绘图、文本、资源、反应、分析和生物学分组。分组只决定文件位置。
规划器从子集合和引用推导导入关系，合并相互依赖的组，使运行时可以解析前向类型注解。
应用从 `cdxml_om` 和 `cdxml_om.creation` 导入公开类型，内部文件可以随规范调整。

生成器从同一个属性定义推导读取、赋值和创建参数类型。例如，`Node.position` 读出 `Point2D` 或 `None`，
创建和赋值时都可以传入坐标元组。`BondValues` 要求两个端点，自动分配的 ID 可以省略。
[创建参数生成器](../../tools/schema_compiler/codegen/creation.py)按集合的元素类型生成
`create()` 和 `create_many()` 的签名。普通导入不会加载这些记录，应用需要显式声明输入类型时
可从 `cdxml_om.creation` 导入。示例见[批量创建](user-guide.md#批量创建)。

[值视图](../../src/cdxml_om/core/views.py)给同一字段提供第二种读法。生成器根据
[编码器声明](../../tools/schema_compiler/codec_specs.py)生成 `Spectrum.samples` 和
`ObjectTag.numeric_value`，并检查名称冲突。视图每次从原字段取值，写入采样序列时复用
`Spectrum.data` 的编辑事务。渲染器只依赖对象模型，原文解析和对象引用解析均由 OM 处理。

## 一条键怎样读写

[`CDXMLDocument`](../../src/cdxml_om/core/document.py) 是文档操作的统一入口。它持有完整的树，并把读写委托给同一份文档内的组件。
`doc.root` 是根元素的生成模型 `CDXMLRoot`。每个模型实例只需持有文档和对应的 XML 元素。
在同一份文档里，通过 ID 和键端点访问同一节点时，拿到的是同一个 Python 对象。

```python
from cdxml_om import Bond, BondOrder, CDXMLDocument, Node

xml = """<CDXML><page id="1"><fragment id="2">
  <n id="3" p="0 0"/><n id="4" p="20 0"/>
  <b id="5" B="3" E="4" VendorNote="keep"/>
</fragment></page></CDXML>"""
doc = CDXMLDocument.from_string(xml)
node = doc.get(Node, 3)
bond = doc.get(Bond, 5)
assert node is not None and bond is not None
assert bond.begin is node
assert bond.order == BondOrder.SINGLE
assert "Order" not in bond.raw_attributes

bond.order = BondOrder.DOUBLE
doc.rename_id(node, 30)
assert bond.raw_attributes["Order"] == "2"
assert bond.raw_attributes["B"] == "30"
assert bond.begin is node

saved = CDXMLDocument.from_string(doc.to_string())
restored = saved.get(Bond, 5)
assert restored is not None and restored.order == BondOrder.DOUBLE
assert restored.begin is saved.get(Node, 30)
assert restored.raw_attributes["VendorNote"] == "keep"
assert saved.validate().is_valid
```

| 操作 | 经过的模块 | 对原树的影响 |
| --- | --- | --- |
| `from_string()` | [XML 输入输出](../../src/cdxml_om/io/cdxml.py)解析整棵树，[`ObjectRegistry`](../../src/cdxml_om/core/registry/objects.py) 建立 ID 与引用索引 | 保留未知内容，按需创建对象 |
| 读取 `bond.order` | `Field` 通过 `CDXMLElement` 调用 [`FieldReader`](../../src/cdxml_om/core/registry/fields.py)，按 `bond.order` 查元数据，再用[编解码器](../../src/cdxml_om/core/codecs/)解释取值 | 省略 `Order` 时返回单键，不补写属性 |
| 读取 `bond.begin` | `RefField` 委托文档将 `B` 解码为 ID，通过索引查找并检查目标类型 | 返回节点 3，不复制节点 |
| 赋值与改 ID | [`FieldWriter`](../../src/cdxml_om/core/editing/fields.py) 检查并编码键级，[`ReferenceEditor`](../../src/cdxml_om/core/editing/references.py) 根据反向索引更新引用 | 写入 `Order="2"`，节点的 `id` 和键的 `B` 同步变为 `30` |
| `to_string()` 与重读 | 序列化整棵树，再解析为独立文档 | `VendorNote` 保留，重读后按新 ID 解析引用 |

[XML 保真](xml-fidelity.md)以结构为准。注释、处理指令和未知扩展都留在原树中，输出的字节、引号或缩进可能变化。

## 编辑时如何保持一致

**标签与模型。** [`bindings.py`](../../src/cdxml_om/core/schema/bindings.py) 汇总标签、字段和子集合的查询规则。
[生成的 `OBJECT_BY_XML_TAG`](../../src/cdxml_om/_generated/schema_registry.py) 只列出 53 个规范标签。
公开的 `MODEL_REGISTRY` 还接受已声明的别名，按 54 种精确拼写选择模型。
例如，DTD 的 `coloredmoleculararea` 和 S27 中的 `ColoredMolecularArea` 共用一个类。
内容模型按规范名匹配，普通保存保留原拼写。新建区域采用 ChemDraw 的拼写。
在 [S27 实机对照](chemdraw-corpus.md)中，ChemDraw 25.5 另存时丢弃了全小写标签的区域。
已有文档可在导出前显式调用 `doc.normalize_chemdraw_tags()`。未声明标签由 `UnknownElement` 包装，仍可遍历。

**对象身份和集合。** `ObjectRegistry` 通过弱引用缓存模型对象。只要调用方仍持有对象，
按 ID 查询、遍历集合和解析引用都会得到同一实例。移除子树并释放最后一个引用后，缓存不会留住已删对象。
[集合](../../src/cdxml_om/core/editing/collections.py)按父元素和目标类型共享有序的 XML 节点列表。
取长度无需创建模型，按下标和切片访问只包装选中的节点。迭代器在创建时确定成员。
`find(Arrow)` 按标签筛选后才创建对象。`doc.texts` 等全局视图只提供导航，`doc.pages` 是根元素的可编辑子集合。

**索引和写入。** `ObjectRegistry` 协调[文档 ID](../../src/cdxml_om/core/ids/index.py)、
[资源索引](../../src/cdxml_om/core/registry/resources.py)和[集合缓存](../../src/cdxml_om/core/registry/membership.py)。
对象、字体、颜色分别使用独立的 [`LinkIndex`](../../src/cdxml_om/core/registry/links.py)，相同编号可以指向不同目标。
增删只使受影响的父集合、
全局视图和父元素的顺序缓存失效。移动色行时，行内已建模后代的全局顺序也会刷新。

开启 `doc.auto_layout` 时，[编辑器](../../src/cdxml_om/core/editing/atoms.py)先判断化学标签
是否可以随元素自动改写。`doc.update_atom()` 可以同时修改元素和氢数。新文字就位后，
[布局引擎](../../src/cdxml_om/layout/engine/edits.py)由内向外测量标签和边界，
只返回坐标变更。编辑器在同一事务中提交内容和坐标。序列化和渲染 SVG 时只需读取当前结果。

[几何编辑会话](../../src/cdxml_om/core/editing/layout.py)在同一事务内发布本次求解的相关编辑。
若求解失败，先前的控制量、父子变换和手工留白一起恢复。请求可写节点或关闭自动排版时，
[XML 适配层](xml-fidelity.md)会把几何结果展开到原树。与重读文件一样，后续编辑以展开后的坐标为准。
持有可写句柄时，OM 编辑会立即更新 XML，直到调用 `reindex()`。

直接写树的字段、ID、引用、资源和子树编辑共用
[`MutationPlan`](../../src/cdxml_om/core/editing/transaction.py)。这些编辑可能改变布局依赖的关系，
因此编辑器先求出旧状态，再在同一事务内更新树、索引和相关几何。
编辑器先检查输入并编码待写值，再更新 XML 和索引，最后保留新 ID。
如果提交中途出错，按逆序撤销已执行的步骤，并从还原的 XML 重建索引。
`KeyboardInterrupt` 等中断也执行[同一套恢复步骤](../../tests/unit/editing/test_transaction_recovery.py)，随后继续传播。
`create_many()` 每收到一条记录就[复制映射和列表](../../src/cdxml_om/core/editing/inputs.py)，其中的对象仍属于原文档。

通过 `doc.tree` 或 `raw_element` 改动结构、标签、ID 或引用后，应先调用 `doc.reindex()`，
再读取集合、按 ID 查找、解析引用或继续编辑。标签改变了模型类型时，需要重新获取对象和子集合。旧对象和旧集合不能再用于写入。
`doc.wrap()` 会拒绝其他文档的元素。常规字体编辑复用已保留的局部 ID。
取出可变 XML 后，分配器在下一次 `reindex()` 之前会重新核对表中的编号。

- 文档级 ID 不允许直接赋值。`rename_id()` 默认先检查所有改动，再原子更新 ID 和已索引的入向引用。
  `update_references=False` 会留下指向旧 ID 的引用。
- `doc.delete()` 遇到来自子树外的已索引引用时会拒绝删除。底层集合的 `remove()` 保留元素后的混合文本，
  跳过引用保护，也不会级联修改引用。
- [ID 分配器](../../src/cdxml_om/core/ids/allocator.py)在文档中保留已经提交的编号。根、未知元素和局部资源不参与文档级查找，
  但加载或重建索引时发现的未知 `id` 和可解析的引用目标 ID 仍会被保留。重建索引不会释放已保留的 ID。

**字体和颜色。** [资源管理器](../../src/cdxml_om/core/editing/resources/manager.py)和验证器共用
[查表规则](../../src/cdxml_om/core/schema/resources.py)。字体使用表内 ID，颜色索引 0 和 1 指向内置色，
首行索引为 2。颜色行和富文本片段没有对象 ID。
[资源编辑](../../src/cdxml_om/core/editing/resources/plans.py)会先根据规范收集受影响的显式引用，再提交改动。
字体 ID 赋值和 `rename_font_id()` 共用检查。自动创建资源时，已有的悬空引用不会指向恰好使用相同编号的新行。
移动色行后，文本的颜色索引可能变化，但仍指向原来那一行。
未知属性中的数字保留原样。操作示例见[字体和颜色](user-guide.md#字体和颜色)。

**子元素顺序。** [`TreeEditor`](../../src/cdxml_om/core/editing/tree.py) 和验证器共用
[内容提取](../../src/cdxml_om/core/schema/content.py)与
[内容模型匹配](../../src/cdxml_om/core/content_model.py)。它们按 DTD 的序列、选择和出现次数处理
已知直接子元素与有意义的 `#PCDATA`，跳过未知扩展、注释和处理指令。
向同一父元素连续追加时，匹配器从上一次成功匹配的状态继续。若末尾不允许追加，会计算所有合法间隙。
批量创建按整批长度选择同一个插入位置，先检查显式 ID，再为其他记录分配编号。

## 验证和回归测试

解析器要求 XML 格式正确，根为 `CDXML`，并关闭外部 DTD 加载、网络访问和实体替换。
即使某些已知字段无效，文档仍可打开以便检查或修复。调用 `doc.validate()` 时，
[验证器](../../src/cdxml_om/validation/document.py)遍历当前树，收集已知字段、子元素顺序和数量问题，
同时记录 ID 和待检查的引用。遍历结束后再检查重复 ID、引用和资源，将结果汇入 `ValidationReport`。
验证使用本次遍历的数据，不会刷新编辑时的索引。该报告不保证完整 DTD 合规、化学正确性或 ChemDraw 可重开。

[特性覆盖率工具](../../tools/schema_coverage/)分别处理来源目录、pytest 运行证据与逐项结果。
每次加载目录时，每个测试文件只解析一次。报告核对来源指纹后，分别统计类型化操作、往返和实机观察。

| 修改目标 | 首先查看 | 验证方法 |
| --- | --- | --- |
| 字段、枚举、标签别名 | [规范定义](schema.md)和[来源差异](schema-maintenance.md) | 运行 `python -m tools.schema_compiler build`，再用 `check` 比对，补充[特性测试](feature-tests.md) |
| 生成代码的结构或引用格式 | [`codegen/`](../../tools/schema_compiler/codegen/) 下的 `models.py`、`records.py`、`metadata.py` 和 `templates/` | [生成器测试](../../tests/unit/compiler/test_schema_generation.py)及生成物差异 |
| 字段读写和子树编辑 | [`FieldReader`](../../src/cdxml_om/core/registry/fields.py)、[`FieldWriter`](../../src/cdxml_om/core/editing/fields.py) 和 [`editing/tree.py`](../../src/cdxml_om/core/editing/tree.py) | [编辑测试](../../tests/unit/editing/test_mutation.py)和[内容模型测试](../../tests/unit/runtime/test_content_model_integration.py) |
| 对象身份和引用 | [`registry/objects.py`](../../src/cdxml_om/core/registry/objects.py) 和 [`editing/references.py`](../../src/cdxml_om/core/editing/references.py) | [索引测试](../../tests/unit/runtime/test_registry_indexes.py)和[生命周期与回滚测试](../../tests/unit/runtime/test_runtime_lifecycle.py) |
| 字体和颜色 | [`schema/resources.py`](../../src/cdxml_om/core/schema/resources.py) 和 [`editing/resources/plans.py`](../../src/cdxml_om/core/editing/resources/plans.py) | [资源解析测试](../../tests/unit/runtime/test_resources.py)和[资源编辑测试](../../tests/unit/editing/test_resource_edits.py) |
| 大型真实文档兼容性 | [S27、S31 回归](../../tests/roundtrip/test_feng_energy_diagrams.py) | 两轮结构往返，核对箭头、区域、富文本，并在批量增删节点和键后比对原图 |
| ChemDraw 另存和重开 | [实机任务包](skydive.md)与[语料记录](chemdraw-corpus.md) | 按文件和应用版本记录观察结果，与[特性覆盖率](coverage.md)分开统计 |

[开发者指南](developer-guide.md)列出了完整检查命令和发布流程。
[RDKit 差异检查](rdkit-differential.md)是可选的分子图对照。
