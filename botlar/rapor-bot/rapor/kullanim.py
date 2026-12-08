"""Aylık kullanım sayacı (rapor sayısı, token, tahmini maliyet)."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from .veri import KOK

DOSYA = KOK / "veri" / "kullanim.json"
_KILIT = threading.Lock()


def maliyet_usd(giris: int, cikis: int, model: str, ayar: dict) -> float:
    f = (ayar.get("fiyatlar_usd_milyon_token") or {}).get(model) or {}
    return giris / 1e6 * float(f.get("giris", 0)) + cikis / 1e6 * float(f.get("cikis", 0))


def kaydet(yz: bool, giris: int, cikis: int, maliyet: float, dosya: Path = DOSYA) -> None:
    ay = datetime.now().strftime("%Y-%m")
    with _KILIT:
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            veri = {}
        k = veri.setdefault(ay, {"rapor": 0, "yz_rapor": 0, "giris_token": 0, "cikis_token": 0, "maliyet_usd": 0.0})
        k["rapor"] += 1
        k["yz_rapor"] += int(yz)
        k["giris_token"] += giris
        k["cikis_token"] += cikis
        k["maliyet_usd"] = round(k["maliyet_usd"] + maliyet, 6)
        dosya.parent.mkdir(parents=True, exist_ok=True)
        dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")


def aylik(dosya: Path = DOSYA) -> dict:
    try:
        return dict(sorted(json.loads(dosya.read_text(encoding="utf-8")).items(), reverse=True))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
