"""PDF ve fotoğraf faturaları Claude ile okur."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageOps

from .model import Fatura, sayi

ARAC = {
    "name": "faturalari_kaydet",
    "description": "Belgede bulunan tüm faturaların bilgilerini kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "faturalar": {
                "type": "array",
                "description": "Belgedeki her fatura/fiş için bir kayıt. Belge fatura değilse boş liste.",
                "items": {
                    "type": "object",
                    "properties": {
                        "belge_turu": {"type": "string", "enum": ["e-Fatura", "e-Arşiv", "Kağıt fatura", "Fiş", "Serbest meslek makbuzu", "Diğer"]},
                        "fatura_tipi": {"type": ["string", "null"], "description": "SATIS, IADE, TEVKIFAT, ISTISNA vb. Belgede yazıyorsa."},
                        "fatura_no": {"type": ["string", "null"]},
                        "fatura_tarihi": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                        "ettn": {"type": ["string", "null"], "description": "ETTN / UUID"},
                        "satici_unvan": {"type": ["string", "null"]},
                        "satici_vkn": {"type": ["string", "null"], "description": "Sadece rakamlar"},
                        "satici_vergi_dairesi": {"type": ["string", "null"]},
                        "alici_unvan": {"type": ["string", "null"]},
                        "alici_vkn": {"type": ["string", "null"], "description": "Sadece rakamlar"},
                        "para_birimi": {"type": ["string", "null"], "description": "TRY, USD, EUR ..."},
                        "matrah": {"type": ["number", "null"], "description": "KDV hariç toplam"},
                        "kdv_dagilimi": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "oran": {"type": "number"},
                                    "matrah": {"type": ["number", "null"]},
                                    "tutar": {"type": "number"},
                                },
                                "required": ["oran", "tutar"],
                            },
                        },
                        "kdv_toplam": {"type": ["number", "null"]},
                        "tevkifat": {"type": ["number", "null"]},
                        "genel_toplam": {"type": ["number", "null"], "description": "KDV dahil toplam"},
                        "odenecek_tutar": {"type": ["number", "null"]},
                        "kalemler": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "aciklama": {"type": ["string", "null"]},
                                    "miktar": {"type": ["number", "null"]},
                                    "birim": {"type": ["string", "null"]},
                                    "birim_fiyat": {"type": ["number", "null"]},
                                    "iskonto": {"type": ["number", "null"]},
                                    "kdv_orani": {"type": ["number", "null"]},
                                    "kdv_tutari": {"type": ["number", "null"]},
                                    "tutar": {"type": ["number", "null"], "description": "KDV hariç satır tutarı"},
                                },
                            },
                        },
                        "notlar": {"type": ["string", "null"], "description": "Okunamayan veya emin olunamayan alanlar"},
                    },
                    "required": ["belge_turu", "fatura_no", "fatura_tarihi", "genel_toplam", "kdv_dagilimi", "kalemler"],
                },
            }
        },
        "required": ["faturalar"],
    },
}

TALIMAT = """Sen Türk muhasebe belgelerini okuyan titiz bir asistansın.
Ekteki belgedeki fatura(lar)ın bilgilerini faturalari_kaydet aracıyla kaydet.

Kurallar:
- Sadece belgede gerçekten yazan bilgileri yaz. Göremediğin veya okuyamadığın alanı null bırak; ASLA tahmin etme veya hesaplayarak uydurma.
- Tutarları sayı olarak yaz: "1.234,56 TL" -> 1234.56
- Tarihleri YYYY-MM-DD biçiminde yaz: "05.03.2026" -> "2026-03-05"
- VKN (10 hane) ve TCKN (11 hane) sadece rakam olsun.
- KDV dağılımında her oran için ayrı satır yaz (ör. %10 ve %20 ayrı).
- Satıcı: faturayı düzenleyen firma. Alıcı: "Sayın" / "Alıcı" bölümündeki firma veya kişi.
- Belgede birden fazla fatura varsa her birini ayrı kaydet.
- Emin olmadığın veya kısmen okunabilen alanları "notlar" alanında belirt."""

GORSEL_TURLERI = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}


def _gorsel_hazirla(veri: bytes) -> tuple[str, bytes]:
    """Fotoğrafı döndürme bilgisine göre düzeltir, makul boyuta indirir."""
    img = Image.open(io.BytesIO(veri))
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((2000, 2000))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return "image/jpeg", out.getvalue()


def icerik_blogu(dosya_adi: str, veri: bytes) -> dict:
    uzanti = dosya_adi.rsplit(".", 1)[-1].lower()
    if uzanti == "pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                               "data": base64.standard_b64encode(veri).decode()}}
    if uzanti in GORSEL_TURLERI:
        tur, veri = _gorsel_hazirla(veri)
        return {"type": "image", "source": {"type": "base64", "media_type": tur,
                                            "data": base64.standard_b64encode(veri).decode()}}
    raise ValueError(f"Desteklenmeyen dosya türü: .{uzanti}")


def token_kullanimi(yanit) -> dict:
    u = getattr(yanit, "usage", None)
    return {
        "giris": int(getattr(u, "input_tokens", 0) or 0)
        + int(getattr(u, "cache_read_input_tokens", 0) or 0)
        + int(getattr(u, "cache_creation_input_tokens", 0) or 0),
        "cikis": int(getattr(u, "output_tokens", 0) or 0),
    }


def claude_cagir(istemci, model: str, dosya_adi: str, veri: bytes) -> tuple[list[dict], dict]:
    # Yeni modeller aracı zorla çağırtmayı kabul etmiyor: talimatta istenir, çağrılmazsa bir kez hatırlatılır.
    sistem = TALIMAT + f"\n\nCevabını yalnızca `{ARAC['name']}` aracını çağırarak ver; araç dışında metin yazma."
    mesajlar = [{"role": "user", "content": [
        icerik_blogu(dosya_adi, veri),
        {"type": "text", "text": f"Dosya adı: {dosya_adi}. Bu belgedeki faturaları kaydet."},
    ]}]
    kullanim = {"giris": 0, "cikis": 0}
    for _ in range(2):
        yanit = istemci.messages.create(model=model, max_tokens=16000, system=sistem, tools=[ARAC], messages=mesajlar)
        k = token_kullanimi(yanit)
        kullanim = {"giris": kullanim["giris"] + k["giris"], "cikis": kullanim["cikis"] + k["cikis"]}
        for blok in yanit.content:
            if getattr(blok, "type", None) == "tool_use":
                return list((blok.input or {}).get("faturalar") or []), kullanim
        onceki = [b.model_dump(mode="json", exclude_none=True) for b in yanit.content]
        if onceki and getattr(yanit, "stop_reason", None) != "max_tokens":
            mesajlar = mesajlar + [{"role": "assistant", "content": onceki},
                                   {"role": "user", "content": f"Lütfen faturaları `{ARAC['name']}` aracını çağırarak kaydet."}]
    return [], kullanim


def _str(x):
    if x is None:
        return None
    x = str(x).strip()
    return x or None


def kayittan_fatura(dosya_adi: str, k: dict) -> Fatura:
    f = Fatura(dosya=dosya_adi, kaynak="Yapay zeka")
    f.belge_turu = k.get("belge_turu") or ""
    f.fatura_tipi = k.get("fatura_tipi") or ""
    for alan in ("fatura_no", "fatura_tarihi", "ettn", "satici_unvan", "satici_vergi_dairesi", "alici_unvan"):
        setattr(f, alan, _str(k.get(alan)))
    for alan in ("satici_vkn", "alici_vkn"):
        v = _str(k.get(alan))
        setattr(f, alan, "".join(ch for ch in v if ch.isdigit()) if v else None)
    f.para_birimi = _str(k.get("para_birimi")) or "TRY"
    for alan in ("matrah", "kdv_toplam", "tevkifat", "genel_toplam", "odenecek_tutar"):
        setattr(f, alan, sayi(k.get(alan)))
    f.kdv_dagilimi = [
        {"oran": sayi(d.get("oran")) or 0.0, "matrah": sayi(d.get("matrah")), "tutar": sayi(d.get("tutar")) or 0.0}
        for d in (k.get("kdv_dagilimi") or []) if isinstance(d, dict)
    ]
    if f.kdv_toplam is None and f.kdv_dagilimi:
        f.kdv_toplam = round(sum(d["tutar"] for d in f.kdv_dagilimi), 2)
    f.kalemler = [
        {a: (sayi(s.get(a)) if a not in ("aciklama", "birim") else _str(s.get(a)))
         for a in ("aciklama", "miktar", "birim", "birim_fiyat", "iskonto", "kdv_orani", "kdv_tutari", "tutar")}
        for s in (k.get("kalemler") or []) if isinstance(s, dict)
    ]
    f.notlar = _str(k.get("notlar")) or ""
    return f
