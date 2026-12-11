"""Bankanın SFTP sunucusundan MT940/MT942 dosyası çekme.

Ek Python kütüphanesi gerektirmez; sistemin OpenSSH `sftp` aracını kullanır.
Güvenlik:
- Yalnız SSH anahtarıyla bağlanılır (şifre yok). Anahtar kimlik deposundan okunur:
  `<id>.ssh_anahtar`.
- Bankanın sunucu anahtarı önceden `deploy/` altındaki known_hosts dosyasına
  sabitlenir; `StrictHostKeyChecking=yes` ile sahte sunucuya bağlanılmaz.
- İndirilen dosyalar `gelen/<id>/` klasörüne düşer ve klasör kaynağı ile işlenir.
- Bankada işlenmiş dosyalar silinmez; aynı dosyanın tekrar indirilmesi sorun
  değildir çünkü veritabanı mükerrer kaydı engeller ve indirilenler listesi tutulur.
"""
from __future__ import annotations

import json
import shlex
import subprocess
from datetime import datetime
from pathlib import Path

from .. import kimlik
from ..model import Ekstre
from .klasor import KlasorKaynagi


class SftpKaynagi:
    def __init__(self, ayar: dict, kok: Path):
        self.id = ayar["id"]
        self.banka = ayar["banka"]
        self.sunucu = ayar["sunucu"]                 # ör. sftp.banka.com.tr
        self.port = int(ayar.get("port", 22))
        self.kullanici = ayar["kullanici"]
        self.uzak_klasor = ayar.get("uzak_klasor", ".")
        self.desen = ayar.get("desen", "*")
        self.known_hosts = Path(ayar.get("known_hosts") or kok / "deploy" / "known_hosts")
        self.klasor = KlasorKaynagi(ayar, kok)
        self.liste = kok / "veri" / f"sftp_{self.id}_indirilenler.json"

    def _komut(self, batch: str) -> str:
        anahtar = kimlik.yol(f"{self.id}.ssh_anahtar")
        arg = [
            "sftp", "-b", "-", "-P", str(self.port), "-i", str(anahtar),
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f"UserKnownHostsFile={self.known_hosts}", "-o", "ConnectTimeout=20",
            "-o", "PasswordAuthentication=no",
            f"{self.kullanici}@{self.sunucu}",
        ]
        r = subprocess.run(arg, input=batch, capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError(f"sftp hata kodu {r.returncode}: {r.stderr.strip()[:300]}")
        return r.stdout

    def cek(self, son_basari: datetime | None, simdi: datetime) -> Ekstre:
        indirilen = set(json.loads(self.liste.read_text())) if self.liste.exists() else set()
        cikti = self._komut(f"cd {shlex.quote(self.uzak_klasor)}\nls -1 {self.desen}\n")
        dosyalar = [s.strip() for s in cikti.splitlines()
                    if s.strip() and not s.startswith("sftp>") and s.strip() not in indirilen]
        if dosyalar:
            komut = f"cd {shlex.quote(self.uzak_klasor)}\nlcd {shlex.quote(str(self.klasor.gelen))}\n"
            komut += "".join(f"get {shlex.quote(d)}\n" for d in dosyalar)
            self._komut(komut)
            indirilen.update(dosyalar)
            self.liste.parent.mkdir(parents=True, exist_ok=True)
            self.liste.write_text(json.dumps(sorted(indirilen)[-5000:]))
        return self.klasor.cek(son_basari, simdi)
