from datetime import date, datetime
from decimal import Decimal

import pytest

from bankahareket.kaynaklar.webservis import halkbank_istek, halkbank_yanit_coz

YANIT = b"""<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>
<EkstreSorgulamaResponse xmlns="http://ornek.halkbank/ws"><EkstreSorgulamaResult>
 <HataKodu>0</HataKodu><HataAciklama/>
 <Hesaplar><Hesap>
  <HesapNo>12345678</HesapNo><SubeKodu>0123</SubeKodu><HesapCinsi>TL</HesapCinsi>
  <Bakiye>150000.00</Bakiye><KullanilabilirBakiye>150000.00</KullanilabilirBakiye>
  <Hareketler>
   <Hareket><Tarih>2026-12-11T00:00:00</Tarih><Saat>10:42:15</Saat><SiraNo>1</SiraNo>
     <HareketTutari>25000.00</HareketTutari><Bakiye>125000.00</Bakiye><Aciklama>FAST GELEN DANISMANLIK</Aciklama>
     <IslemKod>NTRF</IslemKod><DekontNo>D1</DekontNo><Iptal>false</Iptal>
     <KarsiAdSoyad>YILDIZ MADENCILIK</KarsiAdSoyad><KarsiHesapIBAN>TR120001000201234567890123</KarsiHesapIBAN></Hareket>
   <Hareket><Tarih>2026-12-11T00:00:00</Tarih><Saat>11:05:00</Saat><SiraNo>2</SiraNo>
     <HareketTutari>-5000.00</HareketTutari><Bakiye>120000.00</Bakiye><Aciklama>IPTAL EDILEN</Aciklama>
     <DekontNo>D2</DekontNo><Iptal>true</Iptal></Hareket>
   <Hareket><Tarih>2026-12-11T00:00:00</Tarih><Saat>11:30:00</Saat><SiraNo>3</SiraNo>
     <HareketTutari>25000.00</HareketTutari><Bakiye>150000.00</Bakiye><Aciklama>EFT GELEN</Aciklama>
     <DekontNo>D3</DekontNo><Iptal>false</Iptal></Hareket>
  </Hareketler>
 </Hesap></Hesaplar>
</EkstreSorgulamaResult></EkstreSorgulamaResponse></s:Body></s:Envelope>"""


def test_halkbank_yanit():
    e = halkbank_yanit_coz(YANIT, "Halkbank", {"12345678": "TR330001200000000012345678"}, datetime(2026, 12, 11, 11, 31))
    assert [h.banka_ref for h in e.hareketler] == ["D1", "D3"]       # iptal edilen alınmaz
    h = e.hareketler[0]
    assert h.iban == "TR330001200000000012345678" and h.tutar == Decimal("25000.00")
    assert h.karsi_taraf_iban == "TR120001000201234567890123" and h.islem_tarihi == date(2026, 12, 11)
    assert e.bakiyeler[0].tur == "anlik" and e.bakiyeler[0].bakiye == Decimal("150000.00")


def test_halkbank_hata_kodu():
    hata = YANIT.replace(b"<HataKodu>0</HataKodu><HataAciklama/>", b"<HataKodu>101</HataKodu><HataAciklama>IP yetkisiz</HataAciklama>")
    with pytest.raises(RuntimeError, match="IP yetkisiz"):
        halkbank_yanit_coz(hata, "Halkbank", {}, datetime(2026, 12, 11))


def test_halkbank_istek_kacis():
    x = halkbank_istek("kul<", "s&f", datetime(2026, 12, 10), datetime(2026, 12, 11, 12), "urn:x")
    assert b"kul&lt;" in x and b"s&amp;f" in x and b"2026-12-11T12:00:00" in x
