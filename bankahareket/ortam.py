"""Çalışma ortamı: aynı kod ve aynı ayar dosyası, iki yer.

    sunucu  Kapalı sistem (mini bilgisayar / özel sunucu). Gelen klasörü, veritabanı,
            raporlar ve kasa sayfası sunucunun diskinde kalıcıdır. Varsayılan.
    drive   Geçiş dönemi. Gelen dosyalar, veritabanı ve çıktılar Google Drive'da durur;
            her tur geçici bir klasörde çalışır:
              1. Drive'dan veritabanını ve Gelen'deki yeni dosyaları indir,
              2. sunucudakiyle aynı turu çalıştır,
              3. veritabanını, kasa sayfasını, raporları ve uyarıları Drive'a geri yaz.
            Drive'daki banka dosyalarına dokunulmaz (taşınmaz, silinmez).

Seçim: `BANKAHAREKET_ORTAM` ortam değişkeni, yoksa ayar dosyasındaki `[ortam] tur`.
Sunucu servisi `sunucu`, GitHub Actions görevi `drive` verir; böylece aynı ayar
dosyası iki yerde de değiştirilmeden çalışır.

Gelen klasörünün düzeni iki ortamda aynıdır: her banka için bir alt klasör
(ör. `Gelen/Garanti BBVA/`). Ayarda tanımlı olmayan, içinde dosya bulunan her alt
klasör `[ortam] firma` firmasının `klasor` bağlantısı olarak kendiliğinden eklenir.
"""
from __future__ import annotations

import copy
import hashlib
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterator

from .kaynaklar.klasor import UZANTILAR

TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def ortam_turu(cfg: dict) -> str:
    tur = os.environ.get("BANKAHAREKET_ORTAM") or cfg.get("ortam", {}).get("tur", "sunucu")
    if tur not in ("sunucu", "drive"):
        raise ValueError(f"bilinmeyen ortam {tur!r} (sunucu veya drive)")
    return tur


def kisa_ad(ad: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", ad.translate(TR).lower()).strip("-") or "banka"


def klasor_adi(baglanti: dict) -> str:
    """Bağlantının Gelen altındaki klasör adı (iki ortamda da aynı)."""
    return baglanti.get("klasor_adi") or baglanti["id"]


def baglantilari_tamamla(cfg: dict, alt_klasorler: list[str]) -> dict:
    """Ayarda karşılığı olmayan banka klasörlerini otomatik `klasor` bağlantısı yapar."""
    cfg = copy.deepcopy(cfg)
    firma = cfg.get("ortam", {}).get("firma")
    firmalar = cfg.get("firmalar", {})
    tanimli = {klasor_adi(b) for f in firmalar.values() for b in f.get("baglantilar", []) if b.get("tur") == "klasor"}
    if not firma or firma not in firmalar:
        return cfg
    liste = firmalar[firma].setdefault("baglantilar", [])
    idler = {b["id"] for f in firmalar.values() for b in f.get("baglantilar", [])}
    for ad in sorted(alt_klasorler):
        if ad in tanimli:
            continue
        bid = f"{firma}-{kisa_ad(ad)}"
        while bid in idler:
            bid += "-x"
        idler.add(bid)
        liste.append({"id": bid, "banka": ad, "tur": "klasor", "klasor_adi": ad, "otomatik": True})
    return cfg


def _dosyali_alt_klasorler(gelen: Path) -> list[str]:
    if not gelen.is_dir():
        return []
    return [d.name for d in gelen.iterdir()
            if d.is_dir() and not d.name.startswith(".")
            and any(p.is_file() and p.suffix.lower() in UZANTILAR for p in d.iterdir())]


def ortam_olustur(cfg: dict, kok: Path, db: Path, istemci=None):
    if ortam_turu(cfg) == "drive":
        return DriveOrtam(cfg, istemci)
    return SunucuOrtam(cfg, kok, db)


class SunucuOrtam:
    tur = "sunucu"

    def __init__(self, cfg: dict, kok: Path, db: Path):
        self.cfg, self.kok, self.db = cfg, kok, db

    @contextmanager
    def oturum(self) -> Iterator[tuple[dict, Path, Path]]:
        yield baglantilari_tamamla(self.cfg, _dosyali_alt_klasorler(self.kok / "gelen")), self.kok, self.db


# ---------------------------------------------------------------- Google Drive
DRIVE_TABLO = """CREATE TABLE IF NOT EXISTS drive_dosya (
    dosya_id TEXT NOT NULL, surum TEXT NOT NULL, baglanti TEXT, ad TEXT,
    zaman TEXT DEFAULT (datetime('now','localtime')), PRIMARY KEY (dosya_id, surum))"""
DB_ADI = "hareket.db"
CIKTI_KLASORLERI = {"yayin": "", "raporlar": "raporlar", "uyarilar": "uyarilar"}


def _log(mesaj: str) -> None:
    from .calistirici import log
    log(mesaj)


def _surum(d: dict) -> str:
    return d.get("md5Checksum") or d.get("modifiedTime") or "0"


def _guvenli_dosya_adi(ad: str) -> str:
    return re.sub(r"[^\w.\- ]+", "_", ad).strip(". ") or "dosya"


class DriveOrtam:
    tur = "drive"

    def __init__(self, cfg: dict, istemci=None):
        self.cfg = cfg
        self.ayar = cfg.get("ortam", {}).get("drive", {})
        if not self.ayar.get("gelen_klasor"):
            raise ValueError("[ortam.drive] gelen_klasor (Drive klasör kimliği) tanımlı değil")
        if istemci is None:
            from .drive import DriveIstemci, kimlik_bilgisi
            istemci = DriveIstemci(kimlik_bilgisi(self.ayar))
        self.d = istemci
        self._klasor_onbellek: dict[tuple[str, str], str] = {}

    # --- Drive'daki klasörler ---
    def _alt_klasor(self, ad: str, ust: str) -> str:
        k = (ust, ad)
        if k not in self._klasor_onbellek:
            self._klasor_onbellek[k] = self.d.klasor(ad, ust)
        return self._klasor_onbellek[k]

    def klasorler(self) -> tuple[str, str, str]:
        """(gelen, çıktı, sistem) klasör kimlikleri. Çıktı ve sistem verilmezse Gelen'in yanında açılır."""
        gelen = self.ayar["gelen_klasor"]
        cikti, sistem = self.ayar.get("cikti_klasor"), self.ayar.get("sistem_klasor")
        if not (cikti and sistem):
            ustler = self.d.bilgi(gelen).get("parents") or []
            if not ustler:
                raise ValueError("Gelen klasörünün üst klasörü okunamadı; cikti_klasor ve sistem_klasor verin")
            cikti = cikti or self._alt_klasor(self.ayar.get("cikti_klasor_adi", "Kasa"), ustler[0])
            sistem = sistem or self._alt_klasor(self.ayar.get("sistem_klasor_adi", "Sistem"), ustler[0])
        return gelen, cikti, sistem

    # --- tur ---
    @contextmanager
    def oturum(self) -> Iterator[tuple[dict, Path, Path]]:
        gelen_id, cikti_id, sistem_id = self.klasorler()
        with tempfile.TemporaryDirectory(prefix="bankahareket-") as t:
            kok = Path(t)
            os.chmod(kok, 0o700)
            db = kok / "veri" / DB_ADI
            db.parent.mkdir(mode=0o700)
            db_dosyasi = self._db_indir(sistem_id, db)
            banka_klasorleri = self._gelen_listele(gelen_id)
            cfg = baglantilari_tamamla(self.cfg, [ad for ad, (_, dosyalar) in banka_klasorleri.items() if dosyalar])
            bekleyen = self._gelen_indir(cfg, banka_klasorleri, kok, db)
            self._bugunku_ciktilari_indir(cikti_id, kok)
            try:
                yield cfg, kok, db
            finally:
                # önce veritabanı: çıktı yükleme yarıda kalsa da turun kaydı korunur
                self._islenenleri_isaretle(db, bekleyen)
                self._db_yukle(sistem_id, db, db_dosyasi)
                self._ciktilari_yukle(cikti_id, kok)

    def _db_indir(self, sistem_id: str, db: Path) -> dict | None:
        mevcut = self.d.bul(sistem_id, DB_ADI)
        if mevcut:
            db.write_bytes(self.d.indir(mevcut))
        con = sqlite3.connect(db)
        con.execute(DRIVE_TABLO)
        con.commit()
        con.close()
        db.chmod(0o600)
        return mevcut

    def _db_yukle(self, sistem_id: str, db: Path, mevcut: dict | None) -> None:
        self.d.yaz(sistem_id, DB_ADI, db.read_bytes(), "application/x-sqlite3", mevcut)

    def _gelen_listele(self, gelen_id: str) -> dict[str, tuple[str, list[dict]]]:
        """{banka klasörü adı: (klasör id, [işlenebilir dosyalar])}"""
        sonuc = {}
        for x in self.d.cocuklar(gelen_id):
            if x.get("mimeType") != "application/vnd.google-apps.folder":
                _log(f"Gelen kökünde banka klasörü dışında dosya var, işlenmedi: {x.get('name')}")
                continue
            dosyalar = [f for f in self.d.cocuklar(x["id"]) if _islenebilir(f)]
            sonuc[x["name"]] = (x["id"], dosyalar)
        return sonuc

    def _gelen_indir(self, cfg: dict, banka_klasorleri: dict, kok: Path, db: Path) -> list[tuple]:
        con = sqlite3.connect(db)
        islenmis = {(r[0], r[1]) for r in con.execute("SELECT dosya_id, surum FROM drive_dosya")}
        con.close()
        bekleyen = []
        for fa in cfg.get("firmalar", {}).values():
            for b in fa.get("baglantilar", []):
                if b.get("tur") != "klasor" or klasor_adi(b) not in banka_klasorleri:
                    continue
                hedef_klasor = kok / "gelen" / klasor_adi(b)
                hedef_klasor.mkdir(parents=True, exist_ok=True, mode=0o700)
                for f in banka_klasorleri[klasor_adi(b)][1]:
                    s = _surum(f)
                    if (f["id"], s) in islenmis:
                        continue
                    ad = _guvenli_dosya_adi(f["name"])
                    if f.get("mimeType") == "application/vnd.google-apps.spreadsheet":
                        ad += ".xlsx"
                    yol = hedef_klasor / f"{hashlib.sha1(f['id'].encode()).hexdigest()[:6]}_{ad}"
                    yol.write_bytes(self.d.indir(f))
                    yol.chmod(0o600)
                    if f.get("modifiedTime"):  # Drive'daki sıra korunsun (ör. MT942 sonra MT940)
                        z = datetime.fromisoformat(f["modifiedTime"].replace("Z", "+00:00")).timestamp()
                        os.utime(yol, (z, z))
                    bekleyen.append((f["id"], s, b["id"], f["name"], yol))
        if bekleyen:
            _log(f"Drive: {len(bekleyen)} yeni dosya indirildi")
        return bekleyen

    def _islenenleri_isaretle(self, db: Path, bekleyen: list[tuple]) -> None:
        """Gelen klasöründen arşive/hatalıya taşınmış (yani işlenmiş) dosyaları bir daha indirmemek için kaydeder."""
        con = sqlite3.connect(db)
        for dosya_id, surum, bid, ad, yol in bekleyen:
            if not yol.exists():
                con.execute("INSERT OR IGNORE INTO drive_dosya (dosya_id, surum, baglanti, ad) VALUES (?,?,?,?)",
                            (dosya_id, surum, bid, ad))
        con.commit()
        con.close()

    def _bugunku_ciktilari_indir(self, cikti_id: str, kok: Path) -> None:
        """Bugünün uyarı günlüğü ve raporları yerelde de olsun: uyarılar üzerine eklenir, rapor bir kez üretilir."""
        bugun = date.today()
        isaretler = (bugun.isoformat(), bugun.strftime("%Y%m%d"))
        for yerel, uzak in (("raporlar", "raporlar"), ("uyarilar", "uyarilar")):
            k = self.d.bul(cikti_id, uzak)
            if not k:
                continue
            for f in self.d.cocuklar(k["id"]):
                if any(i in f["name"] for i in isaretler) and f.get("mimeType") != "application/vnd.google-apps.folder":
                    hedef = kok / yerel / _guvenli_dosya_adi(f["name"])
                    hedef.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    hedef.write_bytes(self.d.indir(f))

    def _ciktilari_yukle(self, cikti_id: str, kok: Path) -> None:
        yuklenen = 0
        for yerel, uzak in CIKTI_KLASORLERI.items():
            taban = kok / yerel
            if not taban.is_dir():
                continue
            for dosya in sorted(p for p in taban.rglob("*") if p.is_file() and p.suffix != ".tmp"):
                parcalar = ([uzak] if uzak else []) + list(dosya.relative_to(taban).parent.parts)
                ust = cikti_id
                for p in parcalar:
                    ust = self._alt_klasor(p, ust)
                veri = dosya.read_bytes()
                mevcut = self.d.bul(ust, dosya.name)
                if mevcut and mevcut.get("md5Checksum") == hashlib.md5(veri).hexdigest():
                    continue
                self.d.yaz(ust, dosya.name, veri, _mime(dosya), mevcut)
                yuklenen += 1
        kasa = kok / "yayin" / "kasa.html"
        if kasa.exists() and self.ayar.get("google_doc", True):
            # Drive ve telefonda açılabilsin diye kasa sayfasının Google Dokümanlar kopyası
            ad = self.ayar.get("google_doc_adi", "Aktif Kasa")
            try:
                self.d.yaz(cikti_id, ad, kasa.read_bytes(), "text/html", self.d.bul(cikti_id, ad),
                           hedef_mime="application/vnd.google-apps.document")
            except Exception as e:  # doküman kopyası olmasa da tur başarılıdır
                _log(f"Drive: '{ad}' dokümanı güncellenemedi ({type(e).__name__})")
        _log(f"Drive: {yuklenen} çıktı dosyası güncellendi")


def _islenebilir(f: dict) -> bool:
    if f.get("mimeType") == "application/vnd.google-apps.spreadsheet":
        return True
    return Path(f.get("name", "")).suffix.lower() in UZANTILAR


def _mime(p: Path) -> str:
    return {".html": "text/html", ".json": "application/json", ".log": "text/plain"}.get(p.suffix, "application/octet-stream")


# ---------------------------------------------------------------- kapalı sisteme aktarım
def drive_aktar(cfg: dict, kok: Path, db: Path, istemci=None) -> dict:
    """Drive'daki birikmiş veriyi kapalı sisteme bir kez taşır.

    Veritabanı `db` yoluna, Gelen'deki tüm banka dosyaları `arsiv/drive-aktarim/<banka>/`
    altına (işlenmiş olarak) indirilir. Drive'daki dosyalara dokunulmaz; silme işi elle yapılır."""
    o = DriveOrtam(cfg, istemci)
    gelen_id, _, sistem_id = o.klasorler()
    if db.exists():
        raise FileExistsError(f"{db} zaten var; üzerine yazılmaz. Önce yedekleyip kaldırın.")
    db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    mevcut = o.d.bul(sistem_id, DB_ADI)
    if mevcut:
        db.write_bytes(o.d.indir(mevcut))
        db.chmod(0o600)
    sayi = 0
    for ad, (_, dosyalar) in o._gelen_listele(gelen_id).items():
        hedef = kok / "arsiv" / "drive-aktarim" / _guvenli_dosya_adi(ad)
        hedef.mkdir(parents=True, exist_ok=True, mode=0o700)
        for f in dosyalar:
            p = hedef / _guvenli_dosya_adi(f["name"] + (".xlsx" if f.get("mimeType", "").endswith("spreadsheet") else ""))
            p.write_bytes(o.d.indir(f))
            p.chmod(0o600)
            sayi += 1
    return {"veritabani": bool(mevcut), "dosya": sayi}
