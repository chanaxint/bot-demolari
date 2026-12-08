"""Panel ortak yardımcıları: gizli bilgiler, şifre girişi, Claude istemcisi, kullanım sayacı."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

import yaml

KOK = Path(__file__).resolve().parent
_KILIT = threading.Lock()
SAYAC = KOK / "veri" / "kullanim.json"


def ayar_yukle(ad: str) -> dict:
    with open(KOK / ad, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def gizli(ad: str) -> str:
    try:
        import streamlit as st
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(ad, "")


def giris(baslik: str, alt: str = "") -> bool:
    import tema
    return tema.giris_ekrani(baslik, alt, gizli("UYGULAMA_SIFRESI"))


def claude_istemci(anahtar: str | None = None):
    anahtar = anahtar if anahtar is not None else gizli("ANTHROPIC_API_KEY")
    if not anahtar:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=anahtar, max_retries=3, timeout=180)


def token(yanit) -> tuple[int, int]:
    u = getattr(yanit, "usage", None)
    return int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0)


def maliyet_usd(giris_t: int, cikis_t: int, model: str, ayar: dict) -> float:
    f = (ayar.get("fiyatlar_usd_milyon_token") or {}).get(model) or {}
    return giris_t / 1e6 * float(f.get("giris", 0)) + cikis_t / 1e6 * float(f.get("cikis", 0))


def sayac_ekle(is_sayisi: int, giris_t: int, cikis_t: int, maliyet: float, dosya: Path = SAYAC) -> None:
    ay = datetime.now().strftime("%Y-%m")
    with _KILIT:
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            veri = {}
        k = veri.setdefault(ay, {"is": 0, "giris_token": 0, "cikis_token": 0, "maliyet_usd": 0.0})
        k["is"] += is_sayisi
        k["giris_token"] += giris_t
        k["cikis_token"] += cikis_t
        k["maliyet_usd"] = round(k["maliyet_usd"] + maliyet, 6)
        try:
            dosya.parent.mkdir(parents=True, exist_ok=True)
            dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass


def sayac_bu_ay(dosya: Path = SAYAC) -> dict:
    try:
        return json.loads(dosya.read_text(encoding="utf-8")).get(datetime.now().strftime("%Y-%m"), {})
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def kullanim(etiket: str) -> tuple[str, int, float]:
    """Kenar çubuğundaki kullanım kartı için (etiket, adet, maliyet)."""
    k = sayac_bu_ay()
    return etiket, int(k.get("is", 0)), float(k.get("maliyet_usd", 0.0))


def tl(x, kurus: bool = True) -> str:
    if x is None:
        return "–"
    m = f"{x:,.2f}" if kurus else f"{x:,.0f}"
    return m.replace(",", "X").replace(".", ",").replace("X", ".")


def blok_sozluk(b) -> dict:
    """Yanıt bloğunu bir sonraki isteğe eklenecek sözlüğe çevirir (düşünme blokları dahil, eksiksiz)."""
    return b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else dict(b)


def arac_cagir(istemci, model: str, sistem: str, icerik, arac: dict, max_tokens: int = 4000):
    """Claude'dan cevabı tek bir araçla ister: (girdi sözlüğü, giriş token, çıkış token).

    Yeni modeller aracı zorla çağırtmayı (tool_choice "tool") kabul etmiyor; bu yüzden talimatta
    istenir, araç çağrılmazsa bir kez hatırlatılarak tekrar sorulur. Modelin düşünmesi de
    max_tokens'tan yediği için alt sınır 4000'dir (yalnızca kullanılan token ücretlenir).
    """
    ad = arac["name"]
    sistem = f"{sistem}\n\nCevabını yalnızca `{ad}` aracını çağırarak ver; araç dışında metin yazma."
    mesajlar = [{"role": "user", "content": icerik}]
    g = c = 0
    for _ in range(2):
        y = istemci.messages.create(model=model, max_tokens=max(max_tokens, 4000), system=sistem, tools=[arac],
                                    messages=mesajlar)
        gg, cc = token(y)
        g, c = g + gg, c + cc
        for b in y.content:
            if getattr(b, "type", None) == "tool_use" and getattr(b, "name", ad) == ad:
                return dict(b.input or {}), g, c
        onceki = [blok_sozluk(b) for b in y.content]
        if onceki and getattr(y, "stop_reason", None) != "max_tokens":
            mesajlar = mesajlar + [{"role": "assistant", "content": onceki},
                                   {"role": "user", "content": f"Lütfen cevabı `{ad}` aracını çağırarak ver."}]
    raise RuntimeError("Yapay zeka beklenen biçimde cevap vermedi")
