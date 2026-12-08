"""Belgeleri okur, parçalara böler ve Türkçe'ye uygun anahtar kelime aramasıyla (BM25) en ilgili parçaları bulur."""
from __future__ import annotations

import io
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DESTEKLENEN = {".pdf", ".docx", ".txt", ".md", ".xlsx", ".csv"}
_TR = str.maketrans({"İ": "i", "I": "ı"})
DURAK = set("""ve veya ile de da ki bu şu o bir için gibi daha çok en ne mi mı mu mü ise ama fakat ancak her
hangi nasıl neden niçin kadar sonra önce olan olarak ya yani hem diğer tüm bütün göre ayrıca var yok değil
olur olabilir ben sen biz siz onlar bunu şunu onu bana bize size benim bizim sizin""".split())


def kelimeler(metin: str) -> list[str]:
    return [k for k in re.findall(r"[0-9a-zçğıöşüâîû]+", metin.translate(_TR).lower()) if k not in DURAK and len(k) > 1]


def kokler(metin: str) -> list[str]:
    """Kelime + kaba kök (Türkçe ekleri için ilk 5 harf)."""
    sonuc = []
    for k in kelimeler(metin):
        sonuc.append(k)
        if len(k) > 5 and not k.isdigit():
            sonuc.append(k[:5] + "~")
    return sonuc


@dataclass
class Parca:
    belge: str
    konum: str  # "s.3" veya "Bölüm: İzinler"
    metin: str


def _pdf(veri: bytes) -> list[tuple[str, str]]:
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(veri))
    return [(f"s.{i}", (p.extract_text() or "")) for i, p in enumerate(r.pages, 1)]


def _docx(veri: bytes) -> list[tuple[str, str]]:
    from docx import Document
    d = Document(io.BytesIO(veri))
    bolumler, baslik, tampon = [], "Giriş", []
    for p in d.paragraphs:
        if p.style.name.lower().startswith(("heading", "başlık", "title")) and p.text.strip():
            if tampon:
                bolumler.append((f"Bölüm: {baslik}", "\n".join(tampon)))
            baslik, tampon = p.text.strip(), []
        elif p.text.strip():
            tampon.append(p.text.strip())
    if tampon:
        bolumler.append((f"Bölüm: {baslik}", "\n".join(tampon)))
    for i, t in enumerate(d.tables, 1):
        satirlar = [" | ".join(c.text.strip() for c in r.cells) for r in t.rows]
        bolumler.append((f"Tablo {i}", "\n".join(satirlar)))
    return bolumler


def _metin(veri: bytes) -> list[tuple[str, str]]:
    for kod in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            t = veri.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    bolumler, baslik, tampon = [], "Giriş", []
    for satir in t.splitlines():
        if satir.startswith("#"):
            if tampon:
                bolumler.append((f"Bölüm: {baslik}", "\n".join(tampon)))
            baslik, tampon = satir.lstrip("#").strip(), []
        elif satir.strip():
            tampon.append(satir)
    if tampon:
        bolumler.append((f"Bölüm: {baslik}", "\n".join(tampon)))
    return bolumler


def _tablo(veri: bytes, ad: str) -> list[tuple[str, str]]:
    import pandas as pd
    if ad.endswith(".csv"):
        sayfalar = {"": pd.read_csv(io.BytesIO(veri), dtype=str, sep=None, engine="python")}
    else:
        sayfalar = pd.read_excel(io.BytesIO(veri), sheet_name=None, dtype=str)
    sonuc = []
    for s, df in sayfalar.items():
        df = df.dropna(how="all").fillna("")
        satirlar = ["; ".join(f"{k}: {v}" for k, v in r.items() if str(v).strip()) for r in df.to_dict("records")]
        for i in range(0, len(satirlar), 15):
            sonuc.append((f"{('Sayfa ' + s + ', ') if s else ''}satır {i + 2}-{min(i + 16, len(satirlar) + 1)}",
                          "\n".join(satirlar[i:i + 15])))
    return sonuc


def belge_oku(ad: str, veri: bytes) -> list[tuple[str, str]]:
    uz = Path(ad).suffix.lower()
    if uz == ".pdf":
        return _pdf(veri)
    if uz == ".docx":
        return _docx(veri)
    if uz in (".txt", ".md"):
        return _metin(veri)
    if uz in (".xlsx", ".csv"):
        return _tablo(veri, ad.lower())
    raise ValueError(f"Desteklenmeyen dosya: {ad}")


def parcala(ad: str, bolumler: list[tuple[str, str]], boy: int = 900, ortusme: int = 150) -> list[Parca]:
    sonuc = []
    for konum, metin in bolumler:
        metin = re.sub(r"[ \t]+", " ", metin).strip()
        if not metin:
            continue
        if len(metin) <= boy:
            sonuc.append(Parca(ad, konum, metin))
            continue
        i = 0
        while i < len(metin):
            son = min(len(metin), i + boy)
            if son < len(metin):
                kes = max(metin.rfind(". ", i, son), metin.rfind("\n", i, son))
                if kes > i + boy // 2:
                    son = kes + 1
            sonuc.append(Parca(ad, konum, metin[i:son].strip()))
            if son >= len(metin):
                break
            i = max(son - ortusme, i + 1)
    return sonuc


class Dizin:
    def __init__(self):
        self.parcalar: list[Parca] = []
        self.belgeler: dict[str, int] = {}
        self.hatalar: dict[str, str] = {}
        self._tf: list[Counter] = []
        self._df: Counter = Counter()
        self._uzunluk: list[int] = []

    def ekle(self, ad: str, veri: bytes) -> int:
        try:
            p = parcala(ad, belge_oku(ad, veri))
        except Exception as e:  # noqa: BLE001
            self.hatalar[ad] = f"{type(e).__name__}: {e}"
            return 0
        if not p:
            self.hatalar[ad] = "Metin çıkarılamadı (taranmış PDF olabilir)"
            return 0
        for x in p:
            k = kokler(f"{x.belge} {x.konum} {x.metin}")
            self._tf.append(Counter(k))
            self._df.update(set(k))
            self._uzunluk.append(len(k))
            self.parcalar.append(x)
        self.belgeler[ad] = len(p)
        return len(p)

    def klasorden(self, klasor: Path) -> "Dizin":
        for yol in sorted(klasor.rglob("*")):
            if yol.is_file() and yol.suffix.lower() in DESTEKLENEN and not yol.name.startswith((".", "~$")):
                self.ekle(str(yol.relative_to(klasor)), yol.read_bytes())
        return self

    def ara(self, soru: str, k: int = 8, k1: float = 1.4, b: float = 0.75) -> list[tuple[Parca, float]]:
        n = len(self.parcalar)
        if not n:
            return []
        ort = sum(self._uzunluk) / n
        terimler = Counter(kokler(soru))
        puan = []
        for i, tf in enumerate(self._tf):
            s = 0.0
            for t, q in terimler.items():
                f = tf.get(t)
                if not f:
                    continue
                idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
                agirlik = 0.6 if t.endswith("~") else 1.0
                s += agirlik * idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self._uzunluk[i] / ort))
            if s > 0:
                puan.append((i, s))
        puan.sort(key=lambda x: -x[1])
        return [(self.parcalar[i], s) for i, s in puan[:k]]
