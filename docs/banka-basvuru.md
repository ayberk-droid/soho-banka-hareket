# Bankalardan otomatik veri alma: kanal ve başvuru listesi

Amaç: müşterinin internet şubesine hiç girmemesi. Bunun iki yolu var, ikisi de bankaya imzalı başvuru ister:

- **A. Web servis / API:** Sunucumuz bankaya bağlanıp istediği an hareket ve bakiye çeker. Sabit IP ve teknik entegrasyon gerekir.
- **B. Otomatik MT940/MT942 gönderimi:** Banka ekstreyi saatlik veya gün içi olarak e-postaya ya da SFTP'ye kendisi yollar. E-posta kanalı sabit IP gerektirmez, en hızlı başlayan yoldur (kod hazır: `kaynaklar/eposta.py`).

## Banka bazında

✔ bankanın kendi sitesinden teyitli, "teyit" = şube/nakit yönetimiyle doğrulanacak.

| Banka | A. Web servis / API | B. MT940/942 otomatik | Not |
|---|---|---|---|
| Ziraat | ✔ Web Servis Online Hesap Hareketleri | ✔ günlük veya **saatlik**, e-posta/FTP/SFTP/SWIFT | Form: IBAN veya tüm hesaplar, sabit IP, IP sahibi şirket, aktarım beyanı |
| Akbank | ✔ XML web servis, son 3 ay | ✔ MT940 gün sonu + **MT942 gün içi**, SFTP/e-posta/SWIFT | |
| Garanti BBVA | ✔ Elektronik Hesap Özeti API (hesap + hareket) | ✔ MT940/942 ve LUCA, FTP/e-posta/SWIFT | |
| İş Bankası | ✔ Hesaplar API (hareket listeleme); API sözleşmesi + OV/EV SSL sertifikası, api@isbank.com.tr | teyit | "Hesap Özeti API" henüz açılmadı |
| Kuveyt Türk | ✔ API Market + form tabanlı web servis | MT940 var | |
| Ziraat Katılım, Anadolubank, Fibabanka | form tabanlı web servis | teyit | |
| Halkbank, VakıfBank, Yapı Kredi, QNB, DenizBank, TEB, ING, diğer katılım | var (yazılım firmaları kullanıyor), ayrıntı sitede yok | teyit | |

## Gerekenler

**Müşteri firmadan (hesap sahibi):**
1. Her bankaya imza sirkülerindeki yetkili imzalı ve kaşeli başvuru formu
2. Verinin Soho'ya aktarılmasına onay beyanı (formda "başka sisteme aktarım" alanı, KVKK açık rıza)
3. Hesap listesi (IBAN) veya "tüm hesaplar" talebi
4. Soho ile veri paylaşım ve gizlilik protokolü

**Soho'dan:**
1. Teknik yetkili bilgisi (ad, GSM, e-posta)
2. Kanal B için: ekstrelere ayrılmış bir e-posta kutusu (ör. ekstre@sohodanismanlik.com.tr)
3. Kanal A için: ofisteki mini bilgisayar + **sabit IP'li internet hattı** (forma bu IP yazılır)
4. İş Bankası API için: Soho adına OV SSL sertifikası

## Pilot (Soho) ilk adım

Soho'nun çalıştığı bankanın müşteri temsilcisinden **"tüm hesaplar için MT940 ve saatlik MT942 elektronik ekstrenin ekstre@… adresine gönderilmesi"** talep edilir ve formu istenir. Aynı görüşmede web servis başvuru formu ve teknik dokümanı da istenir (mini bilgisayar ve sabit IP hazır olunca kullanılacak).

Bankaya sorulacaklar: ücret var mı, MT942 hangi sıklıkta, e-posta ekinin adı/biçimi, web servis SOAP mı REST mi, test ortamı var mı.
