"""Banka kimlik bilgilerinin (kullanıcı kodu, şifre, sertifika, SSH anahtarı) okunması.

Öncelik sırası:
1. systemd'nin şifreli kimlik bilgileri: `LoadCredentialEncrypted=` ile verilen
   dosyalar servis çalışırken `$CREDENTIALS_DIRECTORY` altında belirir. Diskte
   şifreli durur, yalnız servis çalışırken ve yalnız servis kullanıcısına açılır.
2. Geliştirme/deneme için `BANKAHAREKET_SIRLAR` klasörü. Klasör 0700, dosyalar
   0600 olmak zorundadır; daha açık izinli dosya okunmaz.

Kimlik bilgileri hiçbir zaman loglanmaz, ayar dosyasına veya veritabanına yazılmaz.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path


class KimlikHatasi(RuntimeError):
    pass


def _izin_kontrol(yol: Path, en_fazla: int) -> None:
    mod = stat.S_IMODE(yol.stat().st_mode)
    if mod & ~en_fazla:
        raise KimlikHatasi(f"{yol} izinleri çok açık ({oct(mod)}); en fazla {oct(en_fazla)} olmalı")


def yol(ad: str) -> Path:
    """Kimlik dosyasının yolunu döndürür (sertifika/anahtar gibi dosya isteyen araçlar için)."""
    if "/" in ad or ad.startswith("."):
        raise KimlikHatasi("geçersiz kimlik adı")
    cd = os.environ.get("CREDENTIALS_DIRECTORY")
    if cd and (Path(cd) / ad).exists():
        return Path(cd) / ad
    sd = os.environ.get("BANKAHAREKET_SIRLAR")
    if sd:
        klasor = Path(sd)
        _izin_kontrol(klasor, 0o700)
        p = klasor / ad
        if p.exists():
            _izin_kontrol(p, 0o600)
            return p
    raise KimlikHatasi(f"'{ad}' kimlik bilgisi bulunamadı")


def oku(ad: str) -> str:
    return yol(ad).read_text(encoding="utf-8").strip()


class Gizli(str):
    """Yanlışlıkla loglanırsa değeri göstermeyen metin."""

    def __repr__(self) -> str:
        return "Gizli('***')"

    __str__ = __repr__
