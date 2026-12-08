"""Ortak görünüm ve bileşenler.

Krem zemin ve sağ üstte yumuşak şeftali ışıltısı; mürdüm ana renk, şeftali ikinci renk, bej pasif tonlar.
Başlıklar serif, gövde sans. İçerik yuvarlak köşeli kartlarda. Rakamlar sayaç gibi dönerek gelir,
çubuklar aşağıdan büyür, halka grafik çizilerek dolar, kartlar sırayla belirir.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
TON = {"yesil": "rozet-yesil", "seftali": "rozet-seftali", "murdum": "rozet-murdum", "gri": "rozet-gri", "kirmizi": "rozet-kirmizi"}
AVATAR = ["#5B2A4C", "#E9A27F", "#6E9A54", "#2E1A26", "#B07A5A", "#8A5A78"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400;0,9..144,500;1,9..144,400;1,9..144,500&family=Inter:wght@400;500;600&display=swap');
:root{
  --zemin:#F7F1EA; --yuzey:#FFFFFF; --cizgi:#EFE5D9; --yazi:#2A1D24; --gri:#7C6F72; --gri-acik:#A69B9C;
  --murdum:#5B2A4C; --murdum-koyu:#2E1A26; --murdum-acik:#F1E6EC; --seftali:#F0B08F; --seftali-acik:#FCE6DA;
  --bej:#EFE3D2; --yesil:#5E8C4A; --yesil-acik:#E7F0DF; --kirmizi:#B0473F; --kirmizi-acik:#F7E1DD;
  --golge:0 1px 2px rgba(46,26,38,.04),0 8px 24px -12px rgba(46,26,38,.12); --egri:cubic-bezier(.22,.61,.36,1);
}
html,body,.stApp,.stApp p,.stApp li,.stApp label,.stApp input,.stApp textarea,.stApp button,.stApp summary{font-family:'Inter',system-ui,sans-serif;}
h1 *,h2 *,h3 *,h4 *,.serif *,.deger *,.koyu-deger *{font-family:inherit!important;}
[data-testid="stHeaderActionElements"]{display:none!important;}
.stApp{background:radial-gradient(1200px 600px at 100% -10%,#F7DCCB 0%,rgba(247,220,203,0) 60%),var(--zemin);color:var(--yazi);}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stAppDeployButton"],[data-testid="stDecoration"],footer{display:none!important;}
.block-container{max-width:1280px;padding-top:2.2rem;padding-bottom:4rem;}
[data-testid="stBottomBlockContainer"]{max-width:1280px;}
h1,h2,h3,h4,.serif{font-family:'Fraunces',Georgia,serif!important;color:var(--yazi);font-weight:400!important;letter-spacing:-.01em;}
h3{font-size:1.45rem!important;} h4{font-size:1.15rem!important;}
[data-testid="stCaptionContainer"]{color:var(--gri)!important;}
.etiket{font-size:.68rem;letter-spacing:.16em;text-transform:uppercase;color:var(--gri);font-weight:600;}

/* Kenar çubuğu */
[data-testid="stSidebar"]{background:#FFFDFB;border-right:1px solid var(--cizgi);}
[data-testid="stSidebar"] .block-container,[data-testid="stSidebarContent"]{padding-top:1.4rem;}
.marka{display:flex;align-items:center;gap:.7rem;margin:.2rem 0 1.6rem;}
.marka .logo{width:44px;height:44px;border-radius:12px;background:var(--murdum);display:grid;place-items:center;color:#fff;font-size:1.25rem;box-shadow:var(--golge);}
.marka .ad{font-family:'Fraunces',serif;font-size:1.55rem;line-height:1;}
.marka .ad i{font-style:italic;}
.kenar-firma{font-size:.85rem;color:var(--gri);margin:-1rem 0 1.4rem;}
.yardim{list-style:none;padding:0;margin:.6rem 0 1.4rem;counter-reset:y;}
.yardim li{counter-increment:y;display:flex;gap:.7rem;align-items:flex-start;padding:.55rem .6rem;border-radius:10px;color:var(--yazi);font-size:.92rem;}
.yardim li::before{content:counter(y);flex:none;width:1.45rem;height:1.45rem;border-radius:8px;background:var(--bej);display:grid;place-items:center;font-size:.75rem;font-weight:600;color:var(--murdum);}
.yardim li.aktif{background:var(--murdum);color:#fff;}
.yardim li.aktif::before{background:rgba(255,255,255,.18);color:#fff;}
.yardim li.tamam::before{content:"✓";background:var(--yesil-acik);color:var(--yesil);}
.koyu-mini{position:relative;overflow:hidden;background:var(--murdum);color:#fff;border-radius:18px;padding:1.1rem 1.1rem 1.2rem;margin-top:1rem;}
.koyu-mini::after{content:"";position:absolute;right:-40px;top:-40px;width:150px;height:150px;border-radius:50%;background:radial-gradient(circle,#E9A27F 0%,rgba(233,162,127,0) 70%);opacity:.55;animation:nefes 6s ease-in-out infinite;}
.koyu-mini .serif{color:#fff;font-size:1.25rem;}
.koyu-mini .kucuk{color:rgba(255,255,255,.7);font-size:.8rem;}
.koyu-mini .deger{font-family:'Fraunces',serif;font-size:2rem;line-height:1.1;margin:.3rem 0;}
@keyframes nefes{0%,100%{transform:scale(1);opacity:.45;}50%{transform:scale(1.18);opacity:.7;}}

/* Başlık */
.bas{display:flex;justify-content:space-between;align-items:flex-end;gap:1rem;margin:0 0 1.6rem;animation:belir .6s var(--egri) both;}
.bas h1{font-size:clamp(2.4rem,4.6vw,3.6rem)!important;line-height:1.02;margin:.35rem 0 .5rem!important;padding:0!important;}
.bas h1 i{font-style:italic;color:var(--murdum);}
.bas p{color:var(--gri);max-width:58ch;margin:0;font-size:1rem;line-height:1.55;}

/* KPI kartları */
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1rem;margin:0 0 1.2rem;}
.kpi-k{position:relative;background:var(--yuzey);border:1px solid var(--cizgi);border-radius:20px;padding:1.15rem 1.25rem 1.1rem;box-shadow:var(--golge);
  animation:belir .55s var(--egri) both;animation-delay:calc(var(--i)*80ms);transition:transform .25s var(--egri),box-shadow .25s;}
.kpi-k:hover{transform:translateY(-3px);box-shadow:0 14px 30px -16px rgba(46,26,38,.25);}
.kpi-k.dolu{background:linear-gradient(160deg,#6A3159 0%,#4E2241 100%);border-color:transparent;color:#fff;}
.kpi-k .ust{display:flex;justify-content:space-between;align-items:center;font-size:.9rem;color:var(--gri);}
.kpi-k.dolu .ust{color:rgba(255,255,255,.78);}
.kpi-k .ok{width:30px;height:30px;border-radius:9px;background:var(--zemin);display:grid;place-items:center;font-size:.8rem;color:var(--murdum);}
.kpi-k.dolu .ok{background:rgba(255,255,255,.14);color:#fff;}
.kpi-k .deger.uzun{font-size:clamp(1.6rem,2.3vw,2.1rem);}
.kpi-k .deger{font-family:'Fraunces',serif;font-size:clamp(2rem,3.2vw,2.8rem);line-height:1.05;margin:.9rem 0 .7rem;font-variant-numeric:lining-nums tabular-nums;white-space:nowrap;}
.kpi-k .alt{display:flex;gap:.5rem;align-items:center;font-size:.78rem;color:var(--gri);}
.kpi-k.dolu .alt{color:rgba(255,255,255,.75);}

/* Dönen rakamlar */
.hane{display:inline-block;height:1.05em;overflow:hidden;vertical-align:bottom;line-height:1.05em;}
.hane>span{display:flex;flex-direction:column;transform:translateY(calc(var(--d)*-1.05em));animation:cevir 1.2s var(--egri) both;animation-delay:calc(var(--i)*55ms + 150ms);}
.hane>span>b{font-weight:inherit;height:1.05em;}
@keyframes cevir{from{transform:translateY(0);}to{transform:translateY(calc(var(--d)*-1.05em));}}

/* Rozetler */
.rozet{display:inline-flex;align-items:center;gap:.3rem;padding:.12rem .5rem;border-radius:7px;font-size:.72rem;font-weight:600;white-space:nowrap;}
.rozet::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor;}
.rozet.duz::before{display:none;}
.rozet-yesil{background:var(--yesil-acik);color:var(--yesil);} .rozet-seftali{background:var(--seftali-acik);color:#B4583A;}
.rozet-murdum{background:var(--murdum-acik);color:var(--murdum);} .rozet-gri{background:#F2EDE7;color:var(--gri);}
.rozet-kirmizi{background:var(--kirmizi-acik);color:var(--kirmizi);}
.kpi-k.dolu .rozet{background:rgba(255,255,255,.16);color:#fff;}

/* Kartlar (st.container(border=True)) */
[class*="st-key-kart"]{
  background:var(--yuzey);border:1px solid var(--cizgi)!important;border-radius:20px!important;box-shadow:var(--golge);}
[class*="st-key-kart"]{padding:1.25rem 1.35rem 1.2rem!important;animation:belir .6s var(--egri) both;}
.kart-bas{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:.4rem;}
.kart-bas h3{margin:.15rem 0 0!important;padding:0!important;}
[class*="st-key-koyu"]{background:radial-gradient(400px 260px at 100% 100%,rgba(233,162,127,.35),rgba(233,162,127,0) 70%),var(--murdum-koyu)!important;
  border-radius:20px!important;padding:1.25rem 1.35rem!important;color:#fff;animation:belir .6s var(--egri) both;}
[class*="st-key-koyu"] p,[class*="st-key-koyu"] h3,[class*="st-key-koyu"] .serif{color:#fff!important;}
[class*="st-key-koyu"] .etiket{color:#F0B08F;}
[class*="st-key-koyu"] [data-testid="stBaseButton-secondary"]{background:rgba(255,255,255,.08)!important;border-color:rgba(255,255,255,.28)!important;color:#fff!important;}
[class*="st-key-koyu"] [data-testid="stBaseButton-primary"]{background:#F0B08F!important;color:#2E1A26!important;}
[class*="st-key-koyu"] [data-testid="stBaseButton-primary"] p{color:#2E1A26!important;}
.koyu-deger{font-family:'Fraunces',serif;font-size:clamp(2.4rem,5vw,3.8rem);line-height:1;margin:.6rem 0 .5rem;color:#fff;}
.koyu-alt{display:flex;justify-content:space-between;color:rgba(255,255,255,.72);font-size:.82rem;}
.canli{display:inline-flex;align-items:center;gap:.35rem;background:rgba(255,255,255,.12);border-radius:8px;padding:.15rem .5rem;font-size:.7rem;font-weight:600;color:#fff;}
.canli::before{content:"";width:7px;height:7px;border-radius:50%;background:#F0B08F;animation:nabiz 1.6s ease-in-out infinite;}
@keyframes nabiz{0%,100%{opacity:1;transform:scale(1);}50%{opacity:.35;transform:scale(.7);}}

/* Liste */
.liste{display:flex;flex-direction:column;}
.satir{display:flex;align-items:center;gap:.85rem;padding:.75rem 0;border-bottom:1px solid var(--cizgi);animation:belir .45s var(--egri) both;animation-delay:calc(var(--i)*45ms);}
.satir:last-child{border-bottom:none;}
.avatar{flex:none;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;font-family:'Fraunces',serif;font-size:1.05rem;}
.avatar.kare{border-radius:11px;}
.satir .orta{flex:1;min-width:0;}
.satir .b{font-weight:600;font-size:.93rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.satir .a{font-size:.8rem;color:var(--gri);}
.satir.sar .b{white-space:normal;font-weight:500;line-height:1.45;}
.satir .sag{display:flex;align-items:center;gap:.6rem;font-size:.85rem;}
.satir a.mini{font-size:.78rem;font-weight:600;color:var(--murdum);text-decoration:none;border:1px solid var(--cizgi);border-radius:8px;padding:.22rem .55rem;transition:background .2s;}
.satir a.mini:hover{background:var(--murdum-acik);}

/* Çubuk grafik */
.cubuklar{display:flex;align-items:flex-end;gap:clamp(.4rem,2vw,1.4rem);height:230px;padding:2rem .3rem 0;border-bottom:1px solid var(--cizgi);}
.cubuk{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;position:relative;}
.cubuk .c{width:100%;max-width:58px;border-radius:12px;background:var(--bej);height:var(--h);transform-origin:bottom;animation:buyu .9s var(--egri) both;animation-delay:calc(var(--i)*70ms + 200ms);}
.cubuk.v .c{background:var(--murdum);} .cubuk.s .c{background:var(--seftali);}
.cubuk .ipucu{position:absolute;top:calc(100% - var(--h) - 2rem);background:var(--murdum);color:#fff;font-size:.72rem;font-weight:600;padding:.2rem .45rem;border-radius:7px;animation:belir .4s 1s both;}
.cubuk-etiket{display:flex;gap:clamp(.4rem,2vw,1.4rem);padding:.5rem .3rem 0;}
.cubuk-etiket span{flex:1;text-align:center;font-size:.8rem;color:var(--gri);}
.cubuk-etiket span.v{color:var(--yazi);font-weight:600;}
.lejant{display:flex;gap:1.1rem;flex-wrap:wrap;font-size:.78rem;color:var(--gri);margin-top:.8rem;}
.lejant i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:.35rem;}
@keyframes buyu{from{transform:scaleY(0);}to{transform:scaleY(1);}}

/* Halka */
.halka{display:grid;place-items:center;position:relative;margin:.6rem auto;}
.halka svg{transform:rotate(-90deg);}
.halka .yay{stroke-dasharray:var(--u) 999;stroke-dashoffset:var(--u);animation:ciz 1.3s var(--egri) both;animation-delay:calc(var(--i)*250ms + 200ms);}
.halka .merkez{position:absolute;text-align:center;}
.halka .merkez .serif{font-size:2.6rem;line-height:1;}
@keyframes ciz{to{stroke-dashoffset:0;}}

/* Düğmeler ve alanlar */
.stButton>button,.stDownloadButton>button,.stLinkButton a,[data-testid="stFormSubmitButton"]>button,[data-testid="stPopoverButton"]{
  border-radius:12px!important;font-weight:600!important;min-height:2.7rem;transition:transform .15s var(--egri),box-shadow .2s,background .2s!important;}
[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"],[data-testid="stBaseLinkButton-primary"]{background:var(--murdum)!important;border:none!important;color:#fff!important;box-shadow:0 10px 22px -12px rgba(91,42,76,.8)!important;}
[data-testid="stBaseButton-primary"]:hover,[data-testid="stBaseButton-primaryFormSubmit"]:hover{background:#4A2140!important;transform:translateY(-1px);}
.stButton>button:active,.stDownloadButton>button:active{transform:translateY(1px)!important;}
[data-testid="stBaseButton-secondary"],[data-testid="stPopoverButton"],[data-testid="stBaseLinkButton-secondary"]{background:var(--yuzey)!important;border:1px solid var(--cizgi)!important;color:var(--yazi)!important;}
[data-testid="stBaseButton-secondary"]:hover,[data-testid="stPopoverButton"]:hover,[data-testid="stBaseLinkButton-secondary"]:hover{border-color:var(--murdum)!important;color:var(--murdum)!important;}
[data-baseweb="input"],[data-baseweb="textarea"],[data-baseweb="select"]>div{border-radius:12px!important;border-color:var(--cizgi)!important;background:#FFFDFB!important;}
[data-baseweb="input"]:focus-within,[data-baseweb="textarea"]:focus-within{border-color:var(--murdum)!important;}
[data-testid="stFileUploaderDropzone"]{background:#FFFBF7;border:1.5px dashed #E4D3C2;border-radius:16px;padding:1.4rem;transition:border-color .25s,background .25s;}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--seftali);background:#FFF6F0;}
[data-testid="stExpander"] details{border-radius:14px;border:1px solid var(--cizgi);background:#FFFDFB;}
[data-testid="stAlertContainer"]{border-radius:14px;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]){background:var(--murdum-acik)!important;color:var(--murdum)!important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]){background:var(--seftali-acik)!important;color:#8F4A2F!important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]){background:var(--kirmizi-acik)!important;color:var(--kirmizi)!important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]){background:var(--yesil-acik)!important;color:#3F6630!important;}
[data-testid="stAlertContainer"] p{color:inherit!important;}
[data-testid="stProgress"] [role="progressbar"]>div>div>div{background:linear-gradient(90deg,var(--murdum),var(--seftali))!important;}
[data-testid="stTabs"] [role="tablist"]{gap:.35rem!important;background:var(--yuzey);border:1px solid var(--cizgi)!important;border-radius:14px;padding:.3rem;width:fit-content;margin-bottom:1rem;box-shadow:var(--golge);}
[data-testid="stTab"]{border-radius:10px!important;padding:.45rem 1rem!important;height:auto!important;margin:0!important;transition:background .25s var(--egri);}
[data-testid="stTab"] p{font-weight:500;}
[data-testid="stTab"][aria-selected="true"]{background:var(--murdum)!important;}
[data-testid="stTab"][aria-selected="true"] p{color:#fff!important;}
[data-testid="stTab"]:hover:not([aria-selected="true"]){background:var(--zemin);}
[data-testid="stTabs"] .react-aria-SelectionIndicator,[data-baseweb="tab-highlight"],[data-baseweb="tab-border"]{display:none!important;}
[data-testid="stChatMessage"]{background:var(--yuzey);border:1px solid var(--cizgi);border-radius:16px;padding:.8rem 1rem;animation:belir .35s var(--egri) both;}
[data-testid="stChatMessageAvatarUser"]{background:var(--seftali)!important;color:#fff!important;border-radius:50%!important;}
[data-testid="stChatMessageAvatarAssistant"]{background:var(--murdum)!important;color:#fff!important;border-radius:50%!important;}
[data-testid="stChatInput"]{border-radius:16px!important;border-color:var(--cizgi)!important;background:var(--yuzey)!important;box-shadow:var(--golge);}
[data-testid="stChatInput"] textarea:focus-visible{outline:none!important;}
button:focus-visible,a:focus-visible{outline:2px solid var(--seftali)!important;outline-offset:2px;}
[class*="st-key-sonuc"]{animation:belir .5s var(--egri) both;}
@keyframes belir{from{opacity:0;transform:translateY(8px);}to{opacity:1;transform:none;}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;}}
@media (max-width:700px){.bas{flex-direction:column;align-items:flex-start;}.kpi{grid-template-columns:1fr 1fr;}}
</style>
"""


def _e(x) -> str:
    return escape(str(x)) if x is not None else ""


def sayfa(baslik: str, ikon: str = "") -> None:
    st.set_page_config(page_title=baslik, page_icon=ikon or None, layout="wide", initial_sidebar_state="expanded")


def stil() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def bugun() -> str:
    t = datetime.now(ZoneInfo("Europe/Istanbul"))
    return f"{GUNLER[t.weekday()]} · {t.day} {AYLAR[t.month - 1]}"


def kenar(ad: str, ikon: str, firma: str = "", adimlar: list[str] | None = None, aktif: int = 0,
          kullanim: tuple[str, int, float] | None = None) -> None:
    """Kenar çubuğu: marka, nasıl kullanılır adımları ve kullanım kartı."""
    ilk, _, kalan = ad.partition(" ")
    with st.sidebar:
        st.markdown(f'<div class="marka"><div class="logo">{_e(ikon)}</div><div class="ad">{_e(ilk)} <i>{_e(kalan)}</i></div></div>'
                    + (f'<div class="kenar-firma">{_e(firma)}</div>' if firma else ""), unsafe_allow_html=True)
        if adimlar:
            st.markdown('<div class="etiket">Nasıl kullanılır</div><ol class="yardim">' + "".join(
                f'<li class="{"tamam" if i < aktif else "aktif" if i == aktif else ""}">{_e(a)}</li>' for i, a in enumerate(adimlar))
                + "</ol>", unsafe_allow_html=True)
        if kullanim:
            etiket, adet, usd = kullanim
            st.markdown(f'<div class="koyu-mini"><div class="kucuk">Bu ay</div><div class="deger">{rakam(str(adet))}</div>'
                        f'<div class="serif">{_e(etiket)}</div><div class="kucuk">Tahmini API maliyeti ${usd:.4f}</div></div>',
                        unsafe_allow_html=True)
            st.caption("Sunucu yeniden başlarsa sayaç sıfırlanabilir. Kesin harcama: console.anthropic.com, Usage.")


def baslik(ad: str, italik: str, aciklama: str) -> None:
    """Büyük serif başlık. italik: başlığın italik ve renkli yazılacak kısmı."""
    stil()
    st.markdown(f'<div class="bas"><div><div class="etiket">{_e(bugun())}</div><h1>{_e(ad)} <i>{_e(italik)}</i></h1>'
                f'<p>{_e(aciklama)}</p></div></div>', unsafe_allow_html=True)


def rakam(metin: str) -> str:
    """Rakamları sayaç gibi dönen HTML'e çevirir; diğer karakterler aynen kalır."""
    parca, n = [], 0
    for ch in metin:
        if ch.isdigit():
            sutun = "".join(f"<b>{k}</b>" for k in range(10))
            parca.append(f'<span class="hane"><span style="--d:{ch};--i:{n}">{sutun}</span></span>')
            n += 1
        else:
            parca.append(_e(ch))
    return "".join(parca)


def kpi(kartlar: list[dict]) -> None:
    """kartlar: {etiket, deger, rozet?, ton?, not?, dolu?}"""
    html = []
    for i, k in enumerate(kartlar):
        roz = f'<span class="rozet duz {TON.get(k.get("ton", "seftali"), "")}">{_e(k["rozet"])}</span>' if k.get("rozet") else ""
        html.append(f'<div class="kpi-k {"dolu" if k.get("dolu") else ""}" style="--i:{i}"><div class="ust"><span>{_e(k["etiket"])}</span>'
                    f'<span class="ok">↗</span></div><div class="deger {"uzun" if len(str(k["deger"])) > 7 else ""}">{rakam(str(k["deger"]))}</div>'
                    f'<div class="alt">{roz}<span>{_e(k.get("not", ""))}</span></div></div>')
    st.markdown(f'<div class="kpi">{"".join(html)}</div>', unsafe_allow_html=True)


@contextmanager
def kart(anahtar: str, etiket: str = "", baslik_: str = "", sag: str = ""):
    """Beyaz, yuvarlak köşeli kart. sag: başlığın sağına konacak HTML (ör. rozet)."""
    with st.container(key=f"kart_{anahtar}"):
        if etiket or baslik_:
            st.markdown(f'<div class="kart-bas"><div><div class="etiket">{_e(etiket)}</div><h3>{_e(baslik_)}</h3></div>{sag}</div>',
                        unsafe_allow_html=True)
        yield


@contextmanager
def koyu(anahtar: str):
    with st.container(key=f"koyu_{anahtar}"):
        yield


def koyu_icerik(etiket: str, baslik_: str, deger: str, sol: str = "", sagdaki: str = "", canli: str = "") -> None:
    st.markdown(f'<div class="kart-bas"><div><div class="etiket">{_e(etiket)}</div><h3>{_e(baslik_)}</h3></div>'
                + (f'<span class="canli">{_e(canli)}</span>' if canli else "") + "</div>"
                f'<div class="koyu-deger">{rakam(deger)}</div><div class="koyu-alt"><span>{_e(sol)}</span><span>{_e(sagdaki)}</span></div>',
                unsafe_allow_html=True)


def rozet(metin: str, ton: str = "gri") -> str:
    return f'<span class="rozet {TON.get(ton, "rozet-gri")}">{_e(metin)}</span>'


def liste(satirlar: list[dict]) -> None:
    """satirlar: {baslik, alt?, harf?, renk?, kare?, sag_html?}"""
    html = []
    for i, s in enumerate(satirlar):
        harf = (s.get("harf") or (str(s.get("baslik") or "?").strip()[:1] or "?")).upper()
        renk = s.get("renk") or AVATAR[sum(map(ord, str(s.get("baslik", "")))) % len(AVATAR)]
        html.append(f'<div class="satir {"sar" if s.get("sar") else ""}" style="--i:{min(i, 12)}"><div class="avatar {"kare" if s.get("kare") else ""}" '
                    f'style="background:{renk}">{_e(harf)}</div><div class="orta"><div class="b">{_e(s.get("baslik"))}</div>'
                    f'<div class="a">{_e(s.get("alt", ""))}</div></div><div class="sag">{s.get("sag_html", "")}</div></div>')
    st.markdown(f'<div class="liste">{"".join(html)}</div>', unsafe_allow_html=True)


def cubuk_grafik(etiketler: list[str], degerler: list[float], vurgu: int | None = None, ikinci: int | None = None,
                 ipucu: str = "", lejant: list[tuple[str, str]] | None = None, sag_not: str = "") -> None:
    en = max([v for v in degerler if v] or [1])
    c, e = [], []
    for i, (et, v) in enumerate(zip(etiketler, degerler)):
        sinif = "v" if i == vurgu else "s" if i == ikinci else ""
        ip = f'<span class="ipucu">{_e(ipucu)}</span>' if i == vurgu and ipucu else ""
        c.append(f'<div class="cubuk {sinif}" style="--h:{max(v / en * 82, 3):.1f}%;--i:{i}">{ip}<div class="c"></div></div>')
        e.append(f'<span class="{sinif}">{_e(et)}</span>')
    lj = "".join(f'<span><i style="background:{r}"></i>{_e(t)}</span>' for r, t in (lejant or []))
    st.markdown(f'<div class="cubuklar">{"".join(c)}</div><div class="cubuk-etiket">{"".join(e)}</div>'
                f'<div class="lejant">{lj}<span style="margin-left:auto">{_e(sag_not)}</span></div>', unsafe_allow_html=True)


def halka(dilimler: list[tuple[float, str, str]], merkez: str, alt: str, boyut: int = 210) -> None:
    """dilimler: (oran 0-1, renk, etiket). Toplamı 1'den küçükse kalan bej görünür."""
    r = boyut / 2 - 16
    cevre = 2 * 3.14159 * r
    yaylar, bas = [], 0.0
    for i, (oran, renk, _) in enumerate(dilimler):
        if oran <= 0:
            continue
        u = max(oran * cevre - 6, 0)
        yaylar.append(f'<circle class="yay" cx="{boyut / 2}" cy="{boyut / 2}" r="{r}" fill="none" stroke="{renk}" stroke-width="26" '
                      f'stroke-linecap="round" style="--u:{u:.1f};--i:{i}" transform="rotate({bas * 360} {boyut / 2} {boyut / 2})"/>')
        bas += oran
    lj = "".join(f'<span><i style="background:{renk}"></i>{_e(t)}</span>' for _, renk, t in dilimler)
    st.markdown(f'<div class="halka"><svg width="{boyut}" height="{boyut}"><circle cx="{boyut / 2}" cy="{boyut / 2}" r="{r}" fill="none" '
                f'stroke="#EFE3D2" stroke-width="26"/>{"".join(yaylar)}</svg><div class="merkez"><div class="serif">{rakam(merkez)}</div>'
                f'<div class="etiket">{_e(alt)}</div></div></div><div class="lejant" style="justify-content:center">{lj}</div>',
                unsafe_allow_html=True)


def giris_ekrani(ad: str, firma: str, sifre: str) -> bool:
    import hmac
    if not sifre or st.session_state.get("giris_ok"):
        return True
    ilk, _, kalan = ad.partition(" ")
    baslik(ilk, kalan, f"{firma}. Devam etmek için şifrenizi girin." if firma else "Devam etmek için şifrenizi girin.")
    _, orta, _ = st.columns([1, 2, 1])
    with orta, kart("giris"):
        with st.form("giris_formu", border=False):
            g = st.text_input("Şifre", type="password")
            if st.form_submit_button("Giriş yap", type="primary", width="stretch"):
                if hmac.compare_digest(g.strip().encode(), sifre.strip().encode()):
                    st.session_state["giris_ok"] = True
                    st.rerun()
                st.error("Şifre yanlış. Tekrar deneyin.")
    return False


def tl(x, kurus: bool = False) -> str:
    if x is None:
        return "–"
    m = f"{x:,.2f}" if kurus else f"{x:,.0f}"
    return m.replace(",", "X").replace(".", ",").replace("X", ".")
