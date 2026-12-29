"""Pair adjustments for native caption advances, in 1/2048 of an em."""

from __future__ import annotations

from .metrics import text_advance


def _pairs(*groups: tuple[int, str]) -> dict[str, int]:
    # Underscores denote a leading or trailing space in a pair.
    return {key.replace("_", " "): units for units, pairs in groups for key in pairs.split()}


_TIMES = _pairs(
    (-37, "_T _V _W T_ TO V_ W_ ff rg"),
    (-72, "Ti Tr Tu"),
    (-76, "_Y 11 L_ P_ Y_"),
    (-82, "Ry Wi Wr Wu r,"),
    (-113, "_A A_ Ly RW RY Yi r."),
    (-123, "RT Vi Vr Vu Wy"),
    (-133, "v, v. w, w. y, y."),
    (-143, "Ta Tc Te To Ts Tw Ty"),
    (-152, "Av FA LW T, T."),
    (-164, "AW F, F. RV TA Wa We Wo"),
    (-188, "AY Aw Ay LT LV PA W, W. Yp"),
    (-205, "LY Ya Ye Yo Yv"),
    (-227, "AT P, P. Va Ve Vy WA YA Yq Yu"),
    (-264, "AV V, V. VA Vo Y, Y."),
)
_ARIAL = _pairs(
    (-18, "Wy"),
    (-37, "_T _Y Av Aw Ay P_ RT RV RW RY T_ TO Vi We Wo Wr Wu Y_ ff"),
    (-76, "AW L_ Ly Ti Tr Tu Vr Vu Vy WA Wa Yi"),
    (-113, "_A A_ FA Tw Ty Ve Vo W, W. Yu Yv r, r. w, w."),
    (-152, "11 AT AV AY LT LV LW LY PA TA VA Va YA Ya Yp v, v. y, y."),
    (-188, "V, V. Ye Yo Yq"),
    (-227, "F, F. T, T. Ta Tc Te To Ts"),
    (-264, "P, P. Y, Y."),
)
_BOLD = _pairs(
    (-18, "Wi"),
    (-37, "_Y Aw L_ P_ RV RW TO Ti Vi We Wo Wr Wu Wy Y_"),
    (-76, "_A A_ Av Ay Ly RY Vu Vy Wa Yi w, w."),
    (-113, "11 AW FA LW Tr Va Ve Vr W, W. WA Ya Ye Yp Yu Yv r, r."),
    (-152, "AT AV LT LV PA TA Ta Tc Te To Ts Tu Tw Ty VA Vo Yo Yq v, v. y, y."),
    (-188, "AY LY V, V. YA"),
    (-227, "F, F. T, T. Y, Y."),
    (-264, "P, P."),
)

_BLACK_WIDTH = {
    **dict.fromkeys("'/\\|", 569),
    **dict.fromkeys("!,-.:;`ijl", 682),
    " ": 683,
    **dict.fromkeys("()I[]f{}", 797),
    **dict.fromkeys("rt", 909),
    **dict.fromkeys('"_', 1024),
    **dict.fromkeys("*z", 1139),
    **dict.fromkeys("?svy", 1251),
    **dict.fromkeys("#+<=>^~", 1352),
    **dict.fromkeys("$0123456789FJLabcdeghknopqux", 1366),
    **dict.fromkeys("EPSTZ", 1479),
    "@": 1516,
    **dict.fromkeys("ABCDRVXY", 1593),
    **dict.fromkeys("GHKNOQU", 1706),
    "&": 1821,
    **dict.fromkeys("Mw", 1933),
    **dict.fromkeys("%Wm", 2048),
}
_BLACK = _pairs(
    (-385, "P."),
    (-369, "P,"),
    (-348, "Y."),
    (-332, "Y,"),
    (-313, "F. T."),
    (-299, "F, T,"),
    (-262, "V."),
    (-246, "V,"),
    (-193, "FA YA Yd Ye y."),
    (-190, "v."),
    (-176, "Y- Ya"),
    (-174, "AY PA Yo Yq v, w. y,"),
    (-158, "LY r. w,"),
    (-141, "AT"),
    (-139, "OY T- TA To Ts r,"),
    (-123, "Tc Te Y: Y; YC YG YO Yu f."),
    (-117, "VA"),
    (-113, "AV"),
    (-106, "OX W. f,"),
    (-104, "LT LV QY Ta Ve Vo Yp"),
    (-88, "DA OV QV RY Tm Tr Tu V- Va W, YS"),
    (-72, "ox"),
    (-70, "AU DV DY Fe Fo Fr KC KG KO Ke Ko OA T: T; TC TG TO TQ Tz U. UA VC VG VO VQ Vr"),
    (-70, "Vu XC XG XO ke ko ov"),
    (-55, "nv"),
    (-53, "BU Fa J. JA Je Jo Ju Ku LU O. OT Pe Po Ro U, V: V; Wd We Wo Yv bv cl ev ex pw"),
    (-53, "sw vc ve vo"),
    (-51, "Re vq"),
    (-41, "RQ"),
    (-39, "AQ"),
    (-37, "AC AG AO J, QT RC RG ow"),
    (-35, "Av BA D. Ja Jy Kv Ky LC LG LO LW Lw O, OW Pa RO RU RV Ru Ty WC WG WO Wa Wu at"),
    (-35, "av ch ck cy fe fo o. oy p. py vd wo wq xc xd xe xo ya yc yd ye yo"),
    (-23, "wa wd we"),
    (-20, "Au D, Ly NA Tw W- eb fa o, p, wc zc zd ze zo"),
    (-18, "RT"),
    (16, "AW Fl"),
    (20, "G. ab ap bb dd dw fk gg gl"),
    (33, "B. G, Vi ag re ro"),
    (35, "Ap C. DW Q. QA Rw gy ky ly oz ra rc wh"),
    (37, "gr"),
    (39, "Tl"),
    (51, "B, C, eg ff rd rg rq rs"),
    (55, "Th"),
    (68, "Q, Wh Wi rk rl ru"),
    (86, "r: r; rj rp rr"),
    (102, "rm rn rt"),
    (119, "f_ rv ry"),
    (170, "f! f?"),
)


def pair_adjustment(pair: str, font: str, face: int, size: float) -> float:
    if font == "Arial":
        table = _BOLD if face & 1 else _ARIAL
    elif font == "Times New Roman" and not face & 3:
        table = _TIMES
    elif font == "Arial Black":
        table = _BLACK
    else:
        return 0.0
    return table.get(pair, 0) * size / 2048


def advances(text: str, font: str, face: int, size: float) -> tuple[float, ...]:
    """Distance to the next glyph, including kerning within a single run."""
    if font == "Arial Black" and all(c in _BLACK_WIDTH for c in text):
        return tuple(
            _BLACK_WIDTH[c] * size / 2048 + pair_adjustment(text[i : i + 2], font, face, size)
            for i, c in enumerate(text)
        )
    return tuple(
        text_advance(c, size, font, face) + pair_adjustment(text[i : i + 2], font, face, size)
        for i, c in enumerate(text)
    )
