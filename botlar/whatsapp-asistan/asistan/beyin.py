"""Müşteri mesajına Claude ile cevap üretir; talep kaydeder, gerekirse personele devreder."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from .ayar import sistem_talimati
from .depo import Depo

log = logging.getLogger("asistan")

ARACLAR = [
    {
        "name": "talep_kaydet",
        "description": "Müşterinin randevu, fiyat teklifi, geri arama vb. talebini ekibin görmesi için kaydeder. "
                       "Gerekli bilgileri müşteriden aldıktan sonra kullan.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tur": {"type": "string", "description": "Talep türü (ör. Randevu, Fiyat teklifi, Geri arama, Şikayet, Diğer)"},
                "isim": {"type": "string", "description": "Müşterinin adı soyadı"},
                "hizmet": {"type": "string", "description": "İlgilendiği hizmet/ürün"},
                "tercih": {"type": "string", "description": "Tercih ettiği gün/saat (müşterinin ifadesiyle)"},
                "detay": {"type": "string", "description": "Ekibin bilmesi gereken diğer notlar"},
            },
            "required": ["tur"],
        },
    },
    {
        "name": "personele_devret",
        "description": "Konuşmayı bir ekip üyesine devreder. Devirden sonra asistan bu müşteriye cevap vermez.",
        "input_schema": {
            "type": "object",
            "properties": {"neden": {"type": "string", "description": "Kısa devir nedeni"}},
            "required": ["neden"],
        },
    },
]

ROL = {"musteri": "user", "asistan": "assistant", "personel": "assistant"}


@dataclass
class Yanit:
    metin: str | None
    devredildi: bool = False
    talepler: list[int] = field(default_factory=list)
    giris_token: int = 0
    cikis_token: int = 0
    api_cagri: int = 0


def _gecmisten_mesajlar(gecmis: list[dict]) -> list[dict]:
    mesajlar: list[dict] = []
    for g in gecmis:
        rol = ROL.get(g["rol"])
        if not rol:
            continue
        metin = g["metin"] if g["rol"] != "personel" else f"[Ekip üyesi yazdı] {g['metin']}"
        if mesajlar and mesajlar[-1]["role"] == rol:
            mesajlar[-1]["content"] += "\n" + metin
        else:
            mesajlar.append({"role": rol, "content": metin})
    while mesajlar and mesajlar[0]["role"] != "user":
        mesajlar.pop(0)
    return mesajlar


def _blok(b) -> dict:
    tur = getattr(b, "type", None)
    if tur == "text":
        return {"type": "text", "text": b.text}
    if tur == "tool_use":
        return {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input or {}}
    # Düşünme blokları araç turunda aynen geri gönderilmeli; yoksa API isteği reddeder.
    if tur in ("thinking", "redacted_thinking") and hasattr(b, "model_dump"):
        return b.model_dump(mode="json", exclude_none=True)
    return {}


def maliyet_usd(giris: int, cikis: int, model: str, ayar: dict) -> float:
    f = (ayar.get("fiyatlar_usd_milyon_token") or {}).get(model) or {}
    return giris / 1e6 * float(f.get("giris", 0)) + cikis / 1e6 * float(f.get("cikis", 0))


class Asistan:
    def __init__(self, ayar: dict, depo: Depo, istemci, bildir: Callable[[str], None] | None = None):
        self.ayar, self.depo, self.istemci = ayar, depo, istemci
        self.bildir = bildir or (lambda metin: log.info("BİLDİRİM: %s", metin))
        yz = ayar.get("yapay_zeka") or {}
        self.model = yz.get("model", "claude-haiku-5-5")
        self.gecmis_limit = int(yz.get("gecmis_mesaj", 20))

    def _mesaj(self, anahtar: str, varsayilan: str) -> str:
        return (self.ayar.get("mesajlar") or {}).get(anahtar) or varsayilan

    def cevapla(self, musteri: str, metin: str, kanal: str = "whatsapp", isim: str | None = None) -> Yanit:
        self.depo.musteri_guncelle(musteri, kanal, isim)
        self.depo.mesaj_ekle(musteri, "musteri", metin)
        kayit = self.depo.musteri(musteri) or {}
        if kayit.get("devredildi"):
            return Yanit(None, devredildi=True)  # ekip ilgileniyor, asistan susar

        mesajlar = _gecmisten_mesajlar(self.depo.gecmis(musteri, self.gecmis_limit))
        yanit = Yanit(None)
        metinler: list[str] = []
        try:
            for _ in range(4):
                cevap = self.istemci.messages.create(
                    model=self.model, max_tokens=4000, system=sistem_talimati(self.ayar),
                    tools=ARACLAR, messages=mesajlar,
                )
                yanit.api_cagri += 1
                u = getattr(cevap, "usage", None)
                yanit.giris_token += int(getattr(u, "input_tokens", 0) or 0)
                yanit.cikis_token += int(getattr(u, "output_tokens", 0) or 0)

                sonuclar = []
                for b in cevap.content:
                    if getattr(b, "type", None) == "text" and b.text.strip():
                        metinler.append(b.text.strip())
                    elif getattr(b, "type", None) == "tool_use":
                        sonuclar.append({"type": "tool_result", "tool_use_id": b.id,
                                         "content": self._arac_calistir(musteri, isim, b.name, b.input or {}, yanit)})
                if getattr(cevap, "stop_reason", None) != "tool_use" or not sonuclar:
                    break
                mesajlar = mesajlar + [
                    {"role": "assistant", "content": [_blok(b) for b in cevap.content if _blok(b)]},
                    {"role": "user", "content": sonuclar},
                ]
        except Exception as e:  # noqa: BLE001
            log.exception("Claude hatası: %s", e)
            yanit.metin = self._mesaj("hata", "Şu an teknik bir sorun var, lütfen daha sonra tekrar yazın.")
            self.depo.mesaj_ekle(musteri, "sistem", f"HATA: {type(e).__name__}: {str(e)[:300]}")
            self.depo.mesaj_ekle(musteri, "asistan", yanit.metin)
            return yanit
        finally:
            if yanit.giris_token or yanit.cikis_token:
                self.depo.kullanim_ekle(yanit.giris_token, yanit.cikis_token,
                                        maliyet_usd(yanit.giris_token, yanit.cikis_token, self.model, self.ayar),
                                        yanit.api_cagri)

        yanit.metin = "\n\n".join(metinler).strip() or None
        if yanit.devredildi and not yanit.metin:
            yanit.metin = self._mesaj("devir", "Sizi ekibimize aktarıyorum, en kısa sürede dönüş yapılacak.")
        if yanit.metin:
            self.depo.mesaj_ekle(musteri, "asistan", yanit.metin)
        return yanit

    def _arac_calistir(self, musteri: str, isim: str | None, ad: str, girdi: dict, yanit: Yanit) -> str:
        if ad == "talep_kaydet":
            talep_id = self.depo.talep_ekle(musteri, isim=girdi.get("isim") or isim, tur=girdi.get("tur"),
                                            hizmet=girdi.get("hizmet"), tercih=girdi.get("tercih"),
                                            detay=girdi.get("detay"))
            yanit.talepler.append(talep_id)
            self.bildir(f"🆕 Yeni talep #{talep_id} ({girdi.get('tur')}) · {girdi.get('isim') or isim or musteri} · "
                        f"{girdi.get('hizmet') or ''} · {girdi.get('tercih') or ''} · Tel: {musteri}")
            return f"Talep #{talep_id} kaydedildi. Müşteriye ekibin onay için dönüş yapacağını söyle."
        if ad == "personele_devret":
            neden = girdi.get("neden") or "belirtilmedi"
            self.depo.devret(musteri, neden)
            yanit.devredildi = True
            self.bildir(f"🙋 Personel bekleniyor · {isim or musteri} · Neden: {neden}")
            return ("Konuşma ekibe devredildi. Müşteriye kısaca bir ekip üyesinin en kısa sürede "
                    "buradan döneceğini söyle; başka bir şey sorma.")
        return "Bilinmeyen araç."
