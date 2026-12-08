"""İsteğe bağlı: seçilen müşteriye özel, duruma uygun hatırlatma mesajı yazdırır."""
from __future__ import annotations

from ortak import arac_cagir

ARAC = {
    "name": "mesaj",
    "description": "Hatırlatma mesajını kaydeder.",
    "input_schema": {"type": "object", "properties": {"metin": {"type": "string"}}, "required": ["metin"]},
}

TALIMAT = """Bir firmanın muhasebe biriminde çalışıyorsun. Müşteriye WhatsApp'tan gönderilecek ödeme hatırlatma mesajını yeniden yaz.
Kurallar:
- Rakamları, fatura numaralarını, tarihleri ve IBAN'ı AYNEN koru; yeni rakam ekleme.
- Kullanıcının istediği tona uy; tehdit, hakaret veya yasal işlem iması ekleme (kullanıcı açıkça istemedikçe).
- Kısa ve net yaz; Türkçe."""


def kisisellestir(istemci, model: str, taslak: str, istek: str) -> tuple[str, int, int]:
    girdi, g, c = arac_cagir(istemci, model, TALIMAT,
                             f"MEVCUT MESAJ:\n{taslak}\n\nKULLANICININ İSTEĞİ: {istek}", ARAC, max_tokens=1200)
    return str(girdi.get("metin", "")).strip(), g, c
