"""Kullanım sayacı: okunan fatura, token ve tahmini maliyet takibi (aylık)."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from .model import KOK

DOSYA = KOK / "veri" / "kullanim.json"
_KILIT = threading.Lock()


def maliyet_usd(giris: int, cikis: int, model: str, ayar: dict) -> float:
    fiyatlar = (ayar.get("fiyatlar_usd_milyon_token") or {}).get(model) or {}
    return giris / 1e6 * float(fiyatlar.get("giris", 0)) + cikis / 1e6 * float(fiyatlar.get("cikis", 0))


def _oku(dosya: Path) -> dict:
    try:
        return json.loads(dosya.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def kaydet(fatura: int, ai_belge: int, xml_belge: int, giris: int, cikis: int, maliyet: float,
           dosya: Path = DOSYA, zaman: datetime | None = None) -> None:
    ay = (zaman or datetime.now()).strftime("%Y-%m")
    with _KILIT:
        veri = _oku(dosya)
        k = veri.setdefault(ay, {"fatura": 0, "ai_belge": 0, "xml_belge": 0, "islem": 0,
                                 "giris_token": 0, "cikis_token": 0, "maliyet_usd": 0.0})
        k["fatura"] += fatura
        k["ai_belge"] += ai_belge
        k["xml_belge"] += xml_belge
        k["islem"] += 1
        k["giris_token"] += giris
        k["cikis_token"] += cikis
        k["maliyet_usd"] = round(k["maliyet_usd"] + maliyet, 6)
        dosya.parent.mkdir(parents=True, exist_ok=True)
        gecici = dosya.with_suffix(".tmp")
        gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        gecici.replace(dosya)


def aylik(dosya: Path = DOSYA) -> dict:
    with _KILIT:
        return dict(sorted(_oku(dosya).items(), reverse=True))
