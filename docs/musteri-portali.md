# Müşteri portalı: firmalar kendi nakit durumunu istediği an görür

İstek (Ayberk, 11.12.2026): bankalar veriyi hangi yolla veriyorsa (API ya da e-posta) o yolla alınır,
işlenir ve **firmalar diledikleri zaman girip kullanabilir**.

## Ne görür

Her firma yalnız kendi sayfasını görür (`yayin/firmalar/<firma>/index.html`, yarım saatte bir yenilenir):
- aktif kasa (TL karşılığı, döviz bazında), banka/hesap bakiyeleri, gün içi grafik
- bugünün hareketleri ve son 30 günün hareket listesi (karşı taraf, kategori)
- günlük raporlar arşivi

Göremez: başka firmaların verisi, Soho'nun iç kasa sayfası, banka bağlantı hata ayrıntıları,
banka şifreleri. Bunlar sayfaya hiç yazılmaz (`tests/test_portal.py` bunu sınar).

## Neden statik sayfa

Sunucuda müşteriye açık bir uygulama, veritabanı sorgusu veya form yoktur. Tur her çalıştığında
firma sayfalarını dosya olarak üretir; nginx yalnız bu dosyaları verir. Saldırı yüzeyi en küçük yol budur.

## Erişim: kapalı sistemi bozmadan

Sistem internete kapalı kalır. Firmalar iki kilitle girer:

1. **Ağ kilidi — WireGuard (wg1).** Her firma cihazına ayrı anahtar verilir (`kurulum.sh portal-cihaz <firma> <no>`).
   Bu anahtar yalnız portal adresine (10.81.0.1:443) gider; SSH'a, Soho'nun iç sayfasına ve firmalar arası
   trafiğe nftables izin vermez. Anahtar silinince erişim anında biter.
2. **Kimlik kilidi — firma başına parola dosyası.** `kurulum.sh portal-kullanici <firma> <kullanıcı>`.
   Bir firmanın kullanıcısı başka firmanın yolunu denerse o firmanın parola dosyasına karşı doğrulanır ve reddedilir.

Firma tarafında gereken: WireGuard uygulaması (Windows/Mac/iOS/Android, ücretsiz) + kullanıcı adı/parola.

## Sonraki adımlar (kalıcı sisteme geçerken)

- Ofis hattına sabit IP (hem banka API'leri hem portal için).
- İsteğe bağlı ikinci faktör (TOTP) için portalın önüne küçük bir kimlik katmanı; ilk sürümde WireGuard anahtarı
  ikinci faktör işlevi görür (cihaza bağlı).
- Erişim günlüğü: `/var/log/nginx/portal-erisim.log`, aylık gözden geçirme.

## Test döneminde

Drive döneminde firmalara erişim açılmaz. Firma sayfaları Ayberk istediğinde üretilip sohbette verilir.
