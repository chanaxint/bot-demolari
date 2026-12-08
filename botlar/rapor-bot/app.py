"""Raporlama botu - web paneli."""
from __future__ import annotations

import os
from datetime import datetime

import streamlit as st

import tema
from rapor import kullanim
from rapor.bicim import yuzde
from rapor.olustur import rapor_uret
from rapor.veri import ayarlari_yukle

AYAR = ayarlari_yukle()
UNVAN = (AYAR.get("firma") or {}).get("unvan", "")
GUN = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
tema.sayfa("Rapor Hazırlayıcı", "📊")


def gizli(ad: str) -> str:
    try:
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(ad, "")


if not tema.giris_ekrani("Rapor Hazırlayıcı", UNVAN, gizli("UYGULAMA_SIFRESI")):
    st.stop()


@st.cache_resource
def istemci_olustur(anahtar: str):
    if not anahtar:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=anahtar, max_retries=3, timeout=120)


istemci = istemci_olustur(gizli("ANTHROPIC_API_KEY"))
ss = st.session_state
r = ss.get("rapor")
ay = kullanim.aylik().get(datetime.now().strftime("%Y-%m"), {})
tema.kenar("Rapor Hazırlayıcı", "%", UNVAN, ["Satış dosyasını yükleyin", "Raporu hazırlayın", "Word'ü indirin"],
           2 if r else 1 if ss.get("satis") else 0, ("hazırlanan rapor", int(ay.get("rapor", 0)), float(ay.get("maliyet_usd", 0))))
tema.baslik("Rapor", "hazırlayıcı", "Satış dosyanızı yükleyin; ciro, kâr ve dikkat edilmesi gereken ürünleri anlatan "
            "bir yönetici raporu hazırlansın.")


def rozet_degisim(d, ters=False):
    if d is None:
        return {"rozet": "karşılaştırma yok", "ton": "gri"}
    iyi = (d >= 0) != ters
    return {"rozet": ("↑ " if d >= 0 else "↓ ") + yuzde(abs(d), False), "ton": "yesil" if iyi else "kirmizi"}


if r:
    s, y = r.sonuc, r.yorum
    bu, d = s.ozet["bu"], s.ozet["degisim"]
    kartlar = [{"etiket": "Ciro", "deger": tema.tl(bu["ciro"]) + " ₺", "dolu": True, "not": "önceki döneme göre", **rozet_degisim(d.get("ciro"))}]
    if "brut_kar" in bu:
        kartlar.append({"etiket": "Brüt kâr", "deger": tema.tl(bu["brut_kar"]) + " ₺", "not": "önceki döneme göre", **rozet_degisim(d.get("brut_kar"))})
        mp = d.get("marj_puan")
        kartlar.append({"etiket": "Kâr marjı", "deger": yuzde(bu.get("marj"), False),
                        "rozet": f"{mp:+.1f} puan".replace(".", ",") if mp is not None else "–",
                        "ton": "yesil" if (mp or 0) >= 0 else "kirmizi", "not": "değişim"})
    if "gider" in bu:
        kartlar.append({"etiket": "Giderler", "deger": tema.tl(bu["gider"]) + " ₺", "not": "önceki döneme göre", **rozet_degisim(d.get("gider"), ters=True)})
    tema.kpi(kartlar)

sol, sag = st.columns([1.55, 1], gap="medium")
with sol:
    with tema.kart("yeni", "Yeni rapor", "Dosyaları yükleyin"):
        satis = st.file_uploader("Satış dosyası (Excel veya CSV)", type=["xlsx", "xls", "csv"], key="satis")
        gider = st.file_uploader("Gider dosyası (isteğe bağlı)", type=["xlsx", "xls", "csv"], key="gider")
        a, b, c = st.columns([1.1, 1, 1])
        donem = a.segmented_control("Dönem", ["Haftalık", "Aylık"], label_visibility="collapsed",
                                    default="Haftalık" if (AYAR.get("rapor") or {}).get("donem", "hafta") == "hafta" else "Aylık") or "Haftalık"
        with b.popover("Rapor tarihi", width="stretch"):
            son = st.date_input("Rapor bitiş tarihi", value=None, format="DD.MM.YYYY",
                                help="Boş bırakırsanız dosyadaki son tarih kullanılır.")
        if c.button("Raporu hazırla", type="primary", disabled=satis is None, width="stretch"):
            ayar = {**AYAR, "rapor": {**(AYAR.get("rapor") or {}), "donem": "hafta" if donem == "Haftalık" else "ay"}}
            try:
                with st.spinner("Rapor hazırlanıyor"):
                    ss["rapor"] = rapor_uret((satis.name, satis.getvalue()), (gider.name, gider.getvalue()) if gider else None,
                                             ayar, istemci, son)
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if istemci is None:
            st.caption("Claude API anahtarı tanımlı değil. Rapor yine hazırlanır, yorumları kurallara göre yazılır.")

    if r:
        g = s.gunluk
        degerler = [float(x) for x in g["bu"]]
        en_yuksek = max(range(len(degerler)), key=lambda i: degerler[i]) if degerler else None
        en_dusuk = min(range(len(degerler)), key=lambda i: degerler[i]) if degerler else None
        etiketler = [GUN[t.weekday()] if len(g) <= 7 else f"{t.day}" for t in g["tarih"]]
        with tema.kart("grafik", s.bu.etiket(), "Günlük ciro"):
            tema.cubuk_grafik(etiketler, degerler, en_yuksek, en_dusuk if en_dusuk != en_yuksek else None,
                              tema.tl(degerler[en_yuksek] / 1000, False) + " bin ₺" if en_yuksek is not None else "",
                              [("#5B2A4C", "En yüksek gün"), ("#F0B08F", "En düşük gün")],
                              f"Günlük ortalama {tema.tl(bu['gunluk_ort'])} ₺")

        with tema.kart("urunler", "Bu dönem", "En çok satan ürünler"):
            satir = []
            for urun, x in s.urunler.head(6).iterrows():
                dg = x["degisim"]
                satir.append({"baslik": urun, "alt": f"Cironun {yuzde(x['pay'], False)}'i" +
                              (f", marj {yuzde(x['marj'], False)}" if "marj" in x and x["marj"] == x["marj"] else ""),
                              "kare": True, "sag_html": f'<b>{tema.tl(x["ciro"])} ₺</b>' + (tema.rozet(("↑ " if dg >= 0 else "↓ ") + yuzde(abs(dg), False), "yesil" if dg >= 0 else "kirmizi") if dg is not None else tema.rozet("yeni", "murdum"))})
            tema.liste(satir)

with sag:
    if r:
        with tema.kart("ozet", "Yapay zeka yorumu" if y.kaynak == "yapay zeka" else "Otomatik yorum", "Özet"):
            if r.yz_hatasi:
                st.warning(r.yz_hatasi)
            st.write(y.ozet)
            st.download_button("Word raporunu indir", r.word, file_name=r.dosya_adi, type="primary", width="stretch",
                               mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        if "net" in bu:
            with tema.koyu("net"):
                tema.koyu_icerik("Sonuç", "Net (brüt kâr − gider)", tema.tl(bu["net"]) + " ₺",
                                 f"Önceki: {tema.tl(s.ozet['onceki'].get('net'))} ₺", s.bu.etiket())
        if y.dikkat:
            with tema.kart("dikkat", "Uyarılar", "Dikkat edilmesi gerekenler", tema.rozet(f"{len(y.dikkat)} konu", "seftali")):
                tema.liste([{"baslik": t, "sar": True, "harf": "!", "renk": "#F0B08F", "kare": True} for t in y.dikkat])
        if y.oneriler:
            with tema.kart("oneri", "Ne yapmalı", "Öneriler"):
                tema.liste([{"baslik": t, "sar": True, "harf": str(i + 1), "renk": "#5B2A4C", "kare": True}
                            for i, t in enumerate(y.oneriler)])
        if st.button("Yeni rapor", width="stretch"):
            ss.pop("rapor", None)
            st.rerun()
    else:
        with tema.koyu("bilgi"):
            tema.koyu_icerik("Rapor içeriği", "Neler var", "6", "ciro, kâr, ürünler, kategoriler", "müşteriler, giderler")
        with tema.kart("ipucu", "İpucu", "Hangi dosya?"):
            st.markdown("Muhasebe veya kasa programınızdan **satış detay** raporunu Excel olarak alın. "
                        "Tarih, ürün, miktar ve tutar sütunları yeterli; maliyet sütunu varsa kâr da hesaplanır.")
