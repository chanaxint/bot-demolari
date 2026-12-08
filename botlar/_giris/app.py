"""Demo'nun açılış sayfası: hangi bot neyi test eder, örnek dosyalar."""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

import tema

tema.sayfa("Bot Demoları", "🧪")


def gizli(ad: str) -> str:
    try:
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(ad, "")


if not tema.giris_ekrani("Bot Demoları", "Sekiz bot tek yerde", gizli("UYGULAMA_SIFRESI")):
    st.stop()

tema.baslik("Bot", "demoları", "Üst menüden bir bot seç. Örnek dosyaları aşağıdan indirip her botta deneyebilirsin.")

if not gizli("ANTHROPIC_API_KEY"):
    st.warning("API anahtarı girilmemiş. Streamlit'te Settings → Secrets bölümüne ANTHROPIC_API_KEY ekle.")

with tema.kart("ornek", "Örnek dosyalar", "Test için hazır belgeler"):
    st.write("Faturalar (PDF ve e-fatura XML), satış ve gider dosyaları, cari bakiye listesi ve ürün listesi.")
    st.download_button("Örnek dosyaları indir (zip)", (Path(__file__).parent / "ornek-veriler.zip").read_bytes(),
                       "ornek-veriler.zip", "application/zip", type="primary")

tema.liste([
    {"baslik": "Fatura", "alt": "fatura klasöründeki dosyaları yükle; Excel'i indir, sarı/kırmızı işaretlere bak", "harf": "F"},
    {"baslik": "Tahsilat", "alt": "tahsilat/acik_faturalar.xlsx; bir müşteri için hatırlatma mesajını kişiselleştir", "harf": "T"},
    {"baslik": "Teklif", "alt": "örnek bir müşteri talebi yapıştır; Word teklifini indir", "harf": "T"},
    {"baslik": "Rapor", "alt": "rapor/satislar.xlsx ve giderler.xlsx; Word raporunu indir", "harf": "R"},
    {"baslik": "Müşteri asistanı", "alt": "web sitesi ve WhatsApp için; deneme sohbetinde fiyat, randevu ve şikâyet yaz", "harf": "M"},
    {"baslik": "Bilgi", "alt": "örnek belgeler hazır yüklü; prosedürlerle ilgili soru sor, kaynağına bak", "harf": "B"},
    {"baslik": "Ürün metinleri", "alt": "eticaret/urunler.xlsx; başlık ve açıklamaları kontrol et", "harf": "Ü"},
    {"baslik": "Destek başvurusu", "alt": "bir KOSGEB veya ajans program rehberi (PDF) yükle; şartları ve taslağı incele", "harf": "D"},
])
st.caption("Bu demo tek kullanıcı içindir. Harcamayı console.anthropic.com → Usage sayfasından takip et.")
