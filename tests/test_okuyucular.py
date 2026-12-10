from datetime import date
from decimal import Decimal

from bankahareket.okuyucular import mt940

ORNEK = """{1:F01BANKTRISAXXX0000000000}{2:I940XXXXXXXXXXXXN}{4:
:20:STMT261210
:25:TR330006100519786457841326
:28C:00001/001
:60F:C261209TRY100000,00
:61:2612101210C25000,50NTRFNONREF//GA26121000001
:86:FAST GELEN-YILDIZ MADENCİLİK LTD.ŞTİ.-TR120001000201234567890123-DANIŞMANLIK HİZMET BEDELİ
:61:2612101210D9,45NCHGNONREF//GA26121000002
:86:EFT ÜCRETİ+BSMV
:61:2612101210D5000,00NTRFNONREF//GA26121000003
:86:EFT GİDEN-ATLAS OFİS MALZ. A.Ş.-TR560004600123456789012345-VKN 1234567890 FATURA 12
:62F:C261210TRY119991,05
:64:C261210TRY119991,05
-}"""


def test_mt940_temel():
    e = mt940.oku_metin(ORNEK, "Garanti BBVA")
    assert not e.uyarilar
    assert len(e.hareketler) == 3
    h1, h2, h3 = e.hareketler
    assert h1.iban == "TR330006100519786457841326"
    assert h1.tutar == Decimal("25000.50") and h1.islem_tarihi == date(2026, 12, 10)
    assert h1.karsi_taraf_ad == "YILDIZ MADENCİLİK LTD.ŞTİ."
    assert h1.karsi_taraf_iban == "TR120001000201234567890123"
    assert h1.banka_ref == "GA26121000001"
    assert h2.tutar == Decimal("-9.45") and h2.islem_tipi == "MASRAF"
    assert h3.karsi_taraf_vkn == "1234567890"
    turler = {(b.tur, b.bakiye) for b in e.bakiyeler}
    assert ("acilis", Decimal("100000.00")) in turler and ("kapanis", Decimal("119991.05")) in turler


def test_mt940_bakiye_zinciri_uyarisi():
    bozuk = ORNEK.replace(":62F:C261210TRY119991,05", ":62F:C261210TRY119000,00")
    e = mt940.oku_metin(bozuk, "Garanti BBVA")
    assert any("bakiye zinciri" in u for u in e.uyarilar)


def test_mt942_ile_mt940_ayni_anahtar():
    mt942 = """:20:INTRA261210
:25:TR330006100519786457841326
:28C:00001/001
:34F:TRY0,
:13D:2612101130+0300
:61:2612101210C25000,50NTRFNONREF//GA26121000001
:86:FAST GELEN-YILDIZ MADENCİLİK LTD.ŞTİ.-TR120001000201234567890123-DANIŞMANLIK HİZMET BEDELİ
-"""
    a = mt940.oku_metin(mt942, "Garanti BBVA").hareketler[0]
    b = mt940.oku_metin(ORNEK, "Garanti BBVA").hareketler[0]
    assert a.kaynak == "mt942" and b.kaynak == "mt940"
    assert a.anahtar() == b.anahtar()


def test_tablo_okuyucu(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ZİRAAT BANKASI"])
    ws.append(["Hesap IBAN: TR460001008836152029944613"])
    ws.append([])
    ws.append(["Tarih", "Açıklama", "Tutar", "Bakiye", "Dekont No"])
    ws.append(["10.12.2026", "EFT GİDEN-X LTD-FATURA", -1000.0, 9000.0, "Z2"])
    ws.append(["09.12.2026", "FAST GELEN-Y A.Ş.-ÖDEME", 5000.0, 10000.0, "Z1"])
    yol = tmp_path / "z.xlsx"
    wb.save(yol)
    from bankahareket.okuyucular import tablo

    e = tablo.oku(yol, "Ziraat")
    assert not e.uyarilar
    assert [h.tutar for h in e.hareketler] == [Decimal("-1000.0"), Decimal("5000.0")]
    assert e.hareketler[0].iban == "TR460001008836152029944613"
    assert {b.tarih: b.bakiye for b in e.bakiyeler}[date(2026, 12, 10)] == Decimal("9000.0")


def test_ondalik():
    from bankahareket.model import ondalik

    assert ondalik("1.234,56") == Decimal("1234.56")
    assert ondalik("1,234.56") == Decimal("1234.56")
    assert ondalik("-9,45") == Decimal("-9.45")
