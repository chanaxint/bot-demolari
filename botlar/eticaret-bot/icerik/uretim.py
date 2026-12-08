"""Ürün bilgisinden başlık, açıklama, özellik listesi ve anahtar kelime üretir; kurallara göre kontrol eder."""
from __future__ import annotations

import html
import io
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd

from ortak import arac_cagir


def _arac(ingilizce: bool) -> dict:
    ozellikler = {
        "baslik": {"type": "string", "description": "Pazaryeri ürün başlığı"},
        "kisa_aciklama": {"type": "string", "description": "1-2 cümlelik özet"},
        "aciklama": {"type": "array", "items": {"type": "string"}, "description": "Açıklama paragrafları (2-4 paragraf)"},
        "ozellikler": {"type": "array", "items": {"type": "string"}, "description": "Madde madde öne çıkan özellikler"},
        "anahtar_kelimeler": {"type": "array", "items": {"type": "string"}, "description": "8-15 arama kelimesi/ifadesi"},
        "meta_aciklama": {"type": "string", "description": "Web sitesi için SEO meta açıklaması"},
        "eksik_bilgi": {"type": "array", "items": {"type": "string"},
                        "description": "Daha iyi bir metin için verilmesi gereken ama girdide olmayan bilgiler (ölçü, malzeme vb.)"},
    }
    if ingilizce:
        ozellikler["en_baslik"] = {"type": "string"}
        ozellikler["en_aciklama"] = {"type": "string"}
    return {"name": "urun_icerigi", "description": "Ürün içeriğini kaydeder.",
            "input_schema": {"type": "object", "properties": ozellikler,
                             "required": ["baslik", "kisa_aciklama", "aciklama", "ozellikler", "anahtar_kelimeler", "meta_aciklama", "eksik_bilgi"]}}


def talimat(ayar: dict) -> str:
    m, k = ayar.get("marka") or {}, ayar.get("kurallar") or {}
    return f"""Sen Türkiye'deki pazaryerleri (Trendyol, Hepsiburada, Amazon TR vb.) ve e-ticaret siteleri için ürün içeriği yazan uzman bir metin yazarısın.
Marka: {m.get('ad', '')}. Ton: {m.get('ton', 'sade ve güven veren')}

KESİN KURALLAR:
1. SADECE verilen ürün bilgilerindeki özellikleri kullan. Ölçü, malzeme, menşe, garanti, sertifika gibi bilgileri UYDURMA. Eksikse eksik_bilgi listesine yaz.
2. Başlık {k.get('baslik_en_az', 40)}-{k.get('baslik_en_cok', 100)} karakter olsun. Kalıp: Marka + ürün türü + en ayırt edici 2-3 özellik (renk/ölçü/model). Büyük harfle bağırma, emoji kullanma.
3. Açıklama toplam yaklaşık {k.get('aciklama_kelime', 120)} kelime, 2-4 paragraf. İlk cümle ürünün ne olduğunu ve temel faydasını söylesin.
4. Tam {k.get('ozellik_sayisi', 5)} madde özellik yaz; her madde kısa olsun.
5. Meta açıklama en fazla {k.get('meta_en_cok', 160)} karakter.
6. Şu ifadeleri ASLA kullanma: {', '.join(k.get('yasakli_ifadeler') or [])}. Kanıtlanamaz üstünlük iddiası ("en iyi", "1 numara") ve sağlık iddiası yapma.
7. Anahtar kelimeler müşterinin gerçekten arayacağı Türkçe ifadeler olsun (küçük harf).
8. Doğal, akıcı Türkçe yaz; anahtar kelime doldurma yapma."""


@dataclass
class Sonuc:
    satir: int
    icerik: dict | None = None
    hata: str | None = None
    uyarilar: list[str] = field(default_factory=list)
    giris_token: int = 0
    cikis_token: int = 0


def urun_metni(kayit: dict) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in kayit.items()
                     if v is not None and str(v).strip() and str(v).lower() != "nan")


def kucuk(s: str) -> str:
    """Türkçe küçük harf (İ→i, I→ı)."""
    return s.replace("İ", "i").replace("I", "ı").lower()


def kontrol(ic: dict, ayar: dict) -> list[str]:
    k = ayar.get("kurallar") or {}
    u = []
    b = ic.get("baslik", "")
    if len(b) > int(k.get("baslik_en_cok", 100)):
        u.append(f"Başlık {len(b)} karakter (en çok {k.get('baslik_en_cok')})")
    if len(b) < int(k.get("baslik_en_az", 0)):
        u.append(f"Başlık kısa: {len(b)} karakter")
    meta = ic.get("meta_aciklama", "")
    if len(meta) > int(k.get("meta_en_cok", 160)):
        u.append(f"Meta açıklama {len(meta)} karakter (en çok {k.get('meta_en_cok')})")
    tum = kucuk(" ".join([b, ic.get("kisa_aciklama", ""), meta, *ic.get("aciklama", []), *ic.get("ozellikler", [])]))
    for y in k.get("yasakli_ifadeler") or []:
        if re.search(r"(?<!\w)" + re.escape(kucuk(y)) + r"(?!\w)", tum):
            u.append(f"Yasaklı ifade kullanılmış: '{y}'")
    if len(ic.get("ozellikler", [])) != int(k.get("ozellik_sayisi", 5)):
        u.append(f"Özellik sayısı {len(ic.get('ozellikler', []))}")
    if b.isupper():
        u.append("Başlık tamamen büyük harf")
    return u


def html_aciklama(ic: dict, imza: str = "") -> str:
    p = "".join(f"<p>{html.escape(x)}</p>" for x in ic.get("aciklama", []))
    li = "".join(f"<li>{html.escape(x)}</li>" for x in ic.get("ozellikler", []))
    return p + (f"<ul>{li}</ul>" if li else "") + (f"<p>{html.escape(imza)}</p>" if imza else "")


def uret(istemci, ayar: dict, kayit: dict, satir: int) -> Sonuc:
    yz = ayar.get("yapay_zeka") or {}
    ing = bool((ayar.get("kurallar") or {}).get("ingilizce"))
    try:
        ic, g, c = arac_cagir(istemci, yz.get("model", "claude-sonnet-5-5"), talimat(ayar),
                              f"ÜRÜN BİLGİLERİ:\n{urun_metni(kayit)}", _arac(ing), max_tokens=3000)
        for alan in ("aciklama", "ozellikler", "anahtar_kelimeler", "eksik_bilgi"):
            if isinstance(ic.get(alan), str):
                ic[alan] = [ic[alan]]
            ic[alan] = [str(x).strip() for x in ic.get(alan) or [] if str(x).strip()]
        for alan in ("baslik", "kisa_aciklama", "meta_aciklama"):
            ic[alan] = str(ic.get(alan) or "").strip()
        return Sonuc(satir, ic, None, kontrol(ic, ayar), g, c)
    except Exception as e:  # noqa: BLE001
        return Sonuc(satir, None, f"{type(e).__name__}: {str(e)[:150]}")


def toplu_uret(istemci, ayar: dict, df: pd.DataFrame, ilerleme: Callable[[int, int], None] | None = None) -> list[Sonuc]:
    kayitlar = df.to_dict("records")
    n = max(1, int((ayar.get("yapay_zeka") or {}).get("paralel_islem", 4)))
    sonuc: list[Sonuc] = []
    with ThreadPoolExecutor(max_workers=n) as h:
        isler = [h.submit(uret, istemci, ayar, k, i) for i, k in enumerate(kayitlar)]
        for j, f in enumerate(as_completed(isler), 1):
            sonuc.append(f.result())
            if ilerleme:
                ilerleme(j, len(isler))
    return sorted(sonuc, key=lambda s: s.satir)


def dosya_oku(ad: str, icerik: bytes) -> pd.DataFrame:
    if ad.lower().endswith((".xlsx", ".xls", ".xlsm")):
        df = pd.read_excel(io.BytesIO(icerik), dtype=str)
    else:
        for kod in ("utf-8-sig", "cp1254", "latin-1"):
            try:
                metin = icerik.decode(kod)
                break
            except UnicodeDecodeError:
                continue
        ilk = metin.split("\n", 1)[0]
        df = pd.read_csv(io.StringIO(metin), sep=";" if ilk.count(";") > ilk.count(",") else ",", dtype=str)
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def sonuc_tablosu(df: pd.DataFrame, sonuclar: list[Sonuc], ayar: dict) -> pd.DataFrame:
    imza = (ayar.get("marka") or {}).get("imza", "")
    ing = bool((ayar.get("kurallar") or {}).get("ingilizce"))
    satirlar = []
    for s in sonuclar:
        ic = s.icerik or {}
        r = {
            "Durum": "Hata" if s.hata else ("Kontrol et" if s.uyarilar else "Tamam"),
            "Yeni Başlık": ic.get("baslik"), "Başlık Uzunluğu": len(ic.get("baslik", "")) if ic else None,
            "Kısa Açıklama": ic.get("kisa_aciklama"),
            "Açıklama": "\n\n".join(ic.get("aciklama", [])) + (f"\n\n{imza}" if ic and imza else ""),
            "Özellikler": "\n".join(f"• {x}" for x in ic.get("ozellikler", [])),
            "Açıklama (HTML)": html_aciklama(ic, imza) if ic else None,
            "Anahtar Kelimeler": ", ".join(ic.get("anahtar_kelimeler", [])),
            "Meta Açıklama": ic.get("meta_aciklama"),
            "Eksik Bilgi": "; ".join(ic.get("eksik_bilgi", [])),
            "Uyarılar": s.hata or "; ".join(s.uyarilar),
        }
        if ing:
            r["EN Başlık"], r["EN Açıklama"] = ic.get("en_baslik"), ic.get("en_aciklama")
        satirlar.append(r)
    return pd.concat([df.reset_index(drop=True), pd.DataFrame(satirlar)], axis=1)


SORU_ARACI = {"name": "cevap", "description": "Müşteri sorusuna cevabı kaydeder.",
              "input_schema": {"type": "object", "properties": {
                  "cevap": {"type": "string"},
                  "bilgi_yetersiz": {"type": "boolean", "description": "Ürün bilgisi soruyu cevaplamaya yetmiyorsa true"}},
                  "required": ["cevap", "bilgi_yetersiz"]}}


def soru_cevapla(istemci, ayar: dict, urun: str, soru: str) -> tuple[dict, int, int]:
    m = ayar.get("marka") or {}
    sistem = (f"{m.get('ad', '')} mağazasının pazaryeri müşteri sorularını cevaplıyorsun. Ton: {m.get('ton', '')}\n"
              "SADECE verilen ürün bilgisine dayan. Bilgi yoksa uydurma; 'Bu konuda net bilgi veremiyoruz, mağazamıza mesaj "
              "atarsanız hemen kontrol edelim' gibi kibar bir cevap ver ve bilgi_yetersiz=true yap. "
              "Kısa yaz (en fazla 3 cümle), 'Merhaba' ile başla, iyi alışverişler dileyerek bitir.")
    return arac_cagir(istemci, (ayar.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5"), sistem,
                      f"ÜRÜN BİLGİSİ:\n{urun}\n\nMÜŞTERİ SORUSU: {soru}", SORU_ARACI, max_tokens=600)
