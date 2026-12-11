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
