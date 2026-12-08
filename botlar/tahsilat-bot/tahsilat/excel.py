"""Tahsilat listesini Excel'e yazar (tıklanabilir WhatsApp/e-posta bağlantılarıyla)."""
from __future__ import annotations

import io
from datetime import date

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .analiz import MusteriOzet, eposta_linki, whatsapp_linki

BAS = PatternFill("solid", fgColor="5B2A4C")
BEYAZ = Font(bold=True, color="FFFFFF")
KIRMIZI, TURUNCU, SARI = (PatternFill("solid", fgColor=c) for c in ("F8D7DA", "FDE2C4", "FFF3CD"))
PARA = "#,##0.00"


def _baslik(ws, basliklar, genislik):
    ws.append(basliklar)
    for i, c in enumerate(ws[ws.max_row], 1):
        c.fill, c.font = BAS, BEYAZ
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = genislik[i - 1]


def excel(v: pd.DataFrame, yas: pd.DataFrame, ozetler: list[MusteriOzet], ayar: dict, bugun: date) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Özet"
    ws.append([f"{(ayar.get('firma') or {}).get('unvan', '')} – Alacak Yaşlandırma ({bugun:%d.%m.%Y})"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    _baslik(ws, ["Vade dilimi", "Tutar (TL)", "Fatura", "Pay %"], [22, 18, 10, 10])
    for d, r in yas.iterrows():
        ws.append([d, float(r["Tutar"]), int(r["Fatura"]), float(r["Pay %"])])
        ws.cell(ws.max_row, 2).number_format = PARA
    ws.append(["TOPLAM", float(yas["Tutar"].sum()), int(yas["Fatura"].sum()), 100.0])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    ws.cell(ws.max_row, 2).number_format = PARA

    ws = wb.create_sheet("Müşteriler")
    _baslik(ws, ["Müşteri", "Toplam açık (TL)", "Vadesi geçmiş (TL)", "En eski gecikme (gün)", "Fatura",
                 "Telefon", "E-posta", "Mesaj türü", "WhatsApp", "E-posta gönder", "Mesaj"],
            [32, 16, 16, 12, 8, 15, 26, 18, 14, 14, 80])
    konu = f"{(ayar.get('firma') or {}).get('unvan', '')} – Ödeme hatırlatması"
    for o in ozetler:
        ws.append([o.musteri, o.toplam, o.gecikmis, o.en_eski_gun, o.fatura, o.telefon, o.eposta, o.sablon,
                   None, None, o.mesaj])
        r = ws.max_row
        for j in (2, 3):
            ws.cell(r, j).number_format = PARA
        for j, link, yazi in ((9, whatsapp_linki(o.telefon, o.mesaj), "WhatsApp'ta aç"),
                              (10, eposta_linki(o.eposta, konu, o.mesaj), "E-posta yaz")):
            if link:
                c = ws.cell(r, j, yazi)
                c.hyperlink = link
                c.font = Font(color="0563C1", underline="single")
        ws.cell(r, 11).alignment = Alignment(wrap_text=True, vertical="top")
        dolgu = KIRMIZI if o.en_eski_gun > 60 else TURUNCU if o.en_eski_gun > 30 else SARI if o.en_eski_gun > 0 else None
        if dolgu:
            for j in range(1, 5):
                ws.cell(r, j).fill = dolgu
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Faturalar")
    _baslik(ws, ["Müşteri", "Fatura No", "Fatura Tarihi", "Vade", "Tutar", "Kalan", "Gecikme (gün)", "Dilim"],
            [32, 18, 13, 13, 15, 15, 12, 16])
    for x in v.itertuples():
        ws.append([x.musteri, x.fatura_no, x.fatura_tarihi.to_pydatetime() if pd.notna(x.fatura_tarihi) else None,
                   x.vade.to_pydatetime(), x.tutar, x.kalan, x.gecikme, x.dilim])
        r = ws.max_row
        ws.cell(r, 3).number_format = ws.cell(r, 4).number_format = "DD.MM.YYYY"
        ws.cell(r, 5).number_format = ws.cell(r, 6).number_format = PARA
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
