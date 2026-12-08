"""Bulunan belge parçalarına dayanarak, kaynak göstererek cevap üretir."""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ortak import KOK, arac_cagir
from .dizin import Dizin, Parca

ARAC = {
    "name": "cevap",
    "description": "Soruya verilen cevabı ve kullanılan kaynakları kaydeder.",
    "input_schema": {
        "type": "object",
        "properties": {
            "cevap": {"type": "string", "description": "Cevap metni; ilgili cümlelerden sonra [1], [2] gibi kaynak numaraları"},
            "kaynaklar": {"type": "array", "items": {"type": "integer"}, "description": "Kullanılan parça numaraları"},
            "bulunamadi": {"type": "boolean", "description": "Belgeler soruyu cevaplamaya yetmiyorsa true"},
        },
        "required": ["cevap", "kaynaklar", "bulunamadi"],
    },
}


def talimat(sirket: str) -> str:
    return f"""Sen {sirket} çalışanlarına şirket belgelerine dayanarak cevap veren iç bilgi asistanısın.

KESİN KURALLAR:
1. SADECE aşağıda numaralı verilen belge parçalarındaki bilgiyi kullan. Genel bilgini veya tahminini ekleme.
2. Her bilgiden sonra kaynağını [1], [2] biçiminde yaz.
3. Parçalar soruyu cevaplamıyorsa bulunamadi=true yap ve "Bu konuda belgelerde bilgi bulamadım" de; ilgili olabilecek kişiyi/birimi belgede geçiyorsa öner.
4. Belgeler arasında çelişki varsa ikisini de kaynağıyla belirt.
5. Kısa, net, maddeli cevap ver; Türkçe."""


@dataclass
class Cevap:
    metin: str
    kaynaklar: list[Parca] = field(default_factory=list)
    bulunamadi: bool = False
    giris_token: int = 0
    cikis_token: int = 0


def cevapla(istemci, model: str, dizin: Dizin, soru: str, gecmis: list[dict] | None = None, sirket: str = "",
            k: int = 8) -> Cevap:
    gecmis = gecmis or []
    onceki_sorular = " ".join(m["icerik"] for m in gecmis[-4:] if m["rol"] == "kullanici")
    bulunan = dizin.ara(soru, k)
    if len(bulunan) < k and onceki_sorular:  # "peki ya yıllık izin?" gibi devam sorular
        ek = [p for p in dizin.ara(f"{onceki_sorular} {soru}", k) if p[0] not in [x[0] for x in bulunan]]
        bulunan += ek[:k - len(bulunan)]
    if not bulunan:
        return Cevap("Bu konuda belgelerde bilgi bulamadım.", [], True)
    parcalar = [p for p, _ in bulunan]
    baglam = "\n\n".join(f"[{i}] ({p.belge} · {p.konum})\n{p.metin}" for i, p in enumerate(parcalar, 1))
    konusma = "\n".join(f"{'Çalışan' if m['rol'] == 'kullanici' else 'Asistan'}: {m['icerik'][:500]}" for m in gecmis[-6:])
    icerik = (f"BELGE PARÇALARI:\n{baglam}\n\n" + (f"ÖNCEKİ KONUŞMA:\n{konusma}\n\n" if konusma else "")
              + f"SORU: {soru}")
    g, gt, ct = arac_cagir(istemci, model, talimat(sirket), icerik, ARAC, max_tokens=1500)
    kullanilan = []
    for n in g.get("kaynaklar") or []:
        try:
            n = int(n)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= len(parcalar) and parcalar[n - 1] not in kullanilan:
            kullanilan.append(parcalar[n - 1])
    return Cevap(str(g.get("cevap", "")).strip(), kullanilan, bool(g.get("bulunamadi")), gt, ct)


_KILIT = threading.Lock()
KAYIT = KOK / "veri" / "cevaplanamayan.json"


def cevaplanamayan_kaydet(soru: str, dosya: Path = KAYIT) -> None:
    with _KILIT:
        try:
            liste = json.loads(dosya.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            liste = []
        liste.append({"zaman": datetime.now().strftime("%Y-%m-%d %H:%M"), "soru": soru})
        try:
            dosya.parent.mkdir(parents=True, exist_ok=True)
            dosya.write_text(json.dumps(liste[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass


def cevaplanamayanlar(dosya: Path = KAYIT) -> list[dict]:
    try:
        return list(reversed(json.loads(dosya.read_text(encoding="utf-8"))))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
