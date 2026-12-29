"""Use the public canvas API for the explanatory figures as well as the chemistry."""

from cdxml_om.canvas import Canvas, StyleSheet

INK = "#172F49"
TEAL = "#006B6A"
MUTED = "#45627A"
LINE = "#577789"
PAPER = "#EFF4F8"
MINT = "#E1F3EF"
WARM = "#FBEDDF"
RUST = "#934621"
CENTERS = (90, 260, 430, 600)


class Diagram:
    """One page of labeled objects, in points. Labels use English | Chinese."""

    def __init__(self, zh: bool, height: int = 106):
        self.zh = zh
        self.board = Canvas(
            unit="pt", stylesheet=StyleSheet(line_width=1.2, foreground=INK, caption_size=12)
        )
        self.page = self.board.add_page(width=690, height=height)

    def label(self, x, y, text, *, size=12, color=INK, bold=False, align="center"):
        local = text.split("|")[-1 if self.zh else 0]
        self.page.text(local, at=(x, y), size=size, color=color, bold=bold, align=align)

    def stage(self, x, y, title, detail, fill=PAPER):
        self.page.rectangle(at=(x - 72, y - 27), size=(144, 54), filled=True, color=fill)
        self.label(x, y - 3, title, bold=True, size=13.5)
        self.label(x, y + 15, detail, size=11.5, color=RUST if fill == WARM else TEAL)

    def arrow(self, start, end, color=LINE):
        self.page.arrow(start, end, color=color)

    def row(self, stages, *, y=53, reverse=False):
        for i, (x, stage) in enumerate(zip(CENTERS, stages, strict=True)):
            self.stage(x, y, *stage)
            if i:
                self.arrow((x - 94, y - 6 * reverse), (x - 76, y - 6 * reverse))
                if reverse:
                    self.arrow((x - 76, y + 6), (x - 94, y + 6), TEAL)

    def svg(self):
        return self.board.to_svg(strict=True)


def architecture(zh: bool) -> str:
    sheet = Diagram(zh, 189)
    sheet.label(18, 20, "Open a drawing   →|打开已有文档   →", color=MUTED, bold=True, align="left")
    sheet.label(
        672,
        20,
        "←   Project edits and save|←   映射编辑并保存",
        color=TEAL,
        bold=True,
        align="right",
    )
    sheet.row(
        [
            ("CDXML", "File bytes|文件字节"),
            ("XML", "Tree and extensions|原树与扩展"),
            ("Typed OM|类型化 OM", "Fields and references|字段和引用", MINT),
            ("Canvas|逻辑画布", "Controls and groups|控制量与组合", MINT),
        ],
        y=61,
        reverse=True,
    )
    sheet.arrow((430, 93), (430, 116))
    sheet.stage(430, 147, "Geometry|页面几何", "Resolved page|已求解的页面")
    sheet.arrow((506, 147), (524, 147))
    sheet.stage(600, 147, "SVG", "One page|单页矢量图", MINT)
    sheet.label(18, 142, "Render the solved revision|从已求解的版本渲染", bold=True, align="left")
    sheet.label(
        18,
        161,
        "Use the same page for layout and SVG.|布局和 SVG 共用同一份页面几何。",
        color=MUTED,
        align="left",
    )
    return sheet.svg()


def transaction(zh: bool) -> str:
    sheet = Diagram(zh, 172)
    sheet.stage(90, 86, "Begin|开始事务", "x = 60 mm")
    sheet.stage(260, 86, "translate(5, 0)", "x = 65 mm")
    sheet.stage(430, 86, "tx.flush()", "Private preview|事务内预览", MINT)
    sheet.arrow((166, 86), (184, 86))
    sheet.arrow((336, 86), (354, 86))
    sheet.stage(600, 48, "Commit|提交", "x = 65 mm", MINT)
    sheet.stage(600, 124, "Rollback|回滚", "x = 60 mm", WARM)
    sheet.arrow((505, 76), (524, 55), TEAL)
    sheet.arrow((505, 96), (524, 117), RUST)
    return sheet.svg()


def geometry(zh: bool) -> str:
    sheet = Diagram(zh, 244)
    sheet.label(20, 27, "1   Translate|1   平移", bold=True, align="left", color=TEAL)
    sheet.label(250, 27, "2   Rotate + scale|2   旋转与缩放", bold=True, align="left", color=TEAL)
    sheet.label(477, 27, "3   Extend the arrow|3   延长箭头", bold=True, align="left", color=TEAL)
    page = sheet.page
    for x in (230, 457):
        page.line((x, 14), (x, 230), color="#D4E1EB")
    for i, x in enumerate((43, 283, 509)):
        y = 62
        page.line((x, y), (x + 30, y) if i == 0 else (x, y + 45))
        page.rectangle(at=(x - 3, y - 3), size=(6, 6), filled=True, color=TEAL)
        if i == 0:
            sheet.arrow((x + 60, y), (x + 90, y))
            sheet.label(x, y + 23, "(15, 30)", color=TEAL)
            sheet.arrow((x, 132), (x + 55, 132), MUTED)
            sheet.arrow((x, 132), (x, 187), MUTED)
            sheet.label(x + 70, 136, "+x", color=MUTED)
            sheet.label(x, 203, "+y", color=MUTED)
            sheet.label(122, 162, "pt", color=MUTED)
            continue
        height = 135 if i == 1 else 150
        sheet.arrow((x, y + 90), (x, y + height))
        sheet.label(x + 14, y + 4, "(15, 30)", color=TEAL, align="left")
        sheet.label(x + 14, y + height + 4, f"(15, {30 + height})", align="left")
        sheet.label(x + 14, y + 49, "(15, 75)", align="left", color=MUTED)
        sheet.label(x + 14, y + 94, "(15, 120)", align="left", color=MUTED)
        if i == 1:
            sheet.label(x + 107, y + 26, "90°   ×1.5", color=TEAL, bold=True)
        else:
            sheet.label(x + 107, y + 121, "+15 pt", color=TEAL, bold=True)
    return sheet.svg()


def id_scopes(zh: bool) -> str:
    sheet = Diagram(zh, 175)
    sheet.row(
        [
            ("Bond|化学键", '<b B="6" … />'),
            ("Begin atom|起点原子", "B = 6"),
            ("Document|文档", "Object registry|对象注册表", MINT),
            ("Node|原子节点", '<n id="6" … />', MINT),
        ],
        y=50,
    )
    sheet.row(
        [
            ("Text run|文本段", '<s font="6">…</s>'),
            ("Font number|字体编号", "font = 6"),
            ("FontTable|字体表", "Table lookup|表内查找", WARM),
            ("Font|字体", '<font id="6" … />', WARM),
        ],
        y=125,
    )
    return sheet.svg()


WORKFLOWS = {
    "milestones": [
        ("M2 · Editing|M2 · 逻辑编辑", "Select and modify|选择、修改与回滚", MINT),
        ("M3 · Components|M3 · 组件组合", "Nest and reuse|嵌套、复用与定制"),
        ("M4 · Layout|M4 · 自动排版", "Objects to pages|从局部到整页"),
        ("M5 · Plotting|M5 · 数据绘图", "Data to editable plots|从数据到可编辑图"),
    ],
    "metadata": [
        ("Bond|键对象", "objects/bond.py"),
        ("Display|键的显示样式", "properties/bond.py"),
        ("cite(…)", "provenance.py", MINT),
        ("Source URI|来源 URI", "sources.py", MINT),
    ],
    "schema": [
        ("Sources|规范来源", "DTD · SDK · CDXML"),
        ("Candidates|候选记录", "schema_importer"),
        ("Review|人工审查", "schema/canonical", MINT),
        ("Compile|编译模型", "Python · _generated", MINT),
    ],
    "release": [
        ("Tag|版本标签", "v + PEP 440"),
        ("Verify and build|验证与构建", "Wheel + sdist"),
        ("PyPI", "Verified archives|已验证的发行包", MINT),
        ("GitHub Release", "Same files|同一组文件", MINT),
    ],
    "field": [
        ("XML", '<n id="6" p="137 276"/>'),
        ("fragment.nodes", "Node · id = 6"),
        ("node.position", "Point2D(137, 276)", MINT),
        ("node.position =", "(140, 276)", MINT),
    ],
    "evidence": [
        ("Inventory|清单", "DTD + SDK"),
        ("Typed fields|类型化字段", "Models + codecs|模型与编解码"),
        ("Test cases|测试用例", "pytest + JUnit"),
        ("Reload|重新读取", "Round trip|核对往返结果", MINT),
    ],
    "layout": [
        ("Move the peak|移动能级", "translate(5, 0)"),
        ("Dependents|受影响对象", "Label + two paths|标注和两侧连线"),
        ("Layout|布局求解", "Native coordinates|具体字段坐标", MINT),
        ("Drawing|布局快照", "CDXML + SVG", MINT),
    ],
}


def illustrations():
    for zh in (False, True):
        folder = "guide/zh" if zh else "guide/en"
        for name, recipe in (
            ("architecture", architecture),
            ("id-scopes", id_scopes),
            ("transaction", transaction),
            ("geometry", geometry),
        ):
            yield f"{folder}/{name}", recipe(zh)
        for name, stages in WORKFLOWS.items():
            sheet = Diagram(zh)
            sheet.row(stages)
            yield f"{folder}/{name}", sheet.svg()
