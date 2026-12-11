"""Müşteri portalı: her firma yalnız kendi verisini görür."""
from datetime import datetime

import pytest

from bankahareket import calistirici, portal


def _firma(iban, acilis):
    return {"unvan": iban[-4:], "esik_tl": 100000, "kasa_alt_sinir_tl": 0,
            "baglantilar": [{"id": f"sim-{iban[-4:]}", "banka": "Deneme Bankası", "tur": "simulator",
                             "iban": iban, "acilis_bakiye": acilis, "baslangic": "2026-12-01"}]}


def test_firma_sayfalari_ayri(tmp_path):
    cfg = {"firmalar": {"oz-aras": _firma("TR990001000000000000001111", 500000),
                        "emba": _firma("TR990001000000000000002222", 900000)},
           "calisma": {"gunler": [1, 2, 3, 4, 5], "baslangic": "08:00", "bitis": "19:30",
                       "gun_sonu_rapor_saati": "18:30"}}
    for saat in ["10:00", "18:45"]:
        assert calistirici.tur(cfg, tmp_path, tmp_path / "h.db",
                               datetime.fromisoformat(f"2026-12-10T{saat}"), kur_cevrimici=False) == 0
    yayin = tmp_path / "yayin" / "firmalar"
    oz = (yayin / "oz-aras" / "index.html").read_text(encoding="utf-8")
    em = (yayin / "emba" / "index.html").read_text(encoding="utf-8")
    assert "1111" in oz and "2222" not in oz
    assert "2222" in em and "1111" not in em
    assert "hareketleri" in oz and "Bağlantılar" not in oz          # iç hata ayrıntısı yok
    assert list((yayin / "oz-aras" / "raporlar").glob("oz-aras_2026-12-10.html"))
    assert not list((yayin / "oz-aras" / "raporlar").glob("emba*"))
    # Soho'nun iç sayfası tüm firmaları gösterir
    ic = (tmp_path / "yayin" / "kasa.html").read_text(encoding="utf-8")
    assert "1111" in ic and "2222" in ic


@pytest.mark.parametrize("ad", ["../soho", "Soho", "a/b", "", "x" * 41])
def test_guvensiz_firma_kodu(ad):
    with pytest.raises(ValueError):
        portal.guvenli_ad(ad)
