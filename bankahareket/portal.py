"""Müşteri portalı: her firmaya yalnız kendi kasası ve hareketleri.

Her turda firma başına `<yayin>/firmalar/<firma>/index.html` (aktif kasa + son 30 gün
hareketleri) ve günlük raporların kopyası yazılır. Sayfalar statik dosyadır; sunucuda
uygulama, veritabanı bağlantısı veya form yoktur. Erişim nginx'te firma başına ayrı
parola dosyasıyla, ağ düzeyinde de firma başına ayrı WireGuard anahtarıyla ayrılır
(deploy/nginx-kasa.conf, docs/musteri-portali.md).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from . import kasa
from .depo import Depo
from .rapor import para

FIRMA_ADI = re.compile(r"^[a-z0-9-]{2,40}$")


def guvenli_ad(firma: str) -> str:
    """Klasör adı olarak kullanılacak firma kodu: yalnız küçük harf, rakam, tire."""
    if not FIRMA_ADI.match(firma):
        raise ValueError(f"firma kodu portal için uygun değil: {firma!r} (küçük harf, rakam, tire)")
    return firma


def hareket_tablosu(depo: Depo, firma: str, simdi: datetime, gun: int = 30) -> str:
    hs = depo.hareketler(firma, (simdi - timedelta(days=gun)).date(), simdi.date())
    hs.sort(key=lambda h: (h.islem_tarihi, h.sira), reverse=True)
    satirlar = "".join(
        f"<tr><td>{h.islem_tarihi:%d.%m.%Y}</td><td>{escape(h.banka)}</td><td>…{escape(h.iban[-6:])}</td>"
        f"<td>{escape(h.karsi_taraf_ad or h.aciklama[:60])}</td><td>{escape(h.kategori or '')}</td>"
        f"<td class='r {'g' if h.tutar > 0 else 'c'}'>{para(h.tutar, h.doviz, True)}</td></tr>"
        for h in hs[:1000])
    return (f"<section><h2>Son {gun} günün hareketleri</h2>"
            "<table><thead><tr><th>Tarih</th><th>Banka</th><th>Hesap</th><th>Karşı taraf / açıklama</th>"
            f"<th>Kategori</th><th class=r>Tutar</th></tr></thead><tbody>"
            f"{satirlar or '<tr><td colspan=6>Bu dönemde hareket yok</td></tr>'}</tbody></table></section>")


def rapor_listesi(firma_klasoru: Path) -> str:
    raporlar = sorted((firma_klasoru / "raporlar").glob("*.html"), reverse=True)[:60]
    if not raporlar:
        return ""
    li = "".join(f"<li><a href='raporlar/{escape(r.name)}'>{escape(r.stem)}</a></li>" for r in raporlar)
    return f"<section><h2>Günlük raporlar</h2><ul>{li}</ul></section>"


def _yaz(hedef: Path, icerik: str) -> None:
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_suffix(".tmp")
    gecici.write_text(icerik, encoding="utf-8")
    gecici.chmod(0o640)
    gecici.replace(hedef)


def firma_sayfasi_yaz(yayin: Path, depo: Depo, firma: str, unvan: str, k: dict, seri: list,
                      simdi: datetime, gun: int = 30) -> Path:
    klasor = yayin / "firmalar" / guvenli_ad(firma)
    ek = hareket_tablosu(depo, firma, simdi, gun) + rapor_listesi(klasor)
    # Firma sayfasında bağlantı hata ayrıntıları gösterilmez (iç bilgi); yalnız kasa ve hareketler.
    html = kasa.sayfa([(unvan, k, seri, [])], simdi, baslik=f"{unvan} · nakit durumu", ek_html=ek,
                      dipnot="Gizlidir; yalnız firmanıza tanımlı kullanıcılar görür. Soho Danışmanlık.")
    hedef = klasor / "index.html"
    _yaz(hedef, html)
    return hedef


def rapor_kopyala(yayin: Path, firma: str, rapor_dosyasi: Path) -> None:
    hedef = yayin / "firmalar" / guvenli_ad(firma) / "raporlar" / rapor_dosyasi.name
    _yaz(hedef, rapor_dosyasi.read_text(encoding="utf-8"))
