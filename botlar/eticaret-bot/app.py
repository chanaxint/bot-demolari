"""E-ticaret içerik botu - web paneli."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

import ortak
import tema
from icerik.uretim import dosya_oku, soru_cevapla, sonuc_tablosu, toplu_uret

AYAR = ortak.ayar_yukle("icerik.yaml")


def _d(x) -> str:
    """Tablodaki boş hücreyi (None/NaN) boş metin yapar; yoksa ekranda 'nan' yazar."""
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)

MARKA = (AYAR.get("marka") or {}).get("ad", "")
MODEL = (AYAR.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5")
tema.sayfa("Ürün Metinleri", "🛍️")
if not ortak.giris("Ürün Metinleri", MARKA):
    st.stop()
istemci = st.cache_resource(ortak.claude_istemci)(ortak.gizli("ANTHROPIC_API_KEY"))
ss = st.session_state
tablo = ss.get("icerik_sonuc")

tema.kenar("Ürün Metinleri", "Ü", MARKA, ["Ürün listesini yükleyin", "Metinleri yazdırın", "Excel'i indirin"],
           2 if tablo is not None else 1 if ss.get("liste") else 0, ortak.kullanim("yazılan ürün metni"))
tema.baslik("Ürün", "metinleri", "Ürün listenizi yükleyin; her ürün için pazaryerine hazır başlık, açıklama, özellik "
            "listesi ve arama kelimeleri yazılsın.")
if istemci is None:
    st.warning("Claude API anahtarı tanımlı değil; metin yazılamaz.")

sekme1, sekme2 = st.tabs(["Toplu ürün metni", "Müşteri sorusuna cevap"])

with sekme1:
    if tablo is not None:
        d = tablo["Durum"].value_counts()
        tema.kpi([
            {"etiket": "Yazılan ürün", "deger": len(tablo), "dolu": True, "rozet": f"${ss.get('icerik_maliyet', 0):.3f}", "not": "bu işlemin maliyeti"},
            {"etiket": "Hazır", "deger": int(d.get("Tamam", 0)), "rozet": "yüklenebilir", "ton": "yesil"},
            {"etiket": "Kontrol edilmeli", "deger": int(d.get("Kontrol et", 0)), "rozet": "kurala uymuyor", "ton": "seftali"},
            {"etiket": "Yazılamadı", "deger": int(d.get("Hata", 0)), "rozet": "tekrar deneyin", "ton": "kirmizi" if d.get("Hata") else "gri"},
        ])
    sol, sag = st.columns([1.55, 1], gap="medium")
    with sol, tema.kart("liste", "Yeni iş", "Ürün listesini yükleyin"):
        dosya = st.file_uploader("Ürün listesi (Excel veya CSV)", type=["xlsx", "xls", "csv"], key="liste",
                                 label_visibility="collapsed",
                                 help="Ürün adı yeterli. Marka, renk, ölçü, malzeme gibi sütunlar ne kadar çoksa metin o kadar iyi olur.")
        df = dosya_oku(dosya.name, dosya.getvalue()) if dosya else None
        if dosya is not None and (df is None or df.empty):
            st.error("Dosyada ürün bulunamadı. İlk satırda sütun başlıkları, altında ürünler olmalı.")
        elif df is not None:
            haric = [c for c in df.columns if any(k in c.lower() for k in ("fiyat", "stok", "maliyet", "price", "stock"))]
            with st.expander(f"{len(df)} ürün bulundu. Hangi bilgiler kullanılsın?"):
                secilen = st.multiselect("Metinde kullanılacak sütunlar", list(df.columns),
                                         default=[c for c in df.columns if c not in haric],
                                         help="Fiyat ve stok gibi metne girmemesi gereken sütunlar başta çıkarılmıştır.")
                a, b = st.columns(2)
                bas = a.number_input("Başlangıç satırı", 1, len(df), 1)
                adet = b.number_input("Ürün sayısı", 1, len(df), min(len(df), 20))
            parca = df.iloc[int(bas) - 1:int(bas) - 1 + int(adet)]
            tahmin = ortak.maliyet_usd(1800 * len(parca), 900 * len(parca), MODEL, AYAR)
            x, y = st.columns([1, 1.4])
            if x.button("Metinleri yaz", type="primary", disabled=istemci is None or not secilen, width="stretch"):
                cubuk = st.progress(0.0, text="Başlıyor")
                sonuclar = toplu_uret(istemci, AYAR, parca[secilen], lambda i, n: cubuk.progress(i / n, text=f"{i} / {n} ürün"))
                g = sum(s.giris_token for s in sonuclar)
                c = sum(s.cikis_token for s in sonuclar)
                ortak.sayac_ekle(sum(1 for s in sonuclar if s.icerik), g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
                ss["icerik_sonuc"] = sonuc_tablosu(parca, sonuclar, AYAR)
                ss["icerik_maliyet"] = ortak.maliyet_usd(g, c, MODEL, AYAR)
                st.rerun()
            y.caption(f"{len(parca)} ürün yazılacak. Tahmini maliyet yaklaşık ${tahmin:.3f}.")
    with sag:
        if tablo is not None:
            out = io.BytesIO()
            with pd.ExcelWriter(out, engine="openpyxl") as w:
                tablo.to_excel(w, index=False, sheet_name="Ürün Metinleri")
                ws = w.sheets["Ürün Metinleri"]
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width = 45 if col[0].value in (
                        "Açıklama", "Açıklama (HTML)", "Özellikler", "Kısa Açıklama") else 22
            with tema.koyu("indir"):
                tema.koyu_icerik("Hazır", "Ürün metinleri", str(int(tablo["Durum"].ne("Hata").sum())), "düz metin ve HTML", "Excel dosyası", "tamamlandı")
                st.download_button("Excel'i indir", out.getvalue(), file_name="urun_metinleri.xlsx", type="primary", width="stretch",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                if st.button("Yeni liste", width="stretch"):
                    ss.pop("icerik_sonuc", None)
                    st.rerun()
        else:
            with tema.koyu("bilgi"):
                tema.koyu_icerik("Her ürün için", "Yazılanlar", "6", "başlık, kısa açıklama, açıklama", "özellikler, kelimeler, meta")

    if tablo is not None:
        with tema.kart("urunler", "Sonuçlar", "Ürün metinleri"):
            for _, r in tablo.iterrows():
                ton = {"Tamam": ("hazır", "yesil"), "Kontrol et": ("kontrol et", "seftali"), "Hata": ("yazılamadı", "kirmizi")}[r["Durum"]]
                tema.liste([{"baslik": _d(r["Yeni Başlık"]) or _d(r.iloc[0]), "alt": _d(r["Kısa Açıklama"]) or _d(r["Uyarılar"]),
                             "kare": True, "sag_html": tema.rozet(*ton) + (f'<span class="a">{int(r["Başlık Uzunluğu"])} karakter</span>' if r["Başlık Uzunluğu"] == r["Başlık Uzunluğu"] and r["Başlık Uzunluğu"] else "")}])
                with st.expander("Metni göster"):
                    if r["Uyarılar"]:
                        st.warning(r["Uyarılar"])
                    if r["Durum"] != "Hata":
                        st.write(r["Açıklama"])
                        st.markdown(r["Özellikler"].replace("•", "-"))
                        st.caption(f"Arama kelimeleri: {r['Anahtar Kelimeler']}")
                        if r["Eksik Bilgi"]:
                            st.info(f"Şu bilgiler eklenirse metin güçlenir: {r['Eksik Bilgi']}")

with sekme2:
    sol, sag = st.columns([1.55, 1], gap="medium")
    with sol, tema.kart("soru", "Pazaryeri", "Müşteri sorusuna cevap"):
        urun = st.text_area("Ürün bilgisi", height=140, placeholder="Başlık, açıklama ve özellikleri buraya yapıştırın")
        soru = st.text_input("Müşterinin sorusu", placeholder="Bu nevresim takımı çift kişilik yatağa uyar mı?")
        if st.button("Cevap yaz", type="primary", disabled=istemci is None):
            if not (urun.strip() and soru.strip()):
                st.warning("Ürün bilgisini ve soruyu yazın.")
            else:
                try:
                    with st.spinner("Cevap yazılıyor"):
                        sonuc, g, c = soru_cevapla(istemci, AYAR, urun, soru)
                    ortak.sayac_ekle(0, g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
                    ss["cevap"] = sonuc
                except Exception as e:  # noqa: BLE001
                    st.error(f"Cevap yazılamadı ({type(e).__name__}).")
    with sag:
        if ss.get("cevap"):
            with tema.kart("cevap", "Önerilen cevap", "Göndermeye hazır",
                           tema.rozet("kontrol et", "seftali") if ss["cevap"].get("bilgi_yetersiz") else tema.rozet("hazır", "yesil")):
                st.text_area("Cevap", ss["cevap"].get("cevap", ""), height=160, label_visibility="collapsed")
                if ss["cevap"].get("bilgi_yetersiz"):
                    st.caption("Ürün bilgisi bu soruya tam cevap vermiyor. Göndermeden önce kontrol edin.")
