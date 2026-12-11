"""Aktif kasa bakiyesi: her turda (yarım saatte bir) hesap bazında güncel bakiye.

Bir hesabın aktif bakiyesi şu sırayla bulunur:
1. Banka bugün için anlık bakiye bildirdiyse (web servis) en yenisi.
2. Bugünün kapanış bakiyesi geldiyse (gün sonu MT940) o.
3. Önceki en yakın kapanış bakiyesi + o günden bugüne kadarki hareketler
   (gün içi MT942 veya Excel dökümü ile).
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from html import escape

from .depo import Depo
from .rapor import para

SIFIR = Decimal(0)


def hesap_aktif_bakiye(depo: Depo, firma: str, iban: str, simdi: datetime) -> dict:
    bugun = simdi.date()
    anlik, zaman = depo.son_anlik(firma, iban, bugun)
    if anlik is not None:
        return {"bakiye": anlik, "dayanak": "bankanın anlık bakiyesi", "zaman": zaman}
    kap, kt = depo.son_bakiye(firma, iban, bugun)
    if kap is not None and kt == bugun.isoformat():
        return {"bakiye": kap, "dayanak": "bugünün gün sonu bakiyesi", "zaman": kt}
    once, ot = depo.son_kapanis_once(firma, iban, bugun)
    if once is None:
        return {"bakiye": None, "dayanak": "bakiye bilgisi yok", "zaman": None}
    toplam = depo.hareket_toplami(firma, iban, ot, bugun)
    return {"bakiye": once + toplam, "dayanak": f"{ot} kapanışı + sonraki hareketler", "zaman": ot}


def kasa_hesapla(depo: Depo, firma: str, simdi: datetime, kurlar: dict[str, Decimal]) -> dict:
    hesaplar, toplam_tl = [], SIFIR
    doviz: dict[str, Decimal] = {}
    for hs in sorted(depo.hesaplar(firma), key=lambda x: (x["banka"], x["doviz"], x["iban"])):
        ab = hesap_aktif_bakiye(depo, firma, hs["iban"], simdi)
        kur = kurlar.get(hs["doviz"])
        tl = None if ab["bakiye"] is None or kur is None else (ab["bakiye"] * kur).quantize(Decimal("0.01"))
        hesaplar.append({**hs, **ab, "bakiye_tl": tl})
        if ab["bakiye"] is not None:
            doviz[hs["doviz"]] = doviz.get(hs["doviz"], SIFIR) + ab["bakiye"]
        if tl is not None:
            toplam_tl += tl
    bugun = depo.hareketler(firma, simdi.date(), simdi.date())
    giris = sum((h.tutar * kurlar.get(h.doviz, SIFIR) for h in bugun if h.tutar > 0), SIFIR)
    cikis = sum((h.tutar * kurlar.get(h.doviz, SIFIR) for h in bugun if h.tutar < 0), SIFIR)
    return {
        "firma": firma, "zaman": simdi.isoformat(timespec="seconds"), "toplam_tl": toplam_tl,
        "doviz": doviz, "hesaplar": hesaplar, "bugun_giris_tl": giris.quantize(Decimal("0.01")),
        "bugun_cikis_tl": cikis.quantize(Decimal("0.01")), "bugun_adet": len(bugun),
        "son_hareketler": [
            {"banka": h.banka, "tutar": h.tutar, "doviz": h.doviz, "aciklama": h.aciklama[:90],
             "karsi_taraf": h.karsi_taraf_ad} for h in bugun[-12:][::-1]
        ],
    }


def kaydet(depo: Depo, kasa: dict) -> None:
    detay = json.dumps(kasa, ensure_ascii=False, default=lambda o: str(o) if isinstance(o, Decimal) else o)
    depo.kasa_kaydet(kasa["firma"], datetime.fromisoformat(kasa["zaman"]), kasa["toplam_tl"], detay)


def _cizgi(seri: list[tuple[str, Decimal]], gen: int = 260, yuk: int = 48) -> str:
    if len(seri) < 2:
        return ""
    degerler = [float(v) for _, v in seri]
    lo, hi = min(degerler), max(degerler)
    aralik = (hi - lo) or 1
    nokta = " ".join(f"{i * gen / (len(degerler) - 1):.1f},{yuk - (v - lo) / aralik * (yuk - 6) - 3:.1f}"
                     for i, v in enumerate(degerler))
    return (f'<svg width="{gen}" height="{yuk}" viewBox="0 0 {gen} {yuk}" role="img" aria-label="Gün içi kasa">'
            f'<polyline fill="none" stroke="#1f3a5f" stroke-width="2" points="{nokta}"/></svg>')


def sayfa(kasalar: list[tuple[str, dict, list, list[dict]]], simdi: datetime, yenile_sn: int = 300,
          baslik: str = "Aktif kasa", ek_html: str = "",
          dipnot: str = "Gizli. Yalnız Soho iç ağından görüntülenir.") -> str:
    """kasalar: (firma unvanı, kasa sözlüğü, gün içi seri, bağlantı durumları)."""
    bloklar = []
    genel = sum((k["toplam_tl"] for _, k, _, _ in kasalar), SIFIR)
    for unvan, k, seri, durumlar in kasalar:
        satir = "".join(
            f"<tr><td>{escape(h['banka'])}</td><td>…{escape(h['iban'][-6:])}</td>"
            f"<td class=r>{para(h['bakiye'], h['doviz'])}</td><td class=r>{para(h['bakiye_tl'])}</td>"
            f"<td class=k>{escape(h['dayanak'])}</td></tr>" for h in k["hesaplar"])
        hareket = "".join(
            f"<tr><td>{escape(h['banka'])}</td><td>{escape(h['karsi_taraf'] or h['aciklama'][:40])}</td>"
            f"<td class='r {'g' if h['tutar'] > 0 else 'c'}'>{para(h['tutar'], h['doviz'], True)}</td></tr>"
            for h in k["son_hareketler"])
        durum = "".join(
            f"<li class='{'hata' if d['ardisik_hata'] else ''}'>{escape(d['banka'])} ({escape(d['id'])}): "
            + (f"{d['ardisik_hata']} turdur hata — {escape((d['son_hata'] or '')[:120])}" if d["ardisik_hata"]
               else f"son başarılı çekim {escape((d['son_basari'] or '')[11:16])}") + "</li>"
            for d in durumlar)
        bloklar.append(f"""
<section><h2>{escape(unvan)}</h2>
<div class=kutular><div><span>Aktif kasa (TL karşılığı)</span><b>{para(k['toplam_tl'])}</b>{_cizgi(seri)}</div>
<div><span>Bugün giriş</span><b class=g>{para(k['bugun_giris_tl'])}</b></div>
<div><span>Bugün çıkış</span><b class=c>{para(k['bugun_cikis_tl'])}</b></div>
<div><span>Döviz bazında</span><b class=kucuk>{' · '.join(para(v, d) for d, v in k['doviz'].items()) or '–'}</b></div></div>
<table><thead><tr><th>Banka</th><th>Hesap</th><th class=r>Bakiye</th><th class=r>TL karşılığı</th><th>Dayanak</th></tr></thead><tbody>{satir}</tbody></table>
<h3>Bugünün son hareketleri</h3><table><tbody>{hareket or '<tr><td>Henüz hareket yok</td></tr>'}</tbody></table>
""" + (f"<h3>Bağlantılar</h3><ul class=durum>{durum}</ul>" if durumlar else "") + "</section>")
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="{yenile_sn}"><meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(baslik)}</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f3f4f6;color:#111827}}
header{{background:#1f3a5f;color:#fff;padding:14px 20px}}header b{{font-size:20px}}header span{{color:#c8a24a;margin-left:10px}}
main{{max-width:980px;margin:0 auto;padding:12px}}section{{background:#fff;border-radius:8px;padding:14px 18px;margin:12px 0}}
h2{{margin:0 0 8px;color:#1f3a5f;font-size:18px}}h3{{font-size:13px;color:#1f3a5f;margin:14px 0 4px}}
.kutular{{display:flex;flex-wrap:wrap;gap:8px}}.kutular div{{flex:1 1 200px;border:1px solid #e5e7eb;border-radius:6px;padding:8px 10px}}
.kutular span{{display:block;font-size:11px;color:#6b7280;text-transform:uppercase}}.kutular b{{font-size:20px;color:#1f3a5f}}.kutular b.kucuk{{font-size:14px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}}td,th{{padding:5px 6px;border-bottom:1px solid #eee;text-align:left}}
.r{{text-align:right;white-space:nowrap}}.k{{color:#6b7280;font-size:12px}}.g{{color:#047857}}.c{{color:#b91c1c}}
.durum{{font-size:12px;color:#374151;padding-left:18px}}.durum .hata{{color:#b91c1c;font-weight:600}}</style></head>
<body><header><b>{escape(baslik)}</b><span>{simdi:%d.%m.%Y %H:%M} itibarıyla · toplam {para(genel)}</span></header>
<main>{''.join(bloklar)}{ek_html}<p style="font-size:11px;color:#9ca3af">{escape(dipnot)} Sayfa {yenile_sn // 60} dakikada bir yenilenir; veriler yarım saatte bir bankalardan çekilir.</p></main></body></html>"""


def gun_ici_seri(depo: Depo, firma: str, gun: date) -> list[tuple[str, Decimal]]:
    return depo.kasa_gecmis(firma, gun)

