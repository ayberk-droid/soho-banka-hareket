"""Yarım saatlik tur, aktif kasa ve güvenlik yardımcıları."""
import os
from datetime import date, datetime
from decimal import Decimal

import pytest

from bankahareket import calistirici, kasa, kimlik
from bankahareket.depo import Depo
from bankahareket.model import Bakiye, Hareket
from bankahareket.ornek import uret

KUR = {"TRY": Decimal(1), "USD": Decimal("42.50")}


def _cfg(tmp_path, ek_baglanti=None):
    baglantilar = [
        {"id": "sim", "banka": "Deneme Bankası", "tur": "simulator", "iban": "TR990001000000000000000001",
         "acilis_bakiye": 500000, "baslangic": "2026-12-01"},
        {"id": "garanti-dosya", "banka": "Garanti BBVA", "tur": "klasor"},
    ] + (ek_baglanti or [])
    return {
        "firmalar": {"soho": {"unvan": "Soho", "esik_tl": 100000, "kurlar_elle": {"USD": 42.5},
                              "baglantilar": baglantilar, "kasa_alt_sinir_tl": 0}},
        "calisma": {"gunler": [1, 2, 3, 4, 5], "baslangic": "08:00", "bitis": "19:30",
                    "uyari_ardisik_hata": 2, "gun_sonu_rapor_saati": "18:30"},
    }


def test_aktif_bakiye_kapanis_arti_hareket(tmp_path):
    d = Depo(tmp_path / "t.db")
    iban = "TR11"
    d.bakiye_ekle("f", [Bakiye(iban, "B", date(2026, 12, 9), Decimal("1000"), "TRY", "kapanis")])
    d.hareket_ekle("f", [Hareket(iban, "B", date(2026, 12, 10), Decimal("250"), banka_ref="r1"),
                         Hareket(iban, "B", date(2026, 12, 10), Decimal("-100"), banka_ref="r2")])
    ab = kasa.hesap_aktif_bakiye(d, "f", iban, datetime(2026, 12, 10, 11, 0))
    assert ab["bakiye"] == Decimal("1150")
    # banka anlık bakiye bildirirse o esas alınır
    d.bakiye_ekle("f", [Bakiye(iban, "B", date(2026, 12, 10), Decimal("1175"), "TRY", "anlik",
                               zaman=datetime(2026, 12, 10, 10, 55))])
    assert kasa.hesap_aktif_bakiye(d, "f", iban, datetime(2026, 12, 10, 11, 0))["bakiye"] == Decimal("1175")
    # gün sonu kapanışı gelince o esas alınır (anlık yoksa)
    d2 = Depo(tmp_path / "t2.db")
    d2.bakiye_ekle("f", [Bakiye(iban, "B", date(2026, 12, 10), Decimal("1150"), "TRY", "kapanis")])
    assert kasa.hesap_aktif_bakiye(d2, "f", iban, datetime(2026, 12, 10, 19, 0))["dayanak"].startswith("bugünün")


def test_turlar_gun_boyu(tmp_path):
    kok = tmp_path
    veri = uret(tmp_path / "ornek", date(2026, 12, 10))
    gelen = kok / "gelen" / "garanti-dosya"
    gelen.mkdir(parents=True)
    (gelen / "g.sta").write_bytes([p for p in veri if p.name == "garanti_try_mt940.sta"][0].read_bytes())
    cfg = _cfg(tmp_path)
    db = kok / "veri" / "h.db"
    toplamlar = []
    for saat in ["08:30", "11:00", "14:30", "18:45"]:
        assert calistirici.tur(cfg, kok, db, datetime.fromisoformat(f"2026-12-10T{saat}"), kur_cevrimici=False) == 0
        d = Depo(db)
        toplamlar.append(d.kasa_gecmis("soho", date(2026, 12, 10))[-1][1])
        d.kapat()
    assert len(set(toplamlar)) > 1                      # gün içinde kasa değişti
    assert not any(gelen.iterdir())                      # dosya işlenip arşive taşındı
    assert (kok / "yayin" / "kasa.html").exists()
    assert (kok / "raporlar" / "soho_2026-12-10.html").exists()   # 18:30 sonrası gün sonu raporu
    # simülatörün aynı gün tekrar verdiği hareketler mükerrer sayılmadı
    d = Depo(db)
    sim = [h for h in d.hareketler("soho", date(2026, 12, 10), date(2026, 12, 10)) if h.banka == "Deneme Bankası"]
    assert len(sim) == len({h.banka_ref for h in sim})


def test_mesai_disi_ve_kilit(tmp_path):
    cfg = _cfg(tmp_path)
    assert calistirici.tur(cfg, tmp_path, tmp_path / "h.db", datetime(2026, 12, 12, 10, 0)) == 0  # Cumartesi
    assert not (tmp_path / "yayin" / "kasa.html").exists()
    with calistirici.kilit(tmp_path / "veri" / "tur.kilit") as ilk:
        assert ilk
        with calistirici.kilit(tmp_path / "veri" / "tur.kilit") as ikinci:
            assert not ikinci


def test_bozuk_baglanti_digerlerini_durdurmaz_ve_uyarir(tmp_path):
    cfg = _cfg(tmp_path, [{"id": "ws", "banka": "X Bank", "tur": "webservis", "servis": "yok"}])
    db = tmp_path / "h.db"
    for saat in ["09:00", "09:30"]:
        hata = calistirici.tur(cfg, tmp_path, db, datetime.fromisoformat(f"2026-12-10T{saat}"), kur_cevrimici=False)
        assert hata == 1
    d = Depo(db)
    durum = {x["id"]: x for x in d.tum_durumlar("soho")}
    assert durum["ws"]["ardisik_hata"] == 2 and durum["sim"]["ardisik_hata"] == 0
    uyari = (tmp_path / "uyarilar").glob("*.log")
    assert any("2 turdur çalışmıyor" in p.read_text() for p in uyari)


def test_kimlik_izinleri(tmp_path, monkeypatch):
    sir = tmp_path / "sirlar"
    sir.mkdir(mode=0o700)
    (sir / "a.sifre").write_text("gizli\n")
    os.chmod(sir / "a.sifre", 0o600)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setenv("BANKAHAREKET_SIRLAR", str(sir))
    assert kimlik.oku("a.sifre") == "gizli"
    assert "gizli" not in repr(kimlik.Gizli("gizli")) and "gizli" not in f"{kimlik.Gizli('gizli')}"
    os.chmod(sir / "a.sifre", 0o644)
    with pytest.raises(kimlik.KimlikHatasi):
        kimlik.oku("a.sifre")
    with pytest.raises(kimlik.KimlikHatasi):
        kimlik.oku("../a.sifre")


def test_webservis_izinli_adres_disina_cikmaz():
    from bankahareket.kaynaklar.webservis import GuvenliIstemci

    c = GuvenliIstemci({"id": "x", "izinli_adresler": ["api.banka.com.tr"]})
    with pytest.raises(PermissionError):
        c.gonder("https://baska.site/", None, {})
    with pytest.raises(PermissionError):
        c.gonder("http://api.banka.com.tr/", None, {})


def test_eposta_yalniz_izinli_bankadan_ek_alir():
    from email.message import EmailMessage

    from bankahareket.kaynaklar.eposta import ekleri_ayikla

    m = EmailMessage()
    m["From"] = "Ziraat Ekstre <ekstre@ziraatbank.com.tr>"
    m.set_content("ekstre")
    m.add_attachment(b":20:X\n:25:TR1\n", maintype="text", subtype="plain", filename="../../etc/ekstre.sta")
    m.add_attachment(b"MZ", maintype="application", subtype="octet-stream", filename="zararli.exe")
    ekler = ekleri_ayikla(m, ["ziraatbank.com.tr"])
    assert [a for a, _ in ekler] == ["ekstre.sta"]
    m.replace_header("From", "sahte@ziraatbank.com.tr.saldirgan.com")
    assert ekleri_ayikla(m, ["ziraatbank.com.tr"]) == []
