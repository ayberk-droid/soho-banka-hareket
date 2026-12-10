"""Günlük firma raporu: e-postaya gömülebilen tek parça HTML ve JSON özet."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from html import escape

AY = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
SEMBOL = {"TRY": "₺", "USD": "$", "EUR": "€", "GBP": "£"}


def para(t: Decimal | None, doviz: str = "TRY", isaret: bool = False) -> str:
    if t is None:
        return "–"
    s = f"{abs(t):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    on = "-" if t < 0 else ("+" if isaret and t > 0 else "")
    return f"{on}{s} {SEMBOL.get(doviz, doviz)}"


def tarih_tr(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {AY[d.month]} {d.year}"


def _json_default(o):
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, date):
        return o.isoformat()
    raise TypeError(type(o))


def json_ozet(analiz: dict) -> str:
    return json.dumps(analiz, ensure_ascii=False, indent=2, default=_json_default)


# --- HTML ---
_CSS_TABLO = "border-collapse:collapse;width:100%;font-size:13px;margin:6px 0 18px"
_TH = "text-align:left;padding:6px 8px;border-bottom:2px solid #1f3a5f;color:#1f3a5f;font-weight:600"
_TD = "padding:6px 8px;border-bottom:1px solid #e5e7eb;vertical-align:top"
_TDR = _TD + ";text-align:right;white-space:nowrap"


def _tablo(basliklar: list[str], satirlar: list[list[str]], sag: set[int] = frozenset()) -> str:
    if not satirlar:
        return '<p style="color:#6b7280;font-size:13px;margin:4px 0 18px">Kayıt yok.</p>'
    th = "".join(f'<th style="{_TH}{";text-align:right" if i in sag else ""}">{escape(b)}</th>' for i, b in enumerate(basliklar))
    tr = "".join(
        "<tr>" + "".join(f'<td style="{_TDR if i in sag else _TD}">{c}</td>' for i, c in enumerate(s)) + "</tr>"
        for s in satirlar
    )
    return f'<table style="{_CSS_TABLO}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def _kutu(etiket: str, deger: str, renk: str = "#1f3a5f") -> str:
    return (f'<td style="padding:10px 12px;border:1px solid #e5e7eb;border-radius:6px;width:25%">'
            f'<div style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em">{escape(etiket)}</div>'
            f'<div style="font-size:18px;font-weight:700;color:{renk};margin-top:2px">{deger}</div></td>')


def _h2(metin: str) -> str:
    return f'<h2 style="font-size:15px;color:#1f3a5f;margin:22px 0 4px;border-left:4px solid #c8a24a;padding-left:8px">{escape(metin)}</h2>'


def html_rapor(a: dict, firma_unvan: str, yorum_html: str = "") -> str:
    p, ak = a["pozisyon"], a["akis"]
    net_renk = "#047857" if ak["net_tl"] >= 0 else "#b91c1c"
    kutular = (
        "<table style='width:100%;border-collapse:separate;border-spacing:6px;margin:8px 0'><tr>"
        + _kutu("Toplam nakit (TL karşılığı)", para(p["toplam_tl"]))
        + _kutu("Bugün giriş", para(ak["giris_tl"]), "#047857")
        + _kutu("Bugün çıkış", para(ak["cikis_tl"]), "#b91c1c")
        + _kutu("Net", para(ak["net_tl"], isaret=True), net_renk)
        + "</tr></table>"
    )
    doviz = " · ".join(para(v, k) for k, v in p["doviz_bazinda"].items())
    kur = " · ".join(f"1 {k} = {para(v)}" for k, v in a.get("kurlar", {}).items())

    hesap_satir = [[
        escape(h["banka"]), escape("…" + h["iban"][-6:]), h["doviz"],
        para(h["bakiye"], h["doviz"]) + (" ⚠" if h["eksi"] else ""),
        para(h["bakiye_tl"]),
        para(h["degisim"], h["doviz"], isaret=True) if h["degisim"] is not None else "–",
        ("<span style='color:#b45309'>" + tarih_tr(h["bakiye_tarihi"]) + "</span>") if h["bayat"] else "güncel",
    ] for h in p["hesaplar"]]

    kat_satir = [[escape(k), para(v, isaret=True)] for k, v in ak["kategori_tl"].items()]

    def hsatir(h):
        return [escape(h["banka"]), escape(h["karsi_taraf"] or "–"), escape(h["kategori"]),
                para(h["tutar"], h["doviz"], isaret=True), escape(h["aciklama"][:110] + ("…" if len(h["aciklama"]) > 110 else ""))]

    dikkat = []
    for h in a["buyuk_hareketler"]:
        dikkat.append(["Büyük tutar"] + hsatir(h))
    for h in a["yeni_karsi_taraflar"]:
        dikkat.append(["İlk kez görülen karşı taraf"] + hsatir(h))
    for m in a["mukerrer_suphe"]:
        dikkat.append([f"Mükerrer olabilir ({tarih_tr(m['onceki']['tarih'])} tarihli aynı ödeme)"] + hsatir(m["bugun"]))
    for h in p["eksi_bakiye"]:
        dikkat.append(["Eksi bakiye", escape(h["banka"]), "–", "–", para(h["bakiye"], h["doviz"]), "Hesap eksiye düştü"])
    m = a["masraf"]
    if m["yuksek"]:
        dikkat.append(["Banka masrafı yüksek", "–", "–", "Komisyon ve masraf", para(-m["bugun_tl"]),
                       f"Son 30 gün günlük ortalaması {para(m['gunluk_ort_30_tl'])}"])

    beklenen = [[tarih_tr(b["tahmini_tarih"]), escape(b["karsi_taraf"]), escape(b["kategori"]),
                 para(b["tahmini_tutar"], b["doviz"]), f"{b['gecmis_adet']} kez, ~{b['aralik_gun']} günde bir"]
                for b in a["beklenen_7_gun"]]
    beklenen_toplam = sum((b["tahmini_tutar_tl"] or 0 for b in a["beklenen_7_gun"]), Decimal(0))

    hacim = [[escape(b), f"%{str(v).replace('.', ',')}"] for b, v in a["banka_hacim_payi_30g"].items()]
    alici = [[escape(ad), para(Decimal(t))] for ad, t in a["en_buyuk_alicilar_30g"][:5]]
    odeme = [[escape(ad), para(Decimal(t))] for ad, t in a["en_buyuk_odemeler_30g"][:5]]
    tum = [hsatir(h) for h in a["hareketler"]]
    uyari = "".join(f"<li>{escape(u)}</li>" for u in a["veri_uyarilari"])

    yorum = (_h2("Değerlendirme") + f'<div style="font-size:14px;line-height:1.55">{yorum_html}</div>') if yorum_html else ""

    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>{escape(firma_unvan)} günlük banka raporu</title></head>
<body style="margin:0;background:#f3f4f6;font-family:Segoe UI,Arial,sans-serif;color:#111827">
<div style="max-width:860px;margin:0 auto;background:#fff;padding:24px 28px">
<div style="border-bottom:3px solid #1f3a5f;padding-bottom:10px;margin-bottom:6px">
<div style="font-size:12px;color:#c8a24a;font-weight:700;letter-spacing:.08em">SOHO DANIŞMANLIK · GÜNLÜK BANKA RAPORU</div>
<div style="font-size:22px;font-weight:700;color:#1f3a5f">{escape(firma_unvan)}</div>
<div style="font-size:13px;color:#6b7280">{tarih_tr(a['tarih'])} · {ak['adet']} hareket · {len(p['hesaplar'])} hesap</div>
</div>
{kutular}
<div style="font-size:12px;color:#6b7280">Döviz bazında: {doviz or '–'}{(' · Kur (TCMB döviz alış): ' + kur) if kur else ''}</div>
{yorum}
{_h2('Dikkat edilmesi gerekenler')}
{_tablo(['Konu', 'Banka', 'Karşı taraf', 'Kategori', 'Tutar', 'Açıklama'], dikkat, {4})}
{_h2('Hesap bakiyeleri')}
{_tablo(['Banka', 'Hesap', 'Döviz', 'Bakiye', 'TL karşılığı', 'Düne göre', 'Veri'], hesap_satir, {3, 4, 5})}
{_h2('Bugünün akışı (kategori bazında, TL)')}
{_tablo(['Kategori', 'Tutar'], kat_satir, {1})}
{_h2('Önümüzdeki 7 gün beklenen ödemeler')}
{_tablo(['Tahmini tarih', 'Karşı taraf', 'Kategori', 'Tahmini tutar', 'Dayanak'], beklenen, {3})}
{('<p style="font-size:13px;margin:-10px 0 16px">Beklenen toplam çıkış: <b>' + para(beklenen_toplam) + '</b></p>') if beklenen else ''}
{_h2('Son 30 gün: banka bazında işlem hacmi payı')}
{_tablo(['Banka', 'Pay'], hacim, {1})}
<table style="width:100%"><tr><td style="width:50%;vertical-align:top;padding-right:8px">{_h2('En çok tahsilat yapılan (30 gün)')}{_tablo(['Karşı taraf', 'Tutar'], alici, {1})}</td>
<td style="width:50%;vertical-align:top;padding-left:8px">{_h2('En çok ödeme yapılan (30 gün)')}{_tablo(['Karşı taraf', 'Tutar'], odeme, {1})}</td></tr></table>
{_h2('Bugünün tüm hareketleri')}
{_tablo(['Banka', 'Karşı taraf', 'Kategori', 'Tutar', 'Açıklama'], tum, {3})}
{(_h2('Veri kontrol notları') + '<ul style="font-size:12px;color:#92400e">' + uyari + '</ul>') if uyari else ''}
<p style="font-size:11px;color:#9ca3af;margin-top:24px;border-top:1px solid #e5e7eb;padding-top:8px">
Bu rapor bankalardan doğrudan alınan hesap hareketlerinden otomatik hazırlanmıştır. Gizlidir; yalnızca firmanın yetkili kişileri içindir.</p>
</div></body></html>"""
