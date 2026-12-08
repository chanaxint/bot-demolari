"""Program rehberini okur: şartları çıkarır, uygunluk ön değerlendirmesi yapar, başvuru taslağı yazar."""
from __future__ import annotations

import base64
import io
import json

from ortak import arac_cagir

SART_ARACI = {
    "name": "program_analizi",
    "description": "Destek programı rehberinden çıkarılan bilgileri ve firmanın ön uygunluk değerlendirmesini kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "program_adi": {"type": "string"},
            "kurum": {"type": ["string", "null"]},
            "son_basvuru": {"type": ["string", "null"], "description": "Belgede yazıyorsa, aynen"},
            "destek_ozeti": {"type": "string", "description": "Destek oranı, üst limit, süre — sadece belgede yazanlar, kaynak sayfa/bölümle"},
            "kriterler": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "kriter": {"type": "string"},
                        "kaynak": {"type": "string", "description": "Belgedeki sayfa/madde (ör. 's.4, Madde 6-b')"},
                        "durum": {"type": "string", "enum": ["Uygun", "Belirsiz", "Uygun değil"]},
                        "aciklama": {"type": "string", "description": "Firma bilgisine göre gerekçe; bilgi yoksa ne gerektiği"},
                    },
                    "required": ["kriter", "kaynak", "durum", "aciklama"],
                },
            },
            "gerekli_belgeler": {"type": "array", "items": {"type": "string"}},
            "basvuru_bolumleri": {"type": "array", "items": {"type": "string"},
                                  "description": "Başvuru formunda/iş planında doldurulması gereken bölüm başlıkları (belgedeki sırayla)"},
            "uygun_gider_kalemleri": {"type": "array", "items": {"type": "string"}},
            "uygun_olmayan_giderler": {"type": "array", "items": {"type": "string"}},
            "genel_degerlendirme": {"type": "string", "description": "2-4 cümle"},
        },
        "required": ["program_adi", "destek_ozeti", "kriterler", "gerekli_belgeler", "basvuru_bolumleri", "genel_degerlendirme"],
    },
}

SART_TALIMATI = """Sen Türkiye'deki devlet destekleri (KOSGEB, kalkınma ajansları, TÜBİTAK, Ticaret Bakanlığı vb.) konusunda deneyimli bir proje danışmanısın.
Ekteki program rehberini/çağrı metnini okuyup firmanın başvuruya ön uygunluğunu değerlendir.

KESİN KURALLAR:
- Program şartları, oranlar, limitler ve tarihler İÇİN SADECE ekteki belgeyi kullan. Hafızandan program bilgisi EKLEME; belgede yoksa yazma.
- Her kriter için belgedeki yerini (sayfa / madde) "kaynak" alanına yaz.
- Firma bilgisi bir kriteri değerlendirmeye yetmiyorsa durumu "Belirsiz" yap ve hangi bilginin gerektiğini yaz. Varsayımla "Uygun" deme.
- Türkçe, net ve kısa yaz."""

TASLAK_ARACI = {
    "name": "basvuru_taslagi",
    "description": "Başvuru dokümanının bölüm taslaklarını kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "proje_adi": {"type": "string"},
            "bolumler": {
                "type": "array",
                "items": {"type": "object", "properties": {"baslik": {"type": "string"}, "metin": {"type": "string"}},
                          "required": ["baslik", "metin"]},
            },
            "doldurulacaklar": {"type": "array", "items": {"type": "string"},
                                "description": "Firmanın tamamlaması gereken bilgiler listesi"},
        },
        "required": ["proje_adi", "bolumler", "doldurulacaklar"],
    },
}

TASLAK_TALIMATI = """Sen deneyimli bir hibe/teşvik başvuru yazarısın. Verilen program rehberine, firma bilgilerine ve proje fikrine göre başvuru metninin TASLAĞINI yaz.

KESİN KURALLAR:
- Bölüm başlıklarını ve sırasını rehberdeki başvuru formuna/iş planı şablonuna göre kur.
- Firma bilgisinde olmayan rakam, tarih, isim, makine modeli, müşteri adı vb. UYDURMA. Bunların yerine [DOLDURULACAK: ne gerektiği] yaz ve doldurulacaklar listesine ekle.
- Programın amaçlarıyla projenin bağlantısını somut olarak kur (rehberdeki öncelik/amaç ifadelerine atıf yap).
- Ölçülebilir hedefler öner ama sayısal değerleri firma bilgisinden türetemiyorsan [DOLDURULACAK] bırak.
- Resmi, akıcı Türkçe; abartılı pazarlama dili kullanma.
- Her bölüm 1-3 paragraf olsun."""


def belge_blogu(ad: str, veri: bytes) -> dict:
    uz = ad.rsplit(".", 1)[-1].lower()
    if uz == "pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                               "data": base64.standard_b64encode(veri).decode()},
                "title": ad}
    if uz == "docx":
        from docx import Document
        d = Document(io.BytesIO(veri))
        metin = "\n".join(p.text for p in d.paragraphs)
        for t in d.tables:
            for r in t.rows:
                metin += "\n" + " | ".join(c.text for c in r.cells)
    elif uz in ("txt", "md"):
        metin = veri.decode("utf-8", errors="replace")
    else:
        raise ValueError("Rehber PDF, DOCX veya TXT olmalı")
    return {"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": metin}, "title": ad}


def firma_metni(firma: dict, proje: str, butce: list[dict]) -> str:
    satirlar = [f"- {k}: {v}" for k, v in firma.items() if str(v).strip()]
    b = "\n".join(f"- {x['kalem']}: " + f"{x['tutar']:,.0f}".replace(",", ".") + " TL" for x in butce) if butce else "(bütçe girilmedi)"
    return f"FİRMA BİLGİLERİ:\n" + "\n".join(satirlar) + f"\n\nPROJE FİKRİ:\n{proje or '(girilmedi)'}\n\nPLANLANAN BÜTÇE:\n{b}"


def sartlari_cikar(istemci, model: str, rehber: tuple[str, bytes], firma: dict, proje: str, butce: list[dict]):
    icerik = [belge_blogu(*rehber), {"type": "text", "text": firma_metni(firma, proje, butce)}]
    return arac_cagir(istemci, model, SART_TALIMATI, icerik, SART_ARACI, max_tokens=6000)


def taslak_yaz(istemci, model: str, rehber: tuple[str, bytes], firma: dict, proje: str, butce: list[dict], analiz: dict):
    icerik = [belge_blogu(*rehber), {"type": "text", "text": firma_metni(firma, proje, butce)
                                     + "\n\nÖN ANALİZ (başvuru bölümleri vb.):\n"
                                     + json.dumps({k: analiz.get(k) for k in ("program_adi", "basvuru_bolumleri", "uygun_gider_kalemleri")},
                                                  ensure_ascii=False)}]
    return arac_cagir(istemci, model, TASLAK_TALIMATI, icerik, TASLAK_ARACI, max_tokens=12000)
