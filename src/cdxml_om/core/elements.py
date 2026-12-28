"""Element symbols shared by molecular input, editing and text measurement."""

from __future__ import annotations

from types import MappingProxyType

SYMBOLS = tuple(
    (
        "* H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
        "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr "
        "Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr "
        "Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc "
        "Lv Ts Og"
    ).split()
)
HYDROGEN_ISOTOPES = MappingProxyType({"D": 2, "T": 3})
_ALIASES = {mass: name for name, mass in HYDROGEN_ISOTOPES.items()}


def element_symbol(element: int, isotope: int | None = None) -> str:
    """Use D and T only for the corresponding hydrogen nuclei."""
    if element == 1 and isotope:
        return _ALIASES.get(isotope, "H")
    return SYMBOLS[element]
