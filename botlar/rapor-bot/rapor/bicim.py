"""Türkçe sayı biçimleri."""
from __future__ import annotations

import math


def _bos(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def tl(x, kurus: bool = False) -> str:
    if _bos(x):
        return "–"
    m = f"{x:,.2f}" if kurus else f"{x:,.0f}"
    return m.replace(",", "X").replace(".", ",").replace("X", ".") + " TL"


def sayi(x, ondalik: int = 0) -> str:
    if _bos(x):
        return "–"
    return f"{x:,.{ondalik}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def yuzde(x, isaret: bool = True) -> str:
    """%12,5 · +%12,5 · -%4,8"""
    if _bos(x):
        return "–"
    govde = f"%{abs(x):.1f}".replace(".", ",")
    if x < 0:
        return "-" + govde
    return ("+" + govde) if isaret and x > 0 else govde
