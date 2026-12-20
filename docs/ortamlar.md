# Ortamlar: şimdi Google Drive, sonra kapalı sistem

Kod ve ayar dosyası iki ortamda **aynıdır**. Hangi ortamda çalışılacağını tek bir değer belirler:

| | `drive` (şimdi) | `sunucu` (kapalı sistem) |
|---|---|---|
| Seçen | GitHub Actions görevi: `BANKAHAREKET_ORTAM=drive` | systemd servisi: `BANKAHAREKET_ORTAM=sunucu` |
| Çalıştıran | `.github/workflows/kasa-drive.yml`, hafta içi 08:00–19:30 yarım saatte bir | `deploy/bankahareket.timer`, aynı saatler |
| Gelen dosyalar | Drive: `SOHO / Banka Hareketleri / Gelen / <Banka>/` | Disk: `/var/lib/bankahareket/gelen/<Banka>/` |
| Veritabanı | Drive: `Banka Hareketleri / Sistem / hareket.db` | Disk: `/var/lib/bankahareket/veri/hareket.db` |
| Kasa sayfası, raporlar, uyarılar | Drive: `Banka Hareketleri / Kasa /` (+ "Aktif Kasa" dokümanı) | Disk: `yayin/`, `raporlar/`, `uyarilar/`; VPN içinden portal |
| Banka bağlantısı | Yalnız dosya (Excel/CSV, MT940/942) | Dosya + e-posta + SFTP + web servis (sabit IP) |
| Ek paket | `pip install ".[drive]"` | yok |

Gelen klasörünün düzeni iki ortamda aynıdır: her banka için bir alt klasör. İçinde dosya olan ve
ayarda tanımlı olmayan her banka klasörü `[ortam] firma` firmasının bağlantısı olarak kendiliğinden eklenir.
Drive'daki 20 banka klasöründen hangisine dosya konursa o banka kasaya girer.

## Drive ortamının kurulumu (bir kez)

1. **Depoyu özel yapın.** GitHub > Settings > General > Danger Zone > Change visibility > Private.
   Depo herkese açıkken görev çalışmaz (iş akışında koşul var).
2. **Drive izni (Ayberk'in hesabıyla).**
   - Google Cloud Console'da bir proje açın, *Google Drive API*'yi etkinleştirin.
   - *APIs & Services > Credentials > Create credentials > OAuth client ID*, tür **Desktop app**. JSON'u indirin.
   - *OAuth consent screen*'de uygulamayı **Internal** (Workspace) veya kendinizi test kullanıcısı olarak ekleyin.
     Harici ve "Testing" durumundaki uygulamalarda Google izni 7 günde bir düşürür; Internal ya da
     "In production" seçin.
   - Kendi bilgisayarınızda:
     ```bash
     pip install ".[drive,drive-yetki]"
     python -m bankahareket drive-yetki ~/Downloads/client_secret_XXXX.json
     ```
     Tarayıcı açılır, izin verilir; `gdrive-kimlik.json` oluşur.
3. **GitHub sırları** (Settings > Secrets and variables > Actions > New repository secret):
   - `GDRIVE_KIMLIK`: `gdrive-kimlik.json` dosyasının içeriği. Sonra dosyayı bilgisayardan silin.
   - `FIRMALAR_TOML`: `config/firmalar.example.toml`'dan hazırlanan gerçek ayar dosyasının içeriği.
4. **Deneme.** Actions > "Aktif kasa (Drive)" > Run workflow (`zorla` işaretli). Bitince Drive'da
   `Banka Hareketleri / Kasa / kasa.html`, "Aktif Kasa" dokümanı ve `Sistem / hareket.db` görünür.
   Bağlantıyı yerelden denemek için: `GDRIVE_KIMLIK="$(cat gdrive-kimlik.json)" BANKAHAREKET_ORTAM=drive python -m bankahareket drive-kontrol`.

Hizmet hesabı (service account) da desteklenir; ancak Google hizmet hesaplarının kişisel Drive'da yeni
dosya açmasına izin vermez. Bu yüzden yalnız klasörler bir **Ortak Drive**'a (Shared Drive) taşınırsa kullanılır.
Hizmet hesabı yalnız paylaşılan klasörü gördüğü için daha dar yetkilidir; kişisel izin ise tüm Drive'a erişir.

## Günlük kullanım

- İnternet şubesinden indirilen Excel/CSV veya MT940/942 dosyası Drive'da ilgili banka klasörüne konur.
  En geç 30 dakika içinde kasaya girer. Aynı dosya iki kez konsa da hareketler bir kez sayılır.
- Kasa: Drive'da **Kasa / Aktif Kasa** dokümanı (telefonda da açılır) veya `kasa.html`.
- Gün sonu raporu: 18:30'dan sonraki ilk turda `Kasa / raporlar / <firma>_<tarih>.html` ve `.json`.
- Uyarılar: `Kasa / uyarilar / <tarih>.log`. Bir tur hata verirse GitHub e-postayla bildirir.
- Okunamayan dosya kasayı durdurmaz: uyarıya yazılır, dosya Drive'da kalır. Düzeltilmiş hali aynı klasöre
  konunca (veya dosya güncellenince) yeniden okunur.
- Drive'daki banka dosyaları sistem tarafından taşınmaz, silinmez, değiştirilmez.

## Kapalı sisteme geçiş (mini bilgisayar veya özel sunucu)

Kodda değişiklik gerekmez. Adımlar:

1. Sunucuya kurulum: `sudo deploy/kurulum.sh kur` (servis `BANKAHAREKET_ORTAM=sunucu` ile gelir).
2. Aynı ayar dosyasını `/etc/bankahareket/firmalar.toml` olarak koyun (`FIRMALAR_TOML` sırrındaki içerik).
3. Drive'daki birikmiş veriyi bir kez alın (geçici olarak Drive paketiyle):
   ```bash
   sudo /opt/bankahareket/.venv/bin/pip install -q "/opt/bankahareket[drive]"
   sudo -u bankahareket env BANKAHAREKET_KOK=/var/lib/bankahareket GDRIVE_KIMLIK="$(cat gdrive-kimlik.json)" \
     /opt/bankahareket/.venv/bin/python -m bankahareket --ayar /etc/bankahareket/firmalar.toml \
     --db /var/lib/bankahareket/veri/hareket.db drive-aktar
   ```
   Veritabanı (tüm hareketler ve kasa geçmişi) ve Drive'daki banka dosyalarının kopyası sunucuya gelir.
4. GitHub'da "Aktif kasa (Drive)" görevini kapatın (Actions > görev > Disable workflow) ve
   `GDRIVE_KIMLIK` sırrını silin; Google hesabında uygulamanın iznini kaldırın.
5. Bundan sonra dosyalar sunucunun `gelen/<Banka>/` klasörüne bırakılır; bankalar onaylandıkça
   ayar dosyasında ilgili bağlantının `tur` değeri `eposta`, `sftp` veya `webservis` yapılır.
6. Kontrol ettikten sonra Drive'daki banka dosyalarını ve `Sistem / hareket.db`'yi silin.

Satılabilir üründe müşterinin kendi sunucusuna kurulum da aynı yoldur: 1, 2 ve 5. adımlar.

## KVKK ve güvenlik notları (Drive dönemi)

- Drive ve GitHub Actions sunucuları yurt dışındadır. Bu dönem yalnız Soho'nun kendi verisiyle
  sınırlı tutulmalı; **müşteri firma verisi Drive ortamına alınmamalı**, kapalı sistem beklenmelidir.
- GitHub'da veri kalmaz: görev geçici klasörde çalışır, artifact yüklemez; loglara tasarım gereği yalnız bağlantı adı,
  hareket sayısı ve hata türü yazılır (tutar, IBAN, açıklama yazılmaz). Depo özel olmalıdır.
- Drive "Banka Hareketleri" klasörü kimseyle ve bağlantıyla paylaşılmamalıdır.
- Kişisel izin (OAuth) tüm Drive'a erişir; sır yalnız GitHub'da durur. Sızma şüphesinde
  myaccount.google.com > Güvenlik > Üçüncü taraf erişimi'nden izni kaldırın.
