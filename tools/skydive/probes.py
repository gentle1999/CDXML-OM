"""Small typed edits for the E–H ChemDraw save/reopen exercises."""

from __future__ import annotations

from collections.abc import Iterator

from lxml import etree

from cdxml_om import (
    BondDisplay,
    BondOrder,
    BoundingBox,
    CDXMLDocument,
    Fragment,
    GraphicType,
    Group,
    Page,
    Point2D,
    SymbolType,
)
from tools.build_visual_samples import (
    add_arrow,
    add_atom,
    add_page_text,
    styled_page,
    validated_bytes,
)

BOUNDS = BoundingBox(60, 150, 560, 390)
VENDOR = "urn:cdxml-om:skydive:retention"


def _pair(parent: Page | Group, x: float, y: float, end: str = "C") -> Fragment:
    fragment = parent.fragments.create()
    a = add_atom(fragment, 6, x, y, "C")
    b = add_atom(fragment, {"C": 6, "O": 8, "N": 7}[end], x + 30, y, end)
    fragment.bonds.create(begin=a, end=b, order=BondOrder.SINGLE)
    return fragment


def _molecule(page: Page, case: int) -> str:
    fragment = _pair(page, 225, 260)
    a, b = fragment.nodes
    bond = fragment.bonds[0]
    label = b.texts[0].runs[0]
    elements = ((7, "N"), (8, "O"), (9, "F"), (17, "Cl"), (35, "Br"))
    if case <= 5:
        b.element, label.content = elements[case - 1]
        return f"右端碳改成 {label.content}，检查元素标签和单键。"
    if case == 6:
        b.element, b.charge, b.num_hydrogens, label.content = 7, 1, 3, "NH3+"
        return "末端为带一个正电荷的氮，检查 NH3+ 和相连的碳。"
    if case == 7:
        b.element, b.charge, b.num_hydrogens, label.content = 8, -1, 0, "O-"
        return "末端为带一个负电荷的氧，检查负号和单键。"
    if case == 8:
        fragment.bonds.remove(bond)
        fragment.nodes.remove(b)
        a.element, a.charge, a.texts[0].runs[0].content = 11, 1, "Na+"
        chloride = add_atom(page.fragments.create(), 17, 300, 260, "Cl-")
        chloride.charge = -1
        return "检查 Na+ 和 Cl- 两个独立离子，二者间没有键。"
    if case <= 11:
        number, symbol, mass = ((6, "C", 13), (7, "N", 15), (8, "O", 18))[case - 9]
        b.element, b.isotope, label.content = number, mass, str(mass)
        label.face = 64
        b.texts[0].runs.create(content=symbol, font_id=3, size=10, color=3)
        return f"右端原子是 {mass}{symbol}，检查质量数、上标和单键。"
    if case <= 13:
        bond.order = BondOrder.DOUBLE if case == 12 else BondOrder.TRIPLE
        return "检查双键 C=C 的两条线。" if case == 12 else "检查三键 C≡C 的三条线。"
    if case <= 18:
        display, description = (
            (BondDisplay.WEDGE_BEGIN, "实楔键，左窄右宽"),
            (BondDisplay.WEDGED_HASH_BEGIN, "虚楔键，左窄右宽"),
            (BondDisplay.WAVY, "波浪键"),
            (BondDisplay.DASH, "虚线键"),
            (BondDisplay.BOLD, "粗线键"),
        )[case - 14]
        bond.display = display
        return f"检查两个碳之间的{description}。只记录显示效果。"
    c = add_atom(fragment, 6, 270, 234, "C")
    fragment.bonds.create(begin=b, end=c)
    if case == 19:
        branch = add_atom(fragment, 8, 270, 286, "O")
        fragment.bonds.create(begin=b, end=branch)
        return "检查中间碳的三个相邻节点，右下为氧。"
    d = add_atom(fragment, 6, 240, 234, "C")
    fragment.bonds.create(begin=c, end=d)
    fragment.bonds.create(begin=d, end=a)
    return "检查四个碳组成的闭环，左侧闭合键应存在。"


def _appearance(page: Page, case: int) -> str:
    if case <= 4:
        face, description = ((1, "粗体"), (2, "斜体"), (4, "下划线"), (3, "粗斜体"))[case - 1]
        text = add_page_text(page, "Regular  ", 180, 260, size=16)
        text.runs.create(content="Sample", font_id=3, size=16, face=face, color=3)
        return f"同一行中 Regular 为常规体，Sample 为{description}。"
    if case in (5, 6):
        text = add_page_text(page, "H" if case == 5 else "Ca", 215, 260, size=16)
        if case == 5:
            text.runs.create(content="2", font_id=3, size=16, face=32, color=3)
            text.runs.create(content="O", font_id=3, size=16, color=3)
            return "检查 H₂O 的下标 2，末尾 O 应回到基线。"
        text.runs.create(content="2+", font_id=3, size=16, face=64, color=3)
        return "检查 Ca 的右上角有上标 2+。"
    if case == 7:
        text = add_page_text(page, "Arial  ", 170, 260, size=16)
        text.runs.create(content="Times New Roman", font_id=4, size=16, color=3)
        return "检查同一行中的 Arial 和 Times New Roman 两款字体。"
    if case == 8:
        text = add_page_text(page, "Small  ", 175, 260, size=9)
        text.runs.create(content="Large", font_id=3, size=24, color=3)
        return "检查 9 pt 的 Small 和 24 pt 的 Large 的字号差。"
    if case == 9:
        text = add_page_text(page, "Red  ", 175, 260, size=14)
        text.runs[0].color = 4
        text.runs.create(content="Green  ", font_id=3, size=14, color=6)
        text.runs.create(content="Blue", font_id=3, size=14, color=8)
        return "检查 Red、Green、Blue 依次为红、绿、蓝。"
    if case == 10:
        fragment = _pair(page, 215, 260, "O")
        fragment.bonds[0].color = 8
        fragment.nodes[1].color = 4
        fragment.nodes[1].texts[0].runs[0].color = 4
        return "检查蓝色键、黑色 C 和红色 O 的配色。"
    if case <= 13:
        kind, description = (
            (GraphicType.RECTANGLE, "矩形"),
            (GraphicType.OVAL, "椭圆"),
            (GraphicType.LINE, "斜线"),
        )[case - 11]
        page.graphics.create(graphic_type=kind, bounding_box=BoundingBox(185, 225, 345, 295))
        return f"检查单个{description}的边界与比例。"
    if case == 14:
        add_arrow(page, 175, 335, 255).color = 8
        return "检查蓝色水平箭头，箭头应朝右且填充完整。"
    page.graphics.create(
        graphic_type=GraphicType.RECTANGLE, bounding_box=BoundingBox(155, 215, 375, 300), color=4
    )
    add_page_text(page, "Frame & Label", 207, 260, size=14, z=3)
    return "检查红色边框完整包围黑色 Frame & Label，注意 & 字符。"


def _reaction(page: Page, case: int) -> str:
    left = _pair(page, 100, 260)
    right = _pair(page, 325, 260)
    right.bonds[0].order = BondOrder.DOUBLE
    scheme = page.reaction_schemes.create()
    step = scheme.reaction_steps.create()
    step.reactants, step.products = (left,), (right,)
    step.arrows = (add_arrow(page, 202, 280, 260),)
    if case == 1:
        return "单步反应从 C–C 指向 C=C，检查左右结构和箭头。"
    if case == 2:
        step.reactants = (left, _pair(page, 100, 320, "N"))
        step.products = (right, _pair(page, 325, 320, "O"))
        return "两列各有两个片段，下方左侧 C–N，右侧 C–O。"
    if case == 3:
        step.reactants = (left, _pair(page, 100, 320, "O"))
        plus = page.graphics.create(
            graphic_type=GraphicType.SYMBOL,
            symbol_type=SymbolType.PLUS,
            bounding_box=BoundingBox(109, 284, 121, 296),
        )
        step.reaction_step_plusses = (plus,)
        return "检查左侧两个反应物之间的加号和反应箭头。"
    if case == 4:
        step.reaction_step_objects_above_arrow = (add_page_text(page, "heat", 228, 235),)
        step.reaction_step_objects_below_arrow = (add_page_text(page, "1 h", 230, 285),)
        return "检查反应箭头上方的 heat 和下方的 1 h。"
    if case == 5:
        step.reaction_step_atom_map = (left.nodes[0], right.nodes[0], left.nodes[1], right.nodes[1])
        return "检查单键到双键的两对碳。记录是否显示映射，映射引用留待 XML 核对。"
    final = _pair(page, 475, 260)
    final.bonds[0].order = BondOrder.TRIPLE
    second = scheme.reaction_steps.create()
    second.reactants, second.products = (right,), (final,)
    second.arrows = (add_arrow(page, 383, 450, 260),)
    return "检查两步反应和两个箭头，中间 C=C 被前后两步共用。"


def _layout(document: CDXMLDocument, page: Page, case: int) -> str:
    if case <= 6:
        return _reaction(page, case)
    if case in (7, 8):
        _pair(page, 100, 260)
        _pair(page, 230, 260, "O")
        if case == 7:
            return "同页有两个独立片段 C–C 和 C–O，二者不相连。"
        _pair(page, 360, 260, "N")
        return "同页从左至右为 C–C、C–O、C–N 三个片段。"
    if case <= 12:
        outer = page.groups.create()
        _pair(outer, 150, 260, "O")
        if case == 9:
            _pair(outer, 240, 260)
            return "检查单组内的两个结构。若可观察，记录能否整体选中。"
        if case == 10:
            _pair(outer.groups.create(), 240, 260, "N")
            return "检查外组 C–O 和内组 C–N，嵌套层级留待 XML 核对。"
        if case == 11:
            _pair(page.groups.create(), 300, 260, "N")
            return "检查左右两个独立组，各含一个结构。"
        outer.texts.create(position=Point2D(140, 220)).runs.create(
            content="In group", font_id=3, size=12, color=3
        )
        add_page_text(page, "Outside", 350, 220)
        return "检查组内 In group 与 C–O，右侧 Outside 应在组外。"
    count = 3 if case == 14 else 2
    for i in range(count):
        target = (
            page
            if not i
            else document.pages.create(bounding_box=BOUNDS, width_pages=1, height_pages=1)
        )
        text = add_page_text(target, f"Page {i + 1}", 190, 215, size=14)
        fragment = _pair(target, 195, 260, ("C", "O", "N")[i])
        if case == 15:
            text.runs[0].font_id, text.runs[0].color = 4, 4
            fragment.bonds[0].color = 8
    if case == 15:
        return "逐页检查两页共用的红色 Times New Roman 页签和蓝色键。"
    return f"逐页检查 {count} 页的页码和不同分子，记录有无合并或丢页。"


def _extension(document: CDXMLDocument, page: Page, case: int) -> str:
    fragment = _pair(page, 220, 260, "O")
    marker = f"retain-H{case:02}"
    if case <= 5:
        parent, description = (
            (document.root, "文档根"),
            (page, "页面"),
            (fragment, "片段"),
            (fragment.nodes[1], "氧节点"),
            (fragment.bonds[0], "键"),
        )[case - 1]
        parent.raw_element.set("VendorProbe", marker)
        detail = f"{description}未知属性"
    elif case == 6:
        fragment.nodes[0].raw_element.set(f"{{{VENDOR}}}trace", marker)
        detail = "带命名空间的碳节点属性"
    elif case == 7:
        child = etree.SubElement(page.raw_element, f"{{{VENDOR}}}note")
        child.text = marker
        detail = "带命名空间的页面子元素"
    elif case == 8:
        child = etree.SubElement(fragment.raw_element, f"{{{VENDOR}}}data")
        child.text = "左 & "
        etree.SubElement(child, f"{{{VENDOR}}}part", key=marker).tail = " 右"
        detail = "中文和转义字符混排的嵌套扩展"
    elif case == 9:
        page.raw_element.append(etree.Comment(marker))
        detail = "页面内 XML 注释"
    else:
        page.raw_element.append(etree.ProcessingInstruction("probe", marker))
        detail = "页面内 XML 处理指令"
    return f"{detail}。检查 C–O 结构和弹窗，扩展内容是否保留由 XML 比对确定。"


def probes() -> Iterator[tuple[str, str, bytes]]:
    """Yield the task id, operator's checkpoint and generated input."""
    for group, total in (("E", 20), ("F", 15), ("G", 15), ("H", 10)):
        for i in range(1, total + 1):
            key = f"{group}{i:02}"
            doc, page = styled_page(BOUNDS)
            doc.auto_layout = False  # Keep the archived application probes byte-identical.
            if group == "E":
                note = _molecule(page, i)
            elif group == "F":
                note = _appearance(page, i)
            elif group == "G":
                note = _layout(doc, page, i)
            else:
                note = _extension(doc, page, i)
            yield key, note, validated_bytes(doc, key)
