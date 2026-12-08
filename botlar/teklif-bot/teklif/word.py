"""Teklifi kurumsal Word belgesi olarak oluşturur."""
from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from ortak import KOK, tl
from .hesap import Teklif, yaziyla

ANA = RGBColor(0x5B, 0x2A, 0x4C)
GRI = RGBColor(0x66, 0x66, 0x66)


def _golge(hucre, renk):
    tcPr = hucre._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", renk)):
        shd.set(qn(k), v)
    tcPr.append(shd)


def _kenarsiz(tablo):
    tblPr = tablo._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for kenar in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{kenar}")
        e.set(qn("w:val"), "nil")
        b.append(e)
    tblPr.append(b)


def _genislik(tablo, cm_listesi):
    tablo.autofit = False
    tblPr = tablo._tbl.tblPr
    w = OxmlElement("w:tblW")
    w.set(qn("w:w"), str(int(sum(cm_listesi) * 567)))
    w.set(qn("w:type"), "dxa")
    for eski in tblPr.findall(qn("w:tblW")):
        tblPr.remove(eski)
    tblPr.append(w)
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    grid = tablo._tbl.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(cm_listesi[i] * 567)))
    for satir in tablo.rows:
        for i, h in enumerate(satir.cells):
            h.width = Cm(cm_listesi[i])


def _yaz(hucre, metin, kalin=False, boy=9.5, renk=None, hiza=None):
    p = hucre.paragraphs[0]
    r = p.add_run(metin)
    r.bold, r.font.size = kalin, Pt(boy)
    if renk:
        r.font.color.rgb = renk
    if hiza == "R":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    elif hiza == "C":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def teklif_word(t: Teklif, ayar: dict) -> bytes:
    f = ayar.get("firma") or {}
    ta = ayar.get("teklif") or {}
    pb = t.para_birimi
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after = Pt(3)
    s = doc.sections[0]
    s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Cm(1.6), Cm(1.6), Cm(1.8), Cm(1.8)

    # Başlık: logo + firma | teklif bilgileri
    bas = doc.add_table(rows=1, cols=2)
    _kenarsiz(bas)
    sol, sag = bas.rows[0].cells
    logo = (KOK / f["logo"]) if f.get("logo") else None
    if logo and Path(logo).exists():
        sol.paragraphs[0].add_run().add_picture(str(logo), height=Cm(1.6))
        sol.add_paragraph()
    _yaz(sol, f.get("unvan", ""), True, 12, ANA)
    for satir in (f.get("adres"), " · ".join(x for x in (f.get("telefon"), f.get("eposta"), f.get("web")) if x),
                  f"V.D.: {f.get('vergi_dairesi', '')}  V.No: {f.get('vergi_no', '')}" if f.get("vergi_no") else None):
        if satir:
            r = sol.add_paragraph().add_run(satir)
            r.font.size, r.font.color.rgb = Pt(8.5), GRI
    _yaz(sag, "FİYAT TEKLİFİ", True, 18, ANA, "R")
    for etiket, deger in (("Teklif No", t.no), ("Tarih", f"{t.tarih:%d.%m.%Y}"),
                          ("Geçerlilik", f"{t.gecerlilik:%d.%m.%Y} tarihine kadar")):
        p = sag.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r1 = p.add_run(f"{etiket}: ")
        r1.font.size, r1.font.color.rgb = Pt(9), GRI
        r2 = p.add_run(deger)
        r2.bold, r2.font.size = True, Pt(9.5)
    _genislik(bas, [10.5, 6.9])

    # Ayırıcı çizgi
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    alt = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "F0B08F")):
        alt.set(qn(k), v)
    bdr.append(alt)
    pPr.append(bdr)

    # Müşteri
    p = doc.add_paragraph()
    r = p.add_run("Sayın " + t.musteri_unvan)
    r.bold, r.font.size = True, Pt(11)
    for satir in (f"Dikkatine: {t.musteri_yetkili}" if t.musteri_yetkili else None, t.musteri_adres,
                  " · ".join(x for x in (t.musteri_telefon, t.musteri_eposta) if x)):
        if satir:
            r = doc.add_paragraph().add_run(satir)
            r.font.size, r.font.color.rgb = Pt(9), GRI
    if t.konu:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.add_run("Konu: ").bold = True
        p.add_run(t.konu)
    if t.giris:
        p = doc.add_paragraph(t.giris)
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(8)

    # Kalemler
    iskonto_var = any(k.iskonto for k in t.kalemler)
    bas_ = ["#", "Ürün / Hizmet", "Miktar", "Birim Fiyat"] + (["İsk. %"] if iskonto_var else []) + ["KDV %", "Tutar"]
    gen = [0.8, 7.4 if iskonto_var else 8.6, 1.9, 2.6] + ([1.3] if iskonto_var else []) + [1.3, 2.7]
    tb = doc.add_table(rows=1, cols=len(bas_))
    tb.style = "Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, b in enumerate(bas_):
        _yaz(tb.rows[0].cells[i], b, True, 9, RGBColor(0xFF, 0xFF, 0xFF), "L" if i == 1 else "C" if i == 0 else "R")
        _golge(tb.rows[0].cells[i], "5B2A4C")
    for n, k in enumerate(t.kalemler, 1):
        c = tb.add_row().cells
        _yaz(c[0], str(n), hiza="C")
        _yaz(c[1], k.ad, True)
        if k.aciklama:
            r = c[1].add_paragraph().add_run(k.aciklama)
            r.font.size, r.font.color.rgb = Pt(8), GRI
        _yaz(c[2], f"{tl(k.miktar, k.miktar != int(k.miktar)).rstrip()} {k.birim}", hiza="R")
        _yaz(c[3], f"{tl(k.birim_fiyat)} {pb}", hiza="R")
        j = 4
        if iskonto_var:
            _yaz(c[j], f"%{k.iskonto:g}" if k.iskonto else "–", hiza="R")
            j += 1
        _yaz(c[j], f"%{k.kdv:g}", hiza="R")
        _yaz(c[j + 1], f"{tl(k.net)} {pb}", hiza="R")
        if n % 2 == 0:
            for h in c:
                _golge(h, "FAF5EF")
    for satir in tb.rows:
        satir._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    _genislik(tb, gen)
    th = tb.rows[0]._tr.get_or_add_trPr()
    th.append(OxmlElement("w:tblHeader"))

    # Toplamlar
    doc.add_paragraph()
    satirlar = []
    if t.satir_iskontosu:
        satirlar += [("Brüt toplam", t.brut_toplam), ("Satır iskontoları", -t.satir_iskontosu)]
    satirlar.append(("Ara toplam", t.ara_toplam))
    if t.genel_iskonto:
        satirlar += [(f"Genel iskonto (%{t.genel_iskonto:g})", -t.genel_iskonto_tutari), ("KDV matrahı", t.matrah)]
    satirlar += [(f"KDV (%{o:g})", v) for o, v in t.kdv_dagilimi.items()]
    tt = doc.add_table(rows=0, cols=2)
    tt.alignment = WD_TABLE_ALIGNMENT.RIGHT
    _kenarsiz(tt)
    for e, v in satirlar:
        c = tt.add_row().cells
        _yaz(c[0], e, hiza="R", renk=GRI)
        _yaz(c[1], f"{tl(v)} {pb}", hiza="R")
    c = tt.add_row().cells
    _yaz(c[0], "GENEL TOPLAM", True, 11, RGBColor(0xFF, 0xFF, 0xFF), "R")
    _yaz(c[1], f"{tl(t.genel_toplam)} {pb}", True, 11, RGBColor(0xFF, 0xFF, 0xFF), "R")
    _golge(c[0], "5B2A4C")
    _golge(c[1], "5B2A4C")
    _genislik(tt, [5.5, 4])
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run(yaziyla(t.genel_toplam, pb))
    r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), GRI

    # Şartlar
    sartlar = list(ta.get("sartlar") or []) + list(t.notlar)
    if sartlar:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        r = p.add_run("Teklif Şartları")
        r.bold, r.font.color.rgb, r.font.size = True, ANA, Pt(11)
        for m in sartlar:
            p = doc.add_paragraph(m, style="List Bullet")
            for r in p.runs:
                r.font.size = Pt(9)
    if f.get("iban"):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        r = p.add_run(f"Banka: {f.get('banka', '')}  ·  IBAN: {f['iban']}  ·  Alıcı: {f.get('unvan', '')}")
        r.font.size, r.font.color.rgb = Pt(8.5), GRI
    if ta.get("kapanis"):
        p = doc.add_paragraph(ta["kapanis"])
        p.paragraph_format.space_before = Pt(10)

    # İmza
    doc.add_paragraph().paragraph_format.space_after = Pt(10)
    imza = doc.add_table(rows=1, cols=2)
    _kenarsiz(imza)
    sol, sag = imza.rows[0].cells
    _yaz(sag, "Saygılarımızla,", hiza="C")
    for m, kalin in ((f.get("yetkili_ad", ""), True), (f.get("yetkili_unvan", ""), False), (f.get("unvan", ""), False)):
        if m:
            p = sag.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(m)
            r.bold, r.font.size = kalin, Pt(9.5)
    _yaz(sol, "Müşteri Onayı", True, hiza="C")
    for m in ("", "Ad Soyad / Kaşe / İmza", "Tarih: ....../....../20....."):
        p = sol.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(m)
        r.font.size, r.font.color.rgb = Pt(8.5), GRI
    _genislik(imza, [8.7, 8.7])

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def dosya_adi(t: Teklif) -> str:
    temiz = "".join(ch if ch.isalnum() or ch in " -_" else "" for ch in t.musteri_unvan)[:40].strip().replace(" ", "_")
    return f"{t.no}_{temiz or 'teklif'}.docx"
