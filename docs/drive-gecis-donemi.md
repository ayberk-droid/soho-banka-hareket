# Geçiş dönemi: Google Drive ile çalışma

**20.12.2026 itibarıyla bu dönem kodla otomatikleştirildi.** Kurulum, günlük kullanım ve kapalı sisteme
geçiş adımları: [ortamlar.md](ortamlar.md).

Özet:

1. Banka dosyaları (internet şubesinden indirilen Excel/CSV veya MT940/942) Ayberk'in Drive'ındaki
   **SOHO / Banka Hareketleri / Gelen / <Banka>** klasörüne konur (Gelen klasör kimliği
   `1Vj_Fea0Au0r4fx5KHi7iNYFdspkXDaGZ`). Alt klasörün adı banka adıdır.
2. GitHub Actions görevi hafta içi 08:00–19:30 arasında yarım saatte bir sunucudakiyle **aynı turu**
   çalıştırır: yeni dosyaları okur, veritabanını günceller, aktif kasayı hesaplar.
3. Kasa sayfası, gün sonu raporu ve uyarılar Drive'da **Banka Hareketleri / Kasa** klasörüne,
   veritabanı **Banka Hareketleri / Sistem** klasörüne yazılır. Gelen'deki dosyalara dokunulmaz.
4. Claude'dan yorum istenirse `Kasa / raporlar / <firma>_<tarih>.json` okunur
   (bkz. [claude-rapor-gorevi.md](claude-rapor-gorevi.md)).

Kapalı sisteme geçişte kod ve ayar dosyası değişmez; çalıştığı yer değişir
(`BANKAHAREKET_ORTAM=sunucu`). Drive'daki birikmiş veri `drive-aktar` komutuyla sunucuya alınır.

Not: API (web servis) bağlantısı bankaya kayıtlı **sabit IP**'den yapılır. Drive döneminde (GitHub
sunucularında) API çekimi yapılamaz; API için mini bilgisayar veya sabit IP'li sunucu gerekir.
