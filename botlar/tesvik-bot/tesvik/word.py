"""Ön değerlendirme ve başvuru taslağını Word olarak oluşturur."""
from __future__ import annotations

import io
import re
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ANA = RGBColor(0x5B, 0x2A, 0x4C)
GRI = RGBColor(0x66, 0x66, 0x66)
TURUNCU = RGBColor(0xC0, 0x5A, 0x00)
DURUM_RENK = {"Uygun": "D4EDDA", "Belirsiz": "FFF3CD", "Uygun değil": "F8D7DA"}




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

def _golge(h, renk):
    p = h._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd")
    for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", renk)):
        s.set(qn(k), v)
    p.append(s)


def _tablo(doc, basliklar, satirlar, gen, renkler=None):
    t = doc.add_table(rows=1, cols=len(basliklar))
    t.style = "Table Grid"
    for i, b in enumerate(basliklar):
        r = t.rows[0].cells[i].paragraphs[0].add_run(b)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(0xFF, 0xFF, 0xFF)
        _golge(t.rows[0].cells[i], "5B2A4C")
    for j, s in enumerate(satirlar):
        c = t.add_row().cells
        for i, v in enumerate(s):
            r = c[i].paragraphs[0].add_run(str(v))
            r.font.size = Pt(9)
        if renkler and renkler[j]:
            _golge(c[renkler[j][0]], renkler[j][1])
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for satir in t.rows:
        satir._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    _genislik(t, gen)
    doc.add_paragraph()


def _metin(doc, metin: str):
    """[DOLDURULACAK: ...] ifadelerini turuncu ve kalın yazar."""
    for paragraf in [p for p in re.split(r"\n\s*\n|\n", metin) if p.strip()]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        for parca in re.split(r"(\[DOLDURULACAK[^\]]*\])", paragraf):
            if not parca:
                continue
            r = p.add_run(parca)
            if parca.startswith("[DOLDURULACAK"):
                r.bold, r.font.color.rgb = True, TURUNCU


def word(firma: dict, analiz: dict, taslak: dict | None, butce: list[dict], hazirlayan: str) -> bytes:
    doc = Document()
    _baslik_cizgisi(doc)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for ad, boy in (("Title", 20), ("Heading 1", 14), ("Heading 2", 11.5)):
        h = doc.styles[ad]
        h.font.name, h.font.size, h.font.bold, h.font.color.rgb = "Calibri", Pt(boy), True, ANA
        h.paragraph_format.keep_with_next = True
        h.paragraph_format.space_before = Pt(12 if ad != "Title" else 0)
    for s in doc.sections:
        s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Cm(2)

    doc.add_paragraph(analiz.get("program_adi", "Destek Programı"), style="Title")
    p = doc.add_paragraph()
    r = p.add_run(f"{firma.get('Ünvan', '')} · Başvuru ön değerlendirmesi" + (" ve taslak" if taslak else ""))
    r.bold, r.font.color.rgb = True, ANA
    p = doc.add_paragraph()
    r = p.add_run(f"Hazırlayan: {hazirlayan} · {date.today():%d.%m.%Y}"
                  + (f" · Kurum: {analiz['kurum']}" if analiz.get("kurum") else "")
                  + (f" · Son başvuru: {analiz['son_basvuru']}" if analiz.get("son_basvuru") else ""))
    r.font.size, r.font.color.rgb = Pt(9), GRI
    uy = doc.add_paragraph()
    r = uy.add_run("Bu belge yapay zeka desteğiyle hazırlanmış bir TASLAKTIR. Program şartları resmi rehberden, "
                   "rakamlar firma kayıtlarından kontrol edilmeden başvuruda kullanılmamalıdır.")
    r.italic, r.font.size, r.font.color.rgb = True, Pt(9), TURUNCU

    doc.add_paragraph("1. Programın özeti", style="Heading 1")
    doc.add_paragraph(analiz.get("destek_ozeti", ""))
    doc.add_paragraph("Genel değerlendirme", style="Heading 2")
    doc.add_paragraph(analiz.get("genel_degerlendirme", ""))

    doc.add_paragraph("2. Uygunluk ön değerlendirmesi", style="Heading 1")
    kr = analiz.get("kriterler") or []
    _tablo(doc, ["Kriter", "Kaynak", "Durum", "Açıklama"],
           [[k.get("kriter"), k.get("kaynak"), k.get("durum"), k.get("aciklama")] for k in kr],
           [5.2, 2.3, 2.2, 7.3], [(2, DURUM_RENK.get(k.get("durum"), "FFFFFF")) for k in kr])

    for baslik, anahtar in (("3. Gerekli belgeler", "gerekli_belgeler"),
                            ("Desteklenen gider kalemleri", "uygun_gider_kalemleri"),
                            ("Desteklenmeyen giderler", "uygun_olmayan_giderler")):
        if analiz.get(anahtar):
            doc.add_paragraph(baslik, style="Heading 1" if baslik[0].isdigit() else "Heading 2")
            for x in analiz[anahtar]:
                doc.add_paragraph(("☐ " if anahtar == "gerekli_belgeler" else "") + x,
                                  style=None if anahtar == "gerekli_belgeler" else "List Bullet")

    if butce:
        doc.add_paragraph("4. Planlanan bütçe", style="Heading 1")
        top = sum(x["tutar"] for x in butce)
        satir = [[x["kalem"], f"{x['tutar']:,.0f} TL".replace(",", "."), f"%{x['tutar'] / top * 100:.1f}".replace(".", ",") if top else "–"] for x in butce]
        satir.append(["TOPLAM", f"{top:,.0f} TL".replace(",", "."), "%100"])
        _tablo(doc, ["Gider kalemi", "Tutar", "Pay"], satir, [10, 4, 3])

    if taslak:
        doc.add_page_break()
        doc.add_paragraph(f"5. Başvuru taslağı: {taslak.get('proje_adi', '')}", style="Heading 1")
        for b in taslak.get("bolumler") or []:
            doc.add_paragraph(b.get("baslik", ""), style="Heading 2")
            _metin(doc, b.get("metin", ""))
        if taslak.get("doldurulacaklar"):
            doc.add_paragraph("Firmanın tamamlaması gereken bilgiler", style="Heading 1")
            for x in taslak["doldurulacaklar"]:
                doc.add_paragraph("☐ " + x)

    for s in doc.sections:
        f = s.footer.paragraphs[0]
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = f.add_run(f"{hazirlayan} · Taslak – resmi rehberle kontrol ediniz")
        r.font.size, r.font.color.rgb = Pt(8), GRI
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
