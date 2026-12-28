"""Molecular labels, topology and atom symbols."""

from .model import Feature

MOLECULES = (
    Feature(
        "mol-basic-linear",
        "Single bond ending at OH",
        "单键与末端 OH",
        "count(//b)=1 and //n[@Element='8']",
        "count(//s:line)=1 and //s:text[.='OH']",
    ),
    Feature(
        "mol-basic-branched",
        "Branched skeleton, 20 strokes",
        "支链骨架的 20 条键线",
        "count(//n)=21 and count(//b)=20",
        "count(//s:g[@data-cdxml-tag='b']/s:line)=20",
    ),
    Feature(
        "mol-salt-multi-fragment",
        "Na and Cl with separate + and −",
        "Na、Cl 与独立正负号",
        "count(//fragment)=2 and //graphic[@SymbolType='Plus'] and //graphic[@SymbolType='Minus']",
        "//s:text[.='Na'] and //s:text[.='Cl'] and count(//s:line)=3",
    ),
    Feature(
        "mol-formal-charge-zwitterion",
        "Circled + and − on a zwitterion",
        "两性离子的带圈正负号",
        "//n[@Charge='1'] and //n[@Charge='-1']",
        "count(//s:g[s:circle and s:line])=2 and count(//s:g[s:circle]/s:line)=3",
    ),
    Feature(
        "mol-isotope-13c",
        "Raised 13 and lowered 2 in ¹³CH₂",
        "¹³CH₂ 的上标与下标",
        "//n[@Isotope='13']",
        "//s:tspan[.='13' and @dy<0] and //s:tspan[.='2' and @dy>0]",
    ),
    Feature(
        "mol-hydrogen-modes",
        "Explicit H labels in the second ring",
        "第二个环上的显式氢标签",
        "count(//fragment)=2 and count(//n[@Element='1'])=12",
        "count(//s:text[.='H'])=12 and count(//s:line)=24",
    ),
    Feature(
        "mol-nickname-ethyl",
        "Et with its inner fragment suppressed",
        "显示 Et，隐藏内部片段",
        "//n[@NodeType='Nickname']/fragment//b",
        "//s:text[.='Et'] and count(//s:g[@data-cdxml-tag='b'])=9",
    ),
    Feature(
        "mol-organic-multi-fragment",
        "Three fragments, three double bonds",
        "三个片段与三条双键",
        "count(//fragment)=3 and count(//b)=20",
        "count(//s:g[@data-cdxml-tag='b'])=20 and count(//s:g[count(s:line)=2])=3",
    ),
    Feature(
        "mol-radical-methyl",
        "Methyl radical dot",
        "甲基自由基点",
        "//n[@Radical='Doublet']",
        "//s:text[.='C•']/s:tspan[.='•' and @dy<0 and @font-weight='bold'] "
        "and count(//s:g[@data-cdxml-tag='b']/s:line)=3",
    ),
    Feature(
        "mol-query-atom-element-list",
        "Element list and exclusion list",
        "元素包含和排除列表",
        "//n[@ElementList='7 8 16'] and //n[@ElementList='NOT 7 8 16']",
        "//s:text[.='[N,O,S]'] and //s:text[.='[NOT N,O,S]']",
    ),
    Feature(
        "mol-query-atom-wildcard",
        "X, M, CYC and A labels",
        "X、M、CYC、A 查询标签",
        "count(//n[@GenericNickname])=4",
        "//s:text[.='X'] and //s:text[.='M'] and //s:text[.='CYC'] and //s:text[.='A']",
    ),
    Feature(
        "mol-query-bond-order",
        "S/D query label",
        "单键或双键查询标签 S/D",
        "//b[@Order='1 2']/objecttag[@Name='query']",
        "//s:text[.='S/D']",
    ),
    Feature(
        "mol-coordinate-ring-system",
        "Fused ring skeleton, 11 bonds",
        "稠环骨架的 11 条键线",
        "count(//n[@p])=10 and count(//b)=11",
        "count(//s:g[@data-cdxml-tag='b']/s:line)=11",
    ),
)
