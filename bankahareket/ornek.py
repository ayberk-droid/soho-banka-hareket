"""Sentetik örnek veri: Soho'nun üç bankadaki dört hesabı için ~95 günlük hareket.

Gerçek veri değildir; karşı taraf adları ve IBAN'lar uydurmadır.
Üretilen dosyalar:
  garanti_try_mt940.sta   Garanti BBVA TL hesabı, gün gün MT940
  garanti_try_mt942.sta   aynı hesabın son gün gün içi MT942'si (mükerrer kontrolünü sınar)
  akbank_try_mt940.sta    Akbank TL hesabı
  akbank_usd_mt940.sta    Akbank USD hesabı
  ziraat_try.xlsx         Ziraat internet şubesi Excel dökümü (yeni→eski, bakiye sütunlu)
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


def iban_uret(rnd: random.Random, banka_kodu: str) -> str:
    hesap = banka_kodu + "0" + "".join(str(rnd.randint(0, 9)) for _ in range(16))
    sayi = int(hesap + "2927" + "00")  # T=29 R=27
    kontrol = 98 - sayi % 97
    return f"TR{kontrol:02d}{hesap}"


@dataclass
class H:
    tarih: date
    tutar: Decimal
    metin: str
    tip: str = "NTRF"
    ref: str = ""


MUSTERILER = ["YILDIZ MADENCİLİK LTD.ŞTİ.", "KAYA ALTYAPI İNŞ. A.Ş.", "DEMİR TEKSTİL SAN. A.Ş.",
              "ARSLAN ENERJİ A.Ş.", "ÖZTÜRK GIDA LTD.ŞTİ.", "ŞAHİN LOJİSTİK A.Ş."]
TEDARIKCILER = ["MAVİ BİLİŞİM LTD.ŞTİ.", "ATLAS OFİS MALZ. A.Ş.", "NOVA HUKUK BÜROSU", "PRİZMA REKLAM LTD."]


def _hareketler(rnd: random.Random, bas: date, bit: date, hesap: str, doviz: str) -> list[H]:
    liste: list[H] = []
    musteri_iban = {m: iban_uret(rnd, "00062") for m in MUSTERILER}
    ted_iban = {t: iban_uret(rnd, "00064") for t in TEDARIKCILER}
    g = bas
    while g <= bit:
        is_gunu = g.weekday() < 5
        if doviz == "USD":
            if is_gunu and rnd.random() < 0.12:
                liste.append(H(g, Decimal(rnd.randrange(3000, 18000, 250)),
                               "SWIFT GELEN-GLOBEX TRADING LLC-ADVISORY FEE"))
            if g.day == 28:
                liste.append(H(g, Decimal("-15.00"), "SWIFT MASRAFI+BSMV", "NCHG"))
            g += timedelta(days=1)
            continue
        if is_gunu:
            for _ in range(rnd.choice([0, 0, 1, 1, 2]) if hesap != "ziraat" else rnd.choice([0, 1])):
                m = rnd.choice(MUSTERILER)
                t = Decimal(rnd.randrange(15_000, 140_000, 500))
                ay = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"][g.month - 1]
                liste.append(H(g, t, f"FAST GELEN-{m}-{musteri_iban[m]}-DANIŞMANLIK HİZMET BEDELİ {ay}"))
            if rnd.random() < 0.35:
                tdr = rnd.choice(TEDARIKCILER)
                t = -Decimal(rnd.randrange(3_000, 60_000, 50))
                liste.append(H(g, t, f"EFT GİDEN-{tdr}-{ted_iban[tdr]}-FATURA {rnd.randint(1000, 9999)}"))
                liste.append(H(g, Decimal("-9.45"), "EFT ÜCRETİ+BSMV", "NCHG"))
        # Düzenli ödemeler (hesaba göre dağıtıldı)
        if hesap == "garanti":
            if g.day == 1:
                liste.append(H(g, Decimal("-612400.00"), "MAAŞ ÖDEMESİ TOPLU 14 KİŞİ", "NSAL"))
            if g.day == 5:
                liste.append(H(g, Decimal("-85000.00"), "EFT GİDEN-GÜNEŞ GAYRİMENKUL A.Ş.-TR330006100519786457841326-KİRA ÖDEMESİ"))
            if g.day == 26:
                liste.append(H(g, Decimal("-148250.00"), "SGK PRİM ÖDEMESİ", "NTAX"))
            if g.weekday() == 2:
                liste.append(H(g, Decimal("-4750.00"), "EFT GİDEN-HIZLI KURYE LTD.ŞTİ.-TR120001000201234567890123-HAFTALIK KURYE"))
        if hesap == "akbank":
            if g.day == 15:
                liste.append(H(g, Decimal("-128430.55"), "KREDİ TAKSİT TAHSİLATI 1234567", "NLDP"))
                liste.append(H(g, Decimal("-46210.10"), "KREDİ FAİZ TAHSİLATI 1234567", "NINT"))
            if g.day == 26:
                liste.append(H(g, Decimal("-212300.00"), "GİB KDV ÖDEMESİ", "NTAX"))
            if g.day == 1:
                liste.append(H(g, Decimal("-850.00"), "HESAP İŞLETİM ÜCRETİ+BSMV", "NCHG"))
        if hesap == "ziraat" and g.day == 10:
            liste.append(H(g, Decimal("-3420.70"), "ENERJİSA ELEKTRİK FATURA ÖDEMESİ"))
        g += timedelta(days=1)

    # Son gün: dikkat çekmesi gereken hareketler
    if hesap == "garanti":
        liste.append(H(bit, Decimal("1250000.00"), f"FAST GELEN-KAYA ALTYAPI İNŞ. A.Ş.-{musteri_iban['KAYA ALTYAPI İNŞ. A.Ş.']}-YILLIK DANIŞMANLIK PEŞİN"))
        liste.append(H(bit, Decimal("-38500.00"), "EFT GİDEN-YENİ TEDARİK DANIŞ. LTD.-TR560004600123456789012345-ÖN ÖDEME"))
        tdr = TEDARIKCILER[0]
        liste.append(H(bit - timedelta(days=1), Decimal("-27600.00"), f"EFT GİDEN-{tdr}-{ted_iban[tdr]}-FATURA 7781"))
        liste.append(H(bit, Decimal("-27600.00"), f"EFT GİDEN-{tdr}-{ted_iban[tdr]}-FATURA 7781"))
        liste.append(H(bit, Decimal("-1850.00"), "HAVALE KOMİSYONU+BSMV", "NCHG"))
    for i, h in enumerate(sorted(liste, key=lambda x: x.tarih)):
        h.ref = f"{hesap[:2].upper()}{h.tarih:%y%m%d}{i:05d}"
    return sorted(liste, key=lambda x: x.tarih)


def _mt_tutar(t: Decimal) -> str:
    return f"{abs(t):.2f}".replace(".", ",")


def _mt940(iban: str, doviz: str, acilis: Decimal, hs: list[H], bas: date, bit: date) -> str:
    bloklar, bakiye, no = [], acilis, 1
    g = bas
    while g <= bit:
        gunun = [h for h in hs if h.tarih == g]
        if not gunun and g.weekday() >= 5:
            g += timedelta(days=1)
            continue
        satir = [f":20:STMT{g:%y%m%d}", f":25:{iban}", f":28C:{no:05d}/001",
                 f":60F:{'C' if bakiye >= 0 else 'D'}{g:%y%m%d}{doviz}{_mt_tutar(bakiye)}"]
        for h in gunun:
            satir.append(f":61:{g:%y%m%d}{g:%m%d}{'C' if h.tutar > 0 else 'D'}{_mt_tutar(h.tutar)}{h.tip}NONREF//{h.ref}")
            satir.append(f":86:{h.metin}")
            bakiye += h.tutar
        satir.append(f":62F:{'C' if bakiye >= 0 else 'D'}{g:%y%m%d}{doviz}{_mt_tutar(bakiye)}")
        satir.append(f":64:{'C' if bakiye >= 0 else 'D'}{g:%y%m%d}{doviz}{_mt_tutar(bakiye)}")
        bloklar.append("\n".join(satir) + "\n-")
        no += 1
        g += timedelta(days=1)
    return "\n".join(bloklar) + "\n"


def _mt942(iban: str, doviz: str, hs: list[H], gun: date) -> str:
    satir = [f":20:INTRA{gun:%y%m%d}", f":25:{iban}", ":28C:00001/001", f":34F:{doviz}0,", f":13D:{gun:%y%m%d}1130+0300"]
    for h in hs:
        satir.append(f":61:{gun:%y%m%d}{gun:%m%d}{'C' if h.tutar > 0 else 'D'}{_mt_tutar(h.tutar)}{h.tip}NONREF//{h.ref}")
        satir.append(f":86:{h.metin}")
    return "\n".join(satir) + "\n-\n"


def uret(klasor: Path, bitis: date | None = None, gun: int = 95, tohum: int = 2026) -> list[Path]:
    rnd = random.Random(tohum)
    bit = bitis or date.today()
    bas = bit - timedelta(days=gun - 1)
    klasor.mkdir(parents=True, exist_ok=True)
    cikti = []

    hesaplar = [
        ("garanti", "Garanti BBVA", "00062", "TRY", Decimal("1850000.00")),
        ("akbank", "Akbank", "00046", "TRY", Decimal("920000.00")),
        ("akbank_usd", "Akbank", "00046", "USD", Decimal("48200.00")),
    ]
    for kod, _ad, bkodu, doviz, acilis in hesaplar:
        iban = iban_uret(rnd, bkodu)
        hs = _hareketler(rnd, bas, bit, kod.split("_")[0], doviz)
        ad = {"garanti": "garanti_try", "akbank": "akbank_try", "akbank_usd": "akbank_usd"}[kod]
        yol = klasor / f"{ad}_mt940.sta"
        yol.write_text(_mt940(iban, doviz, acilis, hs, bas, bit), encoding="utf-8")
        cikti.append(yol)
        if kod == "garanti":
            sabah = [h for h in hs if h.tarih == bit][:3]
            y2 = klasor / "garanti_try_mt942.sta"
            y2.write_text(_mt942(iban, doviz, sabah, bit), encoding="utf-8")
            cikti.append(y2)

    # Ziraat Excel dökümü
    import openpyxl

    iban = iban_uret(rnd, "00010")
    hs = _hareketler(rnd, bas, bit, "ziraat", "TRY")
    bakiye = Decimal("310000.00")
    satirlar = []
    for h in hs:
        bakiye += h.tutar
        satirlar.append((h.tarih.strftime("%d.%m.%Y"), h.metin, float(h.tutar), float(bakiye), h.ref))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Hesap Hareketleri"
    ws.append(["T.C. ZİRAAT BANKASI A.Ş. — HESAP HAREKETLERİ"])
    ws.append([f"Hesap IBAN: {iban}"])
    ws.append([f"Dönem: {bas:%d.%m.%Y} - {bit:%d.%m.%Y}"])
    ws.append([])
    ws.append(["Tarih", "Açıklama", "Tutar", "Bakiye", "Dekont No"])
    for s in reversed(satirlar):
        ws.append(list(s))
    yol = klasor / "ziraat_try.xlsx"
    wb.save(yol)
    cikti.append(yol)
    return cikti
