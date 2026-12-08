"""Rakamları hesaplar. Bütün sayılar burada, kodla hesaplanır; yapay zeka sayı üretmez."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


@dataclass
class Donem:
    ad: str
    bas: date
    bit: date  # dahil

    def etiket(self) -> str:
        if self.bas.year == self.bit.year:
            if self.bas.month == self.bit.month:
                return f"{self.bas.day}–{self.bit.day} {AYLAR[self.bit.month - 1]} {self.bit.year}"
            return f"{self.bas.day} {AYLAR[self.bas.month - 1]} – {self.bit.day} {AYLAR[self.bit.month - 1]} {self.bit.year}"
        return f"{self.bas:%d.%m.%Y} – {self.bit:%d.%m.%Y}"


@dataclass
class Sonuc:
    bu: Donem
    onceki: Donem
    ozet: dict
    urunler: pd.DataFrame
    kategoriler: pd.DataFrame
    gunluk: pd.DataFrame
    musteriler: pd.DataFrame | None
    giderler: pd.DataFrame | None
    maliyet_alti: pd.DataFrame
    marj_dusen: pd.DataFrame
    yukselenler: pd.DataFrame
    dusenler: pd.DataFrame
    yeni_urunler: list[str]
    satmayan_urunler: list[str]
    uyarilar: list[str] = field(default_factory=list)


def donemler(son: date, tur: str) -> tuple[Donem, Donem]:
    if tur == "ay":
        bas = son.replace(day=1)
        gun = (son - bas).days
        onceki_bas = (bas - timedelta(days=1)).replace(day=1)
        onceki_bit = min(onceki_bas + timedelta(days=gun), bas - timedelta(days=1))
        return Donem("Bu ay", bas, son), Donem("Geçen ay (aynı günler)", onceki_bas, onceki_bit)
    return (Donem("Son 7 gün", son - timedelta(days=6), son),
            Donem("Önceki 7 gün", son - timedelta(days=13), son - timedelta(days=7)))


def _degisim(yeni: float, eski: float) -> float | None:
    if eski in (0, None) or pd.isna(eski):
        return None
    return round((yeni - eski) / abs(eski) * 100, 1)


def _filtre(df: pd.DataFrame, d: Donem) -> pd.DataFrame:
    return df[(df["tarih"] >= pd.Timestamp(d.bas)) & (df["tarih"] <= pd.Timestamp(d.bit))]


def analiz_et(satis: pd.DataFrame, gider: pd.DataFrame | None, ayar: dict, son_tarih: date | None = None) -> Sonuc:
    r = ayar.get("rapor") or {}
    ilk_n = int(r.get("ilk_n", 10))
    esik = float(r.get("dusus_esik_tl", 1000))
    marj_esik = float(r.get("marj_dusus_esik_puan", 5))
    son = son_tarih or satis["tarih"].max().date()
    bu, onc = donemler(son, r.get("donem", "hafta"))
    S, O = _filtre(satis, bu), _filtre(satis, onc)
    maliyet_var = "maliyet" in satis and satis["maliyet"].notna().any()
    adet_var = "adet" in satis and satis["adet"].notna().any()
    uyarilar = []
    if S.empty:
        uyarilar.append(f"{bu.etiket()} döneminde satış kaydı yok.")
    if O.empty:
        uyarilar.append("Karşılaştırma dönemi için veri yok; değişim oranları hesaplanamadı.")

    def ozetle(df):
        ciro = float(df["tutar"].sum())
        o = {"ciro": round(ciro, 2), "satir": int(len(df)), "gun": int(df["tarih"].nunique())}
        if adet_var:
            o["adet"] = round(float(df["adet"].sum()), 2)
        if maliyet_var:
            mal = float(df["maliyet"].sum())
            o["brut_kar"] = round(ciro - mal, 2)
            o["marj"] = round((ciro - mal) / ciro * 100, 1) if ciro else None
        if df["musteri"].notna().any() if "musteri" in df else False:
            o["musteri"] = int(df["musteri"].nunique())
        o["gunluk_ort"] = round(ciro / max(o["gun"], 1), 2)
        return o

    ob, oo = ozetle(S), ozetle(O)
    ozet = {"bu": ob, "onceki": oo, "degisim": {k: _degisim(ob[k], oo.get(k)) for k in ob if k not in ("marj",)}}
    if "marj" in ob and oo.get("marj") is not None and ob.get("marj") is not None:
        ozet["degisim"]["marj_puan"] = round(ob["marj"] - oo["marj"], 1)

    # Ürünler
    def grupla(df, anahtar):
        ag = {"ciro": ("tutar", "sum")}
        if adet_var:
            ag["adet"] = ("adet", "sum")
        if maliyet_var:
            ag["maliyet"] = ("maliyet", "sum")
        return df.groupby(anahtar).agg(**ag)

    ub, uo = grupla(S, "urun"), grupla(O, "urun")
    u = ub.join(uo, how="outer", rsuffix="_onceki").fillna(0)
    u["degisim"] = [_degisim(a, b) for a, b in zip(u["ciro"], u["ciro_onceki"])]
    u["fark"] = u["ciro"] - u["ciro_onceki"]
    if maliyet_var:
        u["marj"] = ((u["ciro"] - u["maliyet"]) / u["ciro"].where(u["ciro"] != 0) * 100).round(1)
        u["marj_onceki"] = ((u["ciro_onceki"] - u["maliyet_onceki"]) / u["ciro_onceki"].where(u["ciro_onceki"] != 0) * 100).round(1)
    u = u.sort_values("ciro", ascending=False)
    toplam = u["ciro"].sum()
    u["pay"] = (u["ciro"] / toplam * 100).round(1) if toplam else 0

    yukselen = u[(u["ciro_onceki"] >= esik) & (u["fark"] > 0)].sort_values("fark", ascending=False).head(5)
    dusen = u[(u["ciro_onceki"] >= esik) & (u["fark"] < 0)].sort_values("fark").head(5)
    yeni = u[(u["ciro_onceki"] == 0) & (u["ciro"] > 0)].index.tolist()[:10] if not O.empty else []
    satmayan = u[(u["ciro_onceki"] >= esik) & (u["ciro"] == 0)].index.tolist()[:10]

    if maliyet_var:
        md = u[(u["ciro"] > 0) & (u["ciro_onceki"] > 0) & ((u["marj_onceki"] - u["marj"]) >= marj_esik)].copy()
        md["marj_dusus"] = (md["marj_onceki"] - md["marj"]).round(1)
        marj_dusen = md.sort_values("marj_dusus", ascending=False).head(10)
        ma = S[S["maliyet"].notna() & (S["tutar"] < S["maliyet"])]
        maliyet_alti = ma.groupby("urun").agg(satir=("tutar", "size"), ciro=("tutar", "sum"), maliyet=("maliyet", "sum"))
        maliyet_alti["zarar"] = (maliyet_alti["maliyet"] - maliyet_alti["ciro"]).round(2)
        maliyet_alti = maliyet_alti.sort_values("zarar", ascending=False)
    else:
        marj_dusen = maliyet_alti = pd.DataFrame()

    # Kategoriler
    if S["kategori"].notna().any() if "kategori" in S else False:
        kb, ko = grupla(S, "kategori"), grupla(O, "kategori")
        kat = kb.join(ko, how="outer", rsuffix="_onceki").fillna(0).sort_values("ciro", ascending=False)
        kat["degisim"] = [_degisim(a, b) for a, b in zip(kat["ciro"], kat["ciro_onceki"])]
        if maliyet_var:
            kat["marj"] = ((kat["ciro"] - kat["maliyet"]) / kat["ciro"].where(kat["ciro"] != 0) * 100).round(1)
    else:
        kat = pd.DataFrame()

    # Günlük seri (iki dönem gün sırasına göre hizalı)
    def seri(df, d):
        gunler = pd.date_range(d.bas, d.bit)
        return df.groupby("tarih")["tutar"].sum().reindex(gunler, fill_value=0)
    sb, so = seri(S, bu), seri(O, onc)
    onceki_degerler = list(so.values[:len(sb)]) + [None] * max(0, len(sb) - len(so))
    gunluk = pd.DataFrame({"tarih": sb.index, "bu": sb.values, "onceki": onceki_degerler})

    # Müşteriler
    musteriler = None
    if "musteri" in S and S["musteri"].notna().any():
        mb = S.groupby("musteri")["tutar"].sum()
        mo = O.groupby("musteri")["tutar"].sum()
        musteriler = pd.DataFrame({"ciro": mb, "ciro_onceki": mo}).fillna(0).sort_values("ciro", ascending=False)
        musteriler["degisim"] = [_degisim(a, b) for a, b in zip(musteriler["ciro"], musteriler["ciro_onceki"])]
        musteriler = musteriler.head(ilk_n)
        ozet["bu"]["ilk5_musteri_payi"] = round(float(mb.sort_values(ascending=False).head(5).sum() / mb.sum() * 100), 1) if mb.sum() else None

    # Giderler
    giderler = None
    if gider is not None and not gider.empty:
        gb, go = _filtre(gider, bu), _filtre(gider, onc)
        giderler = pd.DataFrame({"tutar": gb.groupby("kalem")["tutar"].sum(),
                                 "tutar_onceki": go.groupby("kalem")["tutar"].sum()}).fillna(0)
        giderler = giderler.sort_values("tutar", ascending=False)
        giderler["degisim"] = [_degisim(a, b) for a, b in zip(giderler["tutar"], giderler["tutar_onceki"])]
        tg, tgo = float(gb["tutar"].sum()), float(go["tutar"].sum())
        ozet["bu"]["gider"], ozet["onceki"]["gider"] = round(tg, 2), round(tgo, 2)
        ozet["degisim"]["gider"] = _degisim(tg, tgo)
        if maliyet_var:
            ozet["bu"]["net"] = round(ob["brut_kar"] - tg, 2)
            ozet["onceki"]["net"] = round(oo.get("brut_kar", 0) - tgo, 2)
            ozet["degisim"]["net"] = _degisim(ozet["bu"]["net"], ozet["onceki"]["net"])

    return Sonuc(bu, onc, ozet, u.head(ilk_n), kat, gunluk, musteriler, giderler,
                 maliyet_alti, marj_dusen, yukselen, dusen, yeni, satmayan, uyarilar)


def _temizle(x):
    if isinstance(x, dict):
        return {k: _temizle(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_temizle(v) for v in x]
    if isinstance(x, float) and x != x:  # NaN
        return None
    if hasattr(x, "item"):  # numpy sayıları
        return _temizle(x.item())
    return x


def yz_icin_ozet(s: Sonuc) -> dict:
    return _temizle(_yz_ham(s))


def _yz_ham(s: Sonuc) -> dict:
    """Yapay zekaya gönderilecek, sadece hesaplanmış rakamları içeren özet."""
    def kayitlar(df, sutunlar, n=10):
        if df is None or df.empty:
            return []
        d = df.reset_index().head(n)
        return [{k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items() if k in sutunlar or k in ("urun", "kategori", "musteri", "kalem")}
                for r in d.to_dict("records")]
    return {
        "donem": {"bu": s.bu.etiket(), "onceki": s.onceki.etiket()},
        "ozet": s.ozet,
        "en_cok_satan_urunler": kayitlar(s.urunler, {"ciro", "ciro_onceki", "degisim", "pay", "marj"}),
        "en_cok_artan": kayitlar(s.yukselenler, {"ciro", "ciro_onceki", "fark", "degisim"}),
        "en_cok_dusen": kayitlar(s.dusenler, {"ciro", "ciro_onceki", "fark", "degisim"}),
        "kategoriler": kayitlar(s.kategoriler, {"ciro", "ciro_onceki", "degisim", "marj"}),
        "maliyetin_altinda_satilan": kayitlar(s.maliyet_alti, {"satir", "ciro", "maliyet", "zarar"}),
        "marji_dusen_urunler": kayitlar(s.marj_dusen, {"marj", "marj_onceki", "marj_dusus"}),
        "en_buyuk_musteriler": kayitlar(s.musteriler, {"ciro", "ciro_onceki", "degisim"}, 5),
        "giderler": kayitlar(s.giderler, {"tutar", "tutar_onceki", "degisim"}),
        "yeni_satilan_urunler": s.yeni_urunler,
        "bu_donem_hic_satmayan_urunler": s.satmayan_urunler,
        "veri_uyarilari": s.uyarilar,
    }
