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
