"""WhatsApp Business Cloud API: gelen mesajları ayrıştırma, imza doğrulama, mesaj gönderme."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
from dataclasses import dataclass

import httpx

log = logging.getLogger("whatsapp")
MAKS_UZUNLUK = 4000


@dataclass
class GelenMesaj:
    mesaj_id: str
    gonderen: str  # telefon numarası (ör. 905321234567)
    isim: str | None
    tur: str
    metin: str | None


def imza_gecerli(govde: bytes, imza_basligi: str | None, uygulama_sirri: str) -> bool:
    if not imza_basligi or not imza_basligi.startswith("sha256="):
        return False
    beklenen = hmac.new(uygulama_sirri.encode(), govde, hashlib.sha256).hexdigest()
    return hmac.compare_digest(beklenen, imza_basligi[7:])


def mesajlari_ayikla(veri: dict) -> list[GelenMesaj]:
    sonuc = []
    for giris in veri.get("entry") or []:
        for degisim in giris.get("changes") or []:
            deger = degisim.get("value") or {}
            isimler = {k.get("wa_id"): (k.get("profile") or {}).get("name") for k in deger.get("contacts") or []}
            for m in deger.get("messages") or []:
                tur = m.get("type") or ""
                metin = None
                if tur == "text":
                    metin = (m.get("text") or {}).get("body")
                elif tur == "button":
                    metin = (m.get("button") or {}).get("text")
                elif tur == "interactive":
                    i = m.get("interactive") or {}
                    metin = ((i.get("button_reply") or i.get("list_reply")) or {}).get("title")
                gonderen = m.get("from") or ""
                if m.get("id") and gonderen:
                    sonuc.append(GelenMesaj(m["id"], gonderen, isimler.get(gonderen), tur, metin))
    return sonuc


class WhatsApp:
    def __init__(self, token: str | None = None, telefon_id: str | None = None, surum: str | None = None):
        self.token = token or os.environ.get("WHATSAPP_TOKEN", "")
        self.telefon_id = telefon_id or os.environ.get("WHATSAPP_TELEFON_ID", "")
        surum = surum or os.environ.get("GRAPH_API_SURUM", "v23.0")
        self.url = f"https://graph.facebook.com/{surum}/{self.telefon_id}/messages"

    @property
    def hazir(self) -> bool:
        return bool(self.token and self.telefon_id)

    def _gonder(self, govde: dict) -> bool:
        if not self.hazir:
            log.warning("WhatsApp ayarları eksik; mesaj gönderilmedi: %s", govde)
            return False
        try:
            r = httpx.post(self.url, json=govde, headers={"Authorization": f"Bearer {self.token}"}, timeout=20)
            if r.status_code >= 300:
                log.error("WhatsApp gönderim hatası %s: %s", r.status_code, r.text[:500])
                return False
            return True
        except httpx.HTTPError as e:
            log.error("WhatsApp bağlantı hatası: %s", e)
            return False

    def metin_gonder(self, alici: str, metin: str) -> bool:
        parcalar = [metin[i:i + MAKS_UZUNLUK] for i in range(0, len(metin), MAKS_UZUNLUK)] or [""]
        return all(self._gonder({"messaging_product": "whatsapp", "to": alici, "type": "text",
                                 "text": {"body": p, "preview_url": False}}) for p in parcalar)

    def okundu_isaretle(self, mesaj_id: str) -> None:
        self._gonder({"messaging_product": "whatsapp", "status": "read", "message_id": mesaj_id})
