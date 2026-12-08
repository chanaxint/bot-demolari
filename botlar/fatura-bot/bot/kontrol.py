"""Okunan faturalarda tutarlılık kontrolleri."""
from __future__ import annotations

import re
from datetime import date, datetime

from .model import Fatura, Uyari

ETTN_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
EBELGE_NO_RE = re.compile(r"^[A-Z0-9]{3}\d{4}\d{9}$")


def vkn_gecerli(vkn: str) -> bool:
    if not re.fullmatch(r"\d{10}", vkn or ""):
        return False
    d = [int(c) for c in vkn]
    toplam = 0
    for i in range(9):
        tmp = (d[i] + 9 - i) % 10
        v = (tmp * 2 ** (9 - i)) % 9
        if tmp != 0 and v == 0:
            v = 9
        toplam += v
    return (10 - toplam % 10) % 10 == d[9]


def tckn_gecerli(tckn: str) -> bool:
    if not re.fullmatch(r"\d{11}", tckn or "") or tckn[0] == "0":
        return False
    d = [int(c) for c in tckn]
    d10 = ((d[0] + d[2] + d[4] + d[6] + d[8]) * 7 - (d[1] + d[3] + d[5] + d[7])) % 10
    return d10 == d[9] and sum(d[:10]) % 10 == d[10]


def kimlik_gecerli(no: str) -> bool:
    return vkn_gecerli(no) if len(no or "") == 10 else tckn_gecerli(no)


def _tl(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fatura_kontrol(f: Fatura, ayar: dict, bugun: date | None = None) -> None:
    k = ayar.get("kontroller", {})
    tol = float(k.get("tutar_toleransi", 0.10))
    oranlar = [float(x) for x in k.get("gecerli_kdv_oranlari", [0, 1, 10, 20])]
    eski_gun = int(k.get("eski_fatura_gun", 400))
    bugun = bugun or date.today()
    U = f.uyarilar

    # Zorunlu alanlar
    for alan, ad in (("fatura_no", "Fatura no"), ("fatura_tarihi", "Fatura tarihi"),
                     ("genel_toplam", "Genel toplam"), ("satici_unvan", "Satıcı ünvanı")):
        if getattr(f, alan) in (None, ""):
            U.append(Uyari("HATA", f"{ad} okunamadı"))

    # Tarih
    if f.fatura_tarihi:
        try:
            t = datetime.strptime(f.fatura_tarihi, "%Y-%m-%d").date()
            if t > bugun:
                U.append(Uyari("HATA", f"Fatura tarihi ileri bir tarih: {f.fatura_tarihi}"))
            elif (bugun - t).days > eski_gun:
                U.append(Uyari("UYARI", f"Fatura {eski_gun} günden eski: {f.fatura_tarihi}"))
        except ValueError:
            U.append(Uyari("HATA", f"Tarih biçimi anlaşılamadı: {f.fatura_tarihi}"))

    # Kimlik numaraları
    for alan, ad in (("satici_vkn", "Satıcı"), ("alici_vkn", "Alıcı")):
        no = getattr(f, alan)
        if not no:
            if alan == "satici_vkn":
                U.append(Uyari("UYARI", "Satıcı VKN/TCKN okunamadı"))
            continue
        if len(no) not in (10, 11):
            U.append(Uyari("HATA", f"{ad} VKN/TCKN hane sayısı hatalı: {no}"))
        elif not kimlik_gecerli(no) and no not in ("1111111111", "11111111111", "2222222222", "22222222222"):
            U.append(Uyari("HATA", f"{ad} VKN/TCKN geçersiz (kontrol hanesi tutmuyor): {no}"))

    # e-Belge biçimi
    if f.belge_turu in ("e-Fatura", "e-Arşiv"):
        if f.fatura_no and not EBELGE_NO_RE.match(f.fatura_no):
            U.append(Uyari("UYARI", f"e-Belge numarası standart biçimde değil (16 hane beklenir): {f.fatura_no}"))
        if f.ettn and not ETTN_RE.match(f.ettn):
            U.append(Uyari("UYARI", f"ETTN biçimi hatalı: {f.ettn}"))

    # KDV oranları ve oran bazında tutar
    for d in f.kdv_dagilimi:
        oran = float(d.get("oran") or 0)
        if not any(abs(oran - o) < 0.001 for o in oranlar):
            U.append(Uyari("UYARI", f"Alışılmadık KDV oranı: %{oran:g}"))
        if d.get("matrah") is not None and d.get("tutar") is not None:
            beklenen = round(float(d["matrah"]) * oran / 100, 2)
            if abs(beklenen - float(d["tutar"])) > tol:
                U.append(Uyari("HATA", f"%{oran:g} KDV tutarı tutmuyor: matrah {_tl(d['matrah'])} × %{oran:g} = {_tl(beklenen)}, faturada {_tl(d['tutar'])}"))

    # Matrah + KDV = Genel toplam
    if f.matrah is not None and f.kdv_toplam is not None and f.genel_toplam is not None:
        if abs(f.matrah + f.kdv_toplam - f.genel_toplam) > tol:
            U.append(Uyari("HATA", f"Toplam tutmuyor: matrah {_tl(f.matrah)} + KDV {_tl(f.kdv_toplam)} ≠ genel toplam {_tl(f.genel_toplam)}"))

    # Ödenecek = Genel toplam - tevkifat
    if f.odenecek_tutar is not None and f.genel_toplam is not None:
        beklenen = f.genel_toplam - (f.tevkifat or 0)
        if abs(beklenen - f.odenecek_tutar) > tol:
            U.append(Uyari("UYARI", f"Ödenecek tutar ({_tl(f.odenecek_tutar)}) genel toplam − tevkifat ({_tl(beklenen)}) ile uyuşmuyor"))

    # Kalem toplamı = matrah
    tutarlar = [s.get("tutar") for s in f.kalemler]
    if f.matrah is not None and tutarlar and all(t is not None for t in tutarlar):
        if abs(sum(tutarlar) - f.matrah) > max(tol, 0.01 * len(tutarlar)):
            U.append(Uyari("UYARI", f"Kalem toplamı ({_tl(sum(tutarlar))}) matrahla ({_tl(f.matrah)}) uyuşmuyor; iskonto olabilir"))

    if f.notlar:
        U.append(Uyari("UYARI", f"Okuma notu: {f.notlar}"))


def toplu_kontrol(faturalar: list[Fatura], ayar: dict, bugun: date | None = None) -> None:
    firma_vkn = str((ayar.get("firma") or {}).get("vkn") or "").strip()
    gorulen: dict[tuple, str] = {}
    for f in faturalar:
        fatura_kontrol(f, ayar, bugun)
        if firma_vkn:
            f.yon = "Satış" if f.satici_vkn == firma_vkn else "Alış" if f.alici_vkn == firma_vkn else "Belirsiz"
            if f.yon == "Belirsiz":
                f.uyarilar.append(Uyari("UYARI", "Firma VKN'si ne satıcı ne alıcı olarak geçiyor"))
        anahtar = (f.ettn.lower(),) if f.ettn else ((f.satici_vkn or f.satici_unvan or "").lower(), (f.fatura_no or "").upper())
        if f.ettn or f.fatura_no:
            if anahtar in gorulen:
                f.uyarilar.append(Uyari("HATA", f"Mükerrer fatura: '{gorulen[anahtar]}' dosyasıyla aynı"))
            else:
                gorulen[anahtar] = f.dosya
