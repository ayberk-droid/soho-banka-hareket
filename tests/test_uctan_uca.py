"""Örnek veriyi üretip yükleyerek tüm akışı sınar."""
from datetime import date
from decimal import Decimal

from bankahareket import analiz, rapor
from bankahareket.depo import Depo
from bankahareket.kategori import Siniflandirici
from bankahareket.okuyucular import oku
from bankahareket.ornek import uret

GUN = date(2026, 12, 10)
KUR = {"TRY": Decimal(1), "USD": Decimal("42.50"), "EUR": Decimal("49.40")}


def _kur(tmp_path):
    dosyalar = {p.name: p for p in uret(tmp_path / "veri", GUN)}
    depo = Depo(tmp_path / "t.db")
    s = Siniflandirici()
    sonuc = {}
    for ad, banka in [("garanti_try_mt942.sta", "Garanti BBVA"), ("garanti_try_mt940.sta", "Garanti BBVA"),
                      ("akbank_try_mt940.sta", "Akbank"), ("akbank_usd_mt940.sta", "Akbank"),
                      ("ziraat_try.xlsx", "Ziraat")]:
        e = oku(dosyalar[ad], banka)
        assert not e.uyarilar, e.uyarilar
        s.uygula(e.hareketler)
        sonuc[ad] = depo.hareket_ekle("soho", e.hareketler)
        depo.bakiye_ekle("soho", e.bakiyeler)
    return depo, sonuc


def test_mukerrer_engellenir(tmp_path):
    depo, sonuc = _kur(tmp_path)
    assert sonuc["garanti_try_mt942.sta"] == (3, 0)
    assert sonuc["garanti_try_mt940.sta"][1] == 3  # MT942'den gelen 3 hareket tekrar eklenmedi
    # aynı dosya ikinci kez yüklenirse hiçbir şey eklenmez
    e = oku(tmp_path / "veri" / "akbank_try_mt940.sta", "Akbank")
    yeni, _ = depo.hareket_ekle("soho", e.hareketler)
    assert yeni == 0


def test_gunluk_analiz(tmp_path):
    depo, _ = _kur(tmp_path)
    a = analiz.gunluk_analiz(depo, "soho", GUN, KUR, Decimal("100000"))
    assert len(a["pozisyon"]["hesaplar"]) == 4
    assert set(a["pozisyon"]["doviz_bazinda"]) == {"TRY", "USD"}
    usd = next(h for h in a["pozisyon"]["hesaplar"] if h["doviz"] == "USD")
    assert usd["bakiye_tl"] == (usd["bakiye"] * Decimal("42.50")).quantize(Decimal("0.01"))
    assert any(h["tutar"] == Decimal("1250000.00") for h in a["buyuk_hareketler"])
    assert any("YENİ TEDARİK" in h["karsi_taraf"] for h in a["yeni_karsi_taraflar"])
    assert len(a["mukerrer_suphe"]) == 1
    assert a["masraf"]["yuksek"] is True
    assert any(b["kategori"] == "Kredi taksiti" and b["tahmini_tarih"] == "2026-12-15" for b in a["beklenen_7_gun"])
    assert abs(sum(a["banka_hacim_payi_30g"].values()) - 100) < 1
    html = rapor.html_rapor(a, "Soho Finans ve Yönetim Danışmanlık", "<p>Deneme yorumu</p>")
    assert "Dikkat edilmesi gerekenler" in html and "Deneme yorumu" in html
    assert "1.250.000,00 ₺" in html
    assert rapor.json_ozet(a).startswith("{")


def test_kategori():
    from bankahareket.model import Hareket

    s = Siniflandirici([{"kategori": "Danışmanlık geliri", "yon": "A", "desen": "DANISMANLIK HIZMET"}])

    def k(metin, tutar):
        return s.siniflandir(Hareket("TR", "X", GUN, Decimal(tutar), aciklama=metin))

    assert k("FAST GELEN-ABC-DANIŞMANLIK HİZMET BEDELİ", "100") == "Danışmanlık geliri"
    assert k("SGK PRİM ÖDEMESİ", "-100") == "SGK"
    assert k("GİB KDV ÖDEMESİ", "-100") == "Vergi"
    assert k("EFT ÜCRETİ+BSMV", "-9.45") == "Komisyon ve masraf"
    assert k("KREDİ TAKSİT TAHSİLATI", "-100") == "Kredi taksiti"
    assert k("MAAŞ ÖDEMESİ TOPLU", "-100") == "Maaş"
