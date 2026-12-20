"""Komut satırı.

  python -m bankahareket yukle --firma soho --banka "Garanti BBVA" dosya1.sta dosya2.xlsx
  python -m bankahareket rapor --firma soho --tarih 2026-12-10
  python -m bankahareket ornek            # örnek Soho dosyalarını üretir
  python -m bankahareket tur              # bağlantılardan çek + aktif kasa (yarım saatte bir)
  python -m bankahareket drive-kontrol    # Drive bağlantısını dener; Gelen'i okur, gerekirse Kasa/Sistem klasörlerini açar
  python -m bankahareket drive-yetki istemci.json   # Drive izni (bir kez, kendi bilgisayarında)
  python -m bankahareket drive-aktar      # kapalı sisteme geçerken Drive'daki veriyi sunucuya alır

Ortam (sunucu / drive) için bkz. bankahareket/ortam.py ve docs/ortamlar.md.
"""
from __future__ import annotations

import argparse
import os
import sys
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import analiz, kur, rapor
from .depo import Depo
from .kategori import Siniflandirici
from .okuyucular import oku

DEPO_KOKU = Path(__file__).resolve().parent.parent
# Sunucuda veri kökü /var/lib/bankahareket, ayar /etc/bankahareket/firmalar.toml (deploy/ dosyalarına bakın)
KOK = Path(os.environ.get("BANKAHAREKET_KOK", DEPO_KOKU))
AYAR = os.environ.get("BANKAHAREKET_AYAR", str(DEPO_KOKU / "config" / "firmalar.toml"))


def ayarlar(yol: Path) -> dict:
    if not yol.exists():
        ornek = DEPO_KOKU / "config" / "firmalar.example.toml"
        print(f"Uyarı: {yol} yok, örnek ayar dosyası kullanılıyor ({ornek.name}).", file=sys.stderr)
        yol = ornek
    return tomllib.loads(yol.read_text(encoding="utf-8"))


def firma_ayar(cfg: dict, firma: str) -> dict:
    f = cfg.get("firmalar", {}).get(firma)
    if f is None:
        sys.exit(f"'{firma}' ayar dosyasında tanımlı değil.")
    return f


def komut_yukle(args, cfg):
    fa = firma_ayar(cfg, args.firma)
    sinif = Siniflandirici(fa.get("kurallar"))
    depo = Depo(args.db)
    for d in args.dosyalar:
        secenek = {}
        if args.iban:
            secenek["iban"] = args.iban
        if args.doviz:
            secenek["doviz"] = args.doviz
        e = oku(d, args.banka, **secenek)
        sinif.uygula(e.hareketler)
        yeni, mukerrer = depo.hareket_ekle(args.firma, e.hareketler)
        depo.bakiye_ekle(args.firma, e.bakiyeler)
        depo.yukleme_kaydet(args.firma, args.banka, Path(d).name, yeni, mukerrer, e.uyarilar)
        print(f"{Path(d).name}: {yeni} yeni, {mukerrer} mükerrer hareket, {len(e.bakiyeler)} bakiye kaydı")
        for u in e.uyarilar:
            print(f"  ! {u}")
    depo.kapat()


def komut_rapor(args, cfg):
    fa = firma_ayar(cfg, args.firma)
    tarih = date.fromisoformat(args.tarih) if args.tarih else date.today()
    kurlar = kur.kur_tablosu(fa.get("kurlar_elle"), tarih, cevrimici=not args.cevrimdisi)
    depo = Depo(args.db)
    a = analiz.gunluk_analiz(depo, args.firma, tarih, kurlar, Decimal(str(fa.get("esik_tl", 250000))))
    depo.kapat()
    cikti = Path(args.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    taban = cikti / f"{args.firma}_{tarih.isoformat()}"
    yorum = Path(args.yorum).read_text(encoding="utf-8") if args.yorum else ""
    taban.with_suffix(".json").write_text(rapor.json_ozet(a), encoding="utf-8")
    taban.with_suffix(".html").write_text(rapor.html_rapor(a, fa.get("unvan", args.firma), yorum), encoding="utf-8")
    print(f"Rapor: {taban.with_suffix('.html')}\nÖzet:  {taban.with_suffix('.json')}")


def komut_ornek(args, cfg):
    from .ornek import uret

    for y in uret(Path(args.klasor), date.fromisoformat(args.bitis) if args.bitis else date.today()):
        print(y)


def komut_tur(args, cfg):
    from datetime import datetime

    from .calistirici import log, mesai_icinde, tur
    from .ortam import ortam_olustur

    simdi = datetime.fromisoformat(args.simdi) if args.simdi else None
    if not args.zorla and not mesai_icinde(cfg, simdi or datetime.now()):
        log("mesai dışında, tur atlandı")
        return
    o = ortam_olustur(cfg, KOK if not args.kok else Path(args.kok), Path(args.db))
    log(f"ortam: {o.tur}")
    with o.oturum() as (cfg2, kok, db):
        hata = tur(cfg2, kok, db, simdi, True, not args.cevrimdisi)
    sys.exit(1 if hata else 0)


def komut_drive_kontrol(args, cfg):
    from .ortam import DriveOrtam, _islenebilir

    o = DriveOrtam(cfg)
    gelen, cikti, sistem = o.klasorler()
    print(f"Gelen klasörü: {o.d.bilgi(gelen).get('name')}  ·  çıktı ve sistem klasörleri hazır")
    toplam = 0
    for x in sorted(o.d.cocuklar(gelen), key=lambda x: x["name"]):
        if x.get("mimeType") != "application/vnd.google-apps.folder":
            print(f"  ! kökte klasör dışında dosya: {x['name']}")
            continue
        n = sum(1 for f in o.d.cocuklar(x["id"]) if _islenebilir(f))
        toplam += n
        print(f"  {x['name']:<24} {n} dosya")
    print(f"Toplam işlenebilir dosya: {toplam}. Veritabanı: {'var' if o.d.bul(sistem, 'hareket.db') else 'henüz yok'}.")


def komut_drive_yetki(args, cfg):
    from .drive import yetki_al

    hedef = Path(args.cikti)
    icerik = yetki_al(args.istemci)
    eski = os.umask(0o077)
    try:
        hedef.write_text(icerik, encoding="utf-8")
    finally:
        os.umask(eski)
    print(f"İzin {hedef} dosyasına yazıldı. İçeriğini GitHub'da GDRIVE_KIMLIK sırrı olarak kaydedin, "
          "sonra bu dosyayı silin.")


def komut_drive_aktar(args, cfg):
    from .ortam import drive_aktar

    kok = KOK if not args.kok else Path(args.kok)
    s = drive_aktar(cfg, kok, Path(args.db))
    print(f"Veritabanı {'alındı' if s['veritabani'] else 'Drive’da yoktu'}; {s['dosya']} banka dosyası "
          f"{kok / 'arsiv' / 'drive-aktarim'} altına kopyalandı. Drive'daki kopyaları kontrol edip elle silin.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="bankahareket", description="Banka hesap hareketi toplama ve günlük rapor")
    p.add_argument("--ayar", default=AYAR)
    p.add_argument("--db", default=str(KOK / "veri" / "hareket.db"))
    alt = p.add_subparsers(dest="komut", required=True)

    y = alt.add_parser("yukle", help="banka dosyalarını veritabanına yükle")
    y.add_argument("--firma", required=True)
    y.add_argument("--banka", required=True)
    y.add_argument("--iban", help="Excel/CSV dosyasında IBAN yoksa")
    y.add_argument("--doviz", help="Excel/CSV dosyasında döviz sütunu yoksa (varsayılan TRY)")
    y.add_argument("dosyalar", nargs="+")

    r = alt.add_parser("rapor", help="günlük raporu üret")
    r.add_argument("--firma", required=True)
    r.add_argument("--tarih")
    r.add_argument("--cikti", default=str(KOK / "raporlar"))
    r.add_argument("--yorum", help="rapora eklenecek değerlendirme (HTML parçası) dosyası")
    r.add_argument("--cevrimdisi", action="store_true", help="TCMB'ye bağlanma, yalnız elle verilen kurları kullan")

    o = alt.add_parser("ornek", help="örnek (sentetik) Soho banka dosyaları üret")
    o.add_argument("--klasor", default=str(DEPO_KOKU / "ornek_veri"))
    o.add_argument("--bitis")

    t = alt.add_parser("tur", help="tüm bağlantılardan veri çek ve aktif kasayı güncelle (yarım saatte bir)")
    t.add_argument("--zorla", action="store_true", help="mesai saati dışında da çalış")
    t.add_argument("--simdi", help="deneme için zaman (ör. 2026-12-11T10:30)")
    t.add_argument("--kok", help="gelen/, arsiv/, raporlar/, uyarilar/ klasörlerinin kökü")
    t.add_argument("--cevrimdisi", action="store_true")
    t.add_argument("--ortam", choices=["sunucu", "drive"], help="ayardaki/ortam değişkenindeki seçimi geç")

    alt.add_parser("drive-kontrol", help="Drive bağlantısını ve Gelen klasörünü dener")
    dy = alt.add_parser("drive-yetki", help="Drive izni al (bir kez, tarayıcılı bilgisayarda)")
    dy.add_argument("istemci", help="Google Cloud'dan indirilen OAuth istemci JSON dosyası")
    dy.add_argument("--cikti", default="gdrive-kimlik.json")
    da = alt.add_parser("drive-aktar", help="kapalı sisteme geçiş: Drive'daki veritabanı ve dosyaları al")
    da.add_argument("--kok", help="sunucuda veri kökü (varsayılan BANKAHAREKET_KOK)")

    args = p.parse_args(argv)
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    cfg = ayarlar(Path(args.ayar))
    if getattr(args, "ortam", None):
        os.environ["BANKAHAREKET_ORTAM"] = args.ortam
    komut = {"yukle": komut_yukle, "rapor": komut_rapor, "ornek": komut_ornek, "tur": komut_tur,
             "drive-kontrol": komut_drive_kontrol, "drive-yetki": komut_drive_yetki,
             "drive-aktar": komut_drive_aktar}[args.komut]
    try:
        komut(args, cfg)
    except Exception as e:
        if type(e).__name__ != "DriveHatasi" or os.environ.get("BANKAHAREKET_DEBUG"):
            raise
        sys.exit(f"Drive: {e}")


if __name__ == "__main__":
    main()
