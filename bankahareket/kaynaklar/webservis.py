"""Bankaların online hesap hareketi web servisleri.

Her bankanın servisi (SOAP veya REST), alan adları ve kimlik doğrulaması
farklıdır. Banka onayı ve teknik doküman (WSDL / API dokümanı, test ortamı)
geldiğinde bankaya özel sınıf bu dosyaya eklenir ve `BANKALAR` sözlüğüne
kaydedilir. Ortak işler (güvenli HTTPS bağlantısı, karşılıklı SSL, zaman aşımı,
yanıt boyutu sınırı) `GuvenliIstemci` içindedir.

Güvenlik kuralları:
- Yalnız HTTPS; sertifika doğrulaması kapatılamaz.
- Bağlanılabilecek alan adları ayar dosyasındaki `izinli_adresler` ile sınırlıdır;
  ağ seviyesinde de güvenlik duvarı yalnız bu adreslere izin verir.
- Kullanıcı kodu, şifre, istemci sertifikası kimlik deposundan okunur:
  `<id>.kullanici`, `<id>.sifre`, `<id>.sertifika` / `<id>.anahtar` (varsa).
- Servisler yalnız okuma yetkisiyle tanımlanır (para transferi yetkisi istenmez).
"""
from __future__ import annotations

import ssl
import urllib.request
from datetime import datetime
from urllib.parse import urlparse

from .. import kimlik
from ..model import Ekstre

AZAMI_YANIT = 20 * 1024 * 1024


class GuvenliIstemci:
    def __init__(self, ayar: dict):
        self.id = ayar["id"]
        self.izinli = set(ayar.get("izinli_adresler", []))
        self.zaman_asimi = float(ayar.get("zaman_asimi", 30))
        self.baglam = ssl.create_default_context()
        self.baglam.minimum_version = ssl.TLSVersion.TLSv1_2
        if ayar.get("istemci_sertifikasi"):
            self.baglam.load_cert_chain(kimlik.yol(f"{self.id}.sertifika"), kimlik.yol(f"{self.id}.anahtar"))

    def gonder(self, url: str, govde: bytes | None, basliklar: dict[str, str]) -> bytes:
        u = urlparse(url)
        if u.scheme != "https":
            raise PermissionError("yalnız https")
        if u.hostname not in self.izinli:
            raise PermissionError(f"{u.hostname} izinli adresler listesinde değil")
        istek = urllib.request.Request(url, data=govde, headers=basliklar, method="POST" if govde else "GET")
        with urllib.request.urlopen(istek, timeout=self.zaman_asimi, context=self.baglam) as y:
            veri = y.read(AZAMI_YANIT + 1)
        if len(veri) > AZAMI_YANIT:
            raise RuntimeError("yanıt çok büyük")
        return veri


class WebServisKaynagi:
    """Bankaya özel sınıfların temeli. Alt sınıf `hareketleri_al` metodunu yazar."""

    def __init__(self, ayar: dict):
        self.id = ayar["id"]
        self.banka = ayar["banka"]
        self.ayar = ayar
        self.istemci = GuvenliIstemci(ayar)

    def kullanici(self) -> kimlik.Gizli:
        return kimlik.Gizli(kimlik.oku(f"{self.id}.kullanici"))

    def sifre(self) -> kimlik.Gizli:
        return kimlik.Gizli(kimlik.oku(f"{self.id}.sifre"))

    def hareketleri_al(self, bas: datetime, bit: datetime) -> Ekstre:
        raise NotImplementedError

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        # Önceki başarılı çekimden bir gün geriden başla: geç işlenen hareketler kaçmaz,
        # tekrar gelenleri veritabanı ayıklar.
        from datetime import timedelta
        bas = (son_basari or simdi - timedelta(days=7)) - timedelta(days=1)
        return self.hareketleri_al(bas.replace(hour=0, minute=0, second=0, microsecond=0), simdi)


# Banka onayı ve doküman geldikçe eklenecek: {"garanti": GarantiKaynagi, "akbank": AkbankKaynagi, ...}
BANKALAR: dict[str, type[WebServisKaynagi]] = {}


def webservis_kaynagi(ayar: dict) -> WebServisKaynagi:
    sinif = BANKALAR.get(ayar.get("servis", ""))
    if sinif is None:
        raise NotImplementedError(
            f"{ayar['id']}: '{ayar.get('servis')}' için web servis adaptörü henüz yazılmadı "
            "(bankanın WSDL/API dokümanı bekleniyor)")
    return sinif(ayar)


# ---------------------------------------------------------------------------
# Halkbank: "Online Web Servisi Hesap Hareketleri" (SOAP, EkstreSorgulama)
# Kaynak: Halkbank talimat formu ve açık kaynak örnekler. Alan adları
# bankanın WSDL'iyle karşılaştırılıp teyit edilecek; adres ve ad alanı ayardan gelir.
# ---------------------------------------------------------------------------
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape as _xml

from ..model import Bakiye, Hareket


def _yerel(etiket: str) -> str:
    return etiket.rsplit("}", 1)[-1]


def _alanlar(el) -> dict[str, str]:
    return {_yerel(c.tag): (c.text or "").strip() for c in el}


def _ondalik(s: str) -> Decimal | None:
    try:
        return Decimal(s.replace(",", ".")) if s else None
    except InvalidOperation:
        return None


def _tarih_saat(t: str, s: str = "") -> datetime | None:
    t = (t or "").strip()
    for b in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            d = datetime.strptime(t[:26], b)
            break
        except ValueError:
            continue
    else:
        return None
    if s and d.hour == 0 and d.minute == 0:
        try:
            p = [int(x) for x in s.replace(".", ":").split(":")[:3]]
            d = d.replace(hour=p[0], minute=p[1] if len(p) > 1 else 0, second=p[2] if len(p) > 2 else 0)
        except (ValueError, IndexError):
            pass
    return d


def halkbank_istek(kullanici: str, sifre: str, bas: datetime, bit: datetime, ns: str) -> bytes:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="{_xml(ns)}">
 <soapenv:Header>
  <wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
   <wsse:UsernameToken>
    <wsse:Username>{_xml(kullanici)}</wsse:Username>
    <wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText">{_xml(sifre)}</wsse:Password>
   </wsse:UsernameToken>
  </wsse:Security>
 </soapenv:Header>
 <soapenv:Body>
  <ns:EkstreSorgulama>
   <ns:request>
    <ns:BaslangicTarihi>{bas:%Y-%m-%dT%H:%M:%S}</ns:BaslangicTarihi>
    <ns:BitisTarihi>{bit:%Y-%m-%dT%H:%M:%S}</ns:BitisTarihi>
   </ns:request>
  </ns:EkstreSorgulama>
 </soapenv:Body>
</soapenv:Envelope>""".encode("utf-8")


def halkbank_yanit_coz(xml: bytes, banka: str, hesap_iban: dict[str, str], simdi: datetime) -> Ekstre:
    """Yanıtı ad alanından bağımsız okur: içinde HesapNo olan düğüm hesap, HareketTutari olan düğüm harekettir."""
    e = Ekstre()
    kok = ET.fromstring(xml)
    for el in kok.iter():
        if _yerel(el.tag) in ("HataKodu",) and (el.text or "").strip() not in ("", "0", "000"):
            aciklama = next((c.text for c in kok.iter() if _yerel(c.tag) == "HataAciklama"), "")
            raise RuntimeError(f"Halkbank hata {el.text}: {aciklama}")
    for hesap in kok.iter():
        a = _alanlar(hesap)
        if "HesapNo" not in a or not any(_yerel(c.tag) in ("Hareketler", "Hareket") or "HareketTutari" in _alanlar(c)
                                         for c in hesap.iter() if c is not hesap) and "KullanilabilirBakiye" not in a:
            continue
        hno = a["HesapNo"]
        iban = hesap_iban.get(hno) or a.get("IBAN") or f"HALK-{a.get('SubeKodu', '')}-{hno}"
        doviz = {"TL": "TRY", "YTL": "TRY"}.get(a.get("HesapCinsi", "TRY"), a.get("HesapCinsi") or "TRY")
        sayac: dict[tuple, int] = {}
        for h in hesap.iter():
            ha = _alanlar(h)
            if "HareketTutari" not in ha:
                continue
            if ha.get("Iptal", "").lower() in ("true", "1", "e", "evet"):
                continue
            an = _tarih_saat(ha.get("Tarih", ""), ha.get("Saat", ""))
            tutar = _ondalik(ha["HareketTutari"])
            if an is None or tutar is None:
                e.uyarilar.append(f"{banka} {hno}: okunamayan hareket")
                continue
            hr = Hareket(
                iban=iban, banka=banka, islem_tarihi=an.date(), valor=an.date(), tutar=tutar, doviz=doviz,
                aciklama=(ha.get("Aciklama") or ha.get("EktreAciklama") or "").strip(),
                karsi_taraf_ad=ha.get("KarsiAdSoyad", ""), karsi_taraf_iban=ha.get("KarsiHesapIBAN", ""),
                karsi_taraf_vkn=ha.get("KarsiKimlikNo", ""), islem_tipi=ha.get("IslemKod", ""),
                banka_ref=ha.get("DekontNo") or ha.get("ReferansNo") or ha.get("SiraNo", ""),
                islem_sonrasi_bakiye=_ondalik(ha.get("Bakiye", "")), kaynak="ws-halkbank",
            )
            k = (hr.islem_tarihi, hr.tutar, hr.banka_ref, hr.aciklama)
            hr.sira = sayac.get(k, 0)
            sayac[k] = hr.sira + 1
            e.hareketler.append(hr)
        guncel = _ondalik(a.get("Bakiye", "")) if a.get("Bakiye") else _ondalik(a.get("KullanilabilirBakiye", ""))
        if guncel is not None:
            e.bakiyeler.append(Bakiye(iban, banka, simdi.date(), guncel, doviz, "anlik", "ws-halkbank", zaman=simdi))
    return e


class HalkbankKaynagi(WebServisKaynagi):
    """Ayar: url, ns (WSDL'deki hedef ad alanı), izinli_adresler, hesaplar = {HesapNo = "TR.."}."""

    def hareketleri_al(self, bas: datetime, bit: datetime) -> Ekstre:
        govde = halkbank_istek(self.kullanici(), self.sifre(), bas, bit, self.ayar["ns"])
        yanit = self.istemci.gonder(self.ayar["url"], govde, {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": self.ayar.get("soap_action", "EkstreSorgulama"),
        })
        return halkbank_yanit_coz(yanit, self.banka, self.ayar.get("hesaplar", {}), bit)


BANKALAR["halkbank"] = HalkbankKaynagi
