"""Tahsilat botu - web paneli."""
from __future__ import annotations

from datetime import date
from html import escape

import streamlit as st

import ortak
import tema
from tahsilat.ai import kisisellestir
from tahsilat.analiz import DILIMLER, eposta_linki, hazirla, musteri_ozetleri, whatsapp_linki, yaslandirma
from tahsilat.excel import excel

AYAR = ortak.ayar_yukle("tahsilat.yaml")
F = AYAR.get("firma") or {}
MODEL = (AYAR.get("yapay_zeka") or {}).get("model", "claude-haiku-5-5")
KONU = f"{F.get('unvan', '')} ödeme hatırlatması"
TONLAR = {"Vadesi yaklaşan": "gri", "Nazik hatırlatma": "seftali", "İkinci hatırlatma": "murdum", "Son uyarı": "kirmizi"}
tema.sayfa("Tahsilat Takibi", "💰")
if not ortak.giris("Tahsilat Takibi", F.get("unvan", "")):
    st.stop()
istemci = st.cache_resource(ortak.claude_istemci)(ortak.gizli("ANTHROPIC_API_KEY"))
ss = st.session_state

tema.kenar("Tahsilat Takibi", "₺", F.get("unvan", ""), ["Açık faturaları yükleyin", "Gecikmeleri inceleyin", "Hatırlatma gönderin"],
           1 if ss.get("dosya") else 0, ortak.kullanim("yapılan analiz"))
tema.baslik("Tahsilat", "takibi", "Açık faturalar listesini yükleyin. Kimin ne kadar geciktiğini görün, hazır hatırlatma "
            "mesajlarını tek tıkla WhatsApp'tan veya e-postayla gönderin.")

v = None
with st.container():
    ust_sol, ust_sag = st.columns([1.55, 1], gap="medium")
    with ust_sol, tema.kart("yukle", "Liste", "Açık faturaları yükleyin"):
        dosya = st.file_uploader("Açık faturalar veya cari bakiye listesi", type=["xlsx", "xls", "csv"], key="dosya",
                                 label_visibility="collapsed")
        a, b = st.columns([1, 1])
        with a.popover("Hesaplama tarihi", width="stretch"):
            bugun = st.date_input("Hesaplama tarihi", value=date.today(), format="DD.MM.YYYY")
        if dosya is not None:
            try:
                v, notlar = hazirla(dosya.name, dosya.getvalue(), AYAR, bugun)
                for n in notlar:
                    st.caption(n)
            except ValueError as e:
                st.error(str(e))
        else:
            st.caption("Listede müşteri adı, vade tarihi (ya da fatura tarihi) ve tutar sütunları olmalı. Telefon ve e-posta "
                       "sütunları varsa mesajlar tek tıkla gönderilir.")
    if v is not None and not v.empty:
        yas = yaslandirma(v)
        oz = musteri_ozetleri(v, AYAR)
        b.download_button("Listeyi Excel olarak indir", excel(v, yas, oz, AYAR, bugun), width="stretch",
                          file_name=f"tahsilat_{bugun:%Y-%m-%d}.xlsx",
                          mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if ss.get("son_dosya") != (dosya.name, dosya.size, bugun):
            ss["son_dosya"] = (dosya.name, dosya.size, bugun)
            ortak.sayac_ekle(1, 0, 0, 0.0)
        toplam = float(v["kalan"].sum())
        gecikmis = float(v.loc[v.gecikme > 0, "kalan"].sum())
        with ust_sag, tema.koyu("gecikmis"):
            tema.koyu_icerik("Vadesi geçmiş", "Tahsil edilecek", tema.tl(gecikmis) + " ₺",
                             f"{sum(1 for o in oz if o.gecikmis > 0)} müşteri", f"toplam alacağın %{gecikmis * 100 // max(toplam, 1):.0f}'i",
                             "güncel")
    elif v is not None:
        st.success("Açık bakiye yok.")
    else:
        with ust_sag, tema.koyu("bilgi"):
            tema.koyu_icerik("Nasıl çalışır", "Hatırlatma türleri", "4", "yaklaşan, nazik, ikinci", "son uyarı")

if v is not None and not v.empty:
    tema.kpi([
        {"etiket": "Toplam açık alacak", "deger": tema.tl(toplam) + " ₺", "dolu": True, "rozet": f"{len(v)} fatura", "not": f"{len(oz)} müşteri"},
        {"etiket": "Vadesi geçmiş", "deger": tema.tl(gecikmis) + " ₺", "rozet": "tahsil edin", "ton": "seftali"},
        {"etiket": "90 günü aşan", "deger": tema.tl(float(v.loc[v.gecikme > 90, 'kalan'].sum())) + " ₺", "rozet": "riskli", "ton": "kirmizi"},
        {"etiket": "Vadesi gelmemiş", "deger": tema.tl(float(v.loc[v.gecikme <= 0, 'kalan'].sum())) + " ₺", "rozet": "takipte", "ton": "yesil"},
    ])
    sol, sag = st.columns([1.55, 1], gap="medium")
    with sol, tema.kart("musteriler", "Müşteriler", "Kim ne kadar gecikti", tema.rozet(f"{len(oz)} müşteri", "murdum")):
        satir = []
        for o in oz:
            wa, ep = whatsapp_linki(o.telefon, o.mesaj), eposta_linki(o.eposta, KONU, o.mesaj)
            baglar = (f'<a class="mini" href="{escape(wa)}" target="_blank">WhatsApp</a>' if wa else "") + \
                     (f'<a class="mini" href="{escape(ep)}">E-posta</a>' if ep else "")
            satir.append({"baslik": o.musteri, "alt": (f"{o.en_eski_gun} gün gecikme, " if o.en_eski_gun > 0 else "Vadesi gelmedi, ")
                          + f"{tema.tl(o.toplam, True)} ₺ açık",
                          "sag_html": (tema.rozet(o.sablon, TONLAR.get(o.sablon, "gri")) if o.sablon else tema.rozet("gerek yok", "yesil")) + baglar})
        tema.liste(satir)
        st.caption("WhatsApp'a tıklayınca mesaj hazır olarak açılır; kontrol edip siz gönderirsiniz.")
    with sag:
        with tema.kart("yas", "Vade dağılımı", "Alacakların yaşı"):
            renk = ["#EFE3D2", "#F0B08F", "#C77F5F", "#8A5A78", "#5B2A4C"]
            tema.halka([(float(yas.loc[d, "Tutar"]) / max(toplam, 1), renk[i], d) for i, (d, _, _) in enumerate(DILIMLER)],
                       f"%{gecikmis * 100 // max(toplam, 1):.0f}", "vadesi geçmiş")
        mesajli = [o for o in oz if o.mesaj]
        if mesajli:
            with tema.kart("mesaj", "Hatırlatma", "Mesajı düzenle"):
                secim = st.selectbox("Müşteri", mesajli, format_func=lambda o: f"{o.musteri} ({o.sablon})", label_visibility="collapsed")
                anahtar = f"mesaj_{secim.musteri}"
                ss.setdefault(anahtar, secim.mesaj)
                metin = st.text_area("Mesaj", key=anahtar, height=230, label_visibility="collapsed")
                wa = whatsapp_linki(secim.telefon, metin)
                ep = eposta_linki(secim.eposta, KONU, metin)
                b1, b2 = st.columns(2)
                if wa:
                    b1.link_button("WhatsApp'ta aç", wa, type="primary", width="stretch")
                else:
                    b1.caption("Telefon listede yok.")
                if ep:
                    b2.link_button("E-posta yaz", ep, width="stretch")
                with st.popover("Yapay zekaya yeniden yazdır", width="stretch", disabled=istemci is None):
                    istek = st.text_input("Nasıl yazılsın?", placeholder="Daha samimi olsun, 2 taksit seçeneği öner")
                    if st.button("Yeniden yaz"):
                        if not istek.strip():
                            st.warning("Nasıl yazılmasını istediğinizi yazın.")
                        else:
                            try:
                                yeni, g, c = kisisellestir(istemci, MODEL, metin, istek)
                                ortak.sayac_ekle(0, g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
                                ss[anahtar] = yeni
                                st.rerun()
                            except Exception as e:  # noqa: BLE001
                                st.error(f"Mesaj yeniden yazılamadı ({type(e).__name__}).")
