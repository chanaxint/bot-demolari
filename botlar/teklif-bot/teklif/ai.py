"""Müşterinin talep mesajından teklif kalemlerini ve giriş yazısını çıkarır."""
from __future__ import annotations

import json

from ortak import arac_cagir

ARAC = {
    "name": "teklif_taslagi",
    "description": "Müşteri talebinden teklif taslağı bilgilerini kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "musteri_unvan": {"type": ["string", "null"]},
            "musteri_yetkili": {"type": ["string", "null"]},
            "musteri_eposta": {"type": ["string", "null"]},
            "musteri_telefon": {"type": ["string", "null"]},
            "musteri_adres": {"type": ["string", "null"]},
            "konu": {"type": "string", "description": "Teklif konusu, kısa (ör. 'Ofis klima sistemi')"},
            "kalemler": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "kod": {"type": ["string", "null"], "description": "Katalogdaki kod. Katalogda yoksa null."},
                        "ad": {"type": "string"},
                        "miktar": {"type": "number"},
                        "not": {"type": ["string", "null"], "description": "Seçim gerekçesi veya varsayım"},
                    },
                    "required": ["ad", "miktar"],
                },
            },
            "giris": {"type": "string", "description": "Teklifin başındaki 2-3 cümlelik kibar giriş yazısı"},
            "eksik_bilgiler": {"type": "array", "items": {"type": "string"},
                               "description": "Teklifi kesinleştirmek için müşteriden öğrenilmesi gerekenler"},
        },
        "required": ["konu", "kalemler", "giris", "eksik_bilgiler"],
    },
}

TALIMAT = """Sen bir firmanın satış asistanısın. Müşterinin talep mesajını okuyup fiyat teklifi taslağı hazırlarsın.

Kurallar:
- Kalemleri SADECE aşağıdaki katalogdan seç ve katalog kodunu yaz. Fiyat YAZMA; fiyatlar sistemde.
- Katalogda olmayan bir ürün/hizmet istenmişse kod=null yaz ve "not" alanında belirt.
- Miktarı mesajdan çıkar. Belirsizse makul bir varsayım yap, "not" alanında varsayımı açıkla ve eksik_bilgiler listesine ekle.
- Firmanın genel teknik bilgisini kullanabilirsin (ör. oda büyüklüğüne göre uygun cihaz kapasitesi), ama seçimini notta gerekçelendir.
- Mesajda olmayan müşteri bilgisini UYDURMA; null bırak.
- Giriş yazısı kurumsal, kısa ve Türkçe olsun; fiyat veya indirim vaadi içermesin."""


def katalog_metni(katalog: list[dict]) -> str:
    return "\n".join(f"- {k['kod']}: {k['ad']} ({k.get('birim', 'Adet')})" for k in katalog)


def talepten_taslak(istemci, model: str, talep: str, katalog: list[dict], firma: str) -> tuple[dict, int, int]:
    icerik = (f"Firma: {firma}\n\nKATALOG:\n{katalog_metni(katalog)}\n\n"
              f"MÜŞTERİ MESAJI:\n<<<\n{talep}\n>>>")
    girdi, g, c = arac_cagir(istemci, model, TALIMAT, icerik, ARAC)
    kodlar = {k["kod"]: k for k in katalog}
    temiz = []
    for k in girdi.get("kalemler") or []:
        kod = k.get("kod")
        if kod and kod not in kodlar:  # model geçersiz kod uydurduysa
            k["not"] = ((k.get("not") or "") + f" (Geçersiz kod '{kod}' kaldırıldı)").strip()
            kod = None
        try:
            miktar = float(k.get("miktar") or 1)
        except (TypeError, ValueError):
            miktar = 1.0
        temiz.append({"kod": kod, "ad": kodlar[kod]["ad"] if kod else str(k.get("ad", "")), "miktar": miktar,
                      "not": k.get("not")})
    girdi["kalemler"] = temiz
    return girdi, g, c


__all__ = ["talepten_taslak", "json"]
