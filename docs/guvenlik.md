# Güvenlik protokolü

Sistem banka hesap hareketleri ve bakiyeler gibi gizli finansal veri işler. Temel ilke: **dışarıdan erişilemez, dışarıya yalnız izin verilen adreslere çıkar, Claude'a veya başka bir buluta veri göndermez.**

## 1. Ağ

| Kural | Nasıl sağlanır |
|---|---|
| Dışarıdan hiçbir bağlantı kabul edilmez | nftables `gelen` zinciri varsayılan `drop`. Açık tek kapı WireGuard (UDP 51820), yalnız anahtarı tanımlı cihazlar bağlanır |
| SSH ve kasa sayfası yalnız VPN içinden | `wg0` arayüzü dışından 22 ve 443 kapalı |
| Dışarı çıkış izin listesiyle | nftables `giden` zinciri varsayılan `drop`; yalnız `banka_adresleri` ve `diger_izinli` kümeleri |
| İkinci katman | systemd `IPAddressDeny=any` + `IPAddressAllow=` (yalnız toplayıcı servisi için) |
| Uygulama katmanı | Web servis istemcisi yalnız HTTPS, TLS 1.2+, sertifika doğrulaması kapatılamaz, yalnız `izinli_adresler` |
| Yedek servisi | `PrivateNetwork=yes`, hiç ağ erişimi yok |

## 2. Kimlik bilgileri (banka kullanıcı kodu, şifre, sertifika, SSH anahtarı)

- `systemd-creds` ile **şifreli** saklanır (`/etc/bankahareket/sirlar/*.cred`). Şifreleme anahtarı makineye özeldir (TPM varsa ona bağlanır); dosya başka makineye kopyalansa açılmaz.
- Yalnız tur çalışırken ve yalnız servis kullanıcısına `$CREDENTIALS_DIRECTORY` altında açılır.
- Kod, ayar dosyası, veritabanı, log, e-posta, Notion veya sohbette **asla** yer almaz. `Gizli` tipi yanlışlıkla loga yazılsa bile `***` görünür.
- Ekleme: `sudo deploy/kurulum.sh kimlik-ekle <id>.sifre` (değer ekrana yazılmaz).
- Banka tarafında servis kullanıcıları **yalnız okuma** yetkisiyle tanımlanır; para transferi yetkisi istenmez.
- Değiştirme: bankanın şifre politikası veya personel değişikliğinde aynı komutla üzerine yazılır.

## 3. Sunucu

- Disk şifrelemesi (LUKS) açık kurulum.
- Servis kendi sistem kullanıcısıyla (`bankahareket`, giriş kabuğu yok) çalışır; uygulama dosyaları root'a ait ve salt okunur.
- systemd sertleştirmesi: `ProtectSystem=strict`, `NoNewPrivileges`, boş yetki seti, sistem çağrısı filtresi, `MemoryDenyWriteExecute` vb.
- SSH yalnız anahtarla, root girişi kapalı, port yönlendirme kapalı.
- Otomatik güvenlik güncellemeleri (`unattended-upgrades`).
- Veri klasörleri 0700, dosyalar 0600 (`UMask=0077`). Kasa sayfası yalnız nginx'in okuyabildiği `yayin/` klasöründe.

## 4. Veri

- Veritabanı ve banka dosyaları yalnız sunucuda. Git deposuna gerçek veri, ayar veya rapor girmez (`.gitignore`).
- İşlenen banka dosyaları `arsiv/` altında saklanır (denetim izi).
- Günlük yedek AES-256 ile şifrelenir, 35 gün tutulur; Soho'nun iç NAS'ına VPN üzerinden alınır.
- Kasa sayfası ve raporlar web'e yayınlanmaz; kasa sayfası VPN + parola + iç TLS sertifikası arkasındadır, arama motoru ve önbellek kapalıdır.
- Claude bu sunucuya bağlanmaz ve veriyi almaz. Claude'a yalnız Ayberk'in kendi isteğiyle ve gerektiği kadar özet paylaşılır.

## 5. KVKK ve banka sırrı

- Hesap sahibi firma, verinin Soho'nun sistemine aktarılmasına yazılı onay verir (banka formu + Soho–firma veri paylaşım protokolü).
- Hareket açıklamalarında gerçek kişi adları geçebileceği için aydınlatma metni hazırlanır.
- Sunucu Türkiye'de tutulur (yurt dışına aktarım yok).

## 6. Log ve denetim

- Toplayıcı logları journald'dadır: `journalctl -u bankahareket`. Loglarda tutar, tam IBAN veya kimlik bilgisi yoktur.
- Her tur, bağlantı bazında `baglanti_durum` ve `yukleme` tablolarına yazılır.
- Kasa sayfası erişimleri `/var/log/nginx/kasa-erisim.log`.
- Güvenlik duvarının reddettiği bağlantılar `nft-gelen-red` / `nft-giden-red` önekiyle kernel loguna düşer.
