"""Teklif botu - web paneli."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

import ortak
import tema
from teklif.ai import talepten_taslak
from teklif.hesap import Kalem, Teklif, numara_kullanildi, numara_onerisi
from teklif.word import dosya_adi, teklif_word

AYAR = ortak.ayar_yukle("teklif.yaml")
F, TA = AYAR.get("firma") or {}, AYAR.get("teklif") or {}
KATALOG = {k["kod"]: k for k in AYAR.get("katalog") or []}
MODEL = (AYAR.get("yapay_zeka") or {}).get("model", "claude-sonnet-5-5")
PB = TA.get("para_birimi", "TL")
NO_DOSYASI = ortak.KOK / "veri" / "teklif_no.json"
tema.sayfa("Teklif Hazırlayıcı", "📝")
if not ortak.giris("Teklif Hazırlayıcı", F.get("unvan", "")):
    st.stop()
istemci = st.cache_resource(ortak.claude_istemci)(ortak.gizli("ANTHROPIC_API_KEY"))

SUTUNLAR = ["Kod", "Ürün / Hizmet", "Miktar", "Birim", "Birim Fiyat", "İskonto %", "KDV %", "Açıklama"]
VARSAYILAN_GIRIS = "Talebiniz doğrultusunda hazırladığımız fiyat teklifimizi bilgilerinize sunarız."


def bos_tablo() -> pd.DataFrame:
    return pd.DataFrame([{"Kod": None, "Ürün / Hizmet": "", "Miktar": 1.0, "Birim": "Adet", "Birim Fiyat": None,
                          "İskonto %": 0.0, "KDV %": 20.0, "Açıklama": ""}], columns=SUTUNLAR)


def katalogdan_doldur(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for i, r in df.iterrows():
        k = KATALOG.get(r["Kod"]) if isinstance(r["Kod"], str) else None
        if k:
            if not isinstance(r["Ürün / Hizmet"], str) or not r["Ürün / Hizmet"].strip():
                df.at[i, "Ürün / Hizmet"] = k["ad"]
            if pd.isna(r["Birim Fiyat"]):
                df.at[i, "Birim Fiyat"] = float(k["fiyat"])
            if not isinstance(r["Birim"], str) or r["Birim"] in ("", "Adet"):
                df.at[i, "Birim"] = k.get("birim", "Adet")
            if pd.isna(r["KDV %"]):
                df.at[i, "KDV %"] = float(k.get("kdv", 20))
    return df


def sayi(x, varsayilan: float = 0.0) -> float:
    try:
        return varsayilan if x is None or pd.isna(x) else float(x)
    except (TypeError, ValueError):
        return varsayilan


ss = st.session_state
ss.setdefault("tablo", bos_tablo())
ss.setdefault("surum", 0)
for alan, v in (("unvan", ""), ("yetkili", ""), ("telefon", ""), ("eposta", ""), ("adres", ""), ("konu", ""),
                ("giris", VARSAYILAN_GIRIS)):
    ss.setdefault(f"m_{alan}", v)

tema.kenar("Teklif Hazırlayıcı", "T", F.get("unvan", ""), ["Müşteri mesajını yapıştırın", "Kalemleri kontrol edin", "Teklifi indirin"],
           2 if ss.get("son") else 1 if (ss["m_unvan"] or ss.get("notlar") is not None) else 0, ortak.kullanim("hazırlanan teklif"))
tema.baslik("Teklif", "hazırlayıcı", "Müşterinin mesajını yapıştırın; ürünler katalogdan seçilip fiyatlansın. "
            "Kontrol edin ve kurumsal Word teklifini indirin.")
ust_sol, ust_sag = st.columns([1.55, 1], gap="medium")

# 1) Talep
with ust_sol, tema.kart("talep", "Otomatik taslak", "Müşterinin mesajı"):
    talep = st.text_area("Müşterinin mesajı", height=120, key="talep",
                         placeholder="Merhaba, 3 odalı ofisimiz için klima teklifi rica ediyoruz. Odalar 15, 20 ve 35 m²…")
    c1, c2 = st.columns([1, 3])
    if c1.button("Taslağı hazırla", type="primary", disabled=istemci is None):
        if not talep.strip():
            st.warning("Önce müşterinin mesajını yapıştırın.")
        else:
            try:
                with st.spinner("Mesaj okunuyor"):
                    t, g, c = talepten_taslak(istemci, MODEL, talep, list(KATALOG.values()), F.get("unvan", ""))
                ortak.sayac_ekle(0, g, c, ortak.maliyet_usd(g, c, MODEL, AYAR))
                for alan in ("unvan", "yetkili", "telefon", "eposta", "adres"):
                    if t.get(f"musteri_{alan}"):
                        ss[f"m_{alan}"] = t[f"musteri_{alan}"]
                ss["m_konu"], ss["m_giris"] = t.get("konu") or "", t.get("giris") or VARSAYILAN_GIRIS
                ss["tablo"] = katalogdan_doldur(pd.DataFrame([{
                    "Kod": k["kod"], "Ürün / Hizmet": k["ad"], "Miktar": k["miktar"], "Birim": "Adet", "Birim Fiyat": None,
                    "İskonto %": 0.0, "KDV %": None if k["kod"] else 20.0, "Açıklama": ""} for k in t["kalemler"]],
                    columns=SUTUNLAR))
                ss["notlar"] = [f"{k['ad']}: {k['not']}" for k in t["kalemler"] if k.get("not")]
                ss["eksik"] = t.get("eksik_bilgiler") or []
                ss["surum"] += 1
                ss.pop("son", None)
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Taslak hazırlanamadı ({type(e).__name__}). Teklifi aşağıdan elle doldurabilirsiniz.")
    if istemci is None:
        c2.caption("Otomatik taslak için Claude API anahtarı gerekir. Teklifi aşağıdan elle doldurabilirsiniz.")
with ust_sag:
    if ss.get("notlar") or ss.get("eksik"):
        with tema.kart("notlar", "Yapay zekanın notları", "Seçim gerekçeleri"):
            tema.liste([{"baslik": n.split(": ", 1)[0], "alt": n.split(": ", 1)[-1], "harf": "i", "renk": "#5B2A4C", "kare": True}
                        for n in ss.get("notlar", [])]
                       + [{"baslik": x, "sar": True, "harf": "?", "renk": "#F0B08F", "kare": True,
                           "sag_html": tema.rozet("müşteriye sor", "seftali")} for x in ss.get("eksik", [])])
    else:
        with tema.koyu("katalog"):
            tema.koyu_icerik("Katalog", "Kayıtlı ürün ve hizmet", str(len(KATALOG)), "fiyatlar teklif.yaml dosyasında",
                             f"para birimi {PB}")

# 2) Kontrol
with tema.kart("musteri", "Teklif", "Müşteri ve kalemler"):
    a, b = st.columns(2)
    a.text_input("Firma veya kişi", key="m_unvan")
    b.text_input("Yetkili", key="m_yetkili")
    with st.expander("İletişim bilgileri ve teklif metni"):
        x, y, z = st.columns(3)
        x.text_input("Telefon", key="m_telefon")
        y.text_input("E-posta", key="m_eposta")
        z.text_input("Teklif konusu", key="m_konu")
        st.text_input("Adres", key="m_adres")
        st.text_area("Giriş yazısı", key="m_giris", height=70)

    duzenlenen = st.data_editor(
        ss["tablo"], key=f"editor_{ss['surum']}", num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "Kod": st.column_config.SelectboxColumn(options=list(KATALOG), width="small",
                                                    help="Kod seçince ad, birim ve fiyat katalogdan gelir"),
            "Ürün / Hizmet": st.column_config.TextColumn(width="large"),
            "Miktar": st.column_config.NumberColumn(min_value=0, step=1, format="%.2f"),
            "Birim Fiyat": st.column_config.NumberColumn(min_value=0, format="%.2f", help=f"KDV hariç, {PB}"),
            "İskonto %": st.column_config.NumberColumn(min_value=0, max_value=100, format="%.1f"),
            "KDV %": st.column_config.SelectboxColumn(options=[0.0, 1.0, 10.0, 20.0]),
        })
    df = katalogdan_doldur(duzenlenen)

    with st.popover("Teklif ayarları"):
        no = st.text_input("Teklif numarası", value=numara_onerisi(TA.get("on_ek", "TKL"), NO_DOSYASI))
        genel_isk = st.number_input("Genel iskonto (%)", 0.0, 100.0, 0.0, 0.5)
        gecerlilik = st.number_input("Geçerlilik süresi (gün)", 1, 365, int(TA.get("gecerlilik_gun", 15)))

kalemler, hatalar = [], []
for _, r in df.iterrows():
    ad = r["Ürün / Hizmet"].strip() if isinstance(r["Ürün / Hizmet"], str) else ""
    if not ad and not isinstance(r["Kod"], str):
        continue
    if pd.isna(r["Birim Fiyat"]):
        hatalar.append(f"{ad or r['Kod']} için birim fiyat girin.")
        continue
    if sayi(r["Miktar"]) <= 0:
        hatalar.append(f"{ad} için miktar girin.")
        continue
    kalemler.append(Kalem(ad=ad, miktar=sayi(r["Miktar"]), birim_fiyat=sayi(r["Birim Fiyat"]),
                          birim=r["Birim"] if isinstance(r["Birim"], str) and r["Birim"] else "Adet",
                          kdv=sayi(r["KDV %"], 20.0), iskonto=sayi(r["İskonto %"]),
                          kod=r["Kod"] if isinstance(r["Kod"], str) else "",
                          aciklama=r["Açıklama"] if isinstance(r["Açıklama"], str) else ""))

for h in hatalar:
    st.error(h)
taslak = Teklif(no, date.today(), int(gecerlilik), ss["m_unvan"], kalemler, genel_iskonto=genel_isk, para_birimi=PB)
tema.kpi([
    {"etiket": "Ara toplam", "deger": tema.tl(taslak.matrah) + " ₺", "rozet": f"{len(kalemler)} kalem", "ton": "murdum", "not": "KDV hariç"},
    {"etiket": "KDV", "deger": tema.tl(taslak.kdv_toplam) + " ₺", "rozet": ", ".join(f"%{o:g}" for o in taslak.kdv_dagilimi) or "–", "ton": "gri"},
    {"etiket": "İskonto", "deger": tema.tl(taslak.satir_iskontosu + taslak.genel_iskonto_tutari) + " ₺", "rozet": f"%{genel_isk:g} genel" if genel_isk else "satır bazında", "ton": "seftali"},
    {"etiket": "Genel toplam", "deger": tema.tl(taslak.genel_toplam) + " ₺", "dolu": True, "rozet": f"{int(gecerlilik)} gün geçerli", "not": "KDV dahil"},
])

# 3) İndir
if st.button("Teklifi oluştur", type="primary", width="content"):
    eksik = "Müşteri adını girin." if not ss["m_unvan"].strip() else "En az bir kalem ekleyin." if not kalemler else ""
    if hatalar or eksik:
        st.error(eksik or "Önce yukarıdaki eksikleri tamamlayın.")
    else:
        t = Teklif(no.strip(), date.today(), int(gecerlilik), ss["m_unvan"].strip(), kalemler, ss["m_yetkili"],
                   ss["m_adres"], ss["m_eposta"], ss["m_telefon"], ss["m_konu"], ss["m_giris"], genel_isk, PB)
        numara_kullanildi(t.no, NO_DOSYASI)
        ss["son"] = (teklif_word(t, AYAR), dosya_adi(t), t.no, t.genel_toplam)
        ortak.sayac_ekle(1, 0, 0, 0.0)
        st.rerun()
if ss.get("son"):
    word, ad, no_, toplam = ss["son"]
    with tema.koyu("sonuc"):
        tema.koyu_icerik("Hazır", f"{no_} numaralı teklif", tema.tl(toplam, False) + " ₺", ss["m_unvan"], "Word dosyası", "hazır")
        d1, d2, _ = st.columns([1, 1, 2])
        d1.download_button("Teklifi indir", word, file_name=ad, type="primary", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        if d2.button("Yeni teklif", width="stretch"):
            for k in [k for k in ss.keys() if k.startswith(("m_", "tablo", "notlar", "eksik", "son", "talep"))]:
                del ss[k]
            ss["surum"] = ss.get("surum", 0) + 1
            st.rerun()

