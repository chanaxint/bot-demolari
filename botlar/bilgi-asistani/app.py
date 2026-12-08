"""Şirket içi bilgi asistanı - web paneli."""
from __future__ import annotations

import os

import streamlit as st

import ortak
import tema
from asistan.cevap import cevapla, cevaplanamayan_kaydet, cevaplanamayanlar
from asistan.dizin import DESTEKLENEN, Dizin

AYAR = ortak.ayar_yukle("bilgi.yaml")
SIRKET = AYAR.get("sirket", "")
MODEL = (AYAR.get("yapay_zeka") or {}).get("model", "claude-haiku-5-5")
K = int(AYAR.get("parca_sayisi", 8))
KLASOR = ortak.KOK / "belgeler"
KALICI = os.environ.get("KALICI_BELGE") == "1"  # kalıcı sunucuda panelden yüklenen belgeler saklanır
TUR_RENK = {".pdf": "#B0473F", ".docx": "#5B2A4C", ".xlsx": "#5E8C4A", ".csv": "#5E8C4A", ".md": "#B07A5A", ".txt": "#B07A5A"}
tema.sayfa("Bilgi Asistanı", "📚")
if not ortak.giris("Bilgi Asistanı", SIRKET):
    st.stop()
istemci = st.cache_resource(ortak.claude_istemci)(ortak.gizli("ANTHROPIC_API_KEY"))


def _imza() -> tuple:
    return tuple(sorted((str(p), p.stat().st_mtime, p.stat().st_size) for p in KLASOR.rglob("*") if p.is_file()))


@st.cache_resource(show_spinner="Belgeler okunuyor")
def kalici_dizin(imza: tuple) -> Dizin:
    return Dizin().klasorden(KLASOR)


ss = st.session_state
ss.setdefault("mesajlar", [])
ss.setdefault("gecici", {})
dizin = kalici_dizin(_imza())
if ss["gecici"]:
    dizin = Dizin().klasorden(KLASOR)
    for ad, veri in ss["gecici"].items():
        dizin.ekle(f"{ad} (geçici)", veri)

tema.kenar("Bilgi Asistanı", "B", SIRKET, ["Belgeleri GitHub'a yükleyin", "Sorunuzu yazın", "Kaynağı kontrol edin"],
           2 if ss["mesajlar"] else 1 if dizin.parcalar else 0, ortak.kullanim("sorulan soru"))
tema.baslik("Bilgi", "asistanı", "Şirket belgeleriyle ilgili sorunuzu yazın. Cevap yalnızca belgelerden verilir ve "
            "hangi belgeden alındığı gösterilir.")
if istemci is None:
    st.warning("Claude API anahtarı tanımlı değil.")

sol, sag = st.columns([1.6, 1], gap="medium")
with sol:
    if not ss["mesajlar"]:
        with tema.kart("bos", "Başlayın", "Ne öğrenmek istersiniz?"):
            st.caption("Aşağıya yazın veya bir örnek soruya tıklayın.")
            kol = st.columns(2)
            for i, s in enumerate(AYAR.get("ornek_sorular") or []):
                if kol[i % 2].button(s, width="stretch", disabled=istemci is None, key=f"ornek_{i}"):
                    ss["bekleyen"] = s
                    st.rerun()
    for m in ss["mesajlar"]:
        with st.chat_message("user" if m["rol"] == "kullanici" else "assistant"):
            st.markdown(m["icerik"])
            if m.get("kaynaklar"):
                with st.expander(f"Kaynaklar ({len(m['kaynaklar'])})"):
                    for p in m["kaynaklar"]:
                        st.markdown(f"**{p['belge']}**, {p['konum']}")
                        st.caption(p["metin"][:600] + ("…" if len(p["metin"]) > 600 else ""))
    if ss["mesajlar"] and st.button("Sohbeti temizle"):
        ss["mesajlar"] = []
        st.rerun()

with sag:
    with tema.kart("belgeler", "Kaynaklar", "Belgeler", tema.rozet(f"{len(dizin.belgeler)} belge", "murdum")):
        if not dizin.parcalar:
            st.info("Henüz belge yok. GitHub'da 'belgeler' klasörüne PDF, Word veya Excel yükleyin.")
        satir = []
        for ad, n in dizin.belgeler.items():
            uz = "." + ad.rsplit(".", 1)[-1].split(" ")[0].lower() if "." in ad else ""
            satir.append({"baslik": ad, "alt": f"{n} bölüm", "harf": uz.strip(".")[:1].upper() or "B", "kare": True,
                          "renk": TUR_RENK.get(uz, "#7C6F72")})
        satir += [{"baslik": ad, "alt": h, "harf": "!", "kare": True, "renk": "#B0473F",
                   "sag_html": tema.rozet("okunamadı", "kirmizi")} for ad, h in dizin.hatalar.items()]
        if satir:
            tema.liste(satir)
        with st.popover("Belge yükle" if KALICI else "Bu oturum için belge ekle", width="stretch"):
            if KALICI:
                st.caption("Yüklenen belgeler sunucuda saklanır ve herkesin sorularında kullanılır.")
            else:
                st.caption("Sayfa kapanınca silinir. Kalıcı olması için GitHub'daki 'belgeler' klasörüne yükleyin.")
            yeni = st.file_uploader("Belge", type=[u.strip(".") for u in DESTEKLENEN], accept_multiple_files=True,
                                    label_visibility="collapsed")
            if yeni and st.button("Belgeleri ekle", type="primary"):
                for f in yeni:
                    if KALICI:
                        ad = os.path.basename(f.name).replace("/", "_").replace("\\", "_")
                        KLASOR.mkdir(parents=True, exist_ok=True)
                        (KLASOR / ad).write_bytes(f.getvalue())
                    else:
                        ss["gecici"][f.name] = f.getvalue()
                st.rerun()
        if KALICI and dizin.belgeler:
            with st.popover("Belge kaldır", width="stretch"):
                sec = st.selectbox("Belge", [b for b in dizin.belgeler if not b.endswith("(geçici)")], label_visibility="collapsed")
                if sec and st.button("Kaldır", type="primary"):
                    hedef = (KLASOR / sec).resolve()
                    if KLASOR.resolve() in hedef.parents and hedef.exists():
                        hedef.unlink()
                    st.rerun()
    liste = cevaplanamayanlar()[:8]
    with tema.kart("eksik", "Eksik bilgi", "Cevaplanamayan sorular", tema.rozet(str(len(liste)), "seftali" if liste else "yesil")):
        if liste:
            tema.liste([{"baslik": x["soru"], "alt": x["zaman"], "harf": "?", "kare": True, "renk": "#F0B08F", "sar": True} for x in liste])
            st.caption("Bu konularda belge eklerseniz asistan cevap verebilir.")
        else:
            st.caption("Şimdilik yok. Belgelerde cevabı olmayan sorular burada listelenir.")

soru = st.chat_input("Sorunuzu yazın", disabled=istemci is None) or ss.pop("bekleyen", None)
if soru and istemci:
    gecmis = list(ss["mesajlar"])
    ss["mesajlar"].append({"rol": "kullanici", "icerik": soru})
    try:
        with st.spinner("Belgeler taranıyor"):
            c = cevapla(istemci, MODEL, dizin, soru, gecmis, SIRKET, K)
        ortak.sayac_ekle(1, c.giris_token, c.cikis_token, ortak.maliyet_usd(c.giris_token, c.cikis_token, MODEL, AYAR))
        if c.bulunamadi:
            cevaplanamayan_kaydet(soru)
        ss["mesajlar"].append({"rol": "asistan", "icerik": c.metin,
                               "kaynaklar": [{"belge": p.belge, "konum": p.konum, "metin": p.metin} for p in c.kaynaklar]})
    except Exception as e:  # noqa: BLE001
        ss["mesajlar"].append({"rol": "asistan", "icerik": f"Cevap alınamadı ({type(e).__name__}). Lütfen tekrar sorun."})
    st.rerun()
