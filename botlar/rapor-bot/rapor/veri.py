"""Excel/CSV dosyalarını okur, sütunları tanır, veriyi standart biçime getirir."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

KOK = Path(__file__).resolve().parent.parent

ESANLAMLI = {
    "satis": {
        "tarih": ["tarih", "islem tarihi", "satis tarihi", "fatura tarihi", "fis tarihi", "date"],
        "urun": ["urun", "urun adi", "stok adi", "stok", "malzeme", "malzeme adi", "hizmet", "aciklama", "product", "item"],
        "kategori": ["kategori", "urun grubu", "grup", "stok grubu", "category"],
        "adet": ["adet", "miktar", "satis miktari", "qty", "quantity"],
        "tutar": ["tutar", "satis tutari", "net tutar", "toplam", "toplam tutar", "ciro", "satir toplami", "amount", "total"],
        "birim_fiyat": ["birim fiyat", "fiyat", "satis fiyati", "unit price", "price"],
        "maliyet": ["birim maliyet", "maliyet", "alis fiyati", "toplam maliyet", "cost", "unit cost"],
        "musteri": ["musteri", "cari", "cari adi", "musteri adi", "unvan", "customer"],
    },
    "gider": {
        "tarih": ["tarih", "odeme tarihi", "islem tarihi", "date"],
        "kalem": ["kalem", "gider kalemi", "kategori", "gider turu", "hesap", "aciklama", "category"],
        "tutar": ["tutar", "gider tutari", "toplam", "odenen", "amount"],
    },
}
ZORUNLU = {"satis": ["tarih"], "gider": ["tarih", "tutar"]}

_TR = str.maketrans("İIıĞğÜüŞşÖöÇç", "iiigguussoocc")


def normal_ad(s: str) -> str:
    s = str(s).translate(_TR).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def ayarlari_yukle(yol: Path | None = None) -> dict:
    with open(yol or KOK / "rapor.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def sayi_serisi(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)

    def cevir(x):
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return None
        if isinstance(x, (int, float)):
            return float(x)
        t = str(x).strip().replace("TL", "").replace("₺", "").replace(" ", "").replace("\xa0", "")
        if not t:
            return None
        neg = t.startswith("(") and t.endswith(")")
        t = t.strip("()")
        if "," in t and "." in t:
            t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
        elif "," in t:
            t = t.replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):  # 1.000 / 22.000 → binlik ayırıcı
            t = t.replace(".", "")
        try:
            v = float(t)
            return -v if neg else v
        except ValueError:
            return None

    return s.map(cevir).astype(float)


def tarih_serisi(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.dt.normalize()
    if pd.api.types.is_numeric_dtype(s):  # Excel seri numarası
        return pd.to_datetime(s, unit="D", origin="1899-12-30", errors="coerce").dt.normalize()
    m = s.astype(str).str.strip()
    iso = m.str.match(r"^\d{4}-\d{2}-\d{2}")
    sonuc = pd.to_datetime(m.where(iso), errors="coerce", format="mixed")
    tr = pd.to_datetime(m.where(~iso).str.replace(r"[./]", ".", regex=True), errors="coerce", dayfirst=True, format="mixed")
    return sonuc.fillna(tr).dt.normalize()


@dataclass
class Veri:
    df: pd.DataFrame
    eslesme: dict[str, str]
    atlanan_satir: int = 0
    notlar: list[str] = field(default_factory=list)


def dosya_oku(ad: str, icerik: bytes) -> pd.DataFrame:
    uz = ad.rsplit(".", 1)[-1].lower()
    if uz in ("xlsx", "xlsm", "xls"):
        ham = pd.read_excel(io.BytesIO(icerik), header=None)
    elif uz in ("csv", "txt"):
        for kod in ("utf-8-sig", "cp1254", "latin-1"):
            try:
                metin = icerik.decode(kod)
                break
            except UnicodeDecodeError:
                continue
        ayirici = ";" if metin.split("\n", 1)[0].count(";") > metin.split("\n", 1)[0].count(",") else ","
        ham = pd.read_csv(io.StringIO(metin), sep=ayirici, header=None, dtype=str)
    else:
        raise ValueError(f"Desteklenmeyen dosya türü: .{uz} (Excel veya CSV yükleyin)")
    # Başlık satırını bul (ilk 15 satırda en çok tanınan sütun adı olan satır)
    tum = {normal_ad(x) for liste in ESANLAMLI["satis"].values() for x in liste} | \
          {normal_ad(x) for liste in ESANLAMLI["gider"].values() for x in liste}
    en_iyi, puan = 0, -1
    for i in range(min(15, len(ham))):
        p = sum(normal_ad(v) in tum for v in ham.iloc[i].tolist() if pd.notna(v))
        if p > puan:
            en_iyi, puan = i, p
    df = ham.iloc[en_iyi + 1:].copy()
    df.columns = [str(c).strip() if pd.notna(c) else f"Sütun{j}" for j, c in enumerate(ham.iloc[en_iyi])]
    return df.dropna(how="all")


def sutun_esle(df: pd.DataFrame, tur: str, elle: dict | None) -> dict[str, str]:
    elle = {k: v for k, v in (elle or {}).items() if v}
    normaller = {normal_ad(c): c for c in df.columns}
    eslesme: dict[str, str] = {}
    for alan, adaylar in ESANLAMLI[tur].items():
        if alan in elle:
            if elle[alan] not in df.columns:
                raise ValueError(f"Ayarlardaki '{elle[alan]}' sütunu dosyada yok. Dosyadaki sütunlar: {', '.join(map(str, df.columns))}")
            eslesme[alan] = elle[alan]
            continue
        for aday in adaylar:
            if aday in normaller and normaller[aday] not in eslesme.values():
                eslesme[alan] = normaller[aday]
                break
    eksik = [a for a in ZORUNLU[tur] if a not in eslesme]
    if tur == "satis" and "tutar" not in eslesme and not {"adet", "birim_fiyat"} <= eslesme.keys():
        eksik.append("tutar (veya adet + birim fiyat)")
    if eksik:
        raise ValueError(f"Şu sütunlar bulunamadı: {', '.join(eksik)}. Dosyadaki sütunlar: "
                         f"{', '.join(map(str, df.columns))}. rapor.yaml içindeki 'sutunlar' bölümünden eşleştirin.")
    return eslesme


def satis_hazirla(ad: str, icerik: bytes, ayar: dict) -> Veri:
    df = dosya_oku(ad, icerik)
    es = sutun_esle(df, "satis", ((ayar.get("sutunlar") or {}).get("satis")))
    v = pd.DataFrame({"tarih": tarih_serisi(df[es["tarih"]])})
    v["urun"] = df[es["urun"]].astype(str).str.strip() if "urun" in es else "(Ürün belirtilmemiş)"
    v["kategori"] = df[es["kategori"]].astype(str).str.strip() if "kategori" in es else None
    v["musteri"] = df[es["musteri"]].astype(str).str.strip() if "musteri" in es else None
    v["adet"] = sayi_serisi(df[es["adet"]]) if "adet" in es else None
    if "tutar" in es:
        v["tutar"] = sayi_serisi(df[es["tutar"]])
    else:
        v["tutar"] = v["adet"] * sayi_serisi(df[es["birim_fiyat"]])
    notlar = []
    if "maliyet" in es:
        m = sayi_serisi(df[es["maliyet"]])
        birim = "birim" in normal_ad(es["maliyet"]) or "alis fiyati" in normal_ad(es["maliyet"])
        adet_var = "adet" in es
        if not birim and adet_var and "toplam" not in normal_ad(es["maliyet"]):
            # Maliyet sütunu birim mi toplam mı? Tutarla karşılaştırarak karar ver.
            oran = (m / v["tutar"]).median()
            birim = bool(pd.notna(oran) and oran < 0.25 and (v["adet"].median() or 1) > 2)
        v["maliyet"] = m * v["adet"] if birim and adet_var else m
        notlar.append(f"Maliyet sütunu '{es['maliyet']}' {'birim maliyet' if birim else 'toplam maliyet'} olarak kullanıldı.")
    else:
        v["maliyet"] = None
    once = len(v)
    v = v.dropna(subset=["tarih", "tutar"])
    return Veri(v.reset_index(drop=True), es, once - len(v), notlar)


def gider_hazirla(ad: str, icerik: bytes, ayar: dict) -> Veri:
    df = dosya_oku(ad, icerik)
    es = sutun_esle(df, "gider", ((ayar.get("sutunlar") or {}).get("gider")))
    v = pd.DataFrame({"tarih": tarih_serisi(df[es["tarih"]]), "tutar": sayi_serisi(df[es["tutar"]]).abs()})
    v["kalem"] = df[es["kalem"]].astype(str).str.strip() if "kalem" in es else "Gider"
    once = len(v)
    v = v.dropna(subset=["tarih", "tutar"])
    return Veri(v.reset_index(drop=True), es, once - len(v))
