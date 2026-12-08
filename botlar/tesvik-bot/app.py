"""Teşvik / hibe başvuru botu - web paneli."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ortak
import tema
from tesvik.ai import sartlari_cikar, taslak_yaz
from tesvik.word import word

AYAR = ortak.ayar_yukle("tesvik.yaml")
MODEL = (AYAR.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5")
HAZIRLAYAN = AYAR.get("hazirlayan", "")
V = AYAR.get("firma_varsayilan") or {}
tema.sayfa("Destek Başvurusu", "🏛️")
if not ortak.giris("Destek Başvurusu", HAZIRLAYAN):
    st.stop()
istemci = st.cache_resource(ortak.claude_istemci)(ortak.gizli("ANTHROPIC_API_KEY"))
ss = st.session_state
an, ts = ss.get("analiz"), ss.get("taslak")
DURUM_TON = {"Uygun": "yesil", "Belirsiz": "seftali", "Uygun değil": "kirmizi"}
DURUM_RENK = {"Uygun": "#5E8C4A", "Belirsiz": "#F0B08F", "Uygun değil": "#B0473F"}

tema.kenar("Destek Başvurusu", "D", HAZIRLAYAN, ["Rehberi yükleyin", "Firmayı tanıtın", "Uygunluğu inceleyin", "Taslağı alın"],
           3 if ts else 2 if an else 1 if ss.get("rehber") else 0, ortak.kullanim("yapılan değerlendirme"))
tema.baslik("Destek", "başvurusu", "Programın rehberini yükleyin. Firmanın şartları karşılayıp karşılamadığını sayfa "
            "numarasıyla görün, başvuru metninin taslağını Word olarak alın.")
if istemci is None:
    st.warning("Claude API anahtarı tanımlı değil; bu bot çalışmaz.")

if an:
    kr = an.get("kriterler") or []
    say = {d: sum(1 for k in kr if k.get("durum") == d) for d in DURUM_TON}
    tema.kpi([
        {"etiket": "Şart sayısı", "deger": len(kr), "dolu": True, "rozet": "rehberden", "not": an.get("kurum") or ""},
        {"etiket": "Karşılanan", "deger": say["Uygun"], "rozet": "uygun", "ton": "yesil"},
        {"etiket": "Netleşmeli", "deger": say["Belirsiz"], "rozet": "bilgi gerekli", "ton": "seftali"},
        {"etiket": "Karşılanmayan", "deger": say["Uygun değil"], "rozet": "engel", "ton": "kirmizi" if say["Uygun değil"] else "gri"},
    ])

sol, sag = st.columns([1.55, 1], gap="medium")
with sol, tema.kart("form", "Başvuru bilgileri", "Rehber, firma ve proje"):
    rehber = st.file_uploader("Program rehberi veya çağrı metni (PDF, Word ya da TXT)", type=["pdf", "docx", "txt"], key="rehber",
                              help="Kurumun sitesinden indirdiğiniz güncel rehberi yükleyin. Program bilgileri yalnızca bu "
                                   "belgeden alınır. PDF en fazla 100 sayfa olmalı.")
    a, b = st.columns(2)
    firma = {"Ünvan": a.text_input("Firma ünvanı", V.get("unvan", "")), "Sektör": b.text_input("Sektör", V.get("sektor", "")),
             "Çalışan sayısı": a.text_input("Çalışan sayısı", str(V.get("calisan", "") or "")),
             "İl": b.text_input("İl", V.get("il", ""))}
    with st.expander("Diğer firma bilgileri (değerlendirmeyi netleştirir)"):
        x, y = st.columns(2)
        firma["NACE kodu"] = x.text_input("NACE kodu", V.get("nace", ""))
        firma["Kuruluş yılı"] = y.text_input("Kuruluş yılı", str(V.get("kurulus_yili", "") or ""))
        firma["Yıllık ciro"] = x.text_input("Son yıl net satış", str(V.get("ciro", "") or ""))
        firma["KOBİ beyannamesi"] = y.selectbox("KOBİ beyannamesi", ["Bilinmiyor", "Var (mikro)", "Var (küçük)", "Var (orta)", "Yok"])
        firma["Vergi/SGK borcu"] = x.selectbox("Vergi veya SGK borcu", ["Bilinmiyor", "Yok", "Var", "Yapılandırılmış"])
        firma["Daha önce alınan destekler"] = y.text_input("Daha önce alınan destekler")
        firma["Faaliyet"] = st.text_area("Faaliyet alanı, ürünler, müşteriler, mevcut makineler", V.get("faaliyet", ""), height=80)
    proje = st.text_area("Proje fikri", height=100, placeholder="Ne yapılacak, neden gerekli, sonunda ne değişecek? "
                         "Ör. CNC tezgâhı alıp dışarıda yaptırdığımız parçaları kendimiz üretmek.")
    ss.setdefault("butce", pd.DataFrame([{"Gider kalemi": "", "Tutar (TL)": 0.0}]))
    with st.expander("Planlanan bütçe"):
        butce_df = st.data_editor(ss["butce"], num_rows="dynamic", hide_index=True, width="stretch",
                                  column_config={"Tutar (TL)": st.column_config.NumberColumn(min_value=0, format="%.0f")})
    butce = [{"kalem": str(r["Gider kalemi"]).strip(), "tutar": 0.0 if pd.isna(r["Tutar (TL)"]) else float(r["Tutar (TL)"])}
             for _, r in butce_df.iterrows() if isinstance(r["Gider kalemi"], str) and r["Gider kalemi"].strip()]

    def eksik_var() -> bool:
        if rehber is None:
            st.warning("Önce program rehberini yükleyin.")
            return True
        if not firma["Ünvan"].strip():
            st.warning("Firma ünvanını yazın.")
            return True
        return False

    k1, k2 = st.columns(2)
    if k1.button("Uygunluğu değerlendir", type="primary", disabled=istemci is None, width="stretch") and not eksik_var():
        try:
            with st.spinner("Rehber okunuyor. Bu işlem 1-2 dakika sürebilir."):
                sonuc, g, c = sartlari_cikar(istemci, MODEL, (rehber.name, rehber.getvalue()), firma, proje, butce)
            ortak.sayac_ekle(1, g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
            ss["analiz"], ss["taslak"] = sonuc, None
            st.rerun()
        except Exception as e:  # noqa: BLE001
            st.error(f"Rehber değerlendirilemedi ({type(e).__name__}). Dosyanın 100 sayfadan kısa olduğundan emin olup tekrar deneyin.")
    if k2.button("Başvuru taslağını yaz", disabled=istemci is None or not an, width="stretch",
                 help="Önce uygunluğu değerlendirin.") and not eksik_var():
        try:
            with st.spinner("Taslak yazılıyor. Bu işlem 2-3 dakika sürebilir."):
                sonuc, g, c = taslak_yaz(istemci, MODEL, (rehber.name, rehber.getvalue()), firma, proje, butce, an)
            ortak.sayac_ekle(1, g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
            ss["taslak"] = sonuc
            st.rerun()
        except Exception as e:  # noqa: BLE001
            st.error(f"Taslak yazılamadı ({type(e).__name__}). Tekrar deneyin.")

with sag:
    if an:
        with tema.koyu("program"):
            tema.koyu_icerik(an.get("kurum") or "Program", an.get("program_adi", ""), an.get("son_basvuru") or "–",
                             "son başvuru tarihi", "rehbere göre", "açık" if an.get("son_basvuru") else "")
        with tema.kart("destek", "Destek", "Programın özeti"):
            st.write(an.get("destek_ozeti", ""))
            st.caption(an.get("genel_degerlendirme", ""))
            st.download_button("Word olarak indir", word(firma, an, ts, butce, HAZIRLAYAN), type="primary", width="stretch",
                               file_name=f"basvuru_{''.join(ch for ch in firma['Ünvan'] if ch.isalnum())[:30] or 'taslak'}.docx",
                               mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            st.caption("Bu bir taslaktır. Başvurudan önce resmi rehberle ve firma kayıtlarıyla kontrol edin.")
    else:
        with tema.koyu("bilgi"):
            tema.koyu_icerik("Ne yapar", "Rehberden çıkarılanlar", "5", "şartlar, belgeler, oranlar", "bölümler, giderler")
        with tema.kart("ipucu", "İpucu", "Doğru rehber"):
            st.markdown("Kurumun sitesindeki **uygulama esasları** veya **başvuru rehberi** PDF'ini yükleyin. "
                        "Haber metni veya duyuru yerine resmi rehber daha doğru sonuç verir.")

if an:
    with tema.kart("kriterler", "Ön değerlendirme", "Şartlar ve durumunuz"):
        tema.liste([{"baslik": k.get("kriter"), "alt": f"{k.get('kaynak')}: {k.get('aciklama')}", "kare": True,
                     "harf": "✓" if k.get("durum") == "Uygun" else "?" if k.get("durum") == "Belirsiz" else "✕",
                     "renk": DURUM_RENK.get(k.get("durum"), "#7C6F72"),
                     "sag_html": tema.rozet(k.get("durum", ""), DURUM_TON.get(k.get("durum"), "gri"))}
                    for k in an.get("kriterler") or []])
    if an.get("gerekli_belgeler"):
        with tema.kart("belgeler", "Hazırlık", "Hazırlanacak belgeler"):
            for i, b_ in enumerate(an["gerekli_belgeler"]):
                st.checkbox(b_, key=f"belge_{i}")
    if ts:
        with tema.kart("taslak", "Taslak", ts.get("proje_adi", "")):
            for bol in ts.get("bolumler") or []:
                with st.expander(bol.get("baslik", "")):
                    st.write(bol.get("metin"))
            if ts.get("doldurulacaklar"):
                tema.liste([{"baslik": d, "sar": True, "harf": "?", "renk": "#F0B08F", "kare": True,
                             "sag_html": tema.rozet("tamamlayın", "seftali")} for d in ts["doldurulacaklar"]])
