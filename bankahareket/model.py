"""Ortak veri modeli: her bankadan gelen veri bu yapılara çevrilir."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass
class Hareket:
    """Tek bir hesap hareketi. Tutar işaretlidir: alacak (giriş) +, borç (çıkış) -."""

    iban: str
    banka: str
    islem_tarihi: date
    tutar: Decimal
    doviz: str = "TRY"
    valor: date | None = None
    aciklama: str = ""
    karsi_taraf_ad: str = ""
    karsi_taraf_iban: str = ""
    karsi_taraf_vkn: str = ""
    islem_tipi: str = ""          # EFT, HAVALE, FAST, POS, CEK, ... (bankanın kodu veya çıkarılan)
    banka_ref: str = ""
    islem_sonrasi_bakiye: Decimal | None = None
    kategori: str = ""
    kaynak: str = ""              # mt940, mt942, csv, ws ...
    sira: int = 0                 # aynı dosyada birebir aynı hareketlerin ayırt edicisi

    @property
    def yon(self) -> str:
        return "A" if self.tutar >= 0 else "B"

    def anahtar(self) -> str:
        """Mükerrer kontrol anahtarı. MT942 ile aynı günün MT940'ı aynı anahtarı üretir."""
        ref = self.banka_ref.strip() if self.banka_ref.strip() not in ("", "NONREF") else ""
        govde = ref or normalize(self.aciklama)
        parca = "|".join([
            self.iban.replace(" ", ""),
            self.islem_tarihi.isoformat(),
            f"{self.tutar:.2f}",
            self.doviz,
            govde,
            str(self.sira),
        ])
        return hashlib.sha1(parca.encode("utf-8")).hexdigest()


@dataclass
class Bakiye:
    iban: str
    banka: str
    tarih: date
    bakiye: Decimal
    doviz: str = "TRY"
    tur: str = "kapanis"          # acilis, kapanis, kullanilabilir, anlik
    kaynak: str = ""
    zaman: datetime | None = None # yalnız "anlik" bakiyelerde: bankanın bildirdiği an


@dataclass
class Ekstre:
    """Bir okuyucunun ürettiği sonuç: hareketler + bakiye kayıtları + kontrol notları."""

    hareketler: list[Hareket] = field(default_factory=list)
    bakiyeler: list[Bakiye] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list)
    olusturma: datetime = field(default_factory=datetime.now)


_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def normalize(metin: str) -> str:
    """Karşılaştırma için: Türkçe karakter sadeleştirme, büyük harf, tek boşluk."""
    m = (metin or "").translate(_TR_MAP).upper()
    m = re.sub(r"[^A-Z0-9 ]+", " ", m)
    return re.sub(r"\s+", " ", m).strip()


def ondalik(metin: str) -> Decimal:
    """'1.234,56' veya '1234,56' veya '1234.56' -> Decimal."""
    s = str(metin).strip().replace(" ", "").replace("₺", "")
    if not s:
        return Decimal("0")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return Decimal(s)
