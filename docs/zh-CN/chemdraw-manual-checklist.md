# ChemDraw 人工采集目录与创建清单

[English 语料说明](../chemdraw-corpus.md) | [简体中文语料说明](chemdraw-corpus.md)

本清单列出 60 个采集选题。登记前先由真实 ChemDraw 创建、保存和重开，记录来源及实际观察到的 XML 结构。手工采集与原生接口采集分别归档。清单保留第一轮任务的原始要求，执行结果见下文。

已收录 **57 份**，其中[实验 01](experiment-01.md)验证了原有 11 份手工导出，[实验 02](experiment-02.md)新增 39 份，[实验 03](experiment-03.md)新增 7 份。首批 20 份均完成两种场景。N08 由应用保存为一个 `page` 上的三张打印页，未实现下表要求的三个独立 XML 页面。N07 的加号由应用根据图形与步骤恢复，文件中没有显式加号引用。

[实验 03 补充包](skydive.md)保留第二轮结束时的十项。N23、N24、N47 缺少实机导出。N25 的多中心连接点、N37 的原子标签和 N48 的图形箭头仅证明文件中实际出现的表示。

## 目录和文件规则

每个真实 ChemDraw 版本和平台使用独立目录。下例给出新手工采集的目录结构。尖括号中的占位符要替换为实际值。自动采集的结构见[原生采集记录](../../tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/acquisition-notes.md)。

```text
tests/fixtures/chemdraw/manual/<actual-version>-<platform>/
├── acquisition-notes.md
├── molecules/
├── stereo/
├── bonds/
├── reactions/
├── documents/
└── advanced/
```

按表格中的路径保存唯一物理 `.cdxml` 文件，例如：
`tests/fixtures/chemdraw/manual/<actual-version>-<platform>/molecules/mol-basic-linear.cdxml`。尖括号是待替换值。

表格中的 ID 是版本目录内稳定的 **case ID/filebase**，文件名为该 case ID 加 `.cdxml`。它不是跨整个 manifest 保证唯一的 `fixture.id`；登记时必须确保 `fixture.id` 全库唯一。同一 case 在多个版本/平台分别采集时，给 manifest ID 加规范化的版本/平台前缀，例如 `v23-1-win11-mol-basic-linear`（仅命名格式示例，不代表实际 ChemDraw 版本）。

每个版本/平台都必须由对应真实 ChemDraw 应用重新创建并保存文件，分别记录哈希；复制旧文件、改名不能算新采集。不要为版本索引或特性索引复制文件，索引只引用 manifest 中的仓库相对路径。可附带 ChemDraw 原生 `.cdx` 文件或截图作为来源/观察材料，但 CDX 不属于本库核心解析范围，也不能替代 CDXML。

每份文件实际创建并保存后，在 `acquisition-notes.md` 记录 case ID、`fixture.id`、ChemDraw 产品名、显示的完整版本和 GUI build、操作系统/平台、保存日期、创建者、实际观察到的 XML 特性、文件 SHA-256，以及再分发状态和依据。未知值写 `null`；许可不明写 `unknown`，不得推定许可或公开分享权。

当前 manifest 支持应用、版本、平台、来源创建者/日期、特性、来源和许可状态，但没有 build 字段；build 先记在采集说明中，不要向 manifest 添加未经 schema 支持的字段。若某功能在所用版本中不可用，记录版本和尝试结果，不猜菜单名称，也不要用其他图形假装实现了该功能。

源文件必须由实际 ChemDraw 保存。不要手改 XML 来补造对象或属性。画面相似不代表 CDXML 具有对应语义：箭头和文字不自动构成反应 scheme/step 或 `objects-above/below-arrow` 关系；可见原子标签不自动具有 atom-map 属性；网格线不自动是 `table`；图形旁的标签不自动是 `annotation` 或 `objecttag`；普通虚线不自动是 Hydrogen 键；圆圈或交替线条不自动具有 aromatic 键语义。只在保存结果确实包含目标对象/关系时记录对应特性。无法创建或无法确认 XML 语义时，将该项记为“未采集”或“仅有外观”，不登记为覆盖。

## 60 项创建清单（首批 20 项已标记）

下面各组的配图取自已经归档的 ChemDraw 原图，供辨认对象和检查显示细节。交付时仍需保存可编辑的 CDXML，并记录实际操作结果。

总数为分子 13 项、立体化学 9 项、键类型 8 项、反应 10 项、文档对象 15 项和高级对象 5 项。标为“首批”的 20 项优先建立常见分子编辑、引用、资源和多页文档基线；不要求先完成 query、自由基、少见键型或高级对象。

每个采集文件都须满足上面的真实保存、来源和分享权限要求。

### 分子（13 项，首批 8 项）

| 同位素 · 碳-13 | 盐 · 两个独立离子 |
| --- | --- |
| ![同位素 · 碳-13](../../tests/fixtures/svg/reference/mol-isotope-13c.png) | ![盐 · 两个独立离子](../../tests/fixtures/svg/reference/mol-salt-multi-fragment.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 首批 | `mol-basic-linear` | `mol-basic-linear.cdxml` | 画一个简单直链分子，如乙醇；保留可区分的节点和键 ID，检查键端点确实引用对应节点。 |
| 首批 | `mol-basic-branched` | `mol-basic-branched.cdxml` | 画一个有一个支链的中性烷烃；确认支链是分子拓扑，不是叠放的独立文字或线条。 |
| 首批 | `mol-salt-multi-fragment` | `mol-salt-multi-fragment.cdxml` | 画氯化钠等含离子的盐，至少两个独立 fragment，并让离子带真实形式电荷。 |
| 首批 | `mol-formal-charge-zwitterion` | `mol-formal-charge-zwitterion.cdxml` | 画甘氨酸两性离子，分别保存带正电氮和带负电羧酸氧的原子。 |
| 首批 | `mol-isotope-13c` | `mol-isotope-13c.cdxml` | 画含一个碳-13 的小分子；同位素需属于原子属性，而不只是旁边的“13C”文字。 |
| 首批 | `mol-hydrogen-modes` | `mol-hydrogen-modes.cdxml` | 在同一文件中放置一个具有显式氢表示的分子和一个使用隐式氢的分子；确认它们不是只靠标签区分。 |
| 首批 | `mol-nickname-ethyl` | `mol-nickname-ethyl.cdxml` | 创建带 `Et`（乙基）nickname 原子的简单分子；确认 nickname 被保存为原子/文本语义，而不是外部手打注释。 |
| 首批 | `mol-organic-multi-fragment` | `mol-organic-multi-fragment.cdxml` | 在同一页面放两个互不成键的有机分子 fragment；用于检查多 fragment 数量和对象边界。 |
| 后续 | `mol-radical-methyl` | `mol-radical-methyl.cdxml` | 画甲基自由基，并使用 ChemDraw 实际自由基属性；单独画一个点不算确认成功。 |
| 后续 | `mol-query-atom-element-list` | `mol-query-atom-element-list.cdxml` | 创建具有元素列表约束的 query atom；保存后确认列表属于 atom 查询属性。 |
| 后续 | `mol-query-atom-wildcard` | `mol-query-atom-wildcard.cdxml` | 创建一个真正的通配 query atom，并与普通元素原子相连。 |
| 后续 | `mol-query-bond-order` | `mol-query-bond-order.cdxml` | 创建可匹配多种键级的 query bond；不要用普通线型或文字代替键查询属性。 |
| 后续 | `mol-coordinate-ring-system` | `mol-coordinate-ring-system.cdxml` | 画一个含两个环和非共线节点坐标的稠合/连接环系，保留便于检查的原子与键引用。 |

### 立体化学（9 项，首批 4 项）

| 实心楔形键 | 虚楔形键 |
| --- | --- |
| ![实心楔形键](../../tests/fixtures/svg/reference/B01.png) | ![虚楔形键](../../tests/fixtures/svg/reference/B02.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 首批 | `stereo-wedge-bond` | `stereo-wedge-bond.cdxml` | 画一个可判定手性的四面体中心，使用真实实楔键连接其取代基。 |
| 首批 | `stereo-hash-bond` | `stereo-hash-bond.cdxml` | 画一个可判定手性的四面体中心，使用真实虚楔/hashed bond 表示朝向。 |
| 首批 | `stereo-rs-labels` | `stereo-rs-labels.cdxml` | 创建至少一个 R 和一个 S 中心，并使用应用生成的立体标记；核对标记对应的中心。 |
| 首批 | `stereo-ez-double-bonds` | `stereo-ez-double-bonds.cdxml` | 在同一文件中放两个独立结构，一个为 E、一个为 Z 双键例子；保留足以辨认各自取代基的结构。 |
| 后续 | `stereo-crossed-double-bond` | `stereo-crossed-double-bond.cdxml` | 创建 ChemDraw 支持的 crossed double bond，并确认保存结果将其作为键语义保存。 |
| 后续 | `stereo-enhanced-abs` | `stereo-enhanced-abs.cdxml` | 创建带 ABS 增强立体组的结构；确认组成员和组类型由应用保存。 |
| 后续 | `stereo-enhanced-and` | `stereo-enhanced-and.cdxml` | 创建至少两个立体中心组成的 AND 增强立体组。 |
| 后续 | `stereo-enhanced-or` | `stereo-enhanced-or.cdxml` | 创建至少两个立体中心组成的 OR 增强立体组。 |
| 后续 | `stereo-undefined-center` | `stereo-undefined-center.cdxml` | 创建一个立体中心但有意不指定构型；不要用 R/S 标签模拟 undefined stereo。 |

### 键类型（8 项）

| 氮指向硼的配位键 | 连接羟基的波浪键 |
| --- | --- |
| ![氮指向硼的配位键](../../tests/fixtures/svg/reference/B22.png) | ![连接羟基的波浪键](../../tests/fixtures/svg/reference/B26.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 后续 | `bond-single-double-triple` | `bond-single-double-triple.cdxml` | 在一个文件中分别画单键、双键和三键，确保各键连接正确原子且键级由应用保存。 |
| 后续 | `bond-aromatic` | `bond-aromatic.cdxml` | 画一个芳香环并使用 ChemDraw 的实际 aromatic 表示；圆圈和 Kekulé 画法本身不能证明输出含芳香键语义。 |
| 后续 | `bond-dative` | `bond-dative.cdxml` | 创建一个有方向/供受体关系的 dative bond；普通箭头或单键加说明文字不算。 |
| 后续 | `bond-ionic` | `bond-ionic.cdxml` | 创建具有 ChemDraw ionic bond 类型的例子；不要用两个带电 fragment 的相邻排版代替。 |
| 后续 | `bond-hydrogen` | `bond-hydrogen.cdxml` | 创建 ChemDraw Hydrogen bond 类型；普通虚线键不得标作氢键。 |
| 后续 | `bond-three-center` | `bond-three-center.cdxml` | 创建应用支持的三中心键对象/语义，并记录涉及的原子。不能用三条普通键线伪装。 |
| 后续 | `bond-wavy` | `bond-wavy.cdxml` | 创建真正的 wavy bond，用于表示未指定立体方向；检查保存后的键 display/stereo 数据。 |
| 后续 | `bond-crossed` | `bond-crossed.cdxml` | 创建 ChemDraw crossed bond 类型并检查 CDXML 中的键属性，不用两条交叉装饰线代替。 |

### 反应（10 项，首批 3 项）

| 普通箭头与平衡箭头 | 箭头上下的条件文字 |
| --- | --- |
| ![普通箭头与平衡箭头](../../tests/fixtures/svg/reference/B29.png) | ![箭头上下的条件文字](../../tests/fixtures/svg/reference/B30.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 首批 | `reaction-single-step` | `reaction-single-step.cdxml` | 创建一个简单反应步骤，至少一个反应物和一个产物；箭头及两侧对象须具有真实 reaction step/role 关系。 |
| 后续 | `reaction-multistep` | `reaction-multistep.cdxml` | 创建前后相连的两步反应，并分别保留每一步的反应物、产物和箭头关系。 |
| 首批 | `reaction-multiple-reactants-products` | `reaction-multiple-reactants-products.cdxml` | 创建至少两个反应物和两个产物的单步反应；确认每个 fragment 在正确的 role 引用中。 |
| 后续 | `reaction-arrow-types` | `reaction-arrow-types.cdxml` | 在同一文件中使用两种以上应用支持的反应箭头类型，并确认它们保存为不同箭头对象/类型。 |
| 后续 | `reaction-objects-above-below-arrow` | `reaction-objects-above-below-arrow.cdxml` | 创建带箭头上方和下方条件/对象的反应；验证真实 above/below 关系，而非仅凭视觉位置判断。 |
| 后续 | `reaction-atom-mapping` | `reaction-atom-mapping.cdxml` | 创建反应物到产物的 atom mapping；每个映射需落在真实原子属性/引用上，而不只是同号文字。 |
| 首批 | `reaction-pluses-and-arrows` | `reaction-pluses-and-arrows.cdxml` | 创建含多个反应物的反应并使用 reaction plus 对象和箭头；独立的“+”文字不算 reaction plus。 |
| 后续 | `reaction-branched-scheme` | `reaction-branched-scheme.cdxml` | 创建一个有共同起始物或分支产物的反应方案，保存各分支对应的步骤和对象角色。 |
| 后续 | `reaction-stereo-change` | `reaction-stereo-change.cdxml` | 创建反应前后立体信息不同的方案，保留分子 stereo 和反应 step 关系。 |
| 后续 | `reaction-integrated-document` | `reaction-integrated-document.cdxml` | 创建两步反应并组合 atom mapping、conditions、reaction plus 和文本说明，作为整体复杂度样本。 |

### 文档对象（15 项，首批 5 项）

| 下标与粗斜体 | 开放曲线与首尾重合的曲线 |
| --- | --- |
| ![下标与粗斜体](../../tests/fixtures/svg/reference/B10.png) | ![开放曲线与首尾重合的曲线](../../tests/fixtures/svg/reference/B36.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 首批 | `document-multiple-pages` | `document-multiple-pages.cdxml` | 创建至少三页，每页包含不同对象；保存后确认确有多个 `page`，不是同页分区排版。 |
| 首批 | `document-nested-groups` | `document-nested-groups.cdxml` | 创建两层嵌套 group，内外各放可辨认对象；检查组边界和每个子对象所属关系。 |
| 首批 | `document-rich-text-runs` | `document-rich-text-runs.cdxml` | 创建包含多种字体样式、上下标或不同 run 的富文本；确保样式附着于文本 runs。 |
| 首批 | `document-font-table` | `document-font-table.cdxml` | 在多个 text/node label 中实际使用不同字体，并确认字体表条目被引用，不只存在未使用表项。 |
| 首批 | `document-color-table` | `document-color-table.cdxml` | 在对象和文字中使用至少两种非默认颜色，并确认颜色表条目与对象颜色关联。 |
| 后续 | `document-graphics` | `document-graphics.cdxml` | 创建至少两种真实 graphic 对象，例如矩形和椭圆；普通分子键不计作图形。 |
| 后续 | `document-curves` | `document-curves.cdxml` | 使用 ChemDraw 曲线工具创建一条曲线和一条闭合/多段曲线对象，检查输出对象类型。 |
| 后续 | `document-tables` | `document-tables.cdxml` | 插入真实 ChemDraw table，含至少两行两列；线条画出的网格不算 table。 |
| 后续 | `document-annotations` | `document-annotations.cdxml` | 创建与对象关联的真实 annotation；普通独立文本框不算 annotation。 |
| 后续 | `document-object-tags` | `document-object-tags.cdxml` | 给至少两个对象添加不同 object tags；标签文字本身不能代替 `objecttag` 对象/关系。 |
| 后续 | `document-embedded-image` | `document-embedded-image.cdxml` | 通过 ChemDraw 插入一张可分享的小图像并保存 embedded object；不要在 XML 中手工塞入数据。 |
| 后续 | `document-rotated-text` | `document-rotated-text.cdxml` | 创建带非零旋转角度的文字对象，并检查角度属于文本对象，而不是只把字画成图形。 |
| 后续 | `document-crossing-bonds` | `document-crossing-bonds.cdxml` | 创建真实相交但不连接的两根键，并创建一个显式连接的对照；核对 bond endpoint 与 crossing 语义。 |
| 后续 | `document-molecule-reaction-integration` | `document-molecule-reaction-integration.cdxml` | 在同一页组合两个分子、一条反应箭头、富文本条件、graphic 和 annotation，确认每种对象仍独立可识别。 |
| 后续 | `document-multipage-resource-references` | `document-multipage-resource-references.cdxml` | 在多个页面复用字体/颜色资源，并放置含 atom/bond 引用的分子；确认资源表和对象引用都实际存在。 |

### 高级对象（5 项）

| 重复单元与方括号 | 带泳道和斑点的 TLC 板 |
| --- | --- |
| ![重复单元与方括号](../../tests/fixtures/svg/reference/N45.png) | ![带泳道和斑点的 TLC 板](../../tests/fixtures/svg/reference/N46.png) |

| 优先 | Case ID / filebase | 文件名 | 在 ChemDraw 中创建并检查 |
| --- | --- | --- | --- |
| 后续 | `advanced-polymer-brackets` | `advanced-polymer-brackets.cdxml` | 创建聚合物重复单元并加真实 polymer brackets/重复标记；普通括号文字不算。 |
| 后续 | `advanced-tlc-plate` | `advanced-tlc-plate.cdxml` | 创建含多个 lane、spot 和标记的 TLC plate 对象，并检查各对象层级。 |
| 后续 | `advanced-spectrum` | `advanced-spectrum.cdxml` | 创建含有多条数据峰/标注的 spectrum 对象；外观类似的曲线图不算 spectrum。 |
| 后续 | `advanced-bio-shape-pathway` | `advanced-bio-shape-pathway.cdxml` | 创建至少两个生物形状并组成 pathway/关系，检查真实 BioShape 类型和对象连接。 |
| 后续 | `advanced-plasmid-map` | `advanced-plasmid-map.cdxml` | 创建一个环状 plasmid map，含 marker 和 region，并检查这些元素是结构化对象。 |

## 采集顺序与验证边界

1. 从首批 20 项开始。某功能若版本不支持或保存后没有相应对象语义，记 `acquisition-notes.md`，跳过该项；不要为了凑满 20 个而用线条、文字或其他对象顶替。
2. 每项创建一个源文档，保存为表格指定的 ASCII 文件名。先在 ChemDraw 中关闭并重新打开刚保存的源文件，确认它确实是该版本生成并能由该版本重开。将这一步记为**源文件采集检查**，它本身不等于 CDXML-OM 的应用验证证据。
3. 注册时只把实际 CDXML 路径写入 `tests/fixtures/chemdraw/manifest.json`；每个 `fixture.id` 全库唯一，每个源文件只保存一次。记录 SHA-256、实际应用/version/platform、来源创建者和日期、真实观察到的 feature、权利状态。对未知项用 `null`/`unknown`；只有在有权分享且许可依据清楚时才标为 permitted。

   当应用元数据 basis 为 `embedded-metadata` 时，验证器要求根节点 `CreationProgram` 与 `application + " " + application_version` 逐字相等。GUI build 记录在 `acquisition-notes.md`；不得修改 XML 来迎合 manifest。若真实来源情况无法由当前 schema/验证器表达，先保留采集记录，不要添加未支持字段或伪造值。

4. 更新并检查 manifest 派生索引，然后验证语料：

   ```bash
   uv run --no-sync python -m tools.chemdraw_corpus index
   uv run --no-sync python -m tools.chemdraw_corpus validate
   ```

5. 另行验证库生成的候选。先从已登记的 fixture 生成零编辑和受控编辑两个版本，再让 ChemDraw 分别另存、关闭并重开输出。默认在整个文档中查找有坐标的节点，包括组内节点。未找到时依次尝试独立文字、嵌入图片和对象颜色。可用 `--edit` 指定 `node-x`、`text`、`font`、`color` 或 `image-x`。没有合适的编辑对象时命令会报错。

   以下命令可复现 `mol1` 的候选文件。

   ```bash
   uv run --no-sync python -m tools.chemdraw_corpus prepare-candidates \
     --fixture mol1 --output-dir tests/fixtures/chemdraw/manual-evidence/mol1/candidates
   ```

   本例使用新的空输出目录；CLI 会创建目录，并拒绝覆盖已存在的候选或 sidecar 文件，除非指定 `--force`。为新文件替换为**已登记**的 ID 和新的输出目录；`<registered-fixture-id>` 是说明占位符，不是现存 fixture。CLI 输出 `<fixture-id>.zero-edit.cdxml`、`<fixture-id>.controlled-edit.cdxml` 和 `<fixture-id>.candidates.json`。保留 sidecar、两个候选输入，以及 ChemDraw 另存的两个输出文件，并在证据记录中分别引用对应文件和哈希。

6. 应用保存输出后，记录两个场景各自的 app/version/platform/date、source/input/output 哈希、执行操作、观察结果，以及有权限分享时的可选截图或其他 artifact。候选文件、截图和源文件的关闭重开都不能单独宣称库验证通过。按当前证据流程检查：

   ```bash
   uv run --no-sync python -m tools.chemdraw_corpus validate-evidence
   ```

   只有 `zero-edit-save-reopen` 和 `controlled-edit-save-reopen` 都有真实 ChemDraw 保存并重新打开的通过记录，才可将 fixture 标记为 `chemdraw-verified`。验证器校验路径、哈希和 CDXML 可解析性；它不观察 ChemDraw 执行，也不能把截图自动转化为应用证据。
