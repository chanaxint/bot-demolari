"""Rapor grafikleri (PNG)."""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .analiz import Sonuc  # noqa: E402

ANA = "#5B2A4C"
IKINCI = "#E8D9C6"
KIRMIZI = "#A5493F"
YESIL = "#5E7A5A"
GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#999999"})


def _bin(x, _=None):
    if abs(x) >= 1e6:
        return f"{x / 1e6:.1f} Mn".replace(".", ",")
    if abs(x) >= 1e3:
        return f"{x / 1e3:.0f} B"
    return f"{x:.0f}"


def _png(fig) -> bytes:
    out = io.BytesIO()
    fig.savefig(out, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    return out.getvalue()


def gunluk_ciro(s: Sonuc) -> bytes:
    g = s.gunluk
    fig, ax = plt.subplots(figsize=(7, 2.8))
    x = range(len(g))
    etiket = [f"{t:%d.%m}\n{GUNLER[t.weekday()]}" for t in g["tarih"]] if len(g) <= 10 else [f"{t:%d.%m}" for t in g["tarih"]]
    if g["onceki"].notna().any():
        ax.plot(x, g["onceki"], color=IKINCI, lw=2, marker="o", ms=3, label=s.onceki.ad)
    ax.plot(x, g["bu"], color=ANA, lw=2.4, marker="o", ms=4, label=s.bu.ad)
    adim = 1 if len(g) <= 10 else max(1, len(g) // 10)
    ax.set_xticks(list(x)[::adim], etiket[::adim])
    ax.yaxis.set_major_formatter(FuncFormatter(_bin))
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color="#e5e5e5")
    ax.legend(frameon=False, loc="upper left", ncol=2)
    ax.set_title("Günlük ciro (TL)", loc="left", fontsize=10, fontweight="bold")
    return _png(fig)


def urun_cubuk(s: Sonuc, n: int = 10) -> bytes:
    u = s.urunler.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 0.32 * len(u) + 0.8))
    y = range(len(u))
    ax.barh([i + 0.2 for i in y], u["ciro_onceki"], height=0.38, color=IKINCI, label=s.onceki.ad)
    ax.barh([i - 0.2 for i in y], u["ciro"], height=0.38, color=ANA, label=s.bu.ad)
    ax.set_yticks(list(y), [str(i)[:32] for i in u.index])
    ax.xaxis.set_major_formatter(FuncFormatter(_bin))
    ax.grid(axis="x", color="#e5e5e5")
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("En çok satan ürünler (TL)", loc="left", fontsize=10, fontweight="bold")
    return _png(fig)


def kategori_cubuk(s: Sonuc) -> bytes | None:
    k = s.kategoriler
    if k is None or k.empty:
        return None
    k = k.head(8).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 0.36 * len(k) + 0.8))
    renk = [YESIL if (d or 0) >= 0 else KIRMIZI for d in k["degisim"]]
    ax.barh(range(len(k)), k["ciro"], color=ANA)
    for i, (c, d, r) in enumerate(zip(k["ciro"], k["degisim"], renk)):
        if d is not None:
            ax.text(c, i, f"  {'+' if d >= 0 else ''}{d:.1f}%".replace(".", ","), va="center", color=r, fontsize=8)
    ax.set_yticks(range(len(k)), [str(i)[:28] for i in k.index])
    ax.xaxis.set_major_formatter(FuncFormatter(_bin))
    ax.margins(x=0.15)
    ax.grid(axis="x", color="#e5e5e5")
    ax.set_title("Kategorilere göre ciro (TL) ve değişim", loc="left", fontsize=10, fontweight="bold")
    return _png(fig)
