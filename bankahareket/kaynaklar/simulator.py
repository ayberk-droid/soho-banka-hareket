"""Banka simülatörü: gerçek banka erişimi gelmeden yarım saatlik akışı uçtan uca denemek için.

Web servis gibi davranır: çağrıldığı ana kadar gerçekleşmiş hareketleri ve
anlık bakiyeyi döndürür. Hareketler tarih ve bağlantı kimliğinden üretildiği
için aynı gün tekrar çağrıldığında aynı hareketler gelir (mükerrer kontrolü
sınanır). Veriler uydurmadır.
"""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from ..model import Bakiye, Ekstre, Hareket

KARSI = ["YILDIZ MADENCİLİK LTD.ŞTİ.", "KAYA ALTYAPI İNŞ. A.Ş.", "MAVİ BİLİŞİM LTD.ŞTİ.",
         "ATLAS OFİS MALZ. A.Ş.", "DEMİR TEKSTİL SAN. A.Ş.", "PRİZMA REKLAM LTD."]


class SimulatorKaynagi:
    def __init__(self, ayar: dict):
        self.id = ayar["id"]
        self.banka = ayar["banka"]
        self.iban = ayar.get("iban", "TR000000000000000000000000")
        self.doviz = ayar.get("doviz", "TRY")
        self.baslangic = date.fromisoformat(ayar.get("baslangic", "2026-12-01"))
        self.acilis = Decimal(str(ayar.get("acilis_bakiye", 1_000_000)))

    def _gun(self, g: date) -> list[tuple[datetime, Hareket]]:
        rnd = random.Random(f"{self.id}-{g.isoformat()}")
        if g.weekday() >= 5:
            return []
        sonuc = []
        for i in range(rnd.randint(3, 9)):
            an = datetime.combine(g, time(8, 30)) + timedelta(minutes=rnd.randint(0, 600))
            giris = rnd.random() < 0.5
            k = rnd.choice(KARSI)
            tutar = Decimal(rnd.randrange(2_000, 90_000, 50)) * (1 if giris else -1)
            metin = f"{'FAST GELEN' if giris else 'EFT GİDEN'}-{k}-{'TAHSİLAT' if giris else 'ÖDEME'}"
            sonuc.append((an, Hareket(self.iban, self.banka, g, tutar, self.doviz, g, metin, k,
                                      islem_tipi="FAST" if giris else "EFT",
                                      banka_ref=f"SIM{g:%y%m%d}{i:03d}", kaynak="simulator")))
            if not giris:
                sonuc.append((an, Hareket(self.iban, self.banka, g, Decimal("-9.45"), self.doviz, g,
                                          "EFT ÜCRETİ+BSMV", banka_ref=f"SIM{g:%y%m%d}{i:03d}M",
                                          kaynak="simulator")))
        return sorted(sonuc, key=lambda x: x[0])

    def _acilis(self, g: date) -> Decimal:
        b, d = self.acilis, self.baslangic
        while d < g:
            b += sum((h.tutar for _, h in self._gun(d)), Decimal(0))
            d += timedelta(days=1)
        return b

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        e = Ekstre()
        bas = max(self.baslangic, (son_basari.date() - timedelta(days=1)) if son_basari else self.baslangic)
        g = bas
        while g <= simdi.date():
            acilis = self._acilis(g)
            gunun = [h for an, h in self._gun(g) if an <= simdi]
            e.hareketler.extend(gunun)
            kapanis = acilis + sum((h.tutar for h in gunun), Decimal(0))
            if g < simdi.date():
                e.bakiyeler.append(Bakiye(self.iban, self.banka, g, kapanis, self.doviz, "kapanis", "simulator"))
            else:
                e.bakiyeler.append(Bakiye(self.iban, self.banka, g, kapanis, self.doviz, "anlik", "simulator",
                                          zaman=simdi))
            g += timedelta(days=1)
        return e
