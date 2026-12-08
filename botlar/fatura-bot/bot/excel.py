"""Sonuçları biçimli Excel dosyasına yazar."""
from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .model import Fatura

BASLIK_DOLGU = PatternFill("solid", fgColor="5B2A4C")
BASLIK_YAZI = Font(bold=True, color="FFFFFF")
KIRMIZI = PatternFill("solid", fgColor="F8D7DA")
SARI = PatternFill("solid", fgColor="FFF3CD")
PARA = '#,##0.00'
PARA_ALANLARI = {"matrah", "kdv_toplam", "tevkifat", "genel_toplam", "odenecek_tutar",
                 "birim_fiyat", "iskonto", "kdv_tutari", "tutar"}


def _sayfa(ws, basliklar, satirlar, para_sutunlari=(), dolgular=None):
    ws.append(basliklar)
    for c in ws[1]:
        c.fill, c.font = BASLIK_DOLGU, BASLIK_YAZI
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, satir in enumerate(satirlar):
        ws.append(satir)
        if dolgular and dolgular[i]:
            for c in ws[ws.max_row]:
                c.fill = dolgular[i]
    for j in para_sutunlari:
        for (c,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
            c.number_format = PARA
    for j, b in enumerate(basliklar, 1):
        uz = max([len(str(b))] + [len(str(ws.cell(r, j).value or "")) for r in range(2, min(ws.max_row, 300) + 1)])
        ws.column_dimensions[get_column_letter(j)].width = min(max(10, uz + 2), 45)
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def _tarih(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except (TypeError, ValueError):
        return s


def excel_olustur(faturalar: list[Fatura], ayar: dict, hatali_dosyalar: list[tuple[str, str]] = (),
                  kullanim: dict | None = None) -> bytes:
    sutunlar = (ayar.get("excel") or {}).get("faturalar_sutunlari") or []
    wb = Workbook()

    # Özet
    ws = wb.active
    ws.title = "Özet"
    unvan = (ayar.get("firma") or {}).get("unvan", "")
    ws.append([f"{unvan} – Fatura Okuma Raporu"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Oluşturulma: {datetime.now():%d.%m.%Y %H:%M}"])
    ws.append([])
    ozet = [
        ("Okunan fatura", len(faturalar)),
        ("Sorunsuz", sum(f.durum == "Tamam" for f in faturalar)),
        ("Kontrol edilmeli", sum(f.durum == "Kontrol et" for f in faturalar)),
        ("Hatalı", sum(f.durum == "Hatalı" for f in faturalar)),
        ("Okunamayan dosya", len(hatali_dosyalar)),
    ]
    for r in ozet:
        ws.append(list(r))
    ws.append([])
    ws.append(["Yön", "Adet", "Matrah", "KDV", "Genel Toplam"])
    for c in ws[ws.max_row]:
        c.fill, c.font = BASLIK_DOLGU, BASLIK_YAZI
    gruplar: dict[str, list[Fatura]] = {}
    for f in faturalar:
        gruplar.setdefault(f.yon or "Tümü", []).append(f)
    for yon, liste in gruplar.items():
        ws.append([yon, len(liste),
                   round(sum(f.matrah or 0 for f in liste), 2),
                   round(sum(f.kdv_toplam or 0 for f in liste), 2),
                   round(sum(f.genel_toplam or 0 for f in liste), 2)])
        for c in ws[ws.max_row][2:]:
            c.number_format = PARA
    if kullanim:
        ws.append([])
        ws.append(["Bu işlemin kullanımı"])
        ws[ws.max_row][0].font = Font(bold=True)
        for etiket, deger in kullanim.items():
            ws.append([etiket, deger])
    ws.append([])
    ws.append(["Not: Tutarlar TL dışı para birimlerini de içerir; döviz faturalar 'Faturalar' sayfasında ayrıca görülebilir."])
    ws.column_dimensions["A"].width = 22
    for col in "BCDE":
        ws.column_dimensions[col].width = 16

    # Faturalar
    ws = wb.create_sheet("Faturalar")
    basliklar = [s["baslik"] for s in sutunlar]
    satirlar, dolgular = [], []
    for f in faturalar:
        satir = []
        for s in sutunlar:
            v = f.alan(s["alan"])
            satir.append(_tarih(v) if s["alan"] == "fatura_tarihi" else v)
        satirlar.append(satir)
        dolgular.append(KIRMIZI if f.durum == "Hatalı" else SARI if f.durum == "Kontrol et" else None)
    para_idx = [i + 1 for i, s in enumerate(sutunlar) if s["alan"] in PARA_ALANLARI or s["alan"].startswith("kdv_")]
    _sayfa(ws, basliklar, satirlar, para_idx, dolgular)
    tarih_idx = [i + 1 for i, s in enumerate(sutunlar) if s["alan"] == "fatura_tarihi"]
    for j in tarih_idx:
        for (c,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
            c.number_format = "DD.MM.YYYY"

    # Kalemler
    ws = wb.create_sheet("Kalemler")
    kb = ["Fatura No", "Satıcı", "Açıklama", "Miktar", "Birim", "Birim Fiyat", "İskonto", "KDV %", "KDV Tutarı", "Tutar"]
    ks = [[f.fatura_no, f.satici_unvan, k.get("aciklama"), k.get("miktar"), k.get("birim"), k.get("birim_fiyat"),
           k.get("iskonto"), k.get("kdv_orani"), k.get("kdv_tutari"), k.get("tutar")]
          for f in faturalar for k in f.kalemler]
    _sayfa(ws, kb, ks, (6, 7, 9, 10))

    # KDV dağılımı
    ws = wb.create_sheet("KDV Dağılımı")
    db = ["Fatura No", "Tarih", "Satıcı", "KDV %", "Matrah", "KDV Tutarı"]
    ds = [[f.fatura_no, _tarih(f.fatura_tarihi), f.satici_unvan, d.get("oran"), d.get("matrah"), d.get("tutar")]
          for f in faturalar for d in f.kdv_dagilimi]
    _sayfa(ws, db, ds, (5, 6))
    for (c,) in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        c.number_format = "DD.MM.YYYY"

    # Uyarılar
    ws = wb.create_sheet("Uyarılar")
    ub = ["Dosya", "Fatura No", "Seviye", "Açıklama"]
    us, ud = [], []
    for f in faturalar:
        for u in f.uyarilar:
            us.append([f.dosya, f.fatura_no, u.seviye, u.mesaj])
            ud.append(KIRMIZI if u.seviye == "HATA" else SARI)
    for dosya, hata in hatali_dosyalar:
        us.append([dosya, None, "OKUNAMADI", hata])
        ud.append(KIRMIZI)
    _sayfa(ws, ub, us, (), ud)
    ws.column_dimensions["D"].width = 90

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
