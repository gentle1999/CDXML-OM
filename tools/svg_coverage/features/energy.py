"""Local checks in the attributed Feng et al. energy diagrams."""

from .model import Feature

_FRAME = "//graphic[@id='63929' and @RectangleType='RoundEdge Dashed']"
_DASHED_RECT = (
    "//s:g[@data-cdxml-id='63929']/s:rect[@rx>0 and @stroke-dasharray and @stroke-dashoffset>0]"
)

ENERGY = (
    Feature(
        "energy-colored-area",
        "ColoredMolecularArea fill mask 104198",
        "ColoredMolecularArea 104198 填色轮廓",
        "//ColoredMolecularArea[@id='104198' and @BasisObjects]",
        "/s:svg/s:g[1][@data-cdxml-id='104198']/s:polygon[@fill='#ebebeb'] "
        "and count(//s:g[@data-cdxml-tag='ColoredMolecularArea']/s:polygon)=2",
        group="FigS27",
    ),
    Feature(
        "energy-double-dagger",
        "Transition-state ‡ 81927",
        "过渡态双剑号 ‡ 81927",
        "//graphic[@id='81927' and @SymbolType='DoubleDagger']",
        "count(//s:g[@data-cdxml-id='81927']/s:line)=3",
        group="FigS27",
    ),
    Feature(
        "energy-arc",
        "Arc direction of arrow 104219",
        "弧形箭头 104219 的方向",
        "//arrow[@id='104219' and @AngularSize]",
        "//s:g[@data-cdxml-id='104219']/s:path[contains(@d,' A ') and contains(@d,' 0 0 1 ')]",
        group="FigS27",
    ),
    Feature(
        "energy-superseded",
        "Arrow 104212 replaces graphic 104137",
        "箭头 104212 替代旧图形 104137",
        "//graphic[@id='104137' and @SupersededBy='104212'] and //arrow[@id='104212']",
        "not(//s:g[@data-cdxml-id='104137']) and count(//s:g[@data-cdxml-id='104212'])=1",
        group="FigS27",
    ),
    Feature(
        "energy-ring-spacing",
        "Inner double-bond stroke 3112, 2.43 pt offset",
        "环内双键 3112 的 2.43 点间距",
        "//b[@id='3112' and @Order='2' and @BondCircularOrdering]",
        "//s:g[@data-cdxml-id='3112' and round(100 * (s:line[2]/@y1 - s:line[1]/@y1))=243]",
        group="FigS27",
    ),
    Feature(
        "energy-dashed-bond",
        "Three dashes on bond 81807 ending at Li",
        "通向 Li 的键 81807 分成三段虚线",
        "//b[@id='81807' and @Display='Dash' and @E='81747'] and //n[@id='81747' and @Element='3']",
        "//s:g[@data-cdxml-id='81807']/s:line[@stroke-dasharray]",
        group="FigS27",
    ),
    Feature(
        "energy-crossing",
        "Blue path 82027 breaks under red 82173",
        "蓝线 82027 在红线 82173 下方断开",
        "//b[@id='82027' and @CrossingBonds='82173']",
        "//s:g[@data-cdxml-id='82027' and count(*)=1]/s:path[@fill='#0000ff' "
        "and contains(@d,'Z M ') and not(contains(substring-after(@d,'Z M '),'Z M '))] and "
        "count(//s:g[@data-cdxml-id='82173']/s:line[@stroke='#ff0000'])=1",
        group="FigS31",
    ),
    Feature(
        "energy-dashed-crossing",
        "Dashed bond 85948 under bold double bond 85952",
        "虚线键 85948 从粗双键 85952 下方穿过",
        "//b[@id='85948' and @Display='Dash' and @CrossingBonds='85952'] and "
        "//b[@id='85952' and @Display='Bold' and @Order='2']",
        "//s:g[@data-cdxml-id='85948' and count(s:line)=2 and s:line[2]/@stroke-dashoffset>0 "
        "and s:line[1]/@stroke-dasharray=s:line[2]/@stroke-dasharray]",
        group="FigS31",
    ),
    Feature(
        "energy-conjugation",
        "Conjugated ring, inner stroke 86797",
        "共轭环双键 86797 的内侧笔画",
        "//b[@id='86797' and @Order='2' and @BondCircularOrdering]",
        "//s:g[@data-cdxml-id='86797' and s:line[2]/@y1 < s:line[1]/@y1]",
        group="FigS31",
    ),
    Feature(
        "energy-dashed-frame",
        "Dashed rounded frame 63929, lower edge",
        "虚线圆角框 63929 的底边",
        _FRAME,
        _DASHED_RECT,
        group="FigS31",
    ),
    Feature(
        "energy-dashed-frame-side",
        "Dashed rounded frame 63929, left edge",
        "虚线圆角框 63929 的左边",
        _FRAME,
        _DASHED_RECT,
        group="FigS31",
    ),
    Feature(
        "energy-dashed-frame-right",
        "Dashed rounded frame 63929, right edge",
        "虚线圆角框 63929 的右边",
        _FRAME,
        _DASHED_RECT,
        group="FigS31",
    ),
    Feature(
        "energy-dashed-frame-top",
        "Dashed rounded frame 63929, upper edge",
        "虚线圆角框 63929 的顶边",
        _FRAME,
        _DASHED_RECT,
        group="FigS31",
    ),
    Feature(
        "energy-labels",
        "ΔG, kcal/mol and Greek labels",
        "ΔG、kcal/mol 与希腊字母",
        "//s[.='G'] and //s[contains(.,'kcal/mol')]",
        "contains(.,'ΔG') and contains(.,'kcal/mol') and "
        "contains(.,'α') and contains(.,'β') and contains(.,'γ')",
        group="FigS31",
    ),
)
