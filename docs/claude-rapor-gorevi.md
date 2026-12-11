# İsteğe bağlı: Claude'dan günlük rapor değerlendirmesi

Sunucu gün sonu raporunu Claude olmadan kendisi üretir. Periyodik Claude görevi **kurulmaz** (kota). Ayberk istediğinde, raporun JSON özeti Claude'a verilerek aşağıdaki talimatla yorum yazdırılabilir.

## Girdi

- `raporlar/<firma>_<tarih>.json` — analiz özeti
- `config/firmalar.toml` — firma unvanı ve rapor alıcıları

## Görev

1. JSON özetini oku. Sayıları **yeniden hesaplama**, olduğu gibi kullan.
2. En fazla 6 maddelik kısa bir değerlendirme yaz (Türkçe, sade, tam cümlelerle):
   - Günün nakit durumu tek cümlede (toplam nakit, net akış).
   - "Dikkat edilmesi gerekenler" listesindeki her kalem için ne yapılması gerektiği (ör. mükerrer ödeme şüphesinde tedarikçiden iade istenmesi).
   - Önümüzdeki 7 günün beklenen ödemeleri mevcut TL nakdi aşıyorsa açık uyarı.
   - Veri kontrol notları varsa hangi bankanın verisinin eksik olduğu.
   - Uydurma yorum yok: JSON'da olmayan bir bilgi (ör. müşteri adı, sebep) yazılmaz.
3. Değerlendirmeyi `<p>` ve `<ul>` etiketleriyle HTML parçası olarak `raporlar/<firma>_<tarih>_yorum.html` dosyasına yaz.
4. `python -m bankahareket rapor --firma <firma> --tarih <tarih> --yorum raporlar/<firma>_<tarih>_yorum.html` ile raporu yeniden üret.
5. E-posta:
   - Konu: `<Firma unvanı> · Günlük banka raporu · <gün ay yıl>`
   - Gövde: üretilen HTML.
   - Alıcılar: yalnızca `rapor_alicilari`.
   - **İlk iki hafta yalnızca taslak** oluşturulur, Ayberk onaylayınca gönderilir. Otomatik gönderime Ayberk'in açık onayıyla geçilir.

## Yapılmayacaklar

- Rapor web'e, Artifact'e veya herkese açık bir bağlantıya konmaz.
- Banka şifreleri ve kullanıcı kodları okunmaz, istenmez.
- Rapor alıcı listesinde olmayan bir adrese gönderilmez.
