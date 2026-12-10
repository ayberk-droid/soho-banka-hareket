"""Kural tabanlı hareket sınıflandırma.

Önce firmanın kendi kuralları (config), sonra genel kurallar uygulanır.
Kurallar açıklama + karşı taraf adı üzerinde, Türkçe karakterleri
sadeleştirilmiş büyük harf metinde aranır.
"""
from __future__ import annotations

import re

from .model import Hareket, normalize

# (kategori, yön kısıtı: "A" giriş / "B" çıkış / None, desen)
GENEL_KURALLAR: list[tuple[str, str | None, str]] = [
    ("Vergi", "B", r"\b(VERGI|GIB|KDV|MUHTASAR|STOPAJ|GECICI VERGI|DAMGA|MTV|BELEDIYE)\b"),
    ("SGK", "B", r"\b(SGK|SOSYAL GUVENLIK|PRIM BORCU)\b"),
    ("Maaş", "B", r"\b(MAAS|UCRET ODEME|PERSONEL ODEME|BORDRO)\b"),
    ("Kredi taksiti", "B", r"\b(KREDI TAKSIT|TAKSIT TAHSIL|KREDI ANAPARA|KREDI GERI ODEME|TKSIT)\b"),
    ("Faiz", None, r"\b(FAIZ|KAR PAYI|TEMETTU)\b"),
    ("Komisyon ve masraf", "B", r"\b(KOMISYON|MASRAF|BSMV|HESAP ISLETIM|EFT UCRETI|UCRET TAHSIL|KART AIDAT)\b"),
    ("Kredi kartı ödemesi", "B", r"\b(KREDI KARTI ODEME|KART BORCU|KK ODEME)\b"),
    ("Kira", "B", r"\bKIRA\b"),
    ("Fatura (elektrik, su, telefon)", "B", r"\b(ELEKTRIK|ENERJISA|CK ENERJI|IGDAS|ISKI|DOGALGAZ|TURKCELL|VODAFONE|TURK TELEKOM|SUPERONLINE)\b"),
    ("POS tahsilatı", "A", r"\b(POS|UYE ISYERI|SANAL POS)\b"),
    ("Çek", None, r"\b(CEK|KESIDE)\b"),
    ("Kredi kullanımı", "A", r"\b(KREDI KULLANDIRIM|KREDI ACILIS|KREDI TAHSIS)\b"),
    ("Hesaplar arası virman", None, r"\b(VIRMAN|KENDI HESABINA|HESAPLAR ARASI)\b"),
    ("Döviz alım/satım", None, r"\b(DOVIZ ALIS|DOVIZ SATIS|ARBITRAJ|KAMBIYO)\b"),
    ("Müşteri tahsilatı", "A", r"\b(EFT|FAST|HAVALE|GELEN)\b"),
    ("Tedarikçi / diğer ödeme", "B", r"\b(EFT|FAST|HAVALE|GIDEN|ODEME)\b"),
]


class Siniflandirici:
    def __init__(self, firma_kurallari: list[dict] | None = None):
        self.kurallar: list[tuple[str, str | None, re.Pattern]] = []
        for k in firma_kurallari or []:
            self.kurallar.append((k["kategori"], k.get("yon"), re.compile(normalize(k["desen"]) if not k.get("regex") else k["desen"])))
        for kat, yon, desen in GENEL_KURALLAR:
            self.kurallar.append((kat, yon, re.compile(desen)))

    def siniflandir(self, h: Hareket) -> str:
        metin = normalize(f"{h.aciklama} {h.karsi_taraf_ad} {h.islem_tipi}")
        for kat, yon, desen in self.kurallar:
            if yon and yon != h.yon:
                continue
            if desen.search(metin):
                return kat
        return "Diğer giriş" if h.yon == "A" else "Diğer çıkış"

    def uygula(self, hareketler: list[Hareket]) -> None:
        for h in hareketler:
            if not h.kategori:
                h.kategori = self.siniflandir(h)
