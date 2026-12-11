"""Bankanın e-postayla gönderdiği MT940/MT942 ekstrelerini ayrılmış bir posta kutusundan alma.

Bankalar elektronik ekstreyi (günlük, saatlik veya gün içi MT942) doğrulanmış bir
e-posta adresine gönderebilir. Bu kanal sabit IP veya teknik entegrasyon gerektirmez;
yalnız bankaya imzalı talep yeterlidir. Müşterinin internet şubesine girmesine gerek kalmaz.

Güvenlik:
- Yalnız bu işe ayrılmış posta kutusu kullanılır (ör. ekstre@...), IMAP TLS (993).
- Yalnız `izinli_gonderenler` listesindeki banka alan adlarından gelen ekler işlenir.
- Posta kutusu şifresi kimlik deposunda: `<id>.imap_sifre`.
- İşlenen iletiler okunmuş işaretlenir ve `islenen_klasor` klasörüne taşınır.
"""
from __future__ import annotations

import email
import imaplib
import ssl
from datetime import datetime
from email.message import Message
from email.utils import parseaddr
from pathlib import Path

from .. import kimlik
from ..model import Ekstre
from .klasor import UZANTILAR, KlasorKaynagi


def ekleri_ayikla(ileti: Message, izinli: list[str]) -> list[tuple[str, bytes]]:
    """İzinli göndericiden gelen iletideki ekstre eklerini (ad, içerik) olarak döndürür."""
    gonderen = parseaddr(ileti.get("From", ""))[1].lower()
    alan = gonderen.rsplit("@", 1)[-1]
    if not any(alan == a.lower() or alan.endswith("." + a.lower()) for a in izinli):
        return []
    ekler = []
    for parca in ileti.walk():
        ad = parca.get_filename()
        if not ad:
            continue
        ad = Path(ad).name  # yol içeren adları temizle
        if Path(ad).suffix.lower() not in UZANTILAR:
            continue
        icerik = parca.get_payload(decode=True)
        if icerik and len(icerik) < 20 * 1024 * 1024:
            ekler.append((ad, icerik))
    return ekler


class EpostaKaynagi:
    def __init__(self, ayar: dict, kok: Path):
        self.id = ayar["id"]
        self.banka = ayar["banka"]
        self.sunucu = ayar["sunucu"]
        self.kullanici = ayar["kullanici"]
        self.izinli = ayar["izinli_gonderenler"]
        self.islenen = ayar.get("islenen_klasor", "Islenen")
        self.klasor = KlasorKaynagi(ayar, kok)

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        baglam = ssl.create_default_context()
        with imaplib.IMAP4_SSL(self.sunucu, 993, ssl_context=baglam, timeout=30) as m:
            m.login(self.kullanici, kimlik.oku(f"{self.id}.imap_sifre"))
            m.select("INBOX")
            _, veri = m.uid("SEARCH", None, "UNSEEN")
            for uid in (veri[0] or b"").split():
                _, parcalar = m.uid("FETCH", uid, "(RFC822)")
                ileti = email.message_from_bytes(parcalar[0][1])
                for ad, icerik in ekleri_ayikla(ileti, self.izinli):
                    hedef = self.klasor.gelen / f"{simdi:%Y%m%d%H%M%S}_{uid.decode()}_{ad}"
                    hedef.write_bytes(icerik)
                    hedef.chmod(0o600)
                m.uid("STORE", uid, "+FLAGS", "(\\Seen)")
                if m.uid("COPY", uid, self.islenen)[0] == "OK":
                    m.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
            m.expunge()
        return self.klasor.cek(son_basari, simdi)
