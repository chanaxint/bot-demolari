"""Raporu Word (.docx) olarak oluşturur."""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import grafik
from .analiz import Sonuc
from .bicim import sayi, tl, yuzde
from .yorum import Yorum

ANA = RGBColor(0x5B, 0x2A, 0x4C)
GRI = RGBColor(0x66, 0x66, 0x66)
YESIL = RGBColor(0x5E, 0x7A, 0x5A)
KIRMIZI = RGBColor(0xA5, 0x49, 0x3F)




def _baslik_cizgisi(doc) -> None:
    """Word'ün varsayılan mavi başlık çizgisini sıcak vurgu rengine çevirir."""
    from docx.oxml.ns import qn as _qn
    for b in doc.styles["Title"].element.iter(_qn("w:bottom")):
        b.set(_qn("w:color"), "F0B08F")
        b.set(_qn("w:sz"), "6")

def _genislik(tablo, cm_listesi):
    """Sütun genişliklerini Word ve LibreOffice'te aynı görünecek şekilde sabitler."""
    from docx.shared import Cm as _Cm
    tablo.autofit = False
    tblPr = tablo._tbl.tblPr
    for eski in tblPr.findall(qn("w:tblW")) + tblPr.findall(qn("w:tblLayout")):
        tblPr.remove(eski)
    w = OxmlElement("w:tblW")
    w.set(qn("w:w"), str(int(sum(cm_listesi) * 567)))
    w.set(qn("w:type"), "dxa")
    tblPr.append(w)
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    for i, gc in enumerate(tablo._tbl.tblGrid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(cm_listesi[i] * 567)))
    for satir in tablo.rows:
        for i, h in enumerate(satir.cells):
            h.width = _Cm(cm_listesi[i])

def _golge(hucre, renk: str) -> None:
    tcPr = hucre._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), renk)
    tcPr.append(shd)


def _stil(doc: Document) -> None:
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after = Pt(4)
    for ad, boy in (("Title", 22), ("Heading 1", 14), ("Heading 2", 11.5)):
        h = doc.styles[ad]
        h.font.name = "Calibri"
        h.font.size = Pt(boy)
        h.font.bold = True
        h.font.color.rgb = ANA
        h.paragraph_format.space_before = Pt(14 if ad != "Title" else 0)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
    for b in doc.sections:
        b.top_margin = b.bottom_margin = Cm(2)
        b.left_margin = b.right_margin = Cm(2)


def _renkli(paragraf, metin: str, deger: float | None, ters: bool = False) -> None:
    r = paragraf.add_run(metin)
    if deger is not None and deger != 0:
        iyi = (deger > 0) != ters
        r.font.color.rgb = YESIL if iyi else KIRMIZI


def _tablo(doc, basliklar, satirlar, genislik_cm, hizalama=None, degisim_sutunu=None, ters=False):
    t = doc.add_table(rows=1, cols=len(basliklar))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hizalama = hizalama or ["L"] + ["R"] * (len(basliklar) - 1)
    for i, b in enumerate(basliklar):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(b)
        r.bold, r.font.color.rgb, r.font.size = True, RGBColor(0xFF, 0xFF, 0xFF), Pt(9.5)
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT if hizalama[i] == "R" else WD_ALIGN_PARAGRAPH.LEFT
        _golge(c, "5B2A4C")
    for j, satir in enumerate(satirlar):
        hucreler = t.add_row().cells
        for i, deger in enumerate(satir):
            p = hucreler[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if hizalama[i] == "R" else WD_ALIGN_PARAGRAPH.LEFT
            if degisim_sutunu is not None and i == degisim_sutunu and isinstance(deger, tuple):
                _renkli(p, deger[0], deger[1], ters)
            else:
                p.add_run(str(deger))
            for r in p.runs:
                r.font.size = Pt(9.5)
            if j % 2:
                _golge(hucreler[i], "FAF5EF")
    for n, satir in enumerate(t.rows):
        trPr = satir._tr.get_or_add_trPr()
        bolme = OxmlElement("w:cantSplit")
        trPr.append(bolme)
        if n == 0:
            tekrar = OxmlElement("w:tblHeader")
            trPr.append(tekrar)
        pass
    _genislik(t, genislik_cm)
    doc.add_paragraph()
    return t


def _resim(doc, png: bytes | None, genislik_cm: float = 16.5) -> None:
    if png:
        doc.add_picture(io.BytesIO(png), width=Cm(genislik_cm))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER


def _madde(doc, metin: str) -> None:
    doc.add_paragraph(metin, style="List Bullet")


def word_olustur(s: Sonuc, y: Yorum, ayar: dict, veri_notlari: list[str] | None = None) -> bytes:
    doc = Document()
    _stil(doc)
    _baslik_cizgisi(doc)
    firma = ayar.get("firma") or {}
    tur = (ayar.get("rapor") or {}).get("donem", "hafta")
    b, o, d = s.ozet["bu"], s.ozet["onceki"], s.ozet["degisim"]

    doc.add_paragraph(f"{'Haftalık' if tur == 'hafta' else 'Aylık'} Yönetici Raporu", style="Title")
    p = doc.add_paragraph()
    r = p.add_run(f"{firma.get('unvan', '')}  ·  {s.bu.etiket()}")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(12), ANA
    p = doc.add_paragraph()
    r = p.add_run(f"Karşılaştırma: {s.onceki.etiket()}  ·  Hazırlanma: {datetime.now():%d.%m.%Y %H:%M}"
                  + (f"  ·  {firma['hazirlanan']} için" if firma.get("hazirlanan") else ""))
    r.font.size, r.font.color.rgb = Pt(9), GRI

    # Göstergeler
    doc.add_paragraph("Temel göstergeler", style="Heading 1")
    satirlar = [["Ciro", tl(b["ciro"]), tl(o["ciro"]), (yuzde(d.get("ciro")), d.get("ciro"))]]
    if "brut_kar" in b:
        satirlar.append(["Brüt kâr", tl(b["brut_kar"]), tl(o.get("brut_kar")), (yuzde(d.get("brut_kar")), d.get("brut_kar"))])
        mp = d.get("marj_puan")
        satirlar.append(["Kâr marjı", yuzde(b.get("marj"), False), yuzde(o.get("marj"), False),
                         ((f"{mp:+.1f} puan".replace(".", ",") if mp is not None else "–"), mp)])
    if "gider" in b:
        satirlar.append(["Giderler", tl(b["gider"]), tl(o["gider"]), (yuzde(d.get("gider")), d.get("gider"))])
    if "net" in b:
        satirlar.append(["Net sonuç (brüt kâr − gider)", tl(b["net"]), tl(o["net"]), (yuzde(d.get("net")), d.get("net"))])
    if "adet" in b:
        satirlar.append(["Satış adedi", sayi(b["adet"]), sayi(o.get("adet")), (yuzde(d.get("adet")), d.get("adet"))])
    satirlar.append(["Günlük ortalama ciro", tl(b["gunluk_ort"]), tl(o.get("gunluk_ort")), (yuzde(d.get("gunluk_ort")), d.get("gunluk_ort"))])
    if "musteri" in b:
        satirlar.append(["Alışveriş yapan müşteri", sayi(b["musteri"]), sayi(o.get("musteri")), (yuzde(d.get("musteri")), d.get("musteri"))])
    t = _tablo(doc, ["Gösterge", s.bu.ad, s.onceki.ad, "Değişim"], satirlar, [6.5, 3.6, 3.6, 3.3], degisim_sutunu=3)
    # Gider satırında artış kötüdür
    for row in t.rows[1:]:
        if row.cells[0].text == "Giderler":
            for run in row.cells[3].paragraphs[0].runs:
                dg = d.get("gider")
                if dg:
                    run.font.color.rgb = KIRMIZI if dg > 0 else YESIL

    # Yorum
    doc.add_paragraph("Yönetici özeti", style="Heading 1")
    doc.add_paragraph(y.ozet)
    if y.dikkat:
        doc.add_paragraph("Dikkat edilmesi gerekenler", style="Heading 2")
        for m in y.dikkat:
            _madde(doc, m)
    if y.oneriler:
        doc.add_paragraph("Öneriler", style="Heading 2")
        for m in y.oneriler:
            _madde(doc, m)

    # Satış grafikleri
    doc.add_paragraph("Satış gelişimi", style="Heading 1")
    _resim(doc, grafik.gunluk_ciro(s))
    if not s.urunler.empty:
        _resim(doc, grafik.urun_cubuk(s))

    # Ürün tablosu
    if not s.urunler.empty:
        doc.add_paragraph("En çok satan ürünler", style="Heading 2")
        marj = "marj" in s.urunler
        bas = ["Ürün", "Ciro", "Önceki", "Değişim", "Pay"] + (["Marj"] if marj else [])
        sat = [[str(u)[:40], tl(r["ciro"]), tl(r["ciro_onceki"]), (yuzde(r["degisim"]), r["degisim"]), yuzde(r["pay"], False)]
               + ([yuzde(r["marj"], False)] if marj else []) for u, r in s.urunler.iterrows()]
        _tablo(doc, bas, sat, [5.5, 2.6, 2.6, 2.2, 1.6] + ([1.6] if marj else []), degisim_sutunu=3)

    if not s.yukselenler.empty or not s.dusenler.empty:
        doc.add_paragraph("En çok artan ve azalan ürünler", style="Heading 2")
        sat = [[str(u)[:40], tl(r["ciro_onceki"]), tl(r["ciro"]), (("+" if r["fark"] > 0 else "") + tl(r["fark"]), r["fark"])]
               for df in (s.yukselenler, s.dusenler) for u, r in df.iterrows()]
        _tablo(doc, ["Ürün", "Önceki", "Bu dönem", "Fark"], sat, [7, 3.3, 3.3, 3.4], degisim_sutunu=3)

    if s.yeni_urunler or s.satmayan_urunler:
        if s.yeni_urunler:
            doc.add_paragraph("Bu dönem ilk kez satılanlar: " + ", ".join(map(str, s.yeni_urunler)))
        if s.satmayan_urunler:
            p = doc.add_paragraph()
            _renkli(p, "Önceki dönem satıp bu dönem hiç satmayanlar: " + ", ".join(map(str, s.satmayan_urunler)), -1)

    if not s.maliyet_alti.empty:
        doc.add_paragraph("⚠ Maliyetinin altında satılan ürünler", style="Heading 2")
        sat = [[str(u)[:40], sayi(r["satir"]), tl(r["ciro"]), tl(r["maliyet"]), (tl(r["zarar"]), -1)]
               for u, r in s.maliyet_alti.head(10).iterrows()]
        _tablo(doc, ["Ürün", "Satış sayısı", "Ciro", "Maliyet", "Zarar"], sat, [6.4, 2.4, 2.7, 2.7, 2.8], degisim_sutunu=4)

    if not s.marj_dusen.empty:
        doc.add_paragraph("Kâr marjı düşen ürünler", style="Heading 2")
        sat = [[str(u)[:40], yuzde(r["marj_onceki"], False), yuzde(r["marj"], False),
                (f"-{r['marj_dusus']:.1f} puan".replace(".", ","), -1)] for u, r in s.marj_dusen.iterrows()]
        _tablo(doc, ["Ürün", "Önceki marj", "Bu dönem marj", "Düşüş"], sat, [7, 3.3, 3.3, 3.4], degisim_sutunu=3)

    if s.kategoriler is not None and not s.kategoriler.empty:
        doc.add_paragraph("Kategoriler", style="Heading 1")
        _resim(doc, grafik.kategori_cubuk(s))

    if s.musteriler is not None and not s.musteriler.empty:
        doc.add_paragraph("En büyük müşteriler", style="Heading 1")
        if b.get("ilk5_musteri_payi") is not None:
            doc.add_paragraph(f"İlk 5 müşteri cironun {yuzde(b['ilk5_musteri_payi'], False)}'ini oluşturuyor.")
        sat = [[str(m)[:40], tl(r["ciro"]), tl(r["ciro_onceki"]), (yuzde(r["degisim"]), r["degisim"])]
               for m, r in s.musteriler.iterrows()]
        _tablo(doc, ["Müşteri", "Ciro", "Önceki", "Değişim"], sat, [7, 3.3, 3.3, 3.4], degisim_sutunu=3)

    if s.giderler is not None and not s.giderler.empty:
        doc.add_paragraph("Giderler", style="Heading 1")
        sat = [[str(k)[:40], tl(r["tutar"]), tl(r["tutar_onceki"]), (yuzde(r["degisim"]), r["degisim"])]
               for k, r in s.giderler.iterrows()]
        _tablo(doc, ["Gider kalemi", "Bu dönem", "Önceki", "Değişim"], sat, [7, 3.3, 3.3, 3.4], degisim_sutunu=3, ters=True)

    # Not
    doc.add_paragraph("Hesaplama notları", style="Heading 2")
    notlar = ["Tüm rakamlar yüklenen veriden otomatik hesaplanmıştır.",
              f"Yorumlar {'yapay zeka (Claude) tarafından hesaplanan rakamlara dayanılarak yazılmıştır; karar vermeden önce kontrol ediniz.' if y.kaynak == 'yapay zeka' else 'kurallara göre otomatik üretilmiştir.'}"]
    notlar += veri_notlari or []
    for n in notlar:
        p = doc.add_paragraph(n, style="List Bullet")
        for r in p.runs:
            r.font.size, r.font.color.rgb = Pt(8.5), GRI

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def rapor_dosya_adi(s: Sonuc, ayar: dict) -> str:
    tur = (ayar.get("rapor") or {}).get("donem", "hafta")
    return f"{'haftalik' if tur == 'hafta' else 'aylik'}_rapor_{s.bu.bit:%Y-%m-%d}.docx"


__all__ = ["word_olustur", "rapor_dosya_adi", "pd"]
