"""Yüklenen dosyaları türüne göre okur, kontrol eder."""
from __future__ import annotations

import io
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Callable

from . import ai_okuma, kullanim, ubl
from .kontrol import toplu_kontrol
from .model import Fatura

DESTEKLENEN = {"pdf", "xml", "jpg", "jpeg", "png", "webp", "gif", "zip"}
MAKS_DOSYA_MB = 30
MAKS_ZIP_DOSYA = 500


@dataclass
class Sonuc:
    faturalar: list[Fatura] = field(default_factory=list)
    hatali_dosyalar: list[tuple[str, str]] = field(default_factory=list)
    ai_belge: int = 0
    xml_belge: int = 0
    giris_token: int = 0
    cikis_token: int = 0
    maliyet_usd: float = 0.0


def _uzanti(ad: str) -> str:
    return ad.rsplit(".", 1)[-1].lower() if "." in ad else ""


def dosyalari_ac(dosyalar: list[tuple[str, bytes]]) -> tuple[list[tuple[str, bytes]], list[tuple[str, str]]]:
    """ZIP'leri açar, desteklenmeyenleri ayırır."""
    acik, hatali = [], []
    for ad, veri in dosyalar:
        uz = _uzanti(ad)
        if uz == "zip":
            try:
                with zipfile.ZipFile(io.BytesIO(veri)) as z:
                    uyelar = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX")]
                    for i in uyelar[:MAKS_ZIP_DOSYA]:
                        ic_ad = f"{ad}/{i.filename}"
                        if _uzanti(i.filename) not in DESTEKLENEN - {"zip"}:
                            continue
                        if i.file_size > MAKS_DOSYA_MB * 1024 * 1024:
                            hatali.append((ic_ad, f"Dosya {MAKS_DOSYA_MB} MB'tan büyük"))
                            continue
                        acik.append((ic_ad, z.read(i)))
            except zipfile.BadZipFile:
                hatali.append((ad, "ZIP dosyası bozuk"))
        elif uz in DESTEKLENEN:
            if len(veri) > MAKS_DOSYA_MB * 1024 * 1024:
                hatali.append((ad, f"Dosya {MAKS_DOSYA_MB} MB'tan büyük"))
            else:
                acik.append((ad, veri))
        else:
            hatali.append((ad, f"Desteklenmeyen dosya türü (.{uz})"))
    return acik, hatali


class OkumaHatasi(RuntimeError):
    def __init__(self, mesaj: str, token: dict | None = None):
        super().__init__(mesaj)
        self.token = token or {"giris": 0, "cikis": 0}


def tek_dosya(ad: str, veri: bytes, istemci, model: str) -> tuple[list[Fatura], dict]:
    """(faturalar, token kullanımı) döndürür."""
    if _uzanti(ad) == "xml":
        return [ubl.ubl_oku(ad, veri)], {"giris": 0, "cikis": 0}
    if istemci is None:
        raise RuntimeError("Claude API anahtarı tanımlı değil; PDF ve fotoğraflar okunamıyor")
    kayitlar, token = ai_okuma.claude_cagir(istemci, model, ad, veri)
    if not kayitlar:
        raise OkumaHatasi("Belgede fatura bulunamadı", token)
    if len(kayitlar) == 1:
        return [ai_okuma.kayittan_fatura(ad, kayitlar[0])], token
    return [ai_okuma.kayittan_fatura(f"{ad} (#{i})", k) for i, k in enumerate(kayitlar, 1)], token


def _hata_metni(e: Exception) -> str:
    ad = type(e).__name__
    if ad == "AuthenticationError":
        return "API anahtarı geçersiz"
    if ad == "PermissionDeniedError":
        return "API anahtarının bu modele erişim izni yok"
    if ad == "RateLimitError":
        return "API kullanım sınırına takıldı; biraz sonra tekrar deneyin"
    if ad == "BadRequestError" and "credit" in str(e).lower():
        return "API hesabında kredi kalmamış"
    if ad == "NotFoundError":
        return "Model bulunamadı; ayarlar.yaml içindeki model adını kontrol edin"
    if ad == "APIConnectionError":
        return "Claude API'ye bağlanılamadı"
    return f"{ad}: {str(e)[:200]}"


def isle(dosyalar: list[tuple[str, bytes]], ayar: dict, istemci=None,
         ilerleme: Callable[[int, int, str], None] | None = None, sayac_kaydet: bool = True) -> Sonuc:
    sonuc = Sonuc()
    acik, sonuc.hatali_dosyalar = dosyalari_ac(dosyalar)
    yz = ayar.get("yapay_zeka") or {}
    model = yz.get("model", "claude-sonnet-5-5")
    paralel = max(1, int(yz.get("paralel_islem", 4)))
    sira = {ad: i for i, (ad, _) in enumerate(acik)}
    toplanan: list[tuple[int, list[Fatura]]] = []

    with ThreadPoolExecutor(max_workers=paralel) as havuz:
        isler = {havuz.submit(tek_dosya, ad, veri, istemci, model): ad for ad, veri in acik}
        for n, is_ in enumerate(as_completed(isler), 1):
            ad = isler[is_]
            xml = _uzanti(ad) == "xml"
            try:
                faturalar, token = is_.result()
                toplanan.append((sira[ad], faturalar))
            except OkumaHatasi as e:
                token = e.token
                sonuc.hatali_dosyalar.append((ad, str(e)))
            except Exception as e:  # noqa: BLE001
                token = {"giris": 0, "cikis": 0}
                sonuc.hatali_dosyalar.append((ad, _hata_metni(e)))
            if xml:
                sonuc.xml_belge += 1
            elif token["giris"] or token["cikis"]:
                sonuc.ai_belge += 1
            sonuc.giris_token += token["giris"]
            sonuc.cikis_token += token["cikis"]
            if ilerleme:
                ilerleme(n, len(acik), ad)

    for _, liste in sorted(toplanan, key=lambda x: x[0]):
        sonuc.faturalar.extend(liste)
    toplu_kontrol(sonuc.faturalar, ayar)
    sonuc.maliyet_usd = kullanim.maliyet_usd(sonuc.giris_token, sonuc.cikis_token, model, ayar)
    if sayac_kaydet and (sonuc.faturalar or sonuc.ai_belge):
        try:
            kullanim.kaydet(len(sonuc.faturalar), sonuc.ai_belge, sonuc.xml_belge,
                            sonuc.giris_token, sonuc.cikis_token, sonuc.maliyet_usd)
        except OSError:
            pass
    return sonuc
