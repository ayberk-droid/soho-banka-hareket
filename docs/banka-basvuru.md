# Bankalardan otomatik veri alma: kanal ve başvuru listesi

Amaç: müşterinin internet şubesine hiç girmemesi. Karar (Ayberk, 11.12.2026): **mümkün olan her bankada API / web servis**. API'si olmayan veya henüz açılmayan bankada geçici olarak otomatik MT940/942 gönderimi (e-posta veya SFTP).

- **API / web servis:** Sunucumuz bankaya bağlanıp yarım saatte bir hareket ve bakiye çeker. Bankaya imzalı talimat + **sabit IP** gerekir.
- **Otomatik MT940/942:** Banka ekstreyi saatlik / gün içi e-postaya veya SFTP'ye yollar. Sabit IP gerekmez (e-posta). Kod: `kaynaklar/eposta.py`, `kaynaklar/sftp.py`.

## İlk 20 banka

Kaynak: Soho banka listesi (SOHO BANKA-BANKACI BİLGİLERİ › BANKA İLİŞKİ MATRİSİ). Sıralama 31.12.2025 aktif büyüklüğüne göre (mevduat ve katılım bankaları; Eximbank kalkınma bankası olduğu ve işletme hesabı tutulmadığı için dışarıda).

✔ bankanın kendi sayfasından, talimat formundan veya muhasebe programlarının yayımladığı başvuru adımlarından teyitli (11.12.2026) · "şubeye sor" = kamuya açık bilgi yok.

Genel tablo: Türkiye'de bankaların neredeyse hepsi kurumsal müşteriye **"online hesap hareketleri web servisi"** veriyor. Akış her bankada aynı: firma imzalı başvuru formunu şubeye verir → banka firmaya web servis kullanıcı adı / şifre (bazılarında müşteri no, firma kodu, WSDL adresi) yollar → bazıları çağrı yapan sunucunun **IP adresini** tanımlar. Bazı bankalar ücret alır (İş Bankası hesap başına yıllık ücret, VakıfBank ve Yapı Kredi "ücret talep edebilir").

| # | Banka | Aktif (mlr ₺) | API / web servis | Otomatik MT940/942 | Kanal kararı |
|---|---|---|---|---|---|
| 1 | Ziraat | 8.474 | ✔ Web Servis Online Hesap Hareketleri | ✔ günlük/saatlik; e-posta, SFTP, SWIFT | **API** |
| 2 | VakıfBank | 5.388 | ✔ hesap hareketleri web servisi (form; müşteri no + kullanıcı/şifre; ücret olabilir) | şubeye sor | **API** |
| 3 | İş Bankası | 4.625 | ✔ web servis (form, ücretli) + Hesaplar API (API sözleşmesi, OV/EV SSL) | ✔ MT940; FTP, e-posta, SWIFT | **API** |
| 4 | Halkbank | 4.293 | ✔ Online Web Servisi Hesap Hareketleri (SOAP) — adaptör yazıldı | şubeye sor | **API** |
| 5 | Garanti BBVA | 3.821 | ✔ Elektronik Hesap Özeti API | ✔ MT940/942; FTP, e-posta, SWIFT | **API** |
| 6 | Akbank | 3.336 | ✔ XML web servis (Akbank Direkt'te kullanıcı + IP tanımı) | ✔ MT940 + MT942; SFTP, e-posta | **API** |
| 7 | Yapı Kredi | 3.172 | ✔ web servis (form; kullanıcı/şifre + firma kodu; ücret olabilir) | şubeye sor | **API** |
| 8 | QNB | 1.837 | ✔ Online Ekstre API (Eki 2024'te yenilendi; başvuru Tüzel İnternet Bankacılığı'ndan, ıslak imza yok) | şubeye sor | **API** |
| 9 | DenizBank | 1.733 | ✔ API portalında "Hesap Hareketleri" API'si; kurumsal başvuru adımı şubeye sorulacak | şubeye sor | **API** (şube teyidi) |
| 10 | Kuveyt Türk | 1.352 | ✔ API Market + form tabanlı web servis | ✔ MT940 | **API** |
| 11 | Vakıf Katılım | 784 | ✔ "Bakiye İzleme / Hesap Hareketleri Web Servisi" (tanım şubede) | şubeye sor | **API** |
| 12 | Ziraat Katılım | 769 | ✔ form tabanlı hesap ekstresi web servisi | ✔ MT940/950 | **API** |
| 13 | TEB | 768 | ✔ web servis (başvuru + talimat formu; firma anahtarı) | ✔ MT940 günlük + MT942 anlık (SWIFT) | **API** |
| 14 | Albaraka Türk | 466 | ✔ web servis (form; müşteri no + kullanıcı/şifre e-postayla) | ✔ MT940 | **API** |
| 15 | Emlak Katılım | 410 | şubeye sor (sitede yok) | şubeye sor | şubeye sor |
| 16 | Türkiye Finans | 390 | sitede yok, şubeye sor | ✔ MT940 e-posta veya FTP; günlük | **E-posta MT940** (web servis varsa API) |
| 17 | ING | 250 | ✔ web servis (form şubeye) | şubeye sor | **API** |
| 18 | Anadolubank | 180 | şubeye sor (5 müşterimiz kullanıyor) | şubeye sor | şubeye sor |
| 19 | Şekerbank | 204 | API portalında hareket servisi yok; şubeye sor | şubeye sor | şubeye sor |
| 20 | Fibabanka | 191 | ✔ web servis (form; kullanıcı/şifre) | şubeye sor | **API** |

Özet: **16 bankada API/web servis teyitli**, 1 bankada (Türkiye Finans) şimdilik e-posta MT940, 3 bankada (Emlak Katılım, Anadolubank, Şekerbank) şubeye sorulacak. Sistem iki kanalı da aynı anda destekler: bankaya göre `webservis` veya `eposta`/`sftp` bağlantısı tanımlanır, veri aynı tabloya düşer.

Kaynaklar: banka sayfaları (Ziraat, Garanti, Akbank, İş, TEB, Türkiye Finans, Vakıf Katılım, Ziraat Katılım, Albaraka, DenizBank API portalı, QNB basın bülteni 21.10.2024, Şekerbank API portalı) ve Paraşüt'ün banka bağlama kılavuzu (parasut.com/kullanim-kilavuzu/banka-hesaplarinin-baglanmasi), bankaların başvuru adımları için.

Not (12.12.2026, Ayberk): HSBC (aktif 244 mlr ₺, hiçbir müşteri kullanmıyor) listeden çıkarıldı, yerine Anadolubank (180 mlr ₺, 5 müşteri) alındı. Sıra numarası liste içi kolaylık içindir.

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
