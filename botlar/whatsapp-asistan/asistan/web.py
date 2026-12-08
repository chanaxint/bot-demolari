"""Web sitesi sohbeti: Meta/WhatsApp gerektirmeyen kanal.

İşletmenin sitesine tek satır eklenir:
    <script src="https://<bot-adresi>/widget.js" defer></script>
Sağ altta bir sohbet düğmesi çıkar; açılan pencere /sohbet sayfasıdır. Aynı asistan, aynı
talepler ve aynı "ekibe devret" akışı kullanılır; ekip cevapları panelden yazılır ve
ziyaretçinin penceresine birkaç saniye içinde düşer.

Ortam değişkenleri (isteğe bağlı):
  WEB_SITELERI       Sohbetin gömülebileceği siteler, boşlukla ayrılmış (ör. "https://ornek.com").
                     Boşsa her sitede gömülebilir.
  WEB_GUNLUK_LIMIT   Günde en çok kaç web mesajına cevap verilsin (API harcamasını sınırlar). Varsayılan 1500.
"""
from __future__ import annotations

import html
import json
import os
import re
import threading
import time
from collections import defaultdict, deque
from datetime import date

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

OTURUM = re.compile(r"^[a-f0-9]{32}$")
EN_UZUN = 1000


class Sinir:
    """Basit, bellek içi istek sınırı (tek süreçte çalışan sunucu için)."""

    def __init__(self):
        self._kilit = threading.Lock()
        self._kayit: dict[str, deque] = defaultdict(deque)
        self._gun, self._gunluk = date.today(), 0

    def izin(self, anahtar: str, adet: int, saniye: int) -> bool:
        simdi = time.monotonic()
        with self._kilit:
            k = self._kayit[anahtar]
            while k and simdi - k[0] > saniye:
                k.popleft()
            if len(k) >= adet:
                return False
            k.append(simdi)
            return True

    def gunluk(self, limit: int) -> bool:
        with self._kilit:
            if self._gun != date.today():
                self._gun, self._gunluk = date.today(), 0
            if self._gunluk >= limit:
                return False
            self._gunluk += 1
            return True


class Mesaj(BaseModel):
    oturum: str
    metin: str


def _ip(istek: Request) -> str:
    ileri = istek.headers.get("x-forwarded-for", "")
    return ileri.split(",")[0].strip() or (istek.client.host if istek.client else "?")


def _oturum(o: str) -> str:
    if not OTURUM.match(o or ""):
        raise HTTPException(status_code=400, detail="Geçersiz oturum")
    return f"web-{o}"


def _gecmis(depo, musteri: str) -> list[dict]:
    return [{"rol": g["rol"], "metin": g["metin"]} for g in depo.gecmis(musteri, 60) if g["rol"] != "sistem"]


def web_sohbet_ekle(app: FastAPI, asistan, depo, ayar: dict) -> None:
    sinir = Sinir()
    gunluk = int(os.environ.get("WEB_GUNLUK_LIMIT", "1500") or 1500)
    siteler = os.environ.get("WEB_SITELERI", "").split()
    cerceve = "frame-ancestors " + (" ".join(["'self'", *siteler]) if siteler else "*")
    isletme = ayar.get("isletme") or {}
    mesajlar = ayar.get("mesajlar") or {}
    bilgi = {
        "ad": isletme.get("ad", "Asistan"),
        "karsilama": mesajlar.get("karsilama", "Merhaba, size nasıl yardımcı olabilirim?"),
        "kvkk": mesajlar.get("kvkk", ""),
        "telefon": isletme.get("telefon", ""),
    }
    yogun = mesajlar.get("hata") or "Şu an çok yoğunuz, lütfen biraz sonra tekrar yazın."

    @app.get("/sohbet", response_class=HTMLResponse)
    def sohbet_sayfasi():
        govde = SAYFA.replace("__AD__", html.escape(bilgi["ad"])).replace(
            "__BILGI__", json.dumps(bilgi, ensure_ascii=False).replace("</", "<\\/"))
        return HTMLResponse(govde, headers={"Content-Security-Policy": f"{cerceve}; default-src 'self'; "
                                            "style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'",
                                            "Cache-Control": "no-store"})

    @app.get("/widget.js")
    def widget():
        return Response(WIDGET, media_type="application/javascript",
                        headers={"Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*"})

    @app.get("/sohbet/gecmis")
    def gecmis(oturum: str):
        musteri = _oturum(oturum)
        kayit = depo.musteri(musteri) or {}
        return {"mesajlar": _gecmis(depo, musteri), "devredildi": bool(kayit.get("devredildi"))}

    @app.post("/sohbet/mesaj")
    def mesaj(m: Mesaj, istek: Request):
        musteri = _oturum(m.oturum)
        metin = (m.metin or "").strip()[:EN_UZUN]
        if not metin:
            raise HTTPException(status_code=400, detail="Boş mesaj")
        ip = _ip(istek)
        if not (sinir.izin(f"o:{musteri}", 20, 600) and sinir.izin(f"i:{ip}", 60, 3600)):
            raise HTTPException(status_code=429, detail="Çok hızlı mesaj gönderiyorsunuz, lütfen biraz bekleyin.")
        if not sinir.gunluk(gunluk):
            depo.musteri_guncelle(musteri, "web", None)
            depo.mesaj_ekle(musteri, "musteri", metin)
            depo.mesaj_ekle(musteri, "sistem", "Günlük web mesajı sınırı doldu; asistan cevap vermedi.")
            return {"mesajlar": _gecmis(depo, musteri), "devredildi": False, "uyari": yogun}
        yanit = asistan.cevapla(musteri, metin, "web", None)
        kayit = depo.musteri(musteri) or {}
        return {"mesajlar": _gecmis(depo, musteri), "devredildi": bool(kayit.get("devredildi") or yanit.devredildi)}


# --------------------------------------------------------------------------- sayfa
SAYFA = r"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>__AD__</title>
<style>
:root{--zemin:#F7F1EA;--murdum:#5B2A4C;--koyu:#2E1A26;--cizgi:#EADFD2;--soluk:#7A6B73;--seftali:#F0B08F}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  background:var(--zemin);color:var(--koyu);display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:12px;padding:14px 16px;background:var(--murdum);color:#fff}
.harf{width:38px;height:38px;border-radius:12px;background:rgba(255,255,255,.16);display:grid;place-items:center;
  font:600 17px Georgia,serif}
header b{display:block;font:600 16px Georgia,"Times New Roman",serif;letter-spacing:.2px}
header small{opacity:.8;font-size:12.5px}
#kapat{margin-left:auto;background:none;border:0;color:#fff;font-size:22px;line-height:1;padding:6px 8px;
  border-radius:8px;cursor:pointer;display:none}
#kapat:focus-visible,button:focus-visible,textarea:focus-visible{outline:2px solid var(--seftali);outline-offset:2px}
main{flex:1;overflow-y:auto;padding:16px 14px 8px;display:flex;flex-direction:column;gap:8px}
.b{max-width:84%;padding:9px 13px;border-radius:16px;white-space:pre-wrap;word-wrap:break-word;
  animation:gir .18s ease-out both}
.asistan,.personel{align-self:flex-start;background:#fff;border:1px solid var(--cizgi);border-bottom-left-radius:6px}
.musteri{align-self:flex-end;background:var(--murdum);color:#fff;border-bottom-right-radius:6px}
.personel{border-color:var(--seftali)}
.etiket{font-size:11.5px;color:var(--soluk);margin:2px 4px -4px;align-self:flex-start}
.not{align-self:center;text-align:center;font-size:12.5px;color:var(--soluk);max-width:90%;padding:4px 8px}
.yaziyor{align-self:flex-start;background:#fff;border:1px solid var(--cizgi);border-radius:16px;padding:12px 14px;display:flex;gap:4px}
.yaziyor i{width:6px;height:6px;border-radius:50%;background:var(--soluk);animation:nokta 1s infinite}
.yaziyor i:nth-child(2){animation-delay:.15s}.yaziyor i:nth-child(3){animation-delay:.3s}
form{display:flex;gap:8px;padding:10px 12px calc(10px + env(safe-area-inset-bottom));background:var(--zemin);
  border-top:1px solid var(--cizgi)}
textarea{flex:1;resize:none;border:1px solid var(--cizgi);border-radius:14px;padding:10px 12px;font:inherit;
  max-height:120px;background:#fff;color:inherit}
form button{border:0;border-radius:14px;background:var(--murdum);color:#fff;padding:0 16px;font:600 14px inherit;cursor:pointer}
form button:disabled{opacity:.5;cursor:default}
@keyframes gir{from{opacity:0;transform:translateY(4px)}}
@keyframes nokta{0%,80%,100%{opacity:.3}40%{opacity:1}}
@media (prefers-reduced-motion:reduce){.b{animation:none}.yaziyor i{animation:none}}
</style></head>
<body>
<header><div class="harf" aria-hidden="true"></div><div><b>__AD__</b><small>Dijital asistan</small></div>
<button id="kapat" type="button" aria-label="Sohbeti kapat">×</button></header>
<main id="akis" aria-live="polite"></main>
<form id="form"><label for="metin" style="position:absolute;left:-9999px">Mesajınız</label>
<textarea id="metin" rows="1" maxlength="1000" placeholder="Mesajınızı yazın…" autocomplete="off"></textarea>
<button id="gonder" type="submit">Gönder</button></form>
<script>
const B = __BILGI__;
const akis = document.getElementById("akis"), form = document.getElementById("form"),
      kutu = document.getElementById("metin"), gonder = document.getElementById("gonder");
document.querySelector(".harf").textContent = (B.ad || "A").trim().charAt(0).toLocaleUpperCase("tr");
if (window.parent !== window) {
  const k = document.getElementById("kapat"); k.style.display = "block";
  k.onclick = () => window.parent.postMessage({sohbet: "kapat"}, "*");
}
function oturumAl() {
  let o = null;
  try { o = localStorage.getItem("sohbet-oturum"); } catch (e) {}
  if (!o || !/^[a-f0-9]{32}$/.test(o)) {
    const d = new Uint8Array(16); crypto.getRandomValues(d);
    o = Array.from(d, x => x.toString(16).padStart(2, "0")).join("");
    try { localStorage.setItem("sohbet-oturum", o); } catch (e) {}
  }
  return o;
}
const oturum = oturumAl();
let son = -1, devredildi = false, bekliyor = false;
function balon(rol, metin) {
  if (rol === "personel") { const e = document.createElement("div"); e.className = "etiket"; e.textContent = "Ekibimizden"; akis.appendChild(e); }
  const d = document.createElement("div"); d.className = "b " + rol; d.textContent = metin; akis.appendChild(d);
}
function notEkle(metin) { const d = document.createElement("div"); d.className = "not"; d.textContent = metin; akis.appendChild(d); }
function ciz(liste, ek) {
  if (liste.length === son && !ek) return;
  son = liste.length; akis.textContent = "";
  balon("asistan", B.karsilama);
  if (B.kvkk) notEkle(B.kvkk);
  liste.forEach(m => balon(m.rol, m.metin));
  if (devredildi) notEkle("Mesajınız ekibimize iletildi. Cevap bu pencereye gelecek.");
  if (ek) notEkle(ek);
  akis.scrollTop = akis.scrollHeight;
}
async function yukle() {
  try {
    const r = await fetch("/sohbet/gecmis?oturum=" + oturum, {cache: "no-store"});
    if (r.ok) { const v = await r.json(); devredildi = v.devredildi; ciz(v.mesajlar); }
  } catch (e) {}
}
form.onsubmit = async (e) => {
  e.preventDefault();
  const metin = kutu.value.trim();
  if (!metin || bekliyor) return;
  bekliyor = true; gonder.disabled = true; kutu.value = ""; kutu.style.height = "";
  balon("musteri", metin);
  const y = document.createElement("div"); y.className = "yaziyor"; y.innerHTML = "<i></i><i></i><i></i>";
  if (!devredildi) akis.appendChild(y);
  akis.scrollTop = akis.scrollHeight;
  try {
    const r = await fetch("/sohbet/mesaj", {method: "POST", headers: {"Content-Type": "application/json"},
                                           body: JSON.stringify({oturum, metin})});
    const v = await r.json().catch(() => ({}));
    y.remove();
    if (r.ok) { devredildi = v.devredildi; ciz(v.mesajlar, v.uyari); }
    else { son = -1; await yukle(); notEkle(v.detail || "Mesaj gönderilemedi, lütfen tekrar deneyin."); }
  } catch (err) {
    y.remove(); notEkle("Bağlantı kurulamadı. İnternetinizi kontrol edip tekrar deneyin." + (B.telefon ? " Telefon: " + B.telefon : ""));
  }
  bekliyor = false; gonder.disabled = false; kutu.focus();
};
kutu.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
kutu.addEventListener("input", () => { kutu.style.height = "auto"; kutu.style.height = Math.min(kutu.scrollHeight, 120) + "px"; });
yukle();
setInterval(() => { if (!bekliyor && !document.hidden && (devredildi || son > 0)) yukle(); }, 8000);
</script></body></html>
"""

WIDGET = r"""(function () {
  if (window.__sohbetWidget) return; window.__sohbetWidget = true;
  var kaynak = document.currentScript && document.currentScript.src;
  var kok = kaynak ? new URL(kaynak).origin : "";
  var renk = (document.currentScript && document.currentScript.getAttribute("data-renk")) || "#5B2A4C";
  var stil = document.createElement("style");
  stil.textContent =
    "#sohbet-dugme{position:fixed;right:20px;bottom:20px;z-index:2147483000;width:58px;height:58px;border-radius:50%;border:0;" +
    "background:" + renk + ";color:#fff;box-shadow:0 8px 24px rgba(46,26,38,.28);cursor:pointer;display:grid;place-items:center;" +
    "transition:transform .18s ease}#sohbet-dugme:hover{transform:scale(1.05)}#sohbet-dugme:focus-visible{outline:3px solid #F0B08F;outline-offset:3px}" +
    "#sohbet-cerceve{position:fixed;right:20px;bottom:90px;z-index:2147483000;width:380px;height:600px;max-height:calc(100vh - 110px);" +
    "border:0;border-radius:18px;box-shadow:0 18px 50px rgba(46,26,38,.3);background:#F7F1EA;display:none}" +
    "@media (max-width:520px){#sohbet-cerceve{right:0;bottom:0;width:100vw;height:100%;max-height:none;border-radius:0}}" +
    "@media (prefers-reduced-motion:reduce){#sohbet-dugme{transition:none}}";
  document.head.appendChild(stil);
  var dugme = document.createElement("button");
  dugme.id = "sohbet-dugme"; dugme.type = "button"; dugme.setAttribute("aria-label", "Sohbeti aç");
  dugme.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4h0A1.5 1.5 0 0 1 4 14.5z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>';
  var cerceve = null;
  function ac(acik) {
    if (!cerceve) {
      cerceve = document.createElement("iframe");
      cerceve.id = "sohbet-cerceve"; cerceve.title = "Sohbet"; cerceve.src = kok + "/sohbet";
      document.body.appendChild(cerceve);
    }
    cerceve.style.display = acik ? "block" : "none";
    dugme.setAttribute("aria-label", acik ? "Sohbeti kapat" : "Sohbeti aç");
    dugme.style.display = acik && window.innerWidth <= 520 ? "none" : "grid";
  }
  dugme.onclick = function () { ac(!cerceve || cerceve.style.display === "none"); };
  window.addEventListener("message", function (e) {
    if (e.origin === kok && e.data && e.data.sohbet === "kapat") ac(false);
  });
  document.body.appendChild(dugme);
})();
"""
