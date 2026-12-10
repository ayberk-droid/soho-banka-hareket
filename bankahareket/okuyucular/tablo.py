"""İnternet şubesinden indirilen Excel (.xlsx) veya CSV hesap hareketi dökümü okuyucu.

Her bankanın sütun adları farklıdır; `SUTUN_ESLERI` sözlüğü yaygın başlıkları
ortak alanlara eşler. Tanınmayan bir dosyada `sutunlar` parametresiyle elle
eşleme verilebilir.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..model import Bakiye, Ekstre, Hareket, normalize, ondalik
from .mt940 import detay_coz

SUTUN_ESLERI: dict[str, list[str]] = {
    "tarih": ["TARIH", "ISLEM TARIHI", "ISLEM TARIH", "TARIH SAAT", "KAYIT TARIHI"],
    "valor": ["VALOR", "VALOR TARIHI"],
    "aciklama": ["ACIKLAMA", "ISLEM ACIKLAMASI", "ISLEM", "DETAY", "ACIKLAMALAR"],
    "tutar": ["TUTAR", "ISLEM TUTARI", "TUTAR TL", "MIKTAR"],
    "borc": ["BORC", "BORC TUTARI", "CIKAN"],
    "alacak": ["ALACAK", "ALACAK TUTARI", "GIREN"],
    "bakiye": ["BAKIYE", "ISLEM SONRASI BAKIYE", "KALAN BAKIYE"],
    "doviz": ["DOVIZ", "DOVIZ CINSI", "PARA BIRIMI"],
    "karsi_taraf_ad": ["KARSI TARAF", "GONDEREN ALICI", "KARSI HESAP ADI", "ALICI GONDEREN"],
    "karsi_taraf_iban": ["KARSI IBAN", "KARSI TARAF IBAN", "GONDEREN IBAN", "ALICI IBAN"],
    "banka_ref": ["DEKONT NO", "REFERANS", "REFERANS NO", "FIS NO", "ISLEM NO"],
    "islem_tipi": ["ISLEM TIPI", "KANAL", "ISLEM TURU"],
    "iban": ["IBAN", "HESAP IBAN", "HESAP NO"],
}

_TARIH_BICIMLERI = ["%d.%m.%Y", "%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"]


def _tarih(deger) -> date | None:
    if deger is None or deger == "":
        return None
    if isinstance(deger, datetime):
        return deger.date()
    if isinstance(deger, date):
        return deger
    s = str(deger).strip()
    for b in _TARIH_BICIMLERI:
        try:
            return datetime.strptime(s, b).date()
        except ValueError:
            continue
    return None


def _sayi(deger) -> Decimal | None:
    if deger is None or str(deger).strip() in ("", "-"):
        return None
    if isinstance(deger, (int, float)):
        return Decimal(str(deger))
    try:
        return ondalik(str(deger))
    except InvalidOperation:
        return None


def _satirlar(yol: Path) -> list[list]:
    if yol.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl  # yalnız Excel için gerekir

        wb = openpyxl.load_workbook(yol, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    metin = yol.read_text(encoding="utf-8-sig", errors="replace")
    ayirici = ";" if metin.count(";") > metin.count(",") else ","
    return [r for r in csv.reader(metin.splitlines(), delimiter=ayirici)]


def _baslik_bul(satirlar: list[list], sutunlar: dict[str, str] | None) -> tuple[int, dict[str, int]]:
    """Dosyanın üstünde banka logosu/hesap bilgisi satırları olabilir; başlık satırını ara."""
    for i, satir in enumerate(satirlar[:40]):
        adlar = [normalize(str(h or "")) for h in satir]
        eslesme: dict[str, int] = {}
        for alan, adaylar in SUTUN_ESLERI.items():
            if sutunlar and alan in sutunlar:
                adaylar = [normalize(sutunlar[alan])]
            for j, ad in enumerate(adlar):
                if ad in adaylar and alan not in eslesme:
                    eslesme[alan] = j
        if "tarih" in eslesme and ("tutar" in eslesme or ("borc" in eslesme and "alacak" in eslesme)):
            return i, eslesme
    raise ValueError("Başlık satırı bulunamadı; `sutunlar` ile elle eşleme verin.")


def oku(yol: str | Path, banka: str, iban: str = "", doviz: str = "TRY",
        sutunlar: dict[str, str] | None = None) -> Ekstre:
    yol = Path(yol)
    satirlar = _satirlar(yol)
    ekstre = Ekstre()
    if not iban:
        # Başlık üstündeki satırlarda IBAN geçiyorsa al
        for satir in satirlar[:15]:
            m = re.search(r"TR\d{2}(?:\s?\d{4}){5}\s?\d{2}", " ".join(str(c or "") for c in satir))
            if m:
                iban = m.group(0).replace(" ", "")
                break
    bas, es = _baslik_bul(satirlar, sutunlar)
    sayac: dict[tuple, int] = {}
    onceki_bakiye: Decimal | None = None
    for no, satir in enumerate(satirlar[bas + 1:], start=bas + 2):
        def al(alan):
            j = es.get(alan)
            return satir[j] if j is not None and j < len(satir) else None

        tarih = _tarih(al("tarih"))
        if tarih is None:
            continue  # boş satır veya alt toplam
        if "tutar" in es:
            tutar = _sayi(al("tutar"))
        else:
            borc, alacak = _sayi(al("borc")) or Decimal(0), _sayi(al("alacak")) or Decimal(0)
            tutar = alacak - abs(borc)
        if tutar is None:
            ekstre.uyarilar.append(f"{yol.name} satır {no}: tutar okunamadı")
            continue
        h = Hareket(
            iban=(str(al("iban") or "").replace(" ", "") or iban), banka=banka, islem_tarihi=tarih,
            valor=_tarih(al("valor")) or tarih, tutar=tutar, doviz=str(al("doviz") or doviz).strip() or doviz,
            aciklama=str(al("aciklama") or "").strip(),
            karsi_taraf_ad=str(al("karsi_taraf_ad") or "").strip(),
            karsi_taraf_iban=str(al("karsi_taraf_iban") or "").replace(" ", ""),
            banka_ref=str(al("banka_ref") or "").strip(),
            islem_tipi=str(al("islem_tipi") or "").strip(),
            islem_sonrasi_bakiye=_sayi(al("bakiye")),
            kaynak="tablo",
        )
        if h.aciklama and not (h.karsi_taraf_ad and h.karsi_taraf_iban):
            d = detay_coz(h.aciklama)
            h.karsi_taraf_ad = h.karsi_taraf_ad or d["karsi_taraf_ad"]
            h.karsi_taraf_iban = h.karsi_taraf_iban or d["karsi_taraf_iban"]
            h.karsi_taraf_vkn = h.karsi_taraf_vkn or d["karsi_taraf_vkn"]
        k = (h.iban, h.islem_tarihi, h.tutar, h.banka_ref, h.aciklama)
        h.sira = sayac.get(k, 0)
        sayac[k] = h.sira + 1
        ekstre.hareketler.append(h)

    # Bankalar dökümü yeni→eski de verebilir; bakiye zinciri kontrolü için eski→yeni sırala
    sirali = ekstre.hareketler
    if len(sirali) > 1 and sirali[0].islem_tarihi > sirali[-1].islem_tarihi:
        sirali = list(reversed(sirali))
    for h in sirali:
        if h.islem_sonrasi_bakiye is not None and onceki_bakiye is not None:
            if onceki_bakiye + h.tutar != h.islem_sonrasi_bakiye:
                ekstre.uyarilar.append(
                    f"{banka} {h.iban} {h.islem_tarihi}: bakiye zinciri tutmuyor ({onceki_bakiye} + {h.tutar} ≠ {h.islem_sonrasi_bakiye})"
                )
        if h.islem_sonrasi_bakiye is not None:
            onceki_bakiye = h.islem_sonrasi_bakiye
    # Gün sonu bakiyeleri: her günün son hareketinin bakiyesi
    gun_sonu: dict[date, Hareket] = {}
    for h in sirali:
        if h.islem_sonrasi_bakiye is not None:
            gun_sonu[h.islem_tarihi] = h
    for g, h in gun_sonu.items():
        ekstre.bakiyeler.append(Bakiye(h.iban, banka, g, h.islem_sonrasi_bakiye, h.doviz, "kapanis", "tablo"))
    return ekstre
