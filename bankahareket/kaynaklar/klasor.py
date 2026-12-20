"""Gelen klasörü kaynağı.

Bankanın SFTP'den bıraktığı, e-postayla gelip kaydedilen ya da internet şubesinden
indirilen MT940/MT942, Excel ve CSV dosyaları `gelen/<klasör adı>/` klasörüne düşer (klasör adı: `klasor_adi`, yoksa bağlantı id).
Her turda işlenmemiş dosyalar okunur. Dosyalar ancak veriler veritabanına yazıldıktan
sonra (`onayla`) `arsiv/<bağlantı id>/` altına taşınır; böylece tur yarıda kalırsa
dosya kaybolmaz, bir sonraki turda yeniden okunur.

Okunamayan dosya diğerlerini durdurmaz: uyarı üretilir ve dosya `hatali/<bağlantı id>/`
altına ayrılır.

Google Drive geçiş döneminde de aynı kaynak kullanılır: Drive eşitleyicisi
(`bankahareket/ortam.py`) Drive'daki dosyaları bu klasöre indirir.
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
        # Gelen altındaki klasör adı: `klasor_adi` (ör. banka adı), yoksa bağlantı kimliği
        self.gelen = Path(ayar.get("klasor") or kok / "gelen" / (ayar.get("klasor_adi") or self.id))
        self.arsiv = Path(ayar.get("arsiv") or kok / "arsiv" / self.id)
        self.hatali = Path(ayar.get("hatali") or kok / "hatali" / self.id)
        self.secenek = {k: ayar[k] for k in ("iban", "doviz") if k in ayar}
        for k in (self.gelen, self.arsiv, self.hatali):
            k.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._tasinacak: list[tuple[Path, Path]] = []

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        toplam = Ekstre()
        self._tasinacak = []
        for dosya in sorted(self.gelen.iterdir(), key=lambda p: (p.stat().st_mtime, p.name)):
            if not dosya.is_file() or dosya.suffix.lower() not in UZANTILAR:
                continue
            ozet = hashlib.sha256(dosya.read_bytes()).hexdigest()[:12]
            ad = f"{simdi:%Y%m%d-%H%M%S}_{ozet}_{dosya.name}"
            try:
                e = oku(dosya, self.banka, **(self.secenek if dosya.suffix.lower() in (".xlsx", ".csv") else {}))
            except Exception as ex:  # bozuk / tanınmayan dosya: ayır, uyar, devam et
                toplam.uyarilar.append(f"{dosya.name} okunamadı ({type(ex).__name__}: {str(ex)[:200]}); "
                                       f"dosya 'hatali' klasörüne ayrıldı")
                self._tasinacak.append((dosya, self.hatali / ad))
                continue
            toplam.hareketler.extend(e.hareketler)
            toplam.bakiyeler.extend(e.bakiyeler)
            toplam.uyarilar.extend(e.uyarilar)
            self._tasinacak.append((dosya, self.arsiv / ad))
        return toplam

    def onayla(self) -> None:
        """Veriler kaydedildikten sonra çağrılır: işlenen dosyaları arşive taşır."""
        for kaynak, hedef in self._tasinacak:
            if kaynak.exists():
                shutil.move(str(kaynak), hedef)
                hedef.chmod(0o600)
        self._tasinacak = []
