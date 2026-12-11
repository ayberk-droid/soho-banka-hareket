"""Gelen klasörü kaynağı.

Bankanın SFTP'den bıraktığı veya e-postayla gelip kaydedilen MT940/MT942,
Excel ve CSV dosyaları `gelen/<bağlantı id>/` klasörüne düşer. Her turda
işlenmemiş dosyalar okunur ve `arsiv/<bağlantı id>/` altına taşınır.
"""
from __future__ import annotations

import hashlib
import shutil
from datetime import datetime
from pathlib import Path

from ..model import Ekstre
from ..okuyucular import oku

UZANTILAR = {".sta", ".mt940", ".mt942", ".txt", ".940", ".942", ".xlsx", ".csv"}


class KlasorKaynagi:
    def __init__(self, ayar: dict, kok: Path):
        self.id = ayar["id"]
        self.banka = ayar["banka"]
        self.gelen = Path(ayar.get("klasor") or kok / "gelen" / self.id)
        self.arsiv = Path(ayar.get("arsiv") or kok / "arsiv" / self.id)
        self.secenek = {k: ayar[k] for k in ("iban", "doviz") if k in ayar}
        self.gelen.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.arsiv.mkdir(parents=True, exist_ok=True, mode=0o700)

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        toplam = Ekstre()
        for dosya in sorted(self.gelen.iterdir(), key=lambda p: p.stat().st_mtime):
            if not dosya.is_file() or dosya.suffix.lower() not in UZANTILAR:
                continue
            e = oku(dosya, self.banka, **(self.secenek if dosya.suffix.lower() in (".xlsx", ".csv") else {}))
            toplam.hareketler.extend(e.hareketler)
            toplam.bakiyeler.extend(e.bakiyeler)
            toplam.uyarilar.extend(e.uyarilar)
            ozet = hashlib.sha256(dosya.read_bytes()).hexdigest()[:12]
            hedef = self.arsiv / f"{simdi:%Y%m%d-%H%M%S}_{ozet}_{dosya.name}"
            shutil.move(str(dosya), hedef)
            hedef.chmod(0o600)
        return toplam
