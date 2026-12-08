"""Teklif tutarlarını hesaplar ve tutarı yazıya çevirir."""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path


def yuvarla(x: float) -> float:
    return float(f"{x + (1e-9 if x >= 0 else -1e-9):.2f}")


@dataclass
class Kalem:
    ad: str
    miktar: float
    birim_fiyat: float
    birim: str = "Adet"
    kdv: float = 20
    iskonto: float = 0  # yüzde
    kod: str = ""
    aciklama: str = ""

    @property
    def brut(self) -> float:
        return yuvarla(self.miktar * yuvarla(self.birim_fiyat))

    @property
    def iskonto_tutari(self) -> float:
        return yuvarla(self.brut * self.iskonto / 100)

    @property
    def net(self) -> float:
        return yuvarla(self.brut - self.iskonto_tutari)


@dataclass
class Teklif:
    no: str
    tarih: date
    gecerlilik_gun: int
    musteri_unvan: str
    kalemler: list[Kalem]
    musteri_yetkili: str = ""
    musteri_adres: str = ""
    musteri_eposta: str = ""
    musteri_telefon: str = ""
    konu: str = ""
    giris: str = ""
    genel_iskonto: float = 0  # yüzde, ara toplama uygulanır
    para_birimi: str = "TL"
    notlar: list[str] = field(default_factory=list)

    @property
    def gecerlilik(self) -> date:
        return self.tarih + timedelta(days=self.gecerlilik_gun)

    @property
    def brut_toplam(self) -> float:
        return yuvarla(sum(k.brut for k in self.kalemler))

    @property
    def satir_iskontosu(self) -> float:
        return yuvarla(sum(k.iskonto_tutari for k in self.kalemler))

    @property
    def ara_toplam(self) -> float:
        return yuvarla(sum(k.net for k in self.kalemler))

    @property
    def genel_iskonto_tutari(self) -> float:
        return yuvarla(self.ara_toplam * self.genel_iskonto / 100)

    @property
    def matrah(self) -> float:
        return yuvarla(self.ara_toplam - self.genel_iskonto_tutari)

    @property
    def kdv_dagilimi(self) -> dict[float, float]:
        oran = 1 - self.genel_iskonto / 100
        d: dict[float, float] = {}
        for k in self.kalemler:
            d[k.kdv] = d.get(k.kdv, 0) + k.net * oran
        return {o: yuvarla(m * o / 100) for o, m in sorted(d.items()) if o}

    @property
    def kdv_toplam(self) -> float:
        return yuvarla(sum(self.kdv_dagilimi.values()))

    @property
    def genel_toplam(self) -> float:
        return yuvarla(self.matrah + self.kdv_toplam)


# ---------------------------------------------------------------- sayıyı yazıya çevirme
_BIR = ["", "Bir", "İki", "Üç", "Dört", "Beş", "Altı", "Yedi", "Sekiz", "Dokuz"]
_ON = ["", "On", "Yirmi", "Otuz", "Kırk", "Elli", "Altmış", "Yetmiş", "Seksen", "Doksan"]
_BUYUK = ["", "Bin", "Milyon", "Milyar", "Trilyon"]


def _uc(n: int) -> str:
    y, o, b = n // 100, (n // 10) % 10, n % 10
    return (("" if y == 1 else _BIR[y]) + "Yüz" if y else "") + _ON[o] + _BIR[b]


def tam_yazi(n: int) -> str:
    if n == 0:
        return "Sıfır"
    parcalar, i = [], 0
    while n:
        g = n % 1000
        if g:
            parcalar.append(("" if (i == 1 and g == 1) else _uc(g)) + _BUYUK[i])
        n //= 1000
        i += 1
    return "".join(reversed(parcalar))


def yaziyla(tutar: float, para: str = "TL") -> str:
    tutar = yuvarla(tutar)
    tam = int(tutar)
    kurus = int(round((tutar - tam) * 100))
    m = f"Yalnız {tam_yazi(tam)} {'Türk Lirası' if para == 'TL' else para}"
    if kurus:
        m += f" {tam_yazi(kurus)} {'Kuruş' if para == 'TL' else 'Cent'}"
    return m


# ---------------------------------------------------------------- teklif numarası
_KILIT = threading.Lock()


def numara_onerisi(on_ek: str, dosya: Path, yil: int | None = None) -> str:
    """Sayacı artırmadan sıradaki numarayı gösterir."""
    yil = yil or date.today().year
    try:
        n = int(json.loads(dosya.read_text(encoding="utf-8")).get(str(yil), 0)) + 1
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        n = 1
    return f"{on_ek}-{yil}-{n:04d}"


def numara_kullanildi(no: str, dosya: Path) -> None:
    """Kullanılan numarayı (elle değiştirilmiş olsa bile) sayaca işler."""
    import re as _re
    m = _re.search(r"(\d{4})-(\d+)$", no)
    if not m:
        return
    yil, n = m.group(1), int(m.group(2))
    with _KILIT:
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            veri = {}
        veri[yil] = max(int(veri.get(yil, 0)), n)
        try:
            dosya.parent.mkdir(parents=True, exist_ok=True)
            dosya.write_text(json.dumps(veri), encoding="utf-8")
        except OSError:
            pass


def sonraki_numara(on_ek: str, dosya: Path, yil: int | None = None) -> str:
    yil = yil or date.today().year
    with _KILIT:
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            veri = {}
        n = int(veri.get(str(yil), 0)) + 1
        veri[str(yil)] = n
        try:
            dosya.parent.mkdir(parents=True, exist_ok=True)
            dosya.write_text(json.dumps(veri), encoding="utf-8")
        except OSError:
            pass
    return f"{on_ek}-{yil}-{n:04d}"
