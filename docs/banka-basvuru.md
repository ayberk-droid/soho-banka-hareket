# Bankalardan otomatik veri alma: kanal ve başvuru listesi

Amaç: müşterinin internet şubesine hiç girmemesi. Karar (Ayberk, 11.12.2026): **mümkün olan her bankada API / web servis**. API'si olmayan veya henüz açılmayan bankada geçici olarak otomatik MT940/942 gönderimi (e-posta veya SFTP).

- **API / web servis:** Sunucumuz bankaya bağlanıp yarım saatte bir hareket ve bakiye çeker. Bankaya imzalı talimat + **sabit IP** gerekir.
- **Otomatik MT940/942:** Banka ekstreyi saatlik / gün içi e-postaya veya SFTP'ye yollar. Sabit IP gerekmez (e-posta). Kod: `kaynaklar/eposta.py`, `kaynaklar/sftp.py`.

## İlk 20 banka

Kaynak: Soho banka listesi (SOHO BANKA-BANKACI BİLGİLERİ › BANKA İLİŞKİ MATRİSİ). Sıralama 31.12.2025 aktif büyüklüğüne göre (mevduat ve katılım bankaları; Eximbank kalkınma bankası olduğu ve işletme hesabı tutulmadığı için dışarıda).

✔ bankanın kendi sayfasından veya talimat formundan teyitli · "teyit" = şube / nakit yönetimiyle doğrulanacak.

| # | Banka | Aktif (mlr ₺) | API / web servis | Otomatik MT940/942 | Önerilen kanal |
|---|---|---|---|---|---|
| 1 | Ziraat | 8.474 | ✔ Web Servis Online Hesap Hareketleri | ✔ günlük/saatlik; e-posta, SFTP, SWIFT | API |
| 2 | VakıfBank | 5.388 | API portalı var, hareket servisi teyit | teyit | API (teyit) |
| 3 | İş Bankası | 4.625 | ✔ Hesaplar API (hareket listeleme); API sözleşmesi + OV/EV SSL | teyit | API |
| 4 | **Halkbank** | 4.293 | ✔ Online Web Servisi Hesap Hareketleri (SOAP) — adaptör yazıldı | teyit | **API** |
| 5 | Garanti BBVA | 3.821 | ✔ Elektronik Hesap Özeti API | ✔ MT940/942, LUCA; FTP, e-posta, SWIFT | API |
| 6 | Akbank | 3.336 | ✔ XML web servis (son 3 ay) | ✔ MT940 gün sonu + MT942 gün içi; SFTP, e-posta | API |
| 7 | Yapı Kredi | 3.172 | web servis (teyit) | teyit | API (teyit) |
| 8 | QNB | 1.837 | REST/OAuth2 (teyit) | teyit | API (teyit) |
| 9 | DenizBank | 1.733 | API portalında hesap/hareket API'si, kurumsal kullanım teyit | teyit | API (teyit) |
| 10 | Kuveyt Türk | 1.352 | ✔ API Market + form tabanlı web servis | MT940 var | API |
| 11 | Vakıf Katılım | 784 | teyit | teyit | teyit |
| 12 | Ziraat Katılım | 769 | ✔ form tabanlı hesap ekstresi web servisi | teyit | API |
| 13 | TEB | 768 | teyit | teyit | teyit |
| 14 | Albaraka Türk | 466 | teyit (API güvenlik sayfası var) | teyit | teyit |
| 15 | Emlak Katılım | 410 | teyit | teyit | teyit |
| 16 | Türkiye Finans | 390 | teyit | teyit | teyit |
| 17 | ING | 250 | teyit | teyit | teyit |
| 18 | HSBC | 244 | teyit | MT940 (HSBCnet, teyit) | teyit |
| 19 | Şekerbank | 204 | teyit | teyit | teyit |
| 20 | Fibabanka | 191 | ✔ form tabanlı hesap ekstresi web servisi | teyit | API |

Not: 21. sıradaki Anadolubank (180) müşterilerin beşinde kullanılıyor; HSBC'yi hiçbir müşteri kullanmıyor. Gerekirse HSBC yerine Anadolubank alınır.

## Halkbank (deneme müşterisi) — yol: API (web servis)

Halkbank'ın kurumsal **Online Web Servisi Hesap Hareketleri** servisi var. SOAP, WS-Security kullanıcı adı/şifre, yalnız bankaya bildirilen IP'den çağrılabiliyor. Dönen alanlar zengin: işlem tarihi ve **saati**, tutar, işlem sonrası bakiye, açıklama, karşı taraf adı, IBAN ve kimlik no, dekont no, iptal işareti; hesap düzeyinde güncel ve kullanılabilir bakiye. Yarım saatlik aktif kasa için doğrudan uygun. Adaptör yazıldı: `kaynaklar/webservis.py › HalkbankKaynagi`.

**Başvuru belgesi:** "Online Web Servisi Hesap Hareketleri Talimatı" (şubeden istenir). İçeriği:
- Şube kodu/adı, hesap numaraları veya IBAN'lar (10 satıra kadar)
- Kurum adı ve müşteri numarası
- Firma yetkilisi ve **teknik yetkili** (Soho) — ad, e-posta, telefon
- **Test ve canlı ortam IP adresleri** (Soho sunucusunun sabit IP'si)
- Firma kaşesi ve imza sirkülerindeki yetkililerin imzası

Banka kullanıcı adını e-postayla, şifreyi SMS ile teknik yetkiliye iletir. Banka test/canlı servis adresini ve WSDL'i verir.

**Müşteriden:** imzalı ve kaşeli talimat, hesap listesi, Soho ile gizlilik ve veri aktarım sözleşmesi (test sonrası).
**Soho'dan:** teknik yetkili bilgileri, **sabit IP** (mini bilgisayarın bağlanacağı hat), WSDL geldikten sonra adaptörün teyidi.

**Sabit IP hazır değilse:** formdaki IP alanı boş kalamaz. Seçenekler: (a) ofis hattına internet sağlayıcıdan sabit IP alınır (önerilen; mini bilgisayar da bu hatta çalışacak), (b) mini bilgisayar hazır olana kadar şubeden MT940'ın e-postayla gönderimi istenir ve API başvurusu IP netleşince yapılır.

## Genel olarak gerekenler

**Müşteri firmadan:** her banka için yetkili imzalı + kaşeli başvuru/talimat formu; verinin Soho'ya aktarılmasına onay (formdaki "başka sisteme aktarım" alanı, KVKK açık rıza); hesap listesi veya "tüm hesaplar"; Soho ile sözleşme.
**Soho'dan:** teknik yetkili; sabit IP (API için); ekstre e-posta kutusu (MT940 e-posta kanalı için); İş Bankası için Soho adına OV SSL sertifikası.

## Bankaya sorulacaklar

Ücret var mı · servis SOAP mı REST mi, WSDL/doküman ve test ortamı · kimlik doğrulama (şifre, sertifika, IP kısıtı) · sorgu sıklığı sınırı · geriye kaç gün sorgulanabiliyor · saat, karşı taraf IBAN/VKN, işlem sonrası bakiye dönüyor mu · MT942 gün içi gönderim sıklığı.
