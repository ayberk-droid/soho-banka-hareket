"""Firma bazında konsolidasyon ve günlük analiz.

Çıktı düz bir sözlüktür (JSON'a yazılabilir). Rapor modülü ve Claude'un yorum
görevi bu sözlüğü okur.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from .depo import Depo
from .model import Hareket, normalize

SIFIR = Decimal("0")


def _tl(tutar: Decimal, doviz: str, kurlar: dict[str, Decimal]) -> Decimal | None:
    k = kurlar.get(doviz)
    return None if k is None else (tutar * k).quantize(Decimal("0.01"))


def _karsi_taraf(h: Hareket) -> str:
    return (h.karsi_taraf_ad or h.karsi_taraf_iban or "").strip()


def _karsi_anahtar(h: Hareket) -> str:
    return h.karsi_taraf_iban or normalize(h.karsi_taraf_ad)


def gunluk_analiz(depo: Depo, firma: str, tarih: date, kurlar: dict[str, Decimal],
                  esik_tl: Decimal = Decimal("250000"), gecmis_gun: int = 120) -> dict:
    gecmis_bas = tarih - timedelta(days=gecmis_gun)
    tum = depo.hareketler(firma, gecmis_bas, tarih)
    bugun = [h for h in tum if h.islem_tarihi == tarih]
    once = [h for h in tum if h.islem_tarihi < tarih]
    uyarilar: list[str] = []

    def tl(h: Hareket) -> Decimal:
        v = _tl(h.tutar, h.doviz, kurlar)
        if v is None:
            uyarilar.append(f"{h.doviz} kuru yok; {h.banka} hareketi TL toplamına eklenmedi")
            return SIFIR
        return v

    # 1) Nakit pozisyonu: hesap bazında rapor günündeki kapanış bakiyesi
    hesaplar = []
    toplam_doviz: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    toplam_tl = SIFIR
    for hs in sorted(depo.hesaplar(firma), key=lambda x: (x["banka"], x["doviz"], x["iban"])):
        bakiye, b_tarih = depo.son_bakiye(firma, hs["iban"], tarih)
        dunku, _ = depo.son_bakiye(firma, hs["iban"], tarih - timedelta(days=1))
        if bakiye is None:
            uyarilar.append(f"{hs['banka']} {hs['iban'][-6:]}: bakiye bilgisi yok")
            continue
        bayat = b_tarih != tarih.isoformat()
        if bayat:
            uyarilar.append(f"{hs['banka']} {hs['iban'][-6:]}: en son bakiye {b_tarih} tarihli (o günden beri hareket yok ya da bugünün verisi gelmedi)")
        b_tl = _tl(bakiye, hs["doviz"], kurlar)
        hesaplar.append({
            "banka": hs["banka"], "iban": hs["iban"], "doviz": hs["doviz"], "bakiye": bakiye,
            "bakiye_tl": b_tl, "degisim": None if dunku is None else bakiye - dunku,
            "bakiye_tarihi": b_tarih, "bayat": bayat, "eksi": bakiye < 0,
        })
        toplam_doviz[hs["doviz"]] += bakiye
        if b_tl is not None:
            toplam_tl += b_tl
    banka_toplam: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    for h in hesaplar:
        if h["bakiye_tl"] is not None:
            banka_toplam[h["banka"]] += h["bakiye_tl"]

    # 2) Gün içi akış ve kategoriler
    giris = sum((tl(h) for h in bugun if h.tutar > 0), SIFIR)
    cikis = sum((tl(h) for h in bugun if h.tutar < 0), SIFIR)
    kategori: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    for h in bugun:
        kategori[h.kategori or "Sınıflandırılmamış"] += tl(h)

    # 3) Önemli hareketler
    buyuk = [h for h in bugun if abs(tl(h)) >= esik_tl]
    gorulen = {_karsi_anahtar(h) for h in once if _karsi_anahtar(h)}
    yeni_karsi = [h for h in bugun if _karsi_anahtar(h) and _karsi_anahtar(h) not in gorulen
                  and h.kategori not in ("Komisyon ve masraf", "Faiz", "Vergi", "SGK")]

    # 4) Mükerrer şüphesi: aynı karşı tarafa aynı tutarda 3 gün içinde ikinci ödeme
    mukerrer = []
    son3 = [h for h in tum if h.islem_tarihi >= tarih - timedelta(days=3) and h.tutar < 0]
    for h in bugun:
        if h.tutar >= 0 or not _karsi_anahtar(h):
            continue
        es = [x for x in son3 if x is not h and _karsi_anahtar(x) == _karsi_anahtar(h)
              and x.tutar == h.tutar and x.doviz == h.doviz]
        if es:
            mukerrer.append((h, es[0]))

    # 5) Banka masrafları: bugünkü toplam ve son 30 günün günlük ortalaması
    masraf_bugun = -sum((tl(h) for h in bugun if h.kategori == "Komisyon ve masraf"), SIFIR)
    m30 = [h for h in once if h.kategori == "Komisyon ve masraf" and h.islem_tarihi >= tarih - timedelta(days=30)]
    masraf_ort = (-sum((tl(h) for h in m30), SIFIR) / 30).quantize(Decimal("0.01"))
    masraf_banka: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    for h in bugun:
        if h.kategori == "Komisyon ve masraf":
            masraf_banka[h.banka] += -tl(h)

    # 6) Kredi ödemeleri
    kredi = [h for h in bugun if h.kategori in ("Kredi taksiti", "Faiz") and h.tutar < 0]

    # 7) Önümüzdeki 7 gün: geçmişte düzenli tekrarlanan çıkışlar
    beklenen = duzenli_odemeler(once + bugun, tarih, kurlar)

    # 8) Karşı taraf sıralaması (son 30 gün)
    son30 = [h for h in tum if h.islem_tarihi > tarih - timedelta(days=30)]
    alicilar, saticilar = Counter(), Counter()
    for h in son30:
        ad = _karsi_taraf(h)
        if not ad or h.kategori in ("Komisyon ve masraf", "Hesaplar arası virman"):
            continue
        (alicilar if h.tutar > 0 else saticilar)[ad] += abs(tl(h))

    # 9) Banka bazında işlem hacmi payı (son 30 gün) — limit görüşmeleri için
    hacim: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    for h in son30:
        if h.kategori != "Hesaplar arası virman":
            hacim[h.banka] += abs(tl(h))
    hacim_toplam = sum(hacim.values(), SIFIR) or Decimal(1)

    return {
        "firma": firma,
        "tarih": tarih.isoformat(),
        "kurlar": {k: v for k, v in kurlar.items() if k != "TRY" and k in toplam_doviz},
        "pozisyon": {
            "toplam_tl": toplam_tl,
            "doviz_bazinda": dict(toplam_doviz),
            "banka_bazinda_tl": dict(sorted(banka_toplam.items(), key=lambda x: -x[1])),
            "hesaplar": hesaplar,
            "eksi_bakiye": [h for h in hesaplar if h["eksi"]],
        },
        "akis": {
            "giris_tl": giris, "cikis_tl": cikis, "net_tl": giris + cikis, "adet": len(bugun),
            "kategori_tl": dict(sorted(kategori.items(), key=lambda x: x[1])),
        },
        "buyuk_hareketler": [_hdict(h, tl(h)) for h in sorted(buyuk, key=lambda x: -abs(tl(x)))],
        "yeni_karsi_taraflar": [_hdict(h, tl(h)) for h in yeni_karsi],
        "mukerrer_suphe": [{"bugun": _hdict(a, tl(a)), "onceki": _hdict(b, tl(b))} for a, b in mukerrer],
        "masraf": {"bugun_tl": masraf_bugun, "gunluk_ort_30_tl": masraf_ort,
                   "yuksek": masraf_ort > 0 and masraf_bugun > 2 * masraf_ort,
                   "banka_bazinda": dict(masraf_banka)},
        "kredi_odemeleri": [_hdict(h, tl(h)) for h in kredi],
        "beklenen_7_gun": beklenen,
        "en_buyuk_alicilar_30g": alicilar.most_common(10),
        "en_buyuk_odemeler_30g": saticilar.most_common(10),
        "banka_hacim_payi_30g": {b: (v / hacim_toplam * 100).quantize(Decimal("0.1"))
                                 for b, v in sorted(hacim.items(), key=lambda x: -x[1])},
        "hareketler": [_hdict(h, tl(h)) for h in bugun],
        "veri_uyarilari": sorted(set(uyarilar)),
        "son_yukleme": depo.son_yukleme(firma),
    }


def duzenli_odemeler(hareketler: list[Hareket], tarih: date, kurlar: dict[str, Decimal], ufuk: int = 7) -> list[dict]:
    """Aynı karşı tarafa en az 3 kez, ~düzenli aralıkla yapılan çıkışlardan sonraki tarihi tahmin et."""
    gruplar: dict[tuple, list[Hareket]] = defaultdict(list)
    for h in hareketler:
        if h.tutar < 0 and (_karsi_anahtar(h) or h.kategori in ("Vergi", "SGK", "Kredi taksiti", "Faiz", "Maaş")):
            gruplar[(_karsi_anahtar(h) or h.kategori, h.kategori, h.doviz)].append(h)
    sonuc = []
    for (anahtar, kat, doviz), hs in gruplar.items():
        tarihler = sorted({h.islem_tarihi for h in hs})
        if len(tarihler) < 3:
            continue
        aralik = [(b - a).days for a, b in zip(tarihler, tarihler[1:])]
        med = median(aralik)
        if med < 5 or max(aralik) - min(aralik) > max(6, med * 0.35):
            continue  # düzensiz
        sonraki = tarihler[-1] + timedelta(days=round(med))
        if tarih < sonraki <= tarih + timedelta(days=ufuk):
            tutar = Decimal(median([h.tutar for h in hs]))
            sonuc.append({
                "tahmini_tarih": sonraki.isoformat(), "karsi_taraf": _karsi_taraf(hs[-1]) or kat,
                "kategori": kat, "tahmini_tutar": tutar, "doviz": doviz,
                "tahmini_tutar_tl": _tl(tutar, doviz, kurlar), "gecmis_adet": len(tarihler),
                "aralik_gun": round(med),
            })
    return sorted(sonuc, key=lambda x: x["tahmini_tarih"])


def _hdict(h: Hareket, tutar_tl: Decimal) -> dict:
    return {
        "tarih": h.islem_tarihi.isoformat(), "banka": h.banka, "iban_son": h.iban[-6:], "tutar": h.tutar,
        "doviz": h.doviz, "tutar_tl": tutar_tl, "kategori": h.kategori, "karsi_taraf": _karsi_taraf(h),
        "aciklama": h.aciklama[:140], "ref": h.banka_ref,
    }
