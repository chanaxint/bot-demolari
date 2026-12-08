"""Sekiz botun test için tek uygulamada toplandığı demo. Üst menüden bot seçilir."""
from __future__ import annotations

import streamlit as st

from calistir import calistir

BOTLAR = [
    ("_giris", "app.py", "Başlangıç", ":material/home:", "baslangic"),
    ("fatura-bot", "app.py", "Fatura", ":material/receipt_long:", "fatura"),
    ("tahsilat-bot", "app.py", "Tahsilat", ":material/payments:", "tahsilat"),
    ("teklif-bot", "app.py", "Teklif", ":material/request_quote:", "teklif"),
    ("rapor-bot", "app.py", "Rapor", ":material/bar_chart:", "rapor"),
    ("whatsapp-asistan", "panel.py", "Müşteri asistanı", ":material/chat:", "whatsapp"),
    ("bilgi-asistani", "app.py", "Bilgi", ":material/menu_book:", "bilgi"),
    ("eticaret-bot", "app.py", "Ürün metinleri", ":material/sell:", "urun"),
    ("tesvik-bot", "app.py", "Destek başvurusu", ":material/account_balance:", "destek"),
]


def sayfa(klasor: str, dosya: str):
    def calis() -> None:
        calistir(klasor, dosya)
    calis.__name__ = f"sayfa_{klasor.replace('-', '_').strip('_')}"
    return calis


secili = st.navigation(
    [st.Page(sayfa(k, d), title=t, icon=i, url_path=u, default=(u == "baslangic")) for k, d, t, i, u in BOTLAR],
    position="top",
)
# Üst menü başlığın üstüne binmesin diye ana alanı biraz aşağı al.
st.markdown('<style>[data-testid="stMain"] .block-container{padding-top:4.6rem;}'
            '[data-testid="stHeader"]{background:#F7F1EA!important;border-bottom:1px solid #EFE5D9;}</style>',
            unsafe_allow_html=True)
secili.run()
