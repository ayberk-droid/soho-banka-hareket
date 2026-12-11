# Geçiş dönemi: Google Drive ile çalışma

Ofisteki mini bilgisayar kurulana kadar sistem şöyle çalışır:

1. Banka dosyaları (internet şubesinden indirilen Excel/CSV veya MT940/942) Ayberk'in Drive'ındaki
   **SOHO / Banka Hareketleri / Gelen** klasörüne (Drive klasör kimliği `1Vj_Fea0Au0r4fx5KHi7iNYFdspkXDaGZ`) konur. Her banka için alt klasör açılır
   (ör. `Garanti BBVA`, `Akbank`, `Ziraat`); alt klasörün adı banka adı olarak kullanılır.
2. Ayberk Claude'a "kasa" ya da "banka raporu" dediğinde Claude:
   - klasördeki dosyaları **yalnız okur** (Drive'a yazmaz),
   - bu depodaki kodu geçici bir ortamda çalıştırır (`yukle` + `tur --zorla` + `rapor`),
   - aktif kasa sayfasını ve günlük raporu sohbete dosya olarak verir.
3. Veritabanı kalıcı tutulmaz: her çalıştırmada klasördeki tüm dosyalardan baştan kurulur
   (mükerrer kontrolü sayesinde üst üste binen dosyalar sorun çıkarmaz). Böylece banka verisinin
   ek bir kopyası oluşmaz.

Bu dönemde yarım saatlik otomatik çekim **yoktur**; periyodik Claude görevi kurulmaz.
Kasa, Drive'a son konan dosyalar kadar günceldir.

Güvenlik notu: Drive klasörü yalnız Ayberk'e ait olmalı, kimseyle ve bağlantıyla paylaşılmamalıdır.
Mini bilgisayar kurulunca dosyalar sunucunun `gelen/` klasörüne taşınır ve Drive'daki kopyalar silinir.

## Test döneminden kapalı sisteme geçiş (Ayberk, 11.12.2026: "test sürecinden sonra mini bilgisayar ve kapalı sisteme döneceğiz")

Kod ve ayar dosyası iki dönemde **aynıdır**; yalnız bağlantı türü ve çalıştığı yer değişir.

| | Test dönemi (Drive) | Kalıcı (mini bilgisayar, dışa kapalı) |
|---|---|---|
| Veri girişi | Drive "Gelen" klasörü → `klasor` bağlantısı | bankaya göre `webservis` (API) veya `eposta` / `sftp` (MT940/942) |
| Çalıştıran | Ayberk istediğinde Claude, geçici ortamda | systemd zamanlayıcısı, yarım saatte bir |
| Veritabanı | her seferinde dosyalardan baştan | kalıcı SQLite, şifreli günlük yedek |
| Banka şifreleri | yok (dosya tabanlı) | yalnız systemd-creds |
| Firma erişimi | yok; sayfalar Ayberk'e sohbette verilir | müşteri portalı (firma başına WireGuard + parola) |

Geçiş adımları: (1) mini bilgisayara `deploy/kurulum.sh kur`; (2) `config/firmalar.toml`'da her bağlantının
`tur` değerini `klasor` → `webservis`/`eposta` yapmak ve şifreleri `kimlik-ekle` ile girmek; (3) Drive'daki
dosyaları bir kez `gelen/` klasörüne kopyalayıp `tur --zorla` ile geçmişi yüklemek; (4) Drive kopyalarını silmek.

Not: API (web servis) bağlantısı bankaya kayıtlı **sabit IP**'den yapılır. Test döneminde Drive'da API
çekimi yapılamaz; bu dönemde API'yi denemek için mini bilgisayar (veya sabit IP'li geçici bir makine) gerekir.
