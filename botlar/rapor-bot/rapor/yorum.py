"""Raporun yorum bölümünü yazar: Claude ile (varsa) ya da kurallarla."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .analiz import Sonuc, yz_icin_ozet
from .bicim import tl, yuzde

ARAC = {
    "name": "rapor_yorumu",
    "description": "Yönetici raporunun yorum bölümlerini kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "ozet": {"type": "string", "description": "Yönetici özeti: 3-5 cümle, en önemli gelişmeler."},
            "dikkat": {"type": "array", "items": {"type": "string"}, "description": "Dikkat edilmesi gereken 2-5 konu."},
            "oneriler": {"type": "array", "items": {"type": "string"}, "description": "Somut, uygulanabilir 2-5 öneri."},
        },
        "required": ["ozet", "dikkat", "oneriler"],
    },
}

TALIMAT = """Sen bir KOBİ'nin patronuna haftalık/aylık rapor hazırlayan deneyimli bir finans analistisin.
Sana verilen JSON, işletmenin satış verisinden KODLA HESAPLANMIŞ rakamlardır.

Kurallar:
- SADECE JSON'daki rakamları kullan. Yeni rakam hesaplama, tahmin etme, yuvarlayarak değiştirme.
- Rakamları Türkçe biçimde yaz: 1.234.567 TL, %12,5.
- JSON'da olmayan sebepler uydurma (hava durumu, rakip, kampanya vb.). Olası sebepleri "olabilir" diye ve sadece veriden çıkarılabiliyorsa söyle.
- Sade, patronun anlayacağı dille yaz; muhasebe jargonu kullanma.
- Öneriler somut olsun: hangi ürün, ne yapılmalı (ör. "X ürününün satış fiyatı maliyetin altında; fiyatı güncelleyin").
- Veri uyarıları varsa özet içinde belirt.
- rapor_yorumu aracıyla kaydet."""


@dataclass
class Yorum:
    ozet: str
    dikkat: list[str] = field(default_factory=list)
    oneriler: list[str] = field(default_factory=list)
    kaynak: str = "otomatik"
    giris_token: int = 0
    cikis_token: int = 0


def kurallarla(s: Sonuc) -> Yorum:
    b, o, d = s.ozet["bu"], s.ozet["onceki"], s.ozet["degisim"]
    cumleler = [f"{s.bu.etiket()} döneminde ciro {tl(b['ciro'])} oldu"
                + (f"; önceki döneme göre {yuzde(abs(d['ciro']), False)} {'arttı' if d['ciro'] >= 0 else 'azaldı'}." if d.get("ciro") is not None else ".")]
    if b.get("marj") is not None:
        c = f"Brüt kâr {tl(b['brut_kar'])}, kâr marjı {yuzde(b['marj'], False)}"
        if d.get("marj_puan") is not None:
            c += f" (önceki dönem {yuzde(o['marj'], False)})"
        cumleler.append(c + ".")
    if b.get("gider") is not None:
        cumleler.append(f"Toplam gider {tl(b['gider'])}" + (f", net sonuç {tl(b['net'])}." if "net" in b else "."))
    if not s.urunler.empty:
        u = s.urunler.index[0]
        cumleler.append(f"En çok satan ürün {u} ({tl(s.urunler.iloc[0]['ciro'])}).")
    dikkat, oneri = [], []
    for urun, r in s.maliyet_alti.head(3).iterrows():
        dikkat.append(f"{urun} maliyetinin altında satılmış ({r['satir']:.0f} satış, zarar {tl(r['zarar'])}).")
        oneri.append(f"{urun} için satış fiyatını veya maliyet kaydını kontrol edin.")
    for urun, r in s.marj_dusen.head(3).iterrows():
        dikkat.append(f"{urun} ürününün kâr marjı {yuzde(r['marj_onceki'], False)} → {yuzde(r['marj'], False)} düştü.")
        oneri.append(f"{urun} alış fiyatı artmış olabilir; satış fiyatını güncellemeyi değerlendirin.")
    for urun, r in s.dusenler.head(3).iterrows():
        dikkat.append(f"{urun} satışı {tl(-r['fark'])} azaldı ({yuzde(r['degisim'])}).")
    if s.giderler is not None and not s.giderler.empty:
        yeni_gider = s.giderler[(s.giderler["tutar_onceki"] == 0) & (s.giderler["tutar"] > 0)]
        if not yeni_gider.empty:
            dikkat.append("Önceki dönemde olmayan giderler bu döneme yansıdı: " + ", ".join(
                f"{k} ({tl(v)})" for k, v in yeni_gider["tutar"].head(4).items())
                + ". Kira, maaş gibi aylık giderler haftalık karşılaştırmayı bozabilir.")
    if s.satmayan_urunler:
        dikkat.append("Önceki dönemde satan ama bu dönem hiç satmayan ürünler: " + ", ".join(s.satmayan_urunler[:5]) + ".")
        oneri.append("Hiç satmayan ürünlerin stok durumunu kontrol edin.")
    dikkat += s.uyarilar
    return Yorum(" ".join(cumleler), dikkat[:8], oneri[:5] or ["Belirgin bir risk görünmüyor; mevcut fiyatlama ve stok düzenini sürdürün."])


def claude_ile(s: Sonuc, istemci, model: str, firma: str) -> Yorum:
    veri = yz_icin_ozet(s)
    cevap = istemci.messages.create(
        model=model, max_tokens=8000, tools=[ARAC],
        system=TALIMAT + f"\n\nCevabını yalnızca `{ARAC['name']}` aracını çağırarak ver; araç dışında metin yazma.",
        messages=[{"role": "user", "content": f"Firma: {firma}\n\nHesaplanmış rakamlar (JSON):\n"
                                              f"{json.dumps(veri, ensure_ascii=False, default=str)}"}],
    )
    u = getattr(cevap, "usage", None)
    for b in cevap.content:
        if getattr(b, "type", None) == "tool_use":
            g = b.input or {}
            return Yorum(str(g.get("ozet", "")).strip(), [str(x) for x in g.get("dikkat") or []],
                         [str(x) for x in g.get("oneriler") or []], "yapay zeka",
                         int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0))
    raise RuntimeError("Yapay zeka yorum döndürmedi")


def yorum_uret(s: Sonuc, istemci, ayar: dict) -> tuple[Yorum, str | None]:
    """(yorum, hata mesajı) döndürür. Claude başarısız olursa kurallara geri döner."""
    if istemci is None:
        return kurallarla(s), None
    try:
        model = (ayar.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5")
        firma = (ayar.get("firma") or {}).get("unvan", "")
        y = claude_ile(s, istemci, model, firma)
        if not y.ozet:
            raise RuntimeError("Boş yorum")
        return y, None
    except Exception as e:  # noqa: BLE001
        return kurallarla(s), f"Yapay zeka yorumu alınamadı ({type(e).__name__}); yorumlar otomatik üretildi."
