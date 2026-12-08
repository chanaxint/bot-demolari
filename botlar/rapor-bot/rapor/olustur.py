"""Panel ve otomatik gönderimin ortak kullandığı rapor üretim adımı."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import kullanim
from .analiz import Sonuc, analiz_et
from .veri import gider_hazirla, satis_hazirla
from .word import rapor_dosya_adi, word_olustur
from .yorum import Yorum, yorum_uret


@dataclass
class Rapor:
    sonuc: Sonuc
    yorum: Yorum
    word: bytes
    dosya_adi: str
    notlar: list[str]
    yz_hatasi: str | None
    maliyet_usd: float


def rapor_uret(satis: tuple[str, bytes], gider: tuple[str, bytes] | None, ayar: dict, istemci=None,
               son_tarih: date | None = None, sayac: bool = True) -> Rapor:
    sv = satis_hazirla(*satis, ayar)
    if sv.df.empty:
        raise ValueError("Satış dosyasında okunabilir satır bulunamadı (tarih ve tutar sütunlarını kontrol edin).")
    gv = gider_hazirla(*gider, ayar) if gider else None
    notlar = list(sv.notlar)
    if sv.atlanan_satir:
        notlar.append(f"Satış dosyasında tarihi veya tutarı okunamayan {sv.atlanan_satir} satır hesaba katılmadı.")
    if gv and gv.atlanan_satir:
        notlar.append(f"Gider dosyasında okunamayan {gv.atlanan_satir} satır hesaba katılmadı.")
    s = analiz_et(sv.df, gv.df if gv else None, ayar, son_tarih)
    y, hata = yorum_uret(s, istemci, ayar)
    model = (ayar.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5")
    maliyet = kullanim.maliyet_usd(y.giris_token, y.cikis_token, model, ayar)
    if sayac:
        try:
            kullanim.kaydet(y.kaynak == "yapay zeka", y.giris_token, y.cikis_token, maliyet)
        except OSError:
            pass
    return Rapor(s, y, word_olustur(s, y, ayar, notlar), rapor_dosya_adi(s, ayar), notlar, hata, maliyet)
