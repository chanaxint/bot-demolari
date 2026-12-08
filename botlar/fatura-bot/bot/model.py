"""Ortak veri yapısı ve yardımcılar."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

KOK = Path(__file__).resolve().parent.parent


def ayarlari_yukle(yol: Path | None = None) -> dict:
    yol = yol or KOK / "ayarlar.yaml"
    with open(yol, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass
class Uyari:
    seviye: str  # "HATA" veya "UYARI"
    mesaj: str


@dataclass
class Fatura:
    dosya: str
    kaynak: str = ""  # "XML" | "Yapay zeka"
    belge_turu: str = ""  # e-Fatura, e-Arşiv, Kağıt fatura, Fiş ...
    fatura_tipi: str = ""  # SATIS, IADE, TEVKIFAT ...
    fatura_no: str | None = None
    fatura_tarihi: str | None = None  # YYYY-MM-DD
    ettn: str | None = None
    satici_unvan: str | None = None
    satici_vkn: str | None = None
    satici_vergi_dairesi: str | None = None
    alici_unvan: str | None = None
    alici_vkn: str | None = None
    para_birimi: str | None = "TRY"
    matrah: float | None = None
    kdv_toplam: float | None = None
    tevkifat: float | None = None
    genel_toplam: float | None = None
    odenecek_tutar: float | None = None
    kdv_dagilimi: list[dict[str, Any]] = field(default_factory=list)  # {oran, matrah, tutar}
    kalemler: list[dict[str, Any]] = field(default_factory=list)
    notlar: str = ""
    yon: str = ""
    uyarilar: list[Uyari] = field(default_factory=list)

    @property
    def durum(self) -> str:
        if any(u.seviye == "HATA" for u in self.uyarilar):
            return "Hatalı"
        if self.uyarilar:
            return "Kontrol et"
        return "Tamam"

    def kdv_orana_gore(self, oran: float) -> float | None:
        toplam = None
        for k in self.kdv_dagilimi:
            try:
                if abs(float(k.get("oran") or 0) - oran) < 0.001:
                    toplam = (toplam or 0) + float(k.get("tutar") or 0)
            except (TypeError, ValueError):
                continue
        return toplam

    def alan(self, ad: str):
        if ad == "durum":
            return self.durum
        if ad.startswith("kdv_") and ad[4:].replace(".", "").isdigit():
            return self.kdv_orana_gore(float(ad[4:]))
        return getattr(self, ad, None)


def sayi(deger) -> float | None:
    """'1.234,56', '1234.56', 1234.56 -> 1234.56"""
    if deger is None or deger == "":
        return None
    if isinstance(deger, (int, float)):
        return float(deger)
    s = str(deger).strip().replace("TL", "").replace("₺", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # 1.000 / 22.000 → binlik ayırıcı
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None
