"""Page layout, document graphics, resources and specialist objects."""

from .model import Feature

DOCUMENTS = (
    Feature(
        "document-multiple-pages",
        "One logical page spanning three sheets",
        "一页跨三张打印纸",
        "count(//page)=1 and //page[@WidthPages='3']",
        "//s:text[.='Page 2'] and //s:ellipse[@cx='1200'] and count(//s:line)=6",
    ),
    Feature(
        "document-nested-groups",
        "Nested group and upper frame edge",
        "嵌套分组与外框上边缘",
        "//group/group and //graphic[@GraphicType='Rectangle']",
        "//s:text[.='Inner'] and //s:rect and count(//s:line)=3",
    ),
    Feature(
        "document-rich-text-runs",
        "Subscript and bold italic run",
        "下标与粗斜体文字",
        "//t[s[@face='32'] and s[@face='3']]",
        "//s:tspan[.='2' and @dy>0] and //s:tspan[@font-weight='bold' and @font-style='italic']",
    ),
    Feature(
        "document-font-table",
        "Arial to Times New Roman",
        "首段从 Arial 改为 Times New Roman",
        "//font[@name='Arial'] and //font[@name='Times New Roman']",
        "//s:tspan[.='Alpha'] and //s:tspan[.='Beta' and starts-with(@font-family,'Times')]",
    ),
    Feature(
        "document-color-table",
        "Blue bond changed to red",
        "蓝键改成红键",
        "//colortable and //b[@id='14633' and @color]",
        "//s:g[@data-cdxml-id='14633']/s:line[@stroke]",
    ),
    Feature(
        "document-graphics",
        "Rectangle beside an ellipse",
        "矩形与椭圆，检查矩形边框",
        "//graphic[@GraphicType='Rectangle'] and //graphic[@GraphicType='Oval']",
        "//s:g[@data-cdxml-id='14629']/s:rect and //s:g[@data-cdxml-id='14630']/s:ellipse",
    ),
    Feature(
        "document-curves",
        "Two multi-segment cubic paths",
        "两条多段三次贝塞尔曲线",
        "count(//curve[@CurvePoints])=2",
        "count(//s:path[contains(substring-after(@d,' C '),' C ')])=2",
    ),
    Feature(
        "document-tables",
        "2×2 table with local A–D labels, checking D",
        "2×2 表格各自定位 A–D，检查右下角 D",
        "//table[count(page[@BoundsInParent])=4]/page[@id='57']//t[@id='49']",
        "count(//s:g[@data-cdxml-tag='page' and @transform]/s:svg[@overflow='hidden'])=4 "
        "and //s:text[.='A'] and //s:text[.='B'] and //s:text[.='C'] and "
        "//s:g[@data-cdxml-id='57']//s:text[.='D']",
    ),
    Feature(
        "document-table-grid",
        "Shared table edges at the central junction",
        "表格中心交点与共用边",
        "//table[count(page)=4]",
        "count(//s:g[@data-cdxml-tag='table']/s:line)=12 and "
        "count(//s:g[@data-cdxml-tag='page']/s:rect[@fill='#ffffff'])=4",
        group="document-tables",
    ),
    Feature(
        "document-annotations",
        "Ring without printing annotation metadata",
        "六元环不显示注释元数据",
        "//annotation[@Content='Ring A']",
        "count(//s:line)=6 and not(//s:text)",
    ),
    Feature(
        "document-object-tags",
        "Rings without printing string tags",
        "两个环不显示字符串标签",
        "count(//objecttag[@TagType='String'])=2",
        "count(//s:line)=9 and not(//s:text)",
    ),
    Feature(
        "document-embedded-image",
        "Embedded PNG moved by 1 pt",
        "嵌入 PNG 右移 1 点",
        "//embeddedobject[@PNG]",
        "//s:image[starts-with(@href,'data:image/png;base64,')]",
    ),
    Feature(
        "document-rotated-text",
        "30° text beside horizontal text",
        "30° 旋转文字与水平文字",
        "//t[@RotationAngle='1966080']",
        "//s:g[starts-with(@transform,'rotate(30 ')] and //s:text[.='Level']",
    ),
    Feature(
        "document-crossing-bonds",
        "Gap in lower bond at crossing",
        "交点下方的键线断开",
        "//b[@id='14633' and @CrossingBonds='14638']",
        "//s:g[@data-cdxml-id='14633' and ((count(*)=2 and count(s:line)=2) or "
        "(count(*)=1 and s:path[@fill='#000000' and contains(@d,'Z M ') and "
        "not(contains(substring-after(@d,'Z M '),'Z M '))]))] and "
        "count(//s:g[@data-cdxml-id='14638']/s:line)=1",
    ),
    Feature(
        "document-molecule-reaction-integration",
        "Reaction and upper frame edge",
        "反应组合图与外框上边缘",
        "//step and //graphic[@GraphicType='Rectangle'] and //fragment",
        "//s:rect and //s:g[@data-cdxml-tag='arrow'] and //s:text[.='A']",
    ),
    Feature(
        "document-multipage-resource-references",
        "Red labels and blue bonds across two sheets",
        "一页跨两张纸，复用红色标签和蓝键",
        "//page[@WidthPages='2'] and count(//b[@color='8'])=9 and "
        "//s[@color='4' and .='Ring 3'] and //s[@color='4' and .='Ring 6']",
        "//s:tspan[@fill='#ff0000' and .='Ring 3'] and //s:tspan[@fill='#ff0000' and .='Ring 6'] "
        "and count(//s:line[@stroke='#0000ff'])=9",
    ),
)

ADVANCED = (
    Feature(
        "advanced-polymer-brackets",
        "SRU bracket pair and n",
        "SRU 重复单元的两侧括号与 n",
        "//bracketedgroup[@BracketUsage='SRU' and @SRULabel='n']",
        "count(//s:g[@data-cdxml-tag='graphic']/s:path)=2 and //s:text[.='n']",
    ),
    Feature(
        "advanced-tlc-plate",
        "Two TLC lanes, spot heights and Rf labels",
        "TLC 板两条泳道的斑点高度与 Rf 标注",
        "//tlcplate[count(tlclane/tlcspot[@ShowRf='yes'])=2]",
        "//s:g[@data-cdxml-tag='tlcplate']/s:polygon and "
        "count(//s:g[@data-cdxml-tag='tlclane']/s:g/s:ellipse)=2 and "
        "//s:text[.='Rf = 0.59'] and //s:text[.='Rf = 0.15']",
    ),
    Feature(
        "advanced-spectrum",
        "Four equally spaced samples in the SDK spectrum probe",
        "SDK 光谱探针的四个等间距采样点",
        "//spectrum[@XSpacing=1 and normalize-space(text())='400 0.2 500 0.5']",
        "//s:g[@data-cdxml-tag='spectrum' and s:rect and count(s:line)=8 and "
        "s:text[.='0'] and s:text[.='3'] and "
        "s:path[string-length(@d) - string-length(translate(@d,'L',''))=3]]",
    ),
    Feature(
        "advanced-bio-shape-pathway",
        "Single-substrate enzyme beside a pathway arrow",
        "通路箭头左侧的单底物酶轮廓",
        "//bioshape[@id='36' and @BioShapeType='1SubstrateEnzyme'] and //arrow[@id='43']",
        "//s:g[@data-cdxml-id='36']/s:path[contains(@d,' C ')] and "
        "//s:g[@data-cdxml-tag='arrow' and @data-cdxml-id='43']/s:path",
    ),
    Feature(
        "advanced-bio-receptor",
        "Receptor at the tip of the pathway arrow",
        "通路箭头右侧的受体轮廓",
        "//bioshape[@id='37' and @BioShapeType='Receptor' and @NeckWidth='25']",
        "//s:g[@data-cdxml-tag='bioshape' and @data-cdxml-id='37']/s:path[contains(@d,' C ')]",
        group="advanced-bio-shape-pathway",
    ),
    Feature(
        "advanced-plasmid-map",
        "Plasmid ring with a 54° hollow region arrow",
        "质粒圆环与 54° 空心区段箭头",
        "//plasmidmap/plasmidregion[@RegionStart='250000' and @RegionEnd='400000']",
        "//s:g[@data-cdxml-tag='plasmidmap']//s:circle and "
        "//s:g[@data-cdxml-tag='plasmidregion']/s:path[contains(substring-after(@d,' C '),' C ') "
        "and contains(@d,' Z')] "
        "and //s:text[.='Region R1'] and //s:text[.='1000000 bp']",
    ),
    Feature(
        "advanced-plasmid-marker",
        "M1 marker and leader at the top of the ring",
        "圆环上方的 M1 标记与引线",
        "//plasmidmap/plasmidmarker[@Value='10000']/arrow[@id='48']",
        "//s:g[@data-cdxml-tag='plasmidmarker' and .//s:text[.='M1']]"
        "/s:g[@data-cdxml-id='48']/s:line[@y1 > @y2]",
        group="advanced-plasmid-map",
    ),
)
