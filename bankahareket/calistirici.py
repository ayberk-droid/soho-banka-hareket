"""Bir çalışma turu: tüm bağlantılardan veri çek, yükle, aktif kasayı hesapla, sayfayı yaz.

systemd zamanlayıcısı bunu yarım saatte bir çağırır (deploy/bankahareket.timer).
Claude'a bağlı değildir; sunucuda kendi başına çalışır.

Güvenlik ve dayanıklılık:
- Aynı anda tek tur çalışır (dosya kilidi). Önceki tur bitmediyse yeni tur atlanır.
- Bir bankanın hatası diğerlerini durdurmaz; hata sayılır, art arda N hata olursa uyarı üretilir.
- Loglara tutar, IBAN'ın tamamı, kullanıcı kodu veya şifre yazılmaz.
"""
from __future__ import annotations

import fcntl
import os
import smtplib
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime, time
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path

from . import portal, analiz, kasa, kimlik, kur, rapor
from .depo import Depo
from .kategori import Siniflandirici
from .kaynaklar import olustur


def log(mesaj: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {mesaj}", file=sys.stderr, flush=True)


@contextmanager
def kilit(yol: Path):
    yol.parent.mkdir(parents=True, exist_ok=True)
    f = open(yol, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        yield False
        return
    try:
        yield True
    finally:
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()


def mesai_icinde(cfg: dict, simdi: datetime) -> bool:
    c = cfg.get("calisma", {})
    gunler = c.get("gunler", [1, 2, 3, 4, 5])
    bas = time.fromisoformat(c.get("baslangic", "08:00"))
    bit = time.fromisoformat(c.get("bitis", "19:30"))
    return simdi.isoweekday() in gunler and bas <= simdi.time() <= bit


def bildir(cfg: dict, kok: Path, konu: str, metin: str) -> None:
    """Uyarıyı yerel klasöre yazar; ayarlıysa iç e-posta sunucusu üzerinden Ayberk'e gönderir."""
    klasor = kok / "uyarilar"
    klasor.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(klasor / f"{datetime.now():%Y%m%d}.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%H:%M:%S} {konu}\n{metin}\n\n")
    log(f"UYARI: {konu}")
    b = cfg.get("bildirim", {})
    if b.get("tur") != "smtp":
        return
    try:
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = f"[Banka toplayıcı] {konu}", b["gonderen"], ", ".join(b["alicilar"])
        m.set_content(metin)
        with smtplib.SMTP(b["sunucu"], int(b.get("port", 587)), timeout=20) as s:
            s.starttls()
            s.login(b["kullanici"], kimlik.oku("smtp.sifre"))
            s.send_message(m)
    except Exception as e:  # uyarı gönderilemedi diye tur durmasın
        log(f"uyarı e-postası gönderilemedi: {type(e).__name__}")


def tur(cfg: dict, kok: Path, db: Path, simdi: datetime | None = None, zorla: bool = False,
        kur_cevrimici: bool = True) -> int:
    simdi = simdi or datetime.now()
    if not zorla and not mesai_icinde(cfg, simdi):
        log("mesai dışında, tur atlandı")
        return 0
    with kilit(kok / "veri" / "tur.kilit") as alindi:
        if not alindi:
            log("önceki tur hâlâ çalışıyor, bu tur atlandı")
            return 0
        return _tur(cfg, kok, db, simdi, kur_cevrimici)


def _tur(cfg: dict, kok: Path, db: Path, simdi: datetime, kur_cevrimici: bool) -> int:
    depo = Depo(db)
    esik = int(cfg.get("calisma", {}).get("uyari_ardisik_hata", 3))
    hata_sayisi = 0
    kasalar = []
    yayin = Path(cfg.get("calisma", {}).get("kasa_sayfasi", kok / "yayin" / "kasa.html")).parent
    try:
        for firma, fa in cfg.get("firmalar", {}).items():
            sinif = Siniflandirici(fa.get("kurallar"))
            for ba in fa.get("baglantilar", []):
                bid = ba["id"]
                try:
                    kaynak = olustur(ba, kok)
                    d = depo.durum_al(bid)
                    son = datetime.fromisoformat(d["son_basari"]) if d and d["son_basari"] else None
                    e = kaynak.cek(son, simdi)
                    sinif.uygula(e.hareketler)
                    yeni, muk = depo.hareket_ekle(firma, e.hareketler)
                    depo.bakiye_ekle(firma, e.bakiyeler)
                    depo.yukleme_kaydet(firma, ba["banka"], f"tur:{bid}", yeni, muk, e.uyarilar)
                    if hasattr(kaynak, "onayla"):  # ör. işlenen dosyaları arşive taşı (kayıttan sonra)
                        kaynak.onayla()
                    depo.durum_kaydet(bid, firma, ba["banka"], simdi, None)
                    log(f"{bid}: {yeni} yeni hareket, {muk} tekrar, {len(e.uyarilar)} uyarı")
                    for u in e.uyarilar:
                        bildir(cfg, kok, f"{bid} veri kontrolü", u)
                except Exception as ex:
                    hata_sayisi += 1
                    ozet = f"{type(ex).__name__}: {str(ex)[:300]}"
                    n = depo.durum_kaydet(bid, firma, ba["banka"], simdi, ozet)
                    log(f"{bid}: HATA ({n}. kez) {ozet}")
                    if os.environ.get("BANKAHAREKET_DEBUG"):
                        traceback.print_exc()
                    if n == esik:
                        bildir(cfg, kok, f"{ba['banka']} bağlantısı {n} turdur çalışmıyor ({bid})", ozet)
            kurlar = kur.kur_tablosu(fa.get("kurlar_elle"), simdi.date(), cevrimici=kur_cevrimici)
            k = kasa.kasa_hesapla(depo, firma, simdi, kurlar)
            kasa.kaydet(depo, k)
            alt = Decimal(str(fa.get("kasa_alt_sinir_tl", 0)))
            if alt and k["toplam_tl"] < alt:
                bildir(cfg, kok, f"{fa.get('unvan', firma)} aktif kasası alt sınırın altında",
                       f"Aktif kasa {rapor.para(k['toplam_tl'])}, alt sınır {rapor.para(alt)}")
            seri = kasa.gun_ici_seri(depo, firma, simdi.date())
            kasalar.append((fa.get("unvan", firma), k, seri, depo.tum_durumlar(firma)))
            yeni_rapor = _gun_sonu_raporu(cfg, kok, depo, firma, fa, simdi, kurlar)
            if fa.get("portal", True):
                if yeni_rapor:
                    portal.rapor_kopyala(yayin, firma, yeni_rapor)
                portal.firma_sayfasi_yaz(yayin, depo, firma, fa.get("unvan", firma), k, seri, simdi,
                                         int(cfg.get("calisma", {}).get("portal_gun", 30)))
        hedef = Path(cfg.get("calisma", {}).get("kasa_sayfasi", kok / "yayin" / "kasa.html"))
        hedef.parent.mkdir(parents=True, exist_ok=True)
        gecici = hedef.with_suffix(".tmp")
        gecici.write_text(kasa.sayfa(kasalar, simdi), encoding="utf-8")
        gecici.chmod(0o640)
        gecici.replace(hedef)
        log(f"tur bitti: {len(kasalar)} firma, {hata_sayisi} bağlantı hatası")
    finally:
        depo.kapat()
    return hata_sayisi


def _gun_sonu_raporu(cfg, kok, depo, firma, fa, simdi, kurlar) -> Path | None:
    """Ayarlanan saatten sonraki ilk turda günlük raporu bir kez üretir (Claude gerekmez)."""
    saat = cfg.get("calisma", {}).get("gun_sonu_rapor_saati")
    if not saat or simdi.time() < time.fromisoformat(saat):
        return None
    klasor = kok / "raporlar"
    hedef = klasor / f"{firma}_{simdi.date().isoformat()}.html"
    if hedef.exists():
        return None
    klasor.mkdir(parents=True, exist_ok=True, mode=0o700)
    a = analiz.gunluk_analiz(depo, firma, simdi.date(), kurlar, Decimal(str(fa.get("esik_tl", 250000))))
    hedef.with_suffix(".json").write_text(rapor.json_ozet(a), encoding="utf-8")
    hedef.write_text(rapor.html_rapor(a, fa.get("unvan", firma)), encoding="utf-8")
    log(f"{firma}: gün sonu raporu üretildi")
    return hedef
