"""e-Fatura / e-Arşiv XML (UBL-TR) dosyalarını yapay zeka kullanmadan, birebir okur."""
from __future__ import annotations

from lxml import etree

from .model import Fatura, sayi

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, remove_comments=True)


def _yerel(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def _cocuk(el, *yol):
    """Ad alanından bağımsız olarak yol boyunca ilk çocuğu bulur."""
    for ad in yol:
        if el is None:
            return None
        el = next((c for c in el if _yerel(c) == ad), None)
    return el


def _cocuklar(el, ad):
    return [c for c in el if _yerel(c) == ad] if el is not None else []


def _metin(el, *yol):
    e = _cocuk(el, *yol)
    if e is None or e.text is None:
        return None
    return e.text.strip() or None


def _taraf(party):
    if party is None:
        return None, None, None
    vkn = None
    for pid in _cocuklar(party, "PartyIdentification"):
        idel = _cocuk(pid, "ID")
        if idel is not None and (idel.get("schemeID") or "").upper() in ("VKN", "TCKN") and idel.text:
            vkn = idel.text.strip()
            break
    unvan = _metin(party, "PartyName", "Name")
    if not unvan:
        kisi = _cocuk(party, "Person")
        if kisi is not None:
            unvan = " ".join(x for x in (_metin(kisi, "FirstName"), _metin(kisi, "FamilyName")) if x) or None
    vd = _metin(party, "PartyTaxScheme", "TaxScheme", "Name")
    return unvan, vkn, vd


def xml_mi(veri: bytes) -> bool:
    bas = veri[:4000].lower()
    return b"<" in bas and b"invoice" in bas


def ubl_oku(dosya_adi: str, veri: bytes) -> Fatura:
    kok = etree.fromstring(veri, parser=_PARSER)
    if _yerel(kok) != "Invoice":
        bulunan = next((e for e in kok.iter() if _yerel(e) == "Invoice"), None)
        if bulunan is None:
            raise ValueError("Dosyada UBL fatura (Invoice) bulunamadı")
        kok = bulunan

    profil = (_metin(kok, "ProfileID") or "").upper()
    f = Fatura(dosya=dosya_adi, kaynak="XML")
    f.belge_turu = "e-Arşiv" if "EARSIV" in profil else "e-Fatura"
    f.fatura_tipi = _metin(kok, "InvoiceTypeCode") or ""
    f.fatura_no = _metin(kok, "ID")
    f.ettn = _metin(kok, "UUID")
    f.fatura_tarihi = _metin(kok, "IssueDate")
    f.para_birimi = _metin(kok, "DocumentCurrencyCode") or "TRY"

    f.satici_unvan, f.satici_vkn, f.satici_vergi_dairesi = _taraf(_cocuk(kok, "AccountingSupplierParty", "Party"))
    f.alici_unvan, f.alici_vkn, _ = _taraf(_cocuk(kok, "AccountingCustomerParty", "Party"))

    mt = _cocuk(kok, "LegalMonetaryTotal")
    f.matrah = sayi(_metin(mt, "TaxExclusiveAmount")) if mt is not None else None
    f.genel_toplam = sayi(_metin(mt, "TaxInclusiveAmount")) if mt is not None else None
    f.odenecek_tutar = sayi(_metin(mt, "PayableAmount")) if mt is not None else None

    kdv_toplam = 0.0
    kdv_var = False
    for tt in _cocuklar(kok, "TaxTotal"):
        for st in _cocuklar(tt, "TaxSubtotal"):
            kod = _metin(st, "TaxCategory", "TaxScheme", "TaxTypeCode")
            if kod and kod != "0015":  # 0015 = KDV
                continue
            tutar = sayi(_metin(st, "TaxAmount")) or 0.0
            f.kdv_dagilimi.append({
                "oran": sayi(_metin(st, "Percent")) or 0.0,
                "matrah": sayi(_metin(st, "TaxableAmount")),
                "tutar": tutar,
            })
            kdv_toplam += tutar
            kdv_var = True
    f.kdv_toplam = round(kdv_toplam, 2) if kdv_var else None

    tev = [sayi(_metin(w, "TaxAmount")) or 0.0 for w in _cocuklar(kok, "WithholdingTaxTotal")]
    f.tevkifat = round(sum(tev), 2) if tev else None

    for satir in _cocuklar(kok, "InvoiceLine"):
        miktar_el = _cocuk(satir, "InvoicedQuantity")
        iskonto = sum(
            sayi(_metin(ac, "Amount")) or 0.0
            for ac in _cocuklar(satir, "AllowanceCharge")
            if (_metin(ac, "ChargeIndicator") or "false").lower() == "false"
        )
        oran = None
        kdv = None
        for tt in _cocuklar(satir, "TaxTotal"):
            for st in _cocuklar(tt, "TaxSubtotal"):
                oran = sayi(_metin(st, "Percent"))
                kdv = sayi(_metin(st, "TaxAmount"))
                break
        f.kalemler.append({
            "aciklama": _metin(satir, "Item", "Name"),
            "miktar": sayi(miktar_el.text) if miktar_el is not None else None,
            "birim": miktar_el.get("unitCode") if miktar_el is not None else None,
            "birim_fiyat": sayi(_metin(satir, "Price", "PriceAmount")),
            "iskonto": iskonto or None,
            "kdv_orani": oran,
            "kdv_tutari": kdv,
            "tutar": sayi(_metin(satir, "LineExtensionAmount")),
        })
    return f
