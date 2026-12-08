"""Konuşmalar, talepler ve kullanım için SQLite deposu."""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from .ayar import KOK, simdi

SEMA = """
CREATE TABLE IF NOT EXISTS musteriler (
    musteri TEXT PRIMARY KEY, isim TEXT, kanal TEXT,
    devredildi INTEGER NOT NULL DEFAULT 0, devir_nedeni TEXT, devir_zamani TEXT,
    ilk_zaman TEXT, son_zaman TEXT
);
CREATE TABLE IF NOT EXISTS mesajlar (
    id INTEGER PRIMARY KEY AUTOINCREMENT, musteri TEXT NOT NULL, rol TEXT NOT NULL,
    metin TEXT NOT NULL, zaman TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mesaj_musteri ON mesajlar(musteri, id);
CREATE TABLE IF NOT EXISTS talepler (
    id INTEGER PRIMARY KEY AUTOINCREMENT, musteri TEXT NOT NULL, isim TEXT, tur TEXT,
    hizmet TEXT, tercih TEXT, detay TEXT, durum TEXT NOT NULL DEFAULT 'Yeni', zaman TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS islenen_mesajlar (mesaj_id TEXT PRIMARY KEY, zaman TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kullanim (
    ay TEXT PRIMARY KEY, istek INTEGER NOT NULL DEFAULT 0, giris INTEGER NOT NULL DEFAULT 0,
    cikis INTEGER NOT NULL DEFAULT 0, maliyet_usd REAL NOT NULL DEFAULT 0
);
"""


class Depo:
    def __init__(self, yol: str | Path | None = None):
        self.yol = str(yol or os.environ.get("VERITABANI", KOK / "veri" / "asistan.db"))
        if self.yol != ":memory:":
            Path(self.yol).parent.mkdir(parents=True, exist_ok=True)
        self._kilit = threading.RLock()
        self._bag = sqlite3.connect(self.yol, check_same_thread=False, timeout=30)
        self._bag.row_factory = sqlite3.Row
        with self._kilit:
            if self.yol != ":memory:":
                self._bag.execute("PRAGMA journal_mode=WAL")
            self._bag.executescript(SEMA)
            self._bag.commit()

    @contextmanager
    def _islem(self):
        with self._kilit:
            try:
                yield self._bag
                self._bag.commit()
            except Exception:
                self._bag.rollback()
                raise

    @staticmethod
    def _zaman() -> str:
        return simdi().strftime("%Y-%m-%d %H:%M:%S")

    # --- mesaj tekrarını önleme (WhatsApp aynı mesajı birden fazla gönderebilir)
    def ilk_kez_mi(self, mesaj_id: str) -> bool:
        with self._islem() as b:
            cur = b.execute("INSERT OR IGNORE INTO islenen_mesajlar VALUES (?, ?)", (mesaj_id, self._zaman()))
            return cur.rowcount == 1

    # --- müşteriler
    def musteri_guncelle(self, musteri: str, kanal: str, isim: str | None = None) -> None:
        z = self._zaman()
        with self._islem() as b:
            b.execute("""INSERT INTO musteriler (musteri, isim, kanal, ilk_zaman, son_zaman) VALUES (?, ?, ?, ?, ?)
                         ON CONFLICT(musteri) DO UPDATE SET son_zaman=excluded.son_zaman,
                         isim=COALESCE(excluded.isim, musteriler.isim)""", (musteri, isim, kanal, z, z))

    def musteri(self, musteri: str) -> dict | None:
        with self._kilit:
            r = self._bag.execute("SELECT * FROM musteriler WHERE musteri=?", (musteri,)).fetchone()
        return dict(r) if r else None

    def devret(self, musteri: str, neden: str) -> None:
        with self._islem() as b:
            b.execute("UPDATE musteriler SET devredildi=1, devir_nedeni=?, devir_zamani=? WHERE musteri=?",
                      (neden, self._zaman(), musteri))

    def devri_kapat(self, musteri: str) -> None:
        with self._islem() as b:
            b.execute("UPDATE musteriler SET devredildi=0 WHERE musteri=?", (musteri,))

    def devredilenler(self) -> list[dict]:
        with self._kilit:
            return [dict(r) for r in self._bag.execute(
                "SELECT * FROM musteriler WHERE devredildi=1 ORDER BY devir_zamani DESC")]

    def musteri_listesi(self, limit: int = 200) -> list[dict]:
        with self._kilit:
            return [dict(r) for r in self._bag.execute(
                """SELECT m.*, (SELECT COUNT(*) FROM mesajlar WHERE musteri=m.musteri) AS mesaj_sayisi
                   FROM musteriler m ORDER BY son_zaman DESC LIMIT ?""", (limit,))]

    # --- mesajlar
    def mesaj_ekle(self, musteri: str, rol: str, metin: str) -> None:
        with self._islem() as b:
            b.execute("INSERT INTO mesajlar (musteri, rol, metin, zaman) VALUES (?, ?, ?, ?)",
                      (musteri, rol, metin, self._zaman()))

    def gecmis(self, musteri: str, limit: int = 20) -> list[dict]:
        with self._kilit:
            satirlar = self._bag.execute(
                "SELECT rol, metin, zaman FROM mesajlar WHERE musteri=? ORDER BY id DESC LIMIT ?",
                (musteri, limit)).fetchall()
        return [dict(r) for r in reversed(satirlar)]

    def konusmayi_sil(self, musteri: str) -> None:
        with self._islem() as b:
            for tablo in ("mesajlar", "talepler", "musteriler"):
                b.execute(f"DELETE FROM {tablo} WHERE musteri=?", (musteri,))

    # --- talepler
    def talep_ekle(self, musteri: str, **alanlar) -> int:
        with self._islem() as b:
            cur = b.execute(
                "INSERT INTO talepler (musteri, isim, tur, hizmet, tercih, detay, zaman) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (musteri, alanlar.get("isim"), alanlar.get("tur"), alanlar.get("hizmet"),
                 alanlar.get("tercih"), alanlar.get("detay"), self._zaman()))
            return int(cur.lastrowid)

    def talepler(self, durum: str | None = None) -> list[dict]:
        sorgu, p = "SELECT * FROM talepler", ()
        if durum:
            sorgu, p = sorgu + " WHERE durum=?", (durum,)
        with self._kilit:
            return [dict(r) for r in self._bag.execute(sorgu + " ORDER BY id DESC", p)]

    def talep_durumu(self, talep_id: int, durum: str) -> None:
        with self._islem() as b:
            b.execute("UPDATE talepler SET durum=? WHERE id=?", (durum, talep_id))

    # --- kullanım
    def kullanim_ekle(self, giris: int, cikis: int, maliyet: float, istek: int = 1) -> None:
        ay = simdi().strftime("%Y-%m")
        with self._islem() as b:
            b.execute("""INSERT INTO kullanim (ay, istek, giris, cikis, maliyet_usd) VALUES (?, ?, ?, ?, ?)
                         ON CONFLICT(ay) DO UPDATE SET istek=istek+excluded.istek, giris=giris+excluded.giris,
                         cikis=cikis+excluded.cikis, maliyet_usd=maliyet_usd+excluded.maliyet_usd""",
                      (ay, istek, giris, cikis, maliyet))

    def kullanim(self) -> list[dict]:
        with self._kilit:
            return [dict(r) for r in self._bag.execute("SELECT * FROM kullanim ORDER BY ay DESC")]

    def aylik_ozet(self, ay: str) -> dict:
        with self._kilit:
            b = self._bag
            return {
                "konusma": b.execute("SELECT COUNT(DISTINCT musteri) FROM mesajlar WHERE zaman LIKE ?", (ay + "%",)).fetchone()[0],
                "musteri_mesaji": b.execute("SELECT COUNT(*) FROM mesajlar WHERE rol='musteri' AND zaman LIKE ?", (ay + "%",)).fetchone()[0],
                "asistan_cevabi": b.execute("SELECT COUNT(*) FROM mesajlar WHERE rol='asistan' AND zaman LIKE ?", (ay + "%",)).fetchone()[0],
                "talep": b.execute("SELECT COUNT(*) FROM talepler WHERE zaman LIKE ?", (ay + "%",)).fetchone()[0],
            }
