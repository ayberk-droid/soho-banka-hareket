"""Yerel veritabanı (SQLite). Pilot için yeterli; sunucuda PostgreSQL'e taşınabilir.

Aynı hareket ikinci kez yüklenirse (ör. önce MT942, akşam MT940) anahtar
sayesinde tekrar eklenmez.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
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
CREATE TABLE IF NOT EXISTS anlik_bakiye (
    firma TEXT NOT NULL, banka TEXT NOT NULL, iban TEXT NOT NULL, zaman TEXT NOT NULL,
    bakiye TEXT NOT NULL, doviz TEXT NOT NULL, kaynak TEXT,
    PRIMARY KEY (firma, iban, zaman)
);
CREATE TABLE IF NOT EXISTS kasa_anlik (
    firma TEXT NOT NULL, zaman TEXT NOT NULL, toplam_tl TEXT NOT NULL, detay TEXT NOT NULL,
    PRIMARY KEY (firma, zaman)
);
CREATE TABLE IF NOT EXISTS baglanti_durum (
    id TEXT PRIMARY KEY, firma TEXT, banka TEXT, son_deneme TEXT, son_basari TEXT,
    ardisik_hata INTEGER DEFAULT 0, son_hata TEXT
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
            if b.tur == "anlik":
                self.db.execute("INSERT OR REPLACE INTO anlik_bakiye VALUES (?,?,?,?,?,?,?)",
                                (firma, b.banka, b.iban, (b.zaman or datetime.now()).isoformat(timespec="seconds"),
                                 str(b.bakiye), b.doviz, b.kaynak))
                continue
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

    def son_anlik(self, firma: str, iban: str, gun: date) -> tuple[Decimal | None, str | None]:
        r = self.db.execute(
            """SELECT bakiye, zaman FROM anlik_bakiye WHERE firma=? AND iban=? AND zaman LIKE ?
               ORDER BY zaman DESC LIMIT 1""", (firma, iban, gun.isoformat() + "%")).fetchone()
        return (Decimal(r["bakiye"]), r["zaman"]) if r else (None, None)

    def son_kapanis_once(self, firma: str, iban: str, gun: date) -> tuple[Decimal | None, str | None]:
        """Verilen günden ÖNCEKİ en yakın kapanış bakiyesi."""
        r = self.db.execute(
            """SELECT bakiye, tarih FROM bakiye WHERE firma=? AND iban=? AND tur='kapanis' AND tarih<?
               ORDER BY tarih DESC LIMIT 1""", (firma, iban, gun.isoformat())).fetchone()
        return (Decimal(r["bakiye"]), r["tarih"]) if r else (None, None)

    def hareket_toplami(self, firma: str, iban: str, sonra: str, kadar: date) -> Decimal:
        rows = self.db.execute(
            "SELECT tutar FROM hareket WHERE firma=? AND iban=? AND islem_tarihi>? AND islem_tarihi<=?",
            (firma, iban, sonra, kadar.isoformat())).fetchall()
        return sum((Decimal(r["tutar"]) for r in rows), Decimal(0))

    def kasa_kaydet(self, firma: str, zaman: datetime, toplam_tl: Decimal, detay: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO kasa_anlik VALUES (?,?,?,?)",
                        (firma, zaman.isoformat(timespec="seconds"), str(toplam_tl), detay))
        self.db.commit()

    def kasa_gecmis(self, firma: str, gun: date) -> list[tuple[str, Decimal]]:
        rows = self.db.execute("SELECT zaman, toplam_tl FROM kasa_anlik WHERE firma=? AND zaman LIKE ? ORDER BY zaman",
                               (firma, gun.isoformat() + "%")).fetchall()
        return [(r["zaman"], Decimal(r["toplam_tl"])) for r in rows]

    def durum_al(self, bid: str) -> dict | None:
        r = self.db.execute("SELECT * FROM baglanti_durum WHERE id=?", (bid,)).fetchone()
        return dict(r) if r else None

    def durum_kaydet(self, bid: str, firma: str, banka: str, zaman: datetime, hata: str | None) -> int:
        onceki = self.durum_al(bid) or {"ardisik_hata": 0, "son_basari": None}
        z = zaman.isoformat(timespec="seconds")
        if hata:
            ardisik = (onceki["ardisik_hata"] or 0) + 1
            self.db.execute("INSERT OR REPLACE INTO baglanti_durum VALUES (?,?,?,?,?,?,?)",
                            (bid, firma, banka, z, onceki["son_basari"], ardisik, hata[:500]))
        else:
            ardisik = 0
            self.db.execute("INSERT OR REPLACE INTO baglanti_durum VALUES (?,?,?,?,?,?,?)",
                            (bid, firma, banka, z, z, 0, None))
        self.db.commit()
        return ardisik

    def tum_durumlar(self, firma: str) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM baglanti_durum WHERE firma=? ORDER BY banka", (firma,))]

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
