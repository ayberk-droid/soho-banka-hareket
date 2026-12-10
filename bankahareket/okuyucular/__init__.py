"""Banka dosyası okuyucuları. Dosya türü uzantıdan ve içerikten anlaşılır."""
from __future__ import annotations

from pathlib import Path

from ..model import Ekstre
from . import mt940, tablo


def oku(yol: str | Path, banka: str, **secenek) -> Ekstre:
    yol = Path(yol)
    if yol.suffix.lower() in (".xlsx", ".xlsm", ".csv"):
        return tablo.oku(yol, banka, **secenek)
    bas = yol.read_text(encoding="utf-8", errors="replace")[:2000]
    if ":20:" in bas and (":61:" in bas or ":25:" in bas):
        return mt940.oku_metin(yol.read_text(encoding="utf-8", errors="replace"), banka)
    raise ValueError(f"{yol.name}: dosya türü tanınmadı (MT940/942, .csv veya .xlsx bekleniyor)")


__all__ = ["oku", "mt940", "tablo"]
