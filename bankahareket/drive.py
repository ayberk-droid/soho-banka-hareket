"""Google Drive istemcisi (yalnız geçiş dönemi, `ortam = "drive"`).

Drive REST API v3'e doğrudan istek atar; yalnız `google-auth` ve `requests` gerekir
(`pip install -e ".[drive]"`). Kapalı sistemde (sunucu ortamı) bu modül hiç yüklenmez.

Kimlik bilgisi (JSON) şu sırayla aranır:
1. Ayardaki `kimlik_degiskeni` adlı ortam değişkeni (varsayılan `GDRIVE_KIMLIK`);
   GitHub Actions'ta depo sırrından gelir.
2. Kimlik deposundaki `gdrive.json` (systemd-creds veya BANKAHAREKET_SIRLAR, bkz. kimlik.py).

İki tür desteklenir:
- `authorized_user`: Ayberk'in hesabıyla verilen izin (`bankahareket drive-yetki` ile alınır).
  Kişisel Drive'da ("Drive'ım") dosya açabilmek için bu gerekir.
- `service_account`: Hizmet hesabı. Yalnız paylaşılan bir klasöre erişir; ancak Google,
  hizmet hesaplarının kişisel Drive'da yeni dosya açmasına izin vermez. Bu yüzden
  yalnız Ortak Drive (Shared Drive) ile kullanılır.

Kimlik bilgisi hiçbir zaman loglanmaz ve diske yazılmaz.
"""
from __future__ import annotations

import json
import os
import uuid
from typing import Any

from . import kimlik

KAPSAM = "https://www.googleapis.com/auth/drive"
API = "https://www.googleapis.com/drive/v3"
YUKLEME = "https://www.googleapis.com/upload/drive/v3"
KLASOR = "application/vnd.google-apps.folder"
TABLO = "application/vnd.google-apps.spreadsheet"
BELGE = "application/vnd.google-apps.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ALANLAR = "id,name,mimeType,md5Checksum,modifiedTime,size,parents"
ORTAK = {"supportsAllDrives": "true"}


class DriveHatasi(RuntimeError):
    pass


def kimlik_bilgisi(ayar: dict) -> dict:
    degisken = ayar.get("kimlik_degiskeni", "GDRIVE_KIMLIK")
    ham = os.environ.get(degisken)
    if not ham:
        try:
            ham = kimlik.oku("gdrive.json")
        except kimlik.KimlikHatasi:
            raise DriveHatasi(f"Drive kimlik bilgisi yok: {degisken} ortam değişkeni veya "
                              "kimlik deposunda gdrive.json bulunamadı") from None
    try:
        return json.loads(ham)
    except json.JSONDecodeError:
        raise DriveHatasi("Drive kimlik bilgisi geçerli JSON değil") from None


def _tirnak(ad: str) -> str:
    return ad.replace("\\", "\\\\").replace("'", "\\'")


class DriveIstemci:
    """Drive'da kullanılan birkaç işlem. Testlerde aynı yöntemleri taşıyan sahte istemci kullanılır."""

    def __init__(self, bilgi: dict, oturum: Any = None, zaman_asimi: int = 60):
        self.zaman_asimi = zaman_asimi
        if oturum is not None:
            self.s = oturum
            return
        try:
            from google.auth.transport.requests import AuthorizedSession
        except ImportError:
            raise DriveHatasi("Drive için google-auth gerekli: pip install -e '.[drive]'") from None
        tur = bilgi.get("type")
        if tur == "service_account":
            from google.oauth2 import service_account
            yetki = service_account.Credentials.from_service_account_info(bilgi, scopes=[KAPSAM])
        elif tur == "authorized_user":
            from google.oauth2.credentials import Credentials
            yetki = Credentials.from_authorized_user_info(bilgi, scopes=[KAPSAM])
        else:
            raise DriveHatasi("Drive kimlik türü tanınmadı (service_account veya authorized_user olmalı)")
        self.s = AuthorizedSession(yetki)

    # --- yardımcı ---
    def _istek(self, yontem: str, url: str, **kw):
        kw.setdefault("timeout", self.zaman_asimi)
        r = self.s.request(yontem, url, **kw)
        if r.status_code >= 400:
            try:
                neden = r.json().get("error", {}).get("message", "")
            except ValueError:
                neden = ""
            raise DriveHatasi(f"Drive {yontem} {r.status_code}: {neden[:200]}")
        return r

    # --- okuma ---
    def bilgi(self, dosya_id: str) -> dict:
        return self._istek("GET", f"{API}/files/{dosya_id}", params={"fields": ALANLAR, **ORTAK}).json()

    def ara(self, sorgu: str) -> list[dict]:
        sonuc, sayfa = [], None
        while True:
            p = {"q": sorgu, "fields": f"nextPageToken,files({ALANLAR})", "pageSize": 1000,
                 "includeItemsFromAllDrives": "true", **ORTAK}
            if sayfa:
                p["pageToken"] = sayfa
            j = self._istek("GET", f"{API}/files", params=p).json()
            sonuc.extend(j.get("files", []))
            sayfa = j.get("nextPageToken")
            if not sayfa:
                return sonuc

    def cocuklar(self, klasor_id: str) -> list[dict]:
        return self.ara(f"'{_tirnak(klasor_id)}' in parents and trashed = false")

    def bul(self, ust_id: str, ad: str) -> dict | None:
        b = self.ara(f"'{_tirnak(ust_id)}' in parents and name = '{_tirnak(ad)}' and trashed = false")
        return b[0] if b else None

    def indir(self, dosya: dict) -> bytes:
        if dosya.get("mimeType") == TABLO:  # Google E-Tablolar dosyası: Excel olarak al
            return self._istek("GET", f"{API}/files/{dosya['id']}/export", params={"mimeType": XLSX}).content
        return self._istek("GET", f"{API}/files/{dosya['id']}", params={"alt": "media", **ORTAK}).content

    # --- yazma ---
    def klasor(self, ad: str, ust_id: str) -> str:
        for d in self.ara(f"'{_tirnak(ust_id)}' in parents and name = '{_tirnak(ad)}' "
                          f"and mimeType = '{KLASOR}' and trashed = false"):
            return d["id"]
        meta = {"name": ad, "mimeType": KLASOR, "parents": [ust_id]}
        return self._istek("POST", f"{API}/files", params={"fields": "id", **ORTAK}, json=meta).json()["id"]

    def yaz(self, ust_id: str, ad: str, veri: bytes, mime: str, mevcut: dict | None = None,
            hedef_mime: str | None = None) -> dict:
        """Dosyayı oluşturur; `mevcut` verilirse aynı dosyanın içeriğini günceller (bağlantı değişmez).

        `hedef_mime` ör. Google Dokümanlar ise Drive içeriği dönüştürür (HTML -> Doküman)."""
        if mevcut:
            return self._istek("PATCH", f"{YUKLEME}/files/{mevcut['id']}",
                               params={"uploadType": "media", "fields": ALANLAR, **ORTAK},
                               data=veri, headers={"Content-Type": mime}).json()
        meta = {"name": ad, "parents": [ust_id]}
        if hedef_mime:
            meta["mimeType"] = hedef_mime
        sinir = f"bankahareket{uuid.uuid4().hex}"
        govde = (f"--{sinir}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
                 f"--{sinir}\r\nContent-Type: {mime}\r\n\r\n").encode() + veri + f"\r\n--{sinir}--".encode()
        return self._istek("POST", f"{YUKLEME}/files", params={"uploadType": "multipart", "fields": ALANLAR, **ORTAK},
                           data=govde, headers={"Content-Type": f"multipart/related; boundary={sinir}"}).json()


def yetki_al(istemci_dosyasi: str) -> str:
    """Ayberk'in hesabıyla bir kez izin alır, `authorized_user` JSON'unu döndürür.

    Google Cloud'da "Masaüstü uygulaması" türünde bir OAuth istemcisi açılır, JSON'u indirilir;
    bu komut tarayıcıyı açar, izin verilince yenileme anahtarını üretir."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise DriveHatasi("Bu adım için: pip install google-auth-oauthlib") from None
    akis = InstalledAppFlow.from_client_secrets_file(istemci_dosyasi, scopes=[KAPSAM])
    yetki = akis.run_local_server(port=0, prompt="consent", access_type="offline")
    return yetki.to_json()
