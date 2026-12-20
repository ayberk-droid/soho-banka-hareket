"""Drive geçiş ortamı ile kapalı sistem (sunucu) ortamının aynı kodla aynı sonucu verdiği."""
import hashlib
import os
import shutil
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from bankahareket import calistirici, ortam
from bankahareket.depo import Depo
from bankahareket.ornek import uret

GUN = date(2026, 12, 10)
KLASOR = "application/vnd.google-apps.folder"
DOSYALAR = {  # Drive'daki Gelen düzeni: banka klasörü -> dosyalar (yükleniş sırasıyla)
    "Garanti BBVA": ["garanti_try_mt942.sta", "garanti_try_mt940.sta"],
    "Akbank": ["akbank_try_mt940.sta", "akbank_usd_mt940.sta"],
    "Ziraat": ["ziraat_try.xlsx"],
    "Halkbank": [],  # boş banka klasörü bağlantı açmaz
}


class SahteDrive:
    """DriveIstemci ile aynı yöntemleri taşıyan bellek içi Drive."""

    def __init__(self):
        self.d: dict[str, dict] = {}
        self.indirilen: list[str] = []
        self.sayac = 0

    def ekle(self, ad, ust=None, veri=None, mime=None):
        self.sayac += 1
        i = f"id{self.sayac}"
        m = {"id": i, "name": ad, "parents": [ust] if ust else [],
             "mimeType": mime or (KLASOR if veri is None else "application/octet-stream"),
             "modifiedTime": f"2026-12-10T{8 + self.sayac % 10:02d}:{self.sayac % 60:02d}:00Z"}
        if veri is not None:
            m["veri"] = veri
            m["md5Checksum"] = hashlib.md5(veri).hexdigest()
        self.d[i] = m
        return i

    def _dis(self, m):
        return {k: v for k, v in m.items() if k != "veri"}

    def bilgi(self, i):
        return self._dis(self.d[i])

    def cocuklar(self, i):
        return [self._dis(m) for m in self.d.values() if i in m["parents"]]

    def bul(self, ust, ad):
        return next((x for x in self.cocuklar(ust) if x["name"] == ad), None)

    def indir(self, f):
        self.indirilen.append(f["name"])
        return self.d[f["id"]]["veri"]

    def klasor(self, ad, ust):
        x = self.bul(ust, ad)
        return x["id"] if x else self.ekle(ad, ust)

    def yaz(self, ust, ad, veri, mime, mevcut=None, hedef_mime=None):
        if mevcut:
            m = self.d[mevcut["id"]]
            m["veri"], m["md5Checksum"] = veri, hashlib.md5(veri).hexdigest()
            return self._dis(m)
        return self.bilgi(self.ekle(ad, ust, veri, hedef_mime or mime))

    def yol(self, *adlar):
        """Kök 'Banka Hareketleri' altından ada göre dosya bul."""
        i = self.kok
        for a in adlar:
            x = self.bul(i, a)
            if x is None:
                return None
            i = x["id"]
        return self.d[i]


def _cfg(gelen_id=None):
    return {
        "ortam": {"tur": "sunucu", "firma": "soho",
                  "drive": {"gelen_klasor": gelen_id or "yok", "google_doc": True}},
        "firmalar": {"soho": {"unvan": "Soho", "esik_tl": 100000, "kurlar_elle": {"USD": 42.5, "EUR": 49.4},
                              "kasa_alt_sinir_tl": 0}},
        "calisma": {"gunler": [1, 2, 3, 4, 5], "baslangic": "08:00", "bitis": "19:30",
                    "gun_sonu_rapor_saati": "18:30"},
    }


@pytest.fixture
def ornek(tmp_path):
    return {p.name: p for p in uret(tmp_path / "ornek", GUN)}


@pytest.fixture
def drive(ornek):
    s = SahteDrive()
    s.kok = s.ekle("Banka Hareketleri")
    s.gelen = s.ekle("Gelen", s.kok)
    for banka, adlar in DOSYALAR.items():
        k = s.ekle(banka, s.gelen)
        for ad in adlar:
            s.ekle(ad, k, ornek[ad].read_bytes())
    return s


def _drive_tur(s, saat, monkeypatch):
    monkeypatch.setenv("BANKAHAREKET_ORTAM", "drive")
    o = ortam.ortam_olustur(_cfg(s.gelen), Path("/yok"), Path("/yok/h.db"), istemci=s)
    assert o.tur == "drive"
    with o.oturum() as (cfg, kok, db):
        assert calistirici.tur(cfg, kok, db, datetime.fromisoformat(f"2026-12-10T{saat}"),
                               kur_cevrimici=False) == 0
        return cfg


def _son_kasa(db_bytes, tmp_path):
    p = tmp_path / "indirilen.db"
    p.write_bytes(db_bytes)
    d = Depo(p)
    k = d.kasa_gecmis("soho", GUN)
    d.kapat()
    return k


def test_drive_turu_ve_kalicilik(drive, tmp_path, monkeypatch):
    cfg = _drive_tur(drive, "10:00", monkeypatch)
    otomatik = {b["banka"] for b in cfg["firmalar"]["soho"]["baglantilar"]}
    assert otomatik == {"Garanti BBVA", "Akbank", "Ziraat"}          # boş Halkbank klasörü eklenmedi
    assert sorted(drive.indirilen) == sorted(a for v in DOSYALAR.values() for a in v)
    # çıktılar Drive'a yazıldı, banka dosyalarına dokunulmadı
    assert drive.yol("Kasa", "kasa.html") is not None
    assert drive.yol("Kasa", "firmalar", "soho", "index.html") is not None
    assert drive.yol("Kasa", "Aktif Kasa")["mimeType"] == "application/vnd.google-apps.document"
    assert drive.yol("Sistem", "hareket.db") is not None
    assert len(drive.cocuklar(drive.yol("Gelen", "Akbank")["id"])) == 2
    k1 = _son_kasa(drive.yol("Sistem", "hareket.db")["veri"], tmp_path)
    assert len(k1) == 1 and k1[0][1] > 0

    # ikinci tur: aynı dosyalar tekrar indirilmez, veritabanı Drive'dan geri gelir
    drive.indirilen.clear()
    _drive_tur(drive, "10:30", monkeypatch)
    assert [a for a in drive.indirilen if a.endswith((".sta", ".xlsx"))] == []
    k2 = _son_kasa(drive.yol("Sistem", "hareket.db")["veri"], tmp_path)
    assert len(k2) == 2 and k2[0][1] == k2[1][1]

    # 18:30 sonrası gün sonu raporu bir kez üretilir ve Drive'a yazılır
    _drive_tur(drive, "18:45", monkeypatch)
    rapor = drive.yol("Kasa", "raporlar", "soho_2026-12-10.html")
    assert rapor is not None
    ilk = rapor["md5Checksum"]
    _drive_tur(drive, "19:15", monkeypatch)
    assert drive.yol("Kasa", "raporlar", "soho_2026-12-10.html")["md5Checksum"] == ilk


def test_drive_ve_sunucu_ayni_sonucu_verir(drive, ornek, tmp_path, monkeypatch):
    _drive_tur(drive, "11:00", monkeypatch)
    drive_kasa = _son_kasa(drive.yol("Sistem", "hareket.db")["veri"], tmp_path)[-1][1]

    # Kapalı sistem: aynı ayar, aynı klasör düzeni, yalnız ortam değişkeni farklı
    monkeypatch.setenv("BANKAHAREKET_ORTAM", "sunucu")
    kok = tmp_path / "sunucu"
    for banka, adlar in DOSYALAR.items():
        (kok / "gelen" / banka).mkdir(parents=True)
        for i, ad in enumerate(adlar):
            hedef = kok / "gelen" / banka / ad
            shutil.copy(ornek[ad], hedef)
            os.utime(hedef, (1_000_000 + i, 1_000_000 + i))
    o = ortam.ortam_olustur(_cfg(drive.gelen), kok, kok / "veri" / "h.db")
    assert o.tur == "sunucu"
    (kok / "veri").mkdir()
    with o.oturum() as (cfg, k, db):
        assert calistirici.tur(cfg, k, db, datetime(2026, 12, 10, 11, 0), kur_cevrimici=False) == 0
    d = Depo(kok / "veri" / "h.db")
    assert d.kasa_gecmis("soho", GUN)[-1][1] == drive_kasa
    d.kapat()
    assert not any((kok / "gelen" / "Akbank").iterdir())               # işlenen dosya arşive taşındı


def test_degisen_drive_dosyasi_yeniden_okunur(drive, ornek, monkeypatch):
    _drive_tur(drive, "09:00", monkeypatch)
    drive.indirilen.clear()
    f = drive.yol("Gelen", "Ziraat", "ziraat_try.xlsx")
    f["veri"] = f["veri"] + b""  # aynı içerik: tekrar indirilmez
    _drive_tur(drive, "09:30", monkeypatch)
    assert "ziraat_try.xlsx" not in drive.indirilen
    f["md5Checksum"] = "yeni-surum"  # dosya Drive'da değiştirildi
    _drive_tur(drive, "10:00", monkeypatch)
    assert "ziraat_try.xlsx" in drive.indirilen


def test_bozuk_dosya_digerlerini_durdurmaz(drive, monkeypatch, tmp_path):
    drive.ekle("bozuk.xlsx", drive.yol("Gelen", "Akbank")["id"], b"excel degil")
    monkeypatch.setenv("BANKAHAREKET_ORTAM", "drive")
    o = ortam.ortam_olustur(_cfg(drive.gelen), Path("/yok"), Path("/yok/h.db"), istemci=drive)
    with o.oturum() as (cfg, kok, db):
        calistirici.tur(cfg, kok, db, datetime(2026, 12, 10, 9, 0), kur_cevrimici=False)
        d = Depo(db)
        assert {h.banka for h in d.hareketler("soho", date(2026, 11, 1), GUN)} >= {"Akbank"}
        d.kapat()
        assert list((kok / "hatali").rglob("*bozuk.xlsx"))
    assert any("bozuk.xlsx okunamadı" in (f.get("veri") or b"").decode("utf-8", "ignore")
               for f in drive.d.values() if f["name"].endswith(".log"))
    # bozuk dosya da işlendi sayılır: aynı sürüm her turda tekrar uyarı üretmez
    (tmp_path / "x.db").write_bytes(drive.yol("Sistem", "hareket.db")["veri"])
    con = sqlite3.connect(tmp_path / "x.db")
    assert ("bozuk.xlsx",) in con.execute("SELECT ad FROM drive_dosya").fetchall()
    con.close()


def test_ortam_secimi(monkeypatch):
    monkeypatch.delenv("BANKAHAREKET_ORTAM", raising=False)
    assert ortam.ortam_turu({}) == "sunucu"
    assert ortam.ortam_turu({"ortam": {"tur": "drive"}}) == "drive"
    monkeypatch.setenv("BANKAHAREKET_ORTAM", "sunucu")
    assert ortam.ortam_turu({"ortam": {"tur": "drive"}}) == "sunucu"
    monkeypatch.setenv("BANKAHAREKET_ORTAM", "bulut")
    with pytest.raises(ValueError):
        ortam.ortam_turu({})


def test_otomatik_baglanti_tanimliyi_ezmez():
    cfg = _cfg()
    cfg["firmalar"]["soho"]["baglantilar"] = [{"id": "soho-ziraat", "banka": "Ziraat", "tur": "klasor",
                                               "klasor_adi": "Ziraat", "iban": "TR1"}]
    yeni = ortam.baglantilari_tamamla(cfg, ["Ziraat", "Türkiye Finans"])
    b = yeni["firmalar"]["soho"]["baglantilar"]
    assert [x["id"] for x in b] == ["soho-ziraat", "soho-turkiye-finans"]
    assert "baglantilar" not in cfg["firmalar"]["soho"] or len(cfg["firmalar"]["soho"]["baglantilar"]) == 1


def test_kapali_sisteme_aktarim(drive, tmp_path, monkeypatch):
    _drive_tur(drive, "10:00", monkeypatch)
    kok = tmp_path / "sunucu"
    s = ortam.drive_aktar(_cfg(drive.gelen), kok, kok / "veri" / "hareket.db", istemci=drive)
    assert s == {"veritabani": True, "dosya": 5}
    d = Depo(kok / "veri" / "hareket.db")
    assert d.kasa_gecmis("soho", GUN)[-1][1] > Decimal(0)
    d.kapat()
    with pytest.raises(FileExistsError):
        ortam.drive_aktar(_cfg(drive.gelen), kok, kok / "veri" / "hareket.db", istemci=drive)


class _Yanit:
    def __init__(self, kod, j=None, icerik=b""):
        self.status_code, self._j, self.content = kod, j, icerik

    def json(self):
        if self._j is None:
            raise ValueError
        return self._j


class _Oturum:
    def __init__(self, yanitlar):
        self.yanitlar, self.istekler = list(yanitlar), []

    def request(self, yontem, url, **kw):
        self.istekler.append((yontem, url, kw))
        return self.yanitlar.pop(0)


def test_drive_istemcisi_istekleri():
    from bankahareket.drive import DriveHatasi, DriveIstemci, TABLO, XLSX

    o = _Oturum([
        _Yanit(200, {"files": [{"id": "a"}], "nextPageToken": "s2"}),
        _Yanit(200, {"files": [{"id": "b"}]}),
        _Yanit(200, icerik=b"xlsx"),
        _Yanit(200, {"id": "yeni"}),
        _Yanit(404, {"error": {"message": "File not found"}}),
    ])
    d = DriveIstemci({}, oturum=o)
    assert [x["id"] for x in d.cocuklar("k'1")] == ["a", "b"]
    assert "'k\\'1' in parents" in o.istekler[0][2]["params"]["q"]
    assert o.istekler[1][2]["params"]["pageToken"] == "s2"
    assert d.indir({"id": "t", "mimeType": TABLO}) == b"xlsx"
    assert o.istekler[2][1].endswith("/files/t/export") and o.istekler[2][2]["params"]["mimeType"] == XLSX
    d.yaz("ust", "kasa.html", b"<html>", "text/html", hedef_mime="application/vnd.google-apps.document")
    y, url, kw = o.istekler[3]
    assert y == "POST" and "upload" in url and kw["params"]["uploadType"] == "multipart"
    assert b'"parents": ["ust"]' in kw["data"] and b"<html>" in kw["data"]
    with pytest.raises(DriveHatasi, match="404: File not found"):
        d.bilgi("yok")


def test_drive_kimligi_yoksa_acik_hata(monkeypatch, tmp_path):
    from bankahareket.drive import DriveHatasi, kimlik_bilgisi

    monkeypatch.delenv("GDRIVE_KIMLIK", raising=False)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.delenv("BANKAHAREKET_SIRLAR", raising=False)
    with pytest.raises(DriveHatasi, match="GDRIVE_KIMLIK"):
        kimlik_bilgisi({})
    monkeypatch.setenv("GDRIVE_KIMLIK", '{"type": "authorized_user"}')
    assert kimlik_bilgisi({})["type"] == "authorized_user"
