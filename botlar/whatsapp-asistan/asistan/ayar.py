"""İşletme ayarlarını yükler ve asistan talimatını oluşturur."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

KOK = Path(__file__).resolve().parent.parent
SAAT_DILIMI = ZoneInfo("Europe/Istanbul")
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def ayarlari_yukle(yol: Path | None = None) -> dict:
    yol = yol or Path(os.environ.get("ISLETME_DOSYASI", KOK / "isletme.yaml"))
    with open(yol, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def simdi() -> datetime:
    return datetime.now(SAAT_DILIMI)


def acik_mi(ayar: dict, an: datetime | None = None) -> bool:
    an = an or simdi()
    aralik = str((ayar.get("calisma_saatleri") or {}).get(GUNLER[an.weekday()], "")).strip()
    if "-" not in aralik:
        return False
    try:
        bas, bit = (datetime.strptime(x.strip(), "%H:%M").time() for x in aralik.split("-", 1))
    except ValueError:
        return False
    return bas <= an.time() < bit


def _liste(baslik: str, satirlar: list[str]) -> str:
    return f"## {baslik}\n" + "\n".join(f"- {s}" for s in satirlar) if satirlar else ""


def sistem_talimati(ayar: dict, an: datetime | None = None) -> str:
    an = an or simdi()
    i = ayar.get("isletme") or {}
    m = ayar.get("mesajlar") or {}
    bolumler = [
        f"""Sen {i.get('ad', 'işletme')} adlı {i.get('sektor', 'işletme')}nin WhatsApp asistanısın.
Müşterilerle Türkçe yazışıyorsun. Konuşma tarzın: {ayar.get('ton', 'nazik ve kısa')}

Şu an: {GUNLER[an.weekday()]} {an:%d.%m.%Y %H:%M} (İstanbul). İşletme şu an {'AÇIK' if acik_mi(ayar, an) else 'KAPALI'}.

# KESİN KURALLAR
1. SADECE aşağıdaki "İşletme bilgileri" bölümündeki bilgileri kullan. Orada olmayan fiyat, hizmet, kampanya, tarih veya bilgi UYDURMA.
2. Bilmediğin bir şey sorulursa "Bu konuda net bilgi veremiyorum" de ve ekibe iletmeyi teklif et; kabul ederse personele_devret aracını kullan.
3. Randevu saatini KESİNLEŞTİRME; uygunluğu göremiyorsun. Müşterinin istediği hizmeti ve gün/saat tercihini al, talep_kaydet ile kaydet ve "ekibimiz uygunluğu kontrol edip onaylayacak" de.
4. Talep kaydetmeden önce gerekli bilgileri (hizmet, tercih edilen gün/saat, isim) sor. Telefon numarasını SORMA; WhatsApp numarası zaten kayıtlı.
5. Aşağıdaki personele devir durumlarından biri oluşursa personele_devret aracını kullan.
6. Mesajların kısa olsun (WhatsApp için en fazla 3-4 kısa cümle). Uzun liste gerekiyorsa madde işareti kullan.
7. Rakip işletmeler, siyaset, din veya işletmeyle ilgisiz konularda sohbet etme; nazikçe konuya dön.
8. Müşteriden TC kimlik no, kart bilgisi, şifre gibi bilgiler İSTEME. Müşteri paylaşırsa gerekmediğini söyle.
9. Kendini insan gibi tanıtma; sorulursa dijital asistan olduğunu söyle.""",
        "# İŞLETME BİLGİLERİ",
        _liste("İletişim", [f"{k}: {v}" for k, v in (
            ("Adres", i.get("adres")), ("Konum", i.get("konum_linki")), ("Telefon", i.get("telefon")),
            ("Web", i.get("web")), ("Instagram", i.get("instagram"))) if v]),
        _liste("Çalışma saatleri", [f"{g}: {s}" for g, s in (ayar.get("calisma_saatleri") or {}).items()]),
        _liste("Hizmetler ve fiyatlar", [
            " · ".join(str(x) for x in (h.get("ad"), h.get("sure"), h.get("fiyat")) if x)
            for h in ayar.get("hizmetler") or []]),
        _liste("Güncel kampanyalar", ayar.get("kampanyalar") or []),
        "## Sık sorulan sorular\n" + "\n".join(
            f"S: {s.get('soru')}\nC: {s.get('cevap')}" for s in ayar.get("sss") or []),
        _liste("Personele devir durumları", ayar.get("personele_devir_durumlari") or []),
    ]
    if m.get("karsilama"):
        bolumler.append(f"## İlk mesaj\nKonuşmanın ilk cevabında şu karşılamayı kullan (gerekirse kısalt): {m['karsilama']}"
                        + (f"\nİlk cevabın sonuna şu notu ekle: {m['kvkk']}" if m.get("kvkk") else ""))
    return "\n\n".join(b for b in bolumler if b)
