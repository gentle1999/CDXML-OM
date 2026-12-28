"""Stereo labels and geometries, bond orders and display overrides."""

from .model import Feature

_CROSSED = (
    "count(//s:g[@data-cdxml-id='14633']/s:line)=2 and "
    "//s:g[@data-cdxml-id='14633' and "
    "(s:line[1]/@y1 - s:line[2]/@y1) * (s:line[1]/@y2 - s:line[2]/@y2)<0]"
)
_BOTH_DASHED = "count(//s:g[count(s:line[@stroke-dasharray])=2])=6"
_BOTH_SOURCE = "count(//b[@Order='1.5' and @Display='Dash' and @Display2='Dash'])=6"
_HYDROGEN_DOTS = (
    "//s:g[@data-cdxml-id='10']/s:line[@stroke-linecap='round' and @stroke-width=1.2"
    " and number(substring-before(@stroke-dasharray, ' ')) < @stroke-width]"
)
_IONIC_SOURCE = "//b[@id='7' and @B='3' and @E='5' and @Order='ionic']"
_IONIC_STROKE = (
    "count(//s:line)=1 and //s:g[@data-cdxml-tag='b' and @data-cdxml-id='7' "
    "and @data-cdxml-order='ionic']/s:line[@x1 < @x2 and @y1 = @y2] and "
    "//s:text[.='+Na']/s:tspan[.='+' and @dy<0] and //s:text[.='Cl-']/s:tspan[.='-' and @dy<0]"
)
_THREE_CENTER_SOURCE = (
    "count(//b)=2 and count(//b[@Order='threecenter'])=2 and "
    "//b[@id='9' and @B='3' and @E='7'] and //b[@id='10' and @B='5' and @E='7'] and "
    "count(//n)=3 and //n[@id='3' and @Element='5'] and //n[@id='5' and @Element='5'] and "
    "//n[@id='7' and @Element='1'] and not(//n[@NodeType='MultiAttachment'])"
)
_THREE_CENTER_STROKES = (
    "count(//s:g[@data-cdxml-tag='b' and @data-cdxml-order='threecenter' and "
    "count(*)=1 and s:line])=2 and count(//s:line)=2 and not(//s:path) and "
    "//s:g[@data-cdxml-id='9']/s:line[@x1 < @x2 and @y1 > @y2] and "
    "//s:g[@data-cdxml-id='10']/s:line[@x1 > @x2 and @y1 > @y2] and "
    "count(//s:text[.='B'])=2 and //s:text[.='H']"
)

STEREO = (
    Feature(
        "stereo-wedge-bond",
        "Filled wedge",
        "实心楔形键",
        "//b[@id='14642' and @Display='WedgeBegin']",
        "//s:g[@data-cdxml-id='14642' and count(*)=1]/"
        "s:path[@fill='#000000' and contains(@d,' Z')]",
    ),
    Feature(
        "stereo-hash-bond",
        "Hashed wedge",
        "虚线楔形键",
        "//b[@id='14642' and @Display='WedgedHashBegin']",
        "//s:g[@data-cdxml-id='14642' and count(*)=5 and "
        "count(s:path[@fill='#000000' and contains(@d,' Z')])=5]",
    ),
    Feature(
        "stereo-rs-labels",
        "Stored (R) and (S) labels",
        "已保存的 (R) 与 (S) 标签",
        "count(//objecttag[@Name='stereo'])=2",
        "//s:text[.='(R)'] and //s:text[.='(S)']",
    ),
    Feature(
        "stereo-ez-double-bonds",
        "Stored (E) and (Z) labels",
        "双键的 (E) 与 (Z) 标签",
        "count(//b[@Order='2'])=2 and count(//objecttag[@Name='stereo'])=2",
        "//s:text[.='(E)'] and //s:text[.='(Z)']",
    ),
    Feature(
        "stereo-crossed-double-bond",
        "Crossed double bond, opposite sides",
        "异侧布局的交叉双键",
        "//b[@id='14633' and @Order='2' and @Display='Wavy'] and //n[@p='150 137.32']",
        _CROSSED,
    ),
    Feature(
        "stereo-enhanced-abs",
        "Absolute stereo label",
        "绝对立体标记 abs",
        "//n[@EnhancedStereoType='Absolute']",
        "//s:text[.='abs']",
    ),
    Feature(
        "stereo-enhanced-and",
        "Two &1 group labels",
        "两个 &1 立体组标签",
        "count(//n[@EnhancedStereoType='And' and @EnhancedStereoGroupNum='1'])=2",
        "count(//s:text[.='&1'])=2",
    ),
    Feature(
        "stereo-enhanced-or",
        "Two or1 group labels",
        "两个 or1 立体组标签",
        "count(//n[@EnhancedStereoType='Or' and @EnhancedStereoGroupNum='1'])=2",
        "count(//s:text[.='or1'])=2",
    ),
    Feature(
        "stereo-undefined-center",
        "Unspecified center without wedges",
        "未指定立体中心时保留普通键",
        "count(//b)=4 and not(//b[@Display])",
        "count(//s:g[@data-cdxml-tag='b' and count(s:line)=1])=4 and not(//s:path)",
    ),
)

BONDS = (
    Feature(
        "bond-single-double-triple",
        "One, two and three strokes",
        "单键、双键、三键的笔画数",
        "count(//b)=3 and //b[@Order='2'] and //b[@Order='3']",
        "count(//s:g[@data-cdxml-id='14633']/s:line)=1 and "
        "count(//s:g[@data-cdxml-id='14638']/s:line)=2 and "
        "count(//s:g[@data-cdxml-id='14643']/s:line)=3",
    ),
    Feature(
        "bond-aromatic",
        "Six aromatic bonds, both strokes dashed",
        "六条芳香键均为双虚线",
        _BOTH_SOURCE,
        _BOTH_DASHED,
    ),
    Feature(
        "bond-aromatic-inner",
        "Aromatic ring, inner dashes at bottom",
        "芳香环底边的内侧虚线",
        "count(//b[@Order='1.5' and not(@Display) and @Display2='Dash'])=6",
        "count(//s:g[s:line[1][not(@stroke-dasharray)] and s:line[2][@stroke-dasharray]])=6",
    ),
    Feature(
        "bond-aromatic-both",
        "Aromatic ring, both strokes at bottom",
        "芳香环底边的双虚线",
        _BOTH_SOURCE,
        _BOTH_DASHED,
    ),
    Feature(
        "bond-dative",
        "Dative bond with arrowhead",
        "带箭头的配位键",
        "//b[@id='14633' and @Order='dative']",
        "//s:g[@data-cdxml-id='14633' and s:line and s:path]",
    ),
    Feature(
        "bond-ionic",
        "Explicit ionic order, solid line between ion labels",
        "显式 ionic 键级，离子标签间为实线",
        _IONIC_SOURCE + " and not(//b[@Display])",
        _IONIC_STROKE + " and not(//s:line[@stroke-dasharray])",
    ),
    Feature(
        "bond-ionic-dashed",
        "Explicit ionic order with Dash, seven dashes",
        "显式 ionic 键级与 Dash，共七段",
        _IONIC_SOURCE + " and //b[@id='7' and @Display='Dash']",
        _IONIC_STROKE + " and //s:line[@stroke-dasharray]",
    ),
    Feature(
        "bond-hydrogen",
        "Hydrogen order with no display override, solid stroke",
        "未指定线型的 hydrogen 键级，画实线",
        "//b[@id='10' and @B='5' and @E='7' and @Order='hydrogen' "
        "and not(@Display) and not(@Display2)]",
        "//s:g[@data-cdxml-id='10' and @data-cdxml-order='hydrogen' and count(*)=1]"
        "/s:line[not(@stroke-dasharray) and @x1 < @x2 and @y1 = @y2] and "
        "//s:text[.='HO'] and //s:text[.='H'] and //s:text[.='OH2']/s:tspan[.='2' and @dy>0]",
    ),
    Feature(
        "bond-dotted-hydrogen",
        "DottedHydrogen display between fragments",
        "片段间的氢键点线样式",
        "//group/b[@id='10' and @Display='Dash' and @Display2='DottedHydrogen' and not(@Order)]",
        _HYDROGEN_DOTS,
    ),
    Feature(
        "bond-three-center",
        "Explicit threecenter, two solid B–H strokes",
        "显式 threecenter 键级，两条 B–H 实线",
        _THREE_CENTER_SOURCE + " and not(//b[@Display])",
        _THREE_CENTER_STROKES + " and not(//s:line[@stroke-dasharray])",
    ),
    Feature(
        "bond-three-center-dashed",
        "Explicit threecenter with Dash, four dashes per B–H stroke",
        "显式 threecenter 键级与 Dash，每条 B–H 键四段",
        _THREE_CENTER_SOURCE + " and count(//b[@Display='Dash'])=2",
        _THREE_CENTER_STROKES + " and count(//s:line[@stroke-dasharray])=2",
    ),
    Feature(
        "bond-multi-attachment",
        "Multi-attachment, both visible parts of B–B bond 39",
        "多中心连接点，B–B 键 39 的两处可见部分",
        "//n[@id='40' and @NodeType='MultiAttachment' and @Attachments='36 38'] "
        "and //b[@id='39' and @B='36' and @E='38' and @CrossingBonds='48'] "
        "and //b[@id='48' and @B='43' and @E='40' and @CrossingBonds='39'] "
        "and not(//b[@Order='threecenter'])",
        "//s:g[@data-cdxml-id='39' and @data-cdxml-tag='b']"
        "/s:path[@fill='#000000' and contains(@d, ' Z M ')] and "
        "//s:g[@data-cdxml-id='48']/s:line and not(//s:g[@data-cdxml-id='40']) and "
        "count(//s:text[.='B'])=2 and //s:text[.='H']",
    ),
    Feature(
        "bond-wavy",
        "Wavy single bond",
        "波浪单键",
        "//b[@id='14642' and @Display='Wavy' and not(@Order='2')]",
        "//s:g[@data-cdxml-id='14642']/s:path[contains(substring-after(@d,' C '),' C ')]",
    ),
    Feature(
        "bond-crossed",
        "Crossed double bond, same side",
        "同侧布局的交叉双键",
        "//b[@id='14633' and @Order='2' and @Display='Wavy'] and //n[@p='150 102.68']",
        _CROSSED,
    ),
)
