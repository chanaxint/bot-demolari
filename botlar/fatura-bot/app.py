"""Fatura Okuma Botu - web paneli."""
from __future__ import annotations

import os
from datetime import datetime

import pandas as pd
import streamlit as st

import tema
from bot import kullanim
from bot.excel import excel_olustur
from bot.isleyici import isle
from bot.model import ayarlari_yukle

AYAR = ayarlari_yukle()
UNVAN = (AYAR.get("firma") or {}).get("unvan", "")
tema.sayfa("Fatura Okuyucu", "🧾")


def gizli(ad: str) -> str:
    try:
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(ad, "")


if not tema.giris_ekrani("Fatura Okuyucu", UNVAN, gizli("UYGULAMA_SIFRESI")):
    st.stop()


@st.cache_resource
def istemci_olustur(anahtar: str):
    if not anahtar:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=anahtar, max_retries=4, timeout=180)


istemci = istemci_olustur(gizli("ANTHROPIC_API_KEY"))
ss = st.session_state
sonuc = ss.get("sonuc")
ay = kullanim.aylik().get(datetime.now().strftime("%Y-%m"), {})
tema.kenar("Fatura Okuyucu", "₺", UNVAN, ["Faturaları yükleyin", "Okutun ve kontrol edin", "Excel'i indirin"],
           2 if sonuc else 1 if ss.get("dosyalar") else 0, ("okunan fatura", int(ay.get("fatura", 0)), float(ay.get("maliyet_usd", 0))))
tema.baslik("Fatura", "okuyucu", "PDF, fotoğraf veya e-Fatura XML dosyalarını bırakın. Bilgileri okur, hataları yakalar "
            "ve muhasebeye hazır bir Excel tablosu verir.")

if sonuc:
    F = sonuc.faturalar
    sorunsuz = sum(f.durum == "Tamam" for f in F)
    kontrol = sum(f.durum != "Tamam" for f in F)
    tema.kpi([
        {"etiket": "Okunan fatura", "deger": len(F), "dolu": True, "rozet": f"{len(sonuc.hatali_dosyalar)} okunamadı" if sonuc.hatali_dosyalar else "hepsi okundu", "not": "bu işlemde"},
        {"etiket": "Sorunsuz", "deger": sorunsuz, "rozet": f"%{sorunsuz * 100 // max(len(F), 1)}", "ton": "yesil", "not": "kontrollerden geçti"},
        {"etiket": "Kontrol edilmeli", "deger": kontrol, "rozet": "incele" if kontrol else "yok", "ton": "seftali" if kontrol else "gri", "not": "tutar, VKN veya mükerrer"},
        {"etiket": "Toplam tutar", "deger": tema.tl(sum(f.genel_toplam or 0 for f in F)) + " ₺", "rozet": f"KDV {tema.tl(sum(f.kdv_toplam or 0 for f in F))} ₺", "ton": "murdum"},
    ])

sol, sag = st.columns([1.55, 1], gap="medium")
with sol:
    with tema.kart("yukle", "Yeni işlem", "Faturaları bırakın"):
        if istemci is None:
            st.info("Claude API anahtarı tanımlı değil. Şimdilik yalnızca e-Fatura XML dosyaları okunabilir.")
        yuklenen = st.file_uploader("Faturalar", type=["pdf", "xml", "jpg", "jpeg", "png", "webp", "zip"], key="dosyalar",
                                    accept_multiple_files=True, label_visibility="collapsed",
                                    help="Birden fazla dosya veya hepsini içeren bir ZIP yükleyebilirsiniz.")
        a, b = st.columns(2)
        if a.button("Faturaları oku", type="primary", disabled=not yuklenen, width="stretch"):
            cubuk = st.progress(0.0, text="Hazırlanıyor")
            ss["sonuc"] = isle([(d.name, d.getvalue()) for d in yuklenen], AYAR, istemci,
                               lambda n, t, ad: cubuk.progress(n / max(t, 1), text=f"{n} / {t} okundu"))
            s = ss["sonuc"]
            ss["excel"] = excel_olustur(s.faturalar, AYAR, s.hatali_dosyalar, {
                "Yapay zeka ile okunan belge": s.ai_belge, "XML ile okunan belge": s.xml_belge,
                "Giriş token": s.giris_token, "Çıkış token": s.cikis_token, "Tahmini maliyet (USD)": round(s.maliyet_usd, 4)})
            st.rerun()
        if sonuc:
            b.download_button("Excel'i indir", ss["excel"], width="stretch",
                              file_name=f"{(AYAR.get('excel') or {}).get('dosya_adi', 'faturalar')}_{datetime.now():%Y-%m-%d_%H%M}.xlsx",
                              mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    if sonuc:
        sorunlu = [f for f in sonuc.faturalar if f.uyarilar]
        with tema.kart("kontrol", "Kontrol listesi", "İncelenecek faturalar",
                       tema.rozet(f"{len(sorunlu) + len(sonuc.hatali_dosyalar)} kayıt", "seftali" if sorunlu else "yesil")):
            if not sorunlu and not sonuc.hatali_dosyalar:
                st.success("Bütün faturalar kontrollerden geçti.")
            satirlar = [{"baslik": d, "alt": h, "harf": "!", "renk": "#B0473F", "kare": True,
                         "sag_html": tema.rozet("okunamadı", "kirmizi")} for d, h in sonuc.hatali_dosyalar]
            satirlar += [{"baslik": f.satici_unvan or "Satıcı okunamadı",
                          "alt": f"{f.fatura_no or 'numara yok'} · {f.uyarilar[0].mesaj}",
                          "sag_html": tema.rozet("hatalı" if f.durum == "Hatalı" else "kontrol et",
                                                 "kirmizi" if f.durum == "Hatalı" else "seftali")} for f in sorunlu]
            if satirlar:
                tema.liste(satirlar)
            for f in sorunlu:
                if len(f.uyarilar) > 1:
                    with st.expander(f"{f.satici_unvan or ''} {f.fatura_no or ''}: {len(f.uyarilar)} uyarı"):
                        for u in f.uyarilar:
                            st.markdown(f"- {u.mesaj}")

with sag:
    if sonuc:
        F = sonuc.faturalar
        n = max(len(F) + len(sonuc.hatali_dosyalar), 1)
        with tema.kart("oran", "Bu işlem", "Okuma sonucu"):
            tema.halka([(sum(f.durum == "Tamam" for f in F) / n, "#5B2A4C", "Sorunsuz"),
                        (sum(f.durum != "Tamam" for f in F) / n, "#F0B08F", "Kontrol"),
                        (len(sonuc.hatali_dosyalar) / n, "#B0473F", "Okunamadı")],
                       f"%{sum(f.durum == 'Tamam' for f in F) * 100 // n}", "sorunsuz")
        with tema.koyu("maliyet"):
            tema.koyu_icerik("Yapay zeka", "Okuma özeti", f"{sonuc.ai_belge + sonuc.xml_belge}",
                             f"{sonuc.ai_belge} yapay zeka, {sonuc.xml_belge} XML", f"${sonuc.maliyet_usd:.4f}", "tamamlandı")
        if st.button("Yeni işlem başlat", width="stretch"):
            for k in ("sonuc", "excel"):
                ss.pop(k, None)
            st.rerun()
    else:
        with tema.koyu("bilgi"):
            tema.koyu_icerik("Ne okur", "Desteklenen belgeler", "4", "PDF, fotoğraf, XML, ZIP", "e-Fatura birebir okunur")
        with tema.kart("ipucu", "İpucu", "Daha hızlı sonuç"):
            st.markdown("e-Fatura ve e-Arşiv faturaları **XML** olarak yüklerseniz ücretsiz ve hatasız okunur. "
                        "Kâğıt faturaları telefonla düz ve aydınlık çekin.")

if sonuc and sonuc.faturalar:
    with tema.kart("tablo", "Tüm kayıtlar", "Okunan faturalar"):
        st.dataframe(pd.DataFrame([{
            "Durum": f.durum, "Fatura no": f.fatura_no, "Tarih": f.fatura_tarihi, "Satıcı": f.satici_unvan,
            "KDV": f.kdv_toplam, "Toplam": f.genel_toplam, "Para": f.para_birimi} for f in sonuc.faturalar]),
            hide_index=True, width="stretch",
            column_config={"KDV": st.column_config.NumberColumn(format="%.2f"), "Toplam": st.column_config.NumberColumn(format="%.2f")})
        st.caption("Yapay zeka ile okunan belgelerde hata olabilir. Muhasebeye kaydetmeden önce işaretli faturaları kontrol edin.")
