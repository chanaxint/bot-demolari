"""Açık faturaları okur, vade yaşlandırması yapar, müşteri bazında hatırlatma mesajı hazırlar."""
from __future__ import annotations

import io
import re
import urllib.parse
from dataclasses import dataclass
from datetime import date

import pandas as pd

_TR = str.maketrans("İIıĞğÜüŞşÖöÇç", "iiigguussoocc")
ESANLAMLI = {
    "musteri": ["musteri", "cari", "cari adi", "cari unvan", "musteri adi", "unvan", "firma"],
    "fatura_no": ["fatura no", "belge no", "evrak no", "fatura numarasi", "fis no"],
    "fatura_tarihi": ["fatura tarihi", "tarih", "belge tarihi", "islem tarihi"],
    "vade": ["vade", "vade tarihi", "son odeme tarihi", "odeme tarihi"],
    "tutar": ["tutar", "fatura tutari", "toplam", "borc", "genel toplam"],
    "odenen": ["odenen", "tahsil edilen", "odenen tutar", "alacak"],
    "kalan": ["kalan", "kalan tutar", "bakiye", "acik tutar", "kalan bakiye"],
    "telefon": ["telefon", "tel", "cep", "gsm", "cep telefonu", "telefon no"],
    "eposta": ["eposta", "e posta", "email", "e mail", "mail"],
}
DILIMLER = [("Vadesi gelmemiş", -10**6, 0), ("1-30 gün", 1, 30), ("31-60 gün", 31, 60), ("61-90 gün", 61, 90), ("90+ gün", 91, 10**6)]


def _ad(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).translate(_TR).lower()).strip()


def _sayi(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    t = str(x).strip().replace("TL", "").replace("₺", "").replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):  # 1.000 / 22.000 → binlik ayırıcı
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _tarih(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.dt.normalize()
    m = s.astype(str).str.strip()
    iso = m.str.match(r"^\d{4}-\d{2}-\d{2}")
    a = pd.to_datetime(m.where(iso), errors="coerce", format="mixed")
    b = pd.to_datetime(m.where(~iso), errors="coerce", dayfirst=True, format="mixed")
    return a.fillna(b).dt.normalize()


def telefon_duzelt(tel, ulke: str = "90") -> str | None:
    if tel is None or (isinstance(tel, float) and pd.isna(tel)):
        return None
    d = re.sub(r"\D", "", str(tel).split(".")[0] if isinstance(tel, float) else str(tel))
    if d.startswith("00"):
        d = d[2:]
    if ulke == "90":
        if len(d) == 11 and d.startswith("0"):
            d = "90" + d[1:]
        elif len(d) == 10 and d.startswith("5"):
            d = "90" + d
    return d if len(d) >= 11 else None


def dosya_oku(ad: str, icerik: bytes) -> pd.DataFrame:
    uz = ad.rsplit(".", 1)[-1].lower()
    if uz in ("xlsx", "xls", "xlsm"):
        ham = pd.read_excel(io.BytesIO(icerik), header=None, dtype=object)
    else:
        for kod in ("utf-8-sig", "cp1254", "latin-1"):
            try:
                metin = icerik.decode(kod)
                break
            except UnicodeDecodeError:
                continue
        ilk = metin.split("\n", 1)[0]
        ham = pd.read_csv(io.StringIO(metin), sep=";" if ilk.count(";") > ilk.count(",") else ",", header=None, dtype=str)
    tum = {x for v in ESANLAMLI.values() for x in v}
    en_iyi = max(range(min(15, len(ham))), key=lambda i: sum(_ad(v) in tum for v in ham.iloc[i] if pd.notna(v)))
    df = ham.iloc[en_iyi + 1:].copy()
    df.columns = [str(c).strip() if pd.notna(c) else f"Sütun{j}" for j, c in enumerate(ham.iloc[en_iyi])]
    return df.dropna(how="all")


def hazirla(ad: str, icerik: bytes, ayar: dict, bugun: date) -> tuple[pd.DataFrame, list[str]]:
    df = dosya_oku(ad, icerik)
    elle = {k: v for k, v in (ayar.get("sutunlar") or {}).items() if v}
    normal = {_ad(c): c for c in df.columns}
    es = {}
    for alan, adaylar in ESANLAMLI.items():
        if alan in elle:
            if elle[alan] not in df.columns:
                raise ValueError(f"Ayarlardaki '{elle[alan]}' sütunu dosyada yok. Sütunlar: {', '.join(df.columns)}")
            es[alan] = elle[alan]
        else:
            for aday in adaylar:
                if aday in normal and normal[aday] not in es.values():
                    es[alan] = normal[aday]
                    break
    eksik = [a for a in ("musteri",) if a not in es]
    if "kalan" not in es and "tutar" not in es:
        eksik.append("tutar veya kalan")
    if "vade" not in es and "fatura_tarihi" not in es:
        eksik.append("vade tarihi veya fatura tarihi")
    if eksik:
        raise ValueError(f"Şu sütunlar bulunamadı: {', '.join(eksik)}. Dosyadaki sütunlar: {', '.join(map(str, df.columns))}")

    v = pd.DataFrame({"musteri": df[es["musteri"]].astype(str).str.strip()})
    v["fatura_no"] = df[es["fatura_no"]].astype(str).str.strip() if "fatura_no" in es else ""
    v["fatura_tarihi"] = _tarih(df[es["fatura_tarihi"]]) if "fatura_tarihi" in es else pd.NaT
    v["vade"] = _tarih(df[es["vade"]]) if "vade" in es else pd.NaT
    v["vade"] = v["vade"].fillna(v["fatura_tarihi"] + pd.Timedelta(days=int(ayar.get("varsayilan_vade_gun", 30))))
    tutar = df[es["tutar"]].map(_sayi) if "tutar" in es else None
    if "kalan" in es:
        v["kalan"] = df[es["kalan"]].map(_sayi)
    else:
        v["kalan"] = tutar - (df[es["odenen"]].map(_sayi).fillna(0) if "odenen" in es else 0)
    v["tutar"] = tutar if tutar is not None else v["kalan"]
    v["telefon"] = df[es["telefon"]].map(lambda t: telefon_duzelt(t, str(ayar.get("ulke_kodu", "90")))) if "telefon" in es else None
    v["eposta"] = df[es["eposta"]].astype(str).str.strip().where(df[es["eposta"]].notna(), None) if "eposta" in es else None
    notlar = []
    once = len(v)
    v = v[v["musteri"].ne("") & v["musteri"].ne("nan") & v["kalan"].notna() & v["vade"].notna()]
    if once - len(v):
        notlar.append(f"{once - len(v)} satır müşteri, tutar veya tarih okunamadığı için atlandı.")
    kapali = (v["kalan"] <= 0.01).sum()
    if kapali:
        notlar.append(f"Bakiyesi kapanmış {kapali} fatura listeden çıkarıldı.")
    v = v[v["kalan"] > 0.01].copy()
    v["gecikme"] = (pd.Timestamp(bugun) - v["vade"]).dt.days.astype(int)
    v["dilim"] = [next(d for d, a, b in DILIMLER if a <= g <= b) for g in v["gecikme"]]
    return v.sort_values(["musteri", "vade"]).reset_index(drop=True), notlar


def yaslandirma(v: pd.DataFrame) -> pd.DataFrame:
    t = v.groupby("dilim")["kalan"].agg(["sum", "count"]).reindex([d for d, _, _ in DILIMLER]).fillna(0)
    t.columns = ["Tutar", "Fatura"]
    t["Pay %"] = (t["Tutar"] / t["Tutar"].sum() * 100).round(1) if t["Tutar"].sum() else 0
    return t


def _tl(x) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@dataclass
class MusteriOzet:
    musteri: str
    toplam: float
    gecikmis: float
    en_eski_gun: int
    fatura: int
    telefon: str | None
    eposta: str | None
    sablon: str | None
    mesaj: str | None


def sablon_doldur(metin: str, alanlar: dict) -> str:
    """{alan} yerlerini doldurur; bilinmeyen alanları olduğu gibi bırakır, hata vermez."""
    return re.sub(r"\{(\w+)\}", lambda m: str(alanlar.get(m.group(1), m.group(0))), metin).strip()


def sablon_sec(en_eski: int, ayar: dict) -> dict | None:
    for s in ayar.get("mesajlar") or []:
        if int(s["gecikme_en_az"]) <= en_eski <= int(s["gecikme_en_cok"]):
            return s
    return None


def musteri_ozetleri(v: pd.DataFrame, ayar: dict, yaklasan_gun: int = 7) -> list[MusteriOzet]:
    f = ayar.get("firma") or {}
    sonuc = []
    for m, g in v.groupby("musteri", sort=False):
        gec = g[g["gecikme"] > 0]
        en_eski = int(g["gecikme"].max())
        ilgili = gec if not gec.empty else g[g["gecikme"] >= -yaklasan_gun]
        s = sablon_sec(en_eski, ayar)
        mesaj = None
        if s and not ilgili.empty:
            liste = "\n".join(
                f"• {r.fatura_no or 'Fatura'} · vade {r.vade:%d.%m.%Y} · {_tl(r.kalan)} TL"
                + (f" ({r.gecikme} gün gecikme)" if r.gecikme > 0 else "") for r in ilgili.itertuples())
            alanlar = {"musteri": m, "toplam": _tl(ilgili["kalan"].sum()), "gecikmis": _tl(gec["kalan"].sum()),
                       "en_eski_gun": max(en_eski, 0), "fatura_listesi": liste, "firma": f.get("unvan", ""),
                       "iban": f.get("iban", ""), "banka": f.get("banka", ""), "telefon": f.get("telefon", ""),
                       "imza": f.get("imza", "")}
            mesaj = sablon_doldur(s["metin"], alanlar)
        sonuc.append(MusteriOzet(m, round(g["kalan"].sum(), 2), round(gec["kalan"].sum(), 2), en_eski, len(g),
                                 next((t for t in g["telefon"] if t), None) if "telefon" in g else None,
                                 next((e for e in g["eposta"] if e and e != "nan"), None) if "eposta" in g else None,
                                 s["ad"] if s and mesaj else None, mesaj))
    return sorted(sonuc, key=lambda x: (-x.gecikmis, -x.toplam))


def whatsapp_linki(tel: str | None, mesaj: str | None) -> str | None:
    if not tel or not mesaj:
        return None
    return f"https://wa.me/{tel}?text={urllib.parse.quote(mesaj)}"


def eposta_linki(adres: str | None, konu: str, mesaj: str | None) -> str | None:
    if not adres or not mesaj:
        return None
    return f"mailto:{adres}?subject={urllib.parse.quote(konu)}&body={urllib.parse.quote(mesaj)}"
