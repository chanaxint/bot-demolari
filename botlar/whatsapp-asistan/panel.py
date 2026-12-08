"""WhatsApp Asistanı - yönetim paneli ve demo sohbet."""
from __future__ import annotations

from html import escape as _e
import os
import uuid

import pandas as pd
import streamlit as st

from asistan.ayar import ayarlari_yukle, simdi
from asistan.beyin import Asistan
from asistan.depo import Depo
from asistan.whatsapp import WhatsApp

import tema

AYAR = ayarlari_yukle()
AD = (AYAR.get("isletme") or {}).get("ad", "İşletme")
tema.sayfa(f"Asistan - {AD}", "💬")


def gizli(ad: str) -> str:
    try:
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(ad, "")


if not tema.giris_ekrani("Müşteri Asistanı", AD, gizli("UYGULAMA_SIFRESI")):
    st.stop()


@st.cache_resource
def kaynaklar(anahtar: str):
    depo = Depo()
    istemci = None
    if anahtar:
        import anthropic
        istemci = anthropic.Anthropic(api_key=anahtar, max_retries=3, timeout=60)
    wa = WhatsApp(gizli("WHATSAPP_TOKEN"), gizli("WHATSAPP_TELEFON_ID"))
    return depo, istemci, wa


depo, istemci, wa = kaynaklar(gizli("ANTHROPIC_API_KEY"))
asistan = Asistan(AYAR, depo, istemci) if istemci else None
KUR = AYAR.get("usd_tl_kur")


def kim(musteri: str, isim: str | None = None) -> str:
    """Listelerde gösterilecek ad: web ziyaretçilerinin adı yoktur, kısa bir kod gösterilir."""
    if isim:
        return isim
    return f"Web ziyaretçisi {musteri[4:10]}" if str(musteri).startswith("web-") else musteri


def para(usd: float) -> str:
    m = f"${usd:,.4f}" if usd < 1 else f"${usd:,.2f}"
    return m + (f" (≈ {usd * float(KUR):,.2f} TL)" if KUR else "")


AY_ = simdi().strftime("%Y-%m")
OZ_ = depo.aylik_ozet(AY_)
KU_ = next((x for x in depo.kullanim() if x["ay"] == AY_), {"istek": 0, "maliyet_usd": 0.0})
tema.kenar("Müşteri Asistanı", "M", AD, ["Deneme sohbetinde test edin", "Talepleri takip edin", "Bekleyenlere cevap verin"],
           0, ("asistan cevabı", int(OZ_["asistan_cevabi"]), float(KU_["maliyet_usd"])))
tema.baslik("Müşteri", "asistanı", "Web sitenizde ve WhatsApp'ta müşterilerinize sizin bilgilerinizle cevap verir, randevu taleplerini toplar ve "
            "gerektiğinde konuşmayı ekibinize devreder.")
bekleyen = len(depo.devredilenler())
yeni_talep = len(depo.talepler("Yeni"))
tema.kpi([
    {"etiket": "Bu ay konuşma", "deger": OZ_["konusma"], "dolu": True, "rozet": f"{OZ_['musteri_mesaji']} mesaj", "not": "müşterilerden"},
    {"etiket": "Asistan cevabı", "deger": OZ_["asistan_cevabi"], "rozet": "otomatik", "ton": "yesil", "not": "7/24"},
    {"etiket": "Yeni talep", "deger": yeni_talep, "rozet": "randevu ve teklif", "ton": "murdum"},
    {"etiket": "Ekibi bekleyen", "deger": bekleyen, "rozet": "cevap bekliyor" if bekleyen else "yok", "ton": "seftali" if bekleyen else "gri"},
])
sekmeler = st.tabs(["Deneme sohbeti", f"Talepler ({yeni_talep})", f"Ekibi bekleyen ({bekleyen})",
                    "Konuşmalar", "Kullanım", "Siteye ekle"])

# ---------------------------------------------------------------- Demo
with sekmeler[0]:
    st.caption("Müşteri gibi yazarak asistanı deneyin. Bu sohbetler kimseye gönderilmez.")
    if "demo_id" not in st.session_state:
        st.session_state["demo_id"] = f"demo-{uuid.uuid4().hex[:8]}"
    demo = st.session_state["demo_id"]
    if asistan is None:
        st.warning("Claude API anahtarı tanımlı değil; demo sohbet çalışmaz.")
    sol, sag = st.columns([3, 1])
    with sag:
        if st.button("Yeni sohbet başlat", width="stretch"):
            depo.konusmayi_sil(demo)
            st.session_state["demo_id"] = f"demo-{uuid.uuid4().hex[:8]}"
            st.rerun()
        k = depo.musteri(demo) or {}
        if k.get("devredildi"):
            st.info("Bu sohbet ekibe devredildi; asistan artık bu müşteriye cevap vermez. Başka bir soru denemek "
                    "için sohbeti asistana geri verin veya yeni sohbet başlatın.")
            if st.button("Asistana geri ver", key="demo_geri_ver", type="primary", width="stretch"):
                depo.devri_kapat(demo)
                st.rerun()
        st.markdown("**Şunları yazmayı deneyin**")
        for ornek in ("Fiyatlarınız nedir?", "Cumartesi cilt bakımı için randevu almak istiyorum", "Otopark var mı?",
                      "Hamileyim, lazer olur mu?", "Yetkiliyle görüşmek istiyorum"):
            if st.button(ornek, key=f"o_{ornek}", width="stretch", disabled=asistan is None):
                with st.spinner("Asistan yazıyor"):
                    asistan.cevapla(demo, ornek, "demo", "Demo Müşteri")
                st.rerun()
    with sol:
        for g in depo.gecmis(demo, 200):
            if g["rol"] == "sistem":
                continue
            with st.chat_message("user" if g["rol"] == "musteri" else "assistant"):
                if g["rol"] == "personel":
                    st.caption("Ekipten")
                st.write(g["metin"])
        if k.get("devredildi"):
            st.caption("Konuşma ekipte: asistan yeni mesajlara cevap vermiyor.")
        if istem := st.chat_input("Müşteri olarak yazın…", disabled=asistan is None):
            with st.spinner("Asistan yazıyor…"):
                asistan.cevapla(demo, istem, "demo", "Demo Müşteri")
            st.rerun()

# ---------------------------------------------------------------- Talepler
with sekmeler[1]:
    filtre = st.radio("Göster", ["Yeni", "Tamamlandı", "Tümü"], horizontal=True)
    liste = depo.talepler(None if filtre == "Tümü" else filtre)
    if not liste:
        st.info("Talep yok.")
    for t in liste:
        a_, b_ = st.columns([6, 1], vertical_alignment="center")
        with a_:
            tema.liste([{"baslik": f"{kim(t['musteri'], t['isim'])}, {t['tur'] or 'Talep'}",
                         "alt": f"{t['hizmet'] or '-'}, tercih: {t['tercih'] or '-'}" + (f". {t['detay']}" if t['detay'] else "") + f" · {t['zaman'][:16]}",
                         "sag_html": tema.rozet(t["durum"].lower(), "murdum" if t["durum"] == "Yeni" else "yesil")}])
        if t["durum"] == "Yeni" and b_.button("Tamamlandı", key=f"t{t['id']}", width="stretch"):
            depo.talep_durumu(t["id"], "Tamamlandı")
            st.rerun()
    if liste:
        st.download_button("Talepleri indir (CSV)", pd.DataFrame(liste).to_csv(index=False).encode("utf-8-sig"),
                           file_name="talepler.csv", mime="text/csv")

# ---------------------------------------------------------------- Personel
with sekmeler[2]:
    devredilen = depo.devredilenler()
    if not devredilen:
        st.success("Ekibinizden cevap bekleyen konuşma yok.")
    for d in devredilen:
        with tema.kart(f"bekleyen_{d['musteri']}"):
            tema.liste([{"baslik": kim(d["musteri"], d["isim"]), "alt": f"{'Web sitesi' if d['kanal'] == 'web' else 'WhatsApp'} · Neden: {d['devir_nedeni'] or '-'} · {d['devir_zamani'] or ''}",
                         "sag_html": tema.rozet("cevap bekliyor", "seftali")}])
            with st.expander("Konuşmayı göster"):
                for g in depo.gecmis(d["musteri"], 30):
                    if g["rol"] != "sistem":
                        st.markdown(f"`{g['zaman'][11:16]}` **{ {'musteri': 'Müşteri', 'asistan': 'Asistan', 'personel': 'Ekip'}[g['rol']] }:** {g['metin']}")
            cevap = st.text_area("Müşteriye cevabınız", key=f"c{d['musteri']}", height=80)
            x, y = st.columns(2)
            if x.button("Cevabı gönder", key=f"g{d['musteri']}"):
                if not cevap.strip():
                    st.warning("Önce cevabınızı yazın.")
                elif d["kanal"] == "whatsapp" and not wa.metin_gonder(d["musteri"], cevap.strip()):
                    st.error("Mesaj WhatsApp'a gönderilemedi. WhatsApp ayarlarını kontrol edin.")
                else:
                    depo.mesaj_ekle(d["musteri"], "personel", cevap.strip())
                    st.rerun()
            if y.button("Asistana geri ver", key=f"a{d['musteri']}"):
                depo.devri_kapat(d["musteri"])
                st.rerun()

# ---------------------------------------------------------------- Konuşmalar
with sekmeler[3]:
    musteriler = depo.musteri_listesi()
    if not musteriler:
        st.info("Henüz konuşma yok.")
    else:
        secim = st.selectbox("Konuşma", musteriler, format_func=lambda m: f"{kim(m['musteri'], m['isim'])} ({m['mesaj_sayisi']} mesaj, {m['son_zaman'][:16]})")
        for g in depo.gecmis(secim["musteri"], 500):
            if g["rol"] == "sistem":
                st.caption(f"Sistem notu: {g['metin']}")
                continue
            with st.chat_message("user" if g["rol"] == "musteri" else "assistant"):
                st.write(g["metin"])
                st.caption(g["zaman"])

# ---------------------------------------------------------------- Kullanım
with sekmeler[4]:
    ay = simdi().strftime("%Y-%m")
    o = depo.aylik_ozet(ay)
    k = next((x for x in depo.kullanim() if x["ay"] == ay), {"istek": 0, "maliyet_usd": 0.0})
    tema.kpi([
        {"etiket": "Müşteri mesajı", "deger": o["musteri_mesaji"], "dolu": True},
        {"etiket": "Asistan cevabı", "deger": o["asistan_cevabi"]},
        {"etiket": "Toplanan talep", "deger": o["talep"]},
        {"etiket": "API maliyeti", "deger": f"${k['maliyet_usd']:.3f}", "rozet": para(k['maliyet_usd'] / o['asistan_cevabi']) + " / cevap" if o["asistan_cevabi"] else "", "ton": "gri"},
    ])
    tum = depo.kullanim()
    if tum:
        st.dataframe(pd.DataFrame([{"Ay": x["ay"], "Claude isteği": x["istek"], "Giriş token": x["giris"],
                                    "Çıkış token": x["cikis"], "Maliyet ($)": round(x["maliyet_usd"], 4)} for x in tum]),
                     hide_index=True, width="stretch")
    st.caption("Kesin harcama için console.anthropic.com'da Usage sayfasına bakın.")

# ---------------------------------------------------------------- Siteye ekle
with sekmeler[5]:
    adres = gizli("SITE_ADRESI").rstrip("/")
    with tema.kart("siteye_ekle", "Web sitesi sohbeti", "Meta hesabı gerekmeden çalışır"):
        st.write("Aşağıdaki satır işletmenin web sitesine eklenince sağ altta bir sohbet düğmesi çıkar. "
                 "Asistan aynı bilgilerle cevap verir; talepler ve ekibe devredilen konuşmalar bu panele düşer, "
                 "ekibin cevabı ziyaretçinin penceresine birkaç saniye içinde gelir.")
        if adres:
            st.code(f'<script src="{adres}/widget.js" defer></script>', language="html")
            st.markdown(f"Doğrudan sohbet bağlantısı (Instagram profili, Google İşletme, QR kod için): {adres}/sohbet")
        else:
            st.info("Bu panel kalıcı sunucuda çalışınca ekleme kodu burada görünür (SITE_ADRESI ayarı).")
        st.caption("Kod sitenin </body> etiketinden hemen önce bir kez eklenir. WordPress, Wix, Ticimax, ikas gibi "
                   "altyapıların hepsinde 'özel kod / script ekle' alanı vardır.")
