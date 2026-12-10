"""Yerel veritabanı (SQLite). Pilot için yeterli; sunucuda PostgreSQL'e taşınabilir.

Aynı hareket ikinci kez yüklenirse (ör. önce MT942, akşam MT940) anahtar
sayesinde tekrar eklenmez.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

from .model import Bakiye, Hareket

SEMA = """
CREATE TABLE IF NOT EXISTS hareket (
    anahtar TEXT PRIMARY KEY,
    firma TEXT NOT NULL,
    banka TEXT NOT NULL,
    iban TEXT NOT NULL,
    islem_tarihi TEXT NOT NULL,
    valor TEXT,
    tutar TEXT NOT NULL,
    doviz TEXT NOT NULL,
    aciklama TEXT,
    karsi_taraf_ad TEXT,
    karsi_taraf_iban TEXT,
    karsi_taraf_vkn TEXT,
    islem_tipi TEXT,
    banka_ref TEXT,
    islem_sonrasi_bakiye TEXT,
    kategori TEXT,
    kaynak TEXT,
    yuklenme TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_hareket_firma_tarih ON hareket(firma, islem_tarihi);
CREATE TABLE IF NOT EXISTS bakiye (
    firma TEXT NOT NULL,
    banka TEXT NOT NULL,
    iban TEXT NOT NULL,
    tarih TEXT NOT NULL,
    tur TEXT NOT NULL,
    bakiye TEXT NOT NULL,
    doviz TEXT NOT NULL,
    kaynak TEXT,
    PRIMARY KEY (firma, iban, tarih, tur)
);
CREATE TABLE IF NOT EXISTS yukleme (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    firma TEXT, banka TEXT, dosya TEXT, yeni INTEGER, mukerrer INTEGER, uyari TEXT,
    zaman TEXT DEFAULT (datetime('now','localtime'))
);
"""


class Depo:
    def __init__(self, yol: str | Path):
        self.db = sqlite3.connect(str(yol))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SEMA)

    def kapat(self):
        self.db.close()

    def hareket_ekle(self, firma: str, hareketler: list[Hareket]) -> tuple[int, int]:
        yeni = 0
        for h in hareketler:
            cur = self.db.execute(
                """INSERT OR IGNORE INTO hareket (anahtar, firma, banka, iban, islem_tarihi, valor, tutar, doviz,
                   aciklama, karsi_taraf_ad, karsi_taraf_iban, karsi_taraf_vkn, islem_tipi, banka_ref,
                   islem_sonrasi_bakiye, kategori, kaynak) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (h.anahtar(), firma, h.banka, h.iban, h.islem_tarihi.isoformat(),
                 h.valor.isoformat() if h.valor else None, str(h.tutar), h.doviz, h.aciklama,
                 h.karsi_taraf_ad, h.karsi_taraf_iban, h.karsi_taraf_vkn, h.islem_tipi, h.banka_ref,
                 None if h.islem_sonrasi_bakiye is None else str(h.islem_sonrasi_bakiye), h.kategori, h.kaynak),
            )
            yeni += cur.rowcount
        self.db.commit()
        return yeni, len(hareketler) - yeni

    def bakiye_ekle(self, firma: str, bakiyeler: list[Bakiye]) -> None:
        for b in bakiyeler:
            self.db.execute(
                "INSERT OR REPLACE INTO bakiye VALUES (?,?,?,?,?,?,?,?)",
                (firma, b.banka, b.iban, b.tarih.isoformat(), b.tur, str(b.bakiye), b.doviz, b.kaynak),
            )
        self.db.commit()

    def yukleme_kaydet(self, firma, banka, dosya, yeni, mukerrer, uyarilar):
        self.db.execute("INSERT INTO yukleme (firma, banka, dosya, yeni, mukerrer, uyari) VALUES (?,?,?,?,?,?)",
                        (firma, banka, dosya, yeni, mukerrer, "\n".join(uyarilar)))
        self.db.commit()

    # --- okuma ---
    def hareketler(self, firma: str, bas: date, son: date) -> list[Hareket]:
        rows = self.db.execute(
            "SELECT * FROM hareket WHERE firma=? AND islem_tarihi BETWEEN ? AND ? ORDER BY islem_tarihi, rowid",
            (firma, bas.isoformat(), son.isoformat()),
        ).fetchall()
        return [_satir_hareket(r) for r in rows]

    def hesaplar(self, firma: str) -> list[dict]:
        rows = self.db.execute(
            """SELECT banka, iban, doviz FROM hareket WHERE firma=?
               UNION SELECT banka, iban, doviz FROM bakiye WHERE firma=?""", (firma, firma)).fetchall()
        return [dict(r) for r in rows]

    def son_bakiye(self, firma: str, iban: str, tarih: date) -> tuple[Decimal | None, str | None]:
        """Rapor tarihindeki (veya öncesindeki en yakın) kapanış bakiyesi ve tarihi."""
        r = self.db.execute(
            """SELECT bakiye, tarih FROM bakiye WHERE firma=? AND iban=? AND tur='kapanis' AND tarih<=?
               ORDER BY tarih DESC LIMIT 1""", (firma, iban, tarih.isoformat())).fetchone()
        if r:
            return Decimal(r["bakiye"]), r["tarih"]
        return None, None

    def son_yukleme(self, firma: str) -> dict[str, str]:
        rows = self.db.execute(
            "SELECT banka, MAX(zaman) AS zaman FROM yukleme WHERE firma=? GROUP BY banka", (firma,)).fetchall()
        return {r["banka"]: r["zaman"] for r in rows}


def _satir_hareket(r: sqlite3.Row) -> Hareket:
    return Hareket(
        iban=r["iban"], banka=r["banka"], islem_tarihi=date.fromisoformat(r["islem_tarihi"]),
        valor=date.fromisoformat(r["valor"]) if r["valor"] else None, tutar=Decimal(r["tutar"]),
        doviz=r["doviz"], aciklama=r["aciklama"] or "", karsi_taraf_ad=r["karsi_taraf_ad"] or "",
        karsi_taraf_iban=r["karsi_taraf_iban"] or "", karsi_taraf_vkn=r["karsi_taraf_vkn"] or "",
        islem_tipi=r["islem_tipi"] or "", banka_ref=r["banka_ref"] or "",
        islem_sonrasi_bakiye=Decimal(r["islem_sonrasi_bakiye"]) if r["islem_sonrasi_bakiye"] else None,
        kategori=r["kategori"] or "", kaynak=r["kaynak"] or "",
    )
