"""Banka veri kaynakları (bağlantılar).

Her bağlantı ayar dosyasında tanımlanır:

    [[firmalar.soho.baglantilar]]
    id = "soho-garanti"          # kimlik bilgisi dosyaları bu ön ekle aranır
    banka = "Garanti BBVA"
    tur = "klasor"               # klasor | eposta | sftp | webservis | simulator
    ...türe özel ayarlar...

Bir kaynak `cek()` çağrıldığında yeni verileri `Ekstre` olarak döndürür.
Aynı veri tekrar gelse de veritabanı mükerrer kaydı engeller.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol

from ..model import Ekstre


class Kaynak(Protocol):
    id: str
    banka: str

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre: ...


def olustur(ayar: dict, kok: Path) -> Kaynak:
    tur = ayar.get("tur")
    if tur == "klasor":
        from .klasor import KlasorKaynagi
        return KlasorKaynagi(ayar, kok)
    if tur == "sftp":
        from .sftp import SftpKaynagi
        return SftpKaynagi(ayar, kok)
    if tur == "eposta":
        from .eposta import EpostaKaynagi
        return EpostaKaynagi(ayar, kok)
    if tur == "webservis":
        from .webservis import webservis_kaynagi
        return webservis_kaynagi(ayar)
    if tur == "simulator":
        from .simulator import SimulatorKaynagi
        return SimulatorKaynagi(ayar)
    raise ValueError(f"{ayar.get('id')}: bilinmeyen bağlantı türü {tur!r}")
