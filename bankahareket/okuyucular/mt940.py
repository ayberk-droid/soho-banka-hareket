"""SWIFT MT940 (gün sonu) ve MT942 (gün içi) ekstre okuyucu.

Dış kütüphane kullanmaz. Türk bankalarının :86: alanındaki serbest metinden
karşı taraf IBAN'ı, VKN'si ve adı mümkün olduğunca çıkarılır; bankaya özel
kalıplar `ozel_kaliplar` ile eklenebilir.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from ..model import Bakiye, Ekstre, Hareket, ondalik

_ETIKET = re.compile(r"^:(\d{2}[A-Z]?):", re.M)

# :61:YYMMDD[MMDD]D/C/RD/RC[fon kodu]tutar Nxxx müşteri_ref[//banka_ref][\nek bilgi]
_SATIR61 = re.compile(
    r"^(?P<valor>\d{6})(?P<kayit>\d{4})?"
    r"(?P<isaret>RC|RD|C|D)(?P<fon>[A-Z])?"
    r"(?P<tutar>\d+(?:,\d{0,2})?)"
    r"(?P<tip>[NSF][A-Z0-9]{3})"
    r"(?P<musteri_ref>[^/\n]*)(?://(?P<banka_ref>[^\n]*))?"
    r"(?:\n(?P<ek>.*))?$",
    re.S,
)
_BAKIYE = re.compile(r"^(?P<isaret>[CD])(?P<tarih>\d{6})(?P<doviz>[A-Z]{3})(?P<tutar>[\d,]+)$")
_IBAN = re.compile(r"TR\d{2}\s?(?:\d{4}\s?){5}\d{2}")
_VKN = re.compile(r"(?:VKN|VN|V\.K\.N\.?|TCKN|VERGI NO)\s*[:\-]?\s*(\d{10,11})", re.I)

# Sık görülen :86: kalıpları: "GÖNDEREN: X", "ALICI: X", "FAST GELEN-X-TR..-açıklama"
_KALIPLAR = [
    re.compile(r"(?:GÖNDEREN|GONDEREN|GÖND\.|ALICI|ALAN|KARŞI TARAF|KARSI TARAF)\s*[:\-]\s*(?P<ad>[^/;|\n]+)", re.I),
    re.compile(r"^(?:EFT|FAST|HAVALE|SWIFT|VİRMAN|VIRMAN)\s+(?:GELEN|GİDEN|GIDEN|GLN|GDN)\s*[-/]\s*(?P<ad>[^-/]+)", re.I),
]

_TIP_KODU = {
    "NTRF": "TRANSFER", "NMSC": "DIGER", "NCHG": "MASRAF", "NINT": "FAIZ",
    "NCHK": "CEK", "NLDP": "KREDI", "NCOM": "KOMISYON", "NTAX": "VERGI",
    "NPOS": "POS", "NSAL": "MAAS", "NEFT": "EFT", "NFST": "FAST",
}


def _tarih(yymmdd: str) -> date:
    return date(2000 + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))


def _bloklar(metin: str) -> list[str]:
    """Bir dosyada birden çok mesaj olabilir; her biri :20: ile başlar."""
    metin = metin.replace("\r\n", "\n").replace("\r", "\n")
    # SWIFT zarfı ({1:...}{4:\n ... -}) varsa içini al
    metin = re.sub(r"\{[1-3]:[^}]*\}", "", metin)
    metin = metin.replace("{4:", "").replace("-}", "")
    parcalar = re.split(r"(?=^:20:)", metin, flags=re.M)
    return [p for p in parcalar if p.strip().startswith(":20:")]


def _alanlar(blok: str) -> list[tuple[str, str]]:
    sonuc = []
    eslesmeler = list(_ETIKET.finditer(blok))
    for i, m in enumerate(eslesmeler):
        bas = m.end()
        son = eslesmeler[i + 1].start() if i + 1 < len(eslesmeler) else len(blok)
        deger = blok[bas:son].strip("\n")
        sonuc.append((m.group(1), deger.rstrip()))
    return sonuc


def _iban_al(alan25: str) -> str:
    m = _IBAN.search(alan25.replace(" ", ""))
    return m.group(0).replace(" ", "") if m else alan25.strip().replace(" ", "")


def detay_coz(metin86: str, ozel_kaliplar: list[re.Pattern] | None = None) -> dict:
    tek = " ".join(metin86.split("\n"))
    # ?20?21 ... alt alan yapısı varsa sadeleştir
    if re.search(r"\?\d{2}", tek):
        tek = re.sub(r"\?\d{2}", " ", tek)
    tek = re.sub(r"\s+", " ", tek).strip()
    d = {"aciklama": tek, "karsi_taraf_ad": "", "karsi_taraf_iban": "", "karsi_taraf_vkn": ""}
    m = _IBAN.search(tek)
    if m:
        d["karsi_taraf_iban"] = m.group(0).replace(" ", "")
    m = _VKN.search(tek)
    if m:
        d["karsi_taraf_vkn"] = m.group(1)
    for kalip in (ozel_kaliplar or []) + _KALIPLAR:
        m = kalip.search(tek)
        if m and m.group("ad").strip():
            d["karsi_taraf_ad"] = m.group("ad").strip(" -/")
            break
    return d


def oku(yol: str | Path, banka: str, ozel_kaliplar: list[re.Pattern] | None = None) -> Ekstre:
    metin = Path(yol).read_text(encoding="utf-8", errors="replace")
    return oku_metin(metin, banka, ozel_kaliplar)


def oku_metin(metin: str, banka: str, ozel_kaliplar: list[re.Pattern] | None = None) -> Ekstre:
    ekstre = Ekstre()
    for blok in _bloklar(metin):
        alanlar = _alanlar(blok)
        iban, doviz = "", "TRY"
        acilis: Decimal | None = None
        kapanis: Decimal | None = None
        kaynak = "mt940"
        bloktaki: list[Hareket] = []
        son: Hareket | None = None
        for etiket, deger in alanlar:
            if etiket == "25":
                iban = _iban_al(deger)
            elif etiket in ("34F", "13D"):
                kaynak = "mt942"
            elif etiket in ("60F", "60M"):
                m = _BAKIYE.match(deger.replace("\n", ""))
                if m:
                    doviz = m["doviz"]
                    acilis = ondalik(m["tutar"]) * (-1 if m["isaret"] == "D" else 1)
                    ekstre.bakiyeler.append(Bakiye(iban, banka, _tarih(m["tarih"]), acilis, doviz, "acilis", kaynak))
            elif etiket in ("62F", "62M", "64"):
                m = _BAKIYE.match(deger.replace("\n", ""))
                if m:
                    doviz = m["doviz"]
                    tutar = ondalik(m["tutar"]) * (-1 if m["isaret"] == "D" else 1)
                    tur = "kullanilabilir" if etiket == "64" else "kapanis"
                    if etiket.startswith("62"):
                        kapanis = tutar
                    ekstre.bakiyeler.append(Bakiye(iban, banka, _tarih(m["tarih"]), tutar, doviz, tur, kaynak))
            elif etiket == "34F":
                pass
            elif etiket == "61":
                m = _SATIR61.match(deger)
                if not m:
                    ekstre.uyarilar.append(f"{banka} {iban}: okunamayan :61: satırı: {deger[:60]!r}")
                    son = None
                    continue
                tutar = ondalik(m["tutar"])
                if m["isaret"] in ("D", "RC"):
                    tutar = -tutar
                valor = _tarih(m["valor"])
                kayit = valor
                if m["kayit"]:
                    ay, gun = int(m["kayit"][:2]), int(m["kayit"][2:])
                    yil = valor.year + (1 if ay < valor.month - 6 else 0) - (1 if ay > valor.month + 6 else 0)
                    kayit = date(yil, ay, gun)
                son = Hareket(
                    iban=iban, banka=banka, islem_tarihi=kayit, valor=valor, tutar=tutar, doviz=doviz,
                    islem_tipi=_TIP_KODU.get(m["tip"], m["tip"]),
                    banka_ref=(m["banka_ref"] or m["musteri_ref"] or "").strip(),
                    kaynak=kaynak,
                )
                bloktaki.append(son)
            elif etiket == "86" and son is not None:
                for k, v in detay_coz(deger, ozel_kaliplar).items():
                    setattr(son, k, v)
        # MT942'de :60: yoksa döviz kodu :34F:'ten gelir
        for etiket, deger in alanlar:
            if etiket == "34F" and re.match(r"[A-Z]{3}", deger):
                for h in bloktaki:
                    h.doviz = deger[:3]
        # Aynı blokta birebir aynı hareketlere sıra numarası ver
        sayac: dict[tuple, int] = {}
        for h in bloktaki:
            k = (h.islem_tarihi, h.tutar, h.banka_ref, h.aciklama)
            h.sira = sayac.get(k, 0)
            sayac[k] = h.sira + 1
            h.iban = h.iban or iban
        # Bakiye zinciri: açılış + hareketler = kapanış
        if acilis is not None and kapanis is not None:
            toplam = acilis + sum((h.tutar for h in bloktaki), Decimal("0"))
            if toplam != kapanis:
                ekstre.uyarilar.append(
                    f"{banka} {iban}: bakiye zinciri tutmuyor (açılış {acilis} + hareketler = {toplam}, kapanış {kapanis})"
                )
        ekstre.hareketler.extend(bloktaki)
    return ekstre
