"""Döviz kurları: doğrudan TCMB'nin günlük kur dosyasından (aracı yok).

Ağ yoksa veya hafta sonu/tatil ise config'teki elle verilen kurlar kullanılır.
"""
from __future__ import annotations

import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from decimal import Decimal

TCMB_URL = "https://www.tcmb.gov.tr/kurlar/{yyyymm}/{ddmmyyyy}.xml"
TCMB_BUGUN = "https://www.tcmb.gov.tr/kurlar/today.xml"


def tcmb_kurlari(tarih: date | None = None, zaman_asimi: float = 8.0, geri_gun: int = 5) -> dict[str, Decimal]:
    """Döviz alış kurları (TRY karşılığı). Tatil günlerinde geriye doğru en yakın iş gününü dener."""
    denemeler = []
    if tarih is None:
        denemeler.append(TCMB_BUGUN)
        tarih = date.today()
    for i in range(geri_gun + 1):
        g = tarih - timedelta(days=i)
        denemeler.append(TCMB_URL.format(yyyymm=g.strftime("%Y%m"), ddmmyyyy=g.strftime("%d%m%Y")))
    for url in denemeler:
        try:
            with urllib.request.urlopen(url, timeout=zaman_asimi) as yanit:
                kok = ET.fromstring(yanit.read())
        except Exception:
            continue
        kurlar = {"TRY": Decimal(1)}
        for c in kok.findall("Currency"):
            kod = c.get("CurrencyCode") or c.get("Kod")
            birim = Decimal(c.findtext("Unit") or "1")
            alis = c.findtext("ForexBuying")
            if kod and alis:
                kurlar[kod] = Decimal(alis) / birim
        if len(kurlar) > 1:
            return kurlar
    return {}


def kur_tablosu(elle: dict[str, float | str] | None, tarih: date | None = None, cevrimici: bool = True) -> dict[str, Decimal]:
    kurlar = {"TRY": Decimal(1)}
    if elle:
        kurlar.update({k: Decimal(str(v)) for k, v in elle.items()})
    if cevrimici:
        kurlar.update(tcmb_kurlari(tarih))
    return kurlar
