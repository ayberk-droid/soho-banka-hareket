# Operasyon el kitabı

## Çalışma düzeni

| Ne | Ne zaman | Nasıl |
|---|---|---|
| Veri çekme + aktif kasa | Hafta içi 08:00–19:30, yarım saatte bir | `bankahareket.timer` → `bankahareket.service` (Claude kullanılmaz) |
| Gün sonu raporu | 18:30'dan sonraki ilk tur | `raporlar/<firma>_<tarih>.html` |
| Şifreli yedek | Her gün 21:00 | `bankahareket-yedek.timer` |
| Kasa sayfası | Her turda güncellenir | VPN içinden `https://10.80.0.1/` |

Bir tur: her bağlantıdan yeni veri al → ortak modele çevir → sınıflandır → mükerrerleri ayıkla → kaydet → hesap bazında aktif bakiye → firma kasası → kasa sayfası.

## Veri kaynakları (şu an)

Banka sözleşmesi gerektiren kanallar (web servis, bankanın SFTP'si) **ikinci planda**. Şimdilik:

1. **Gelen klasörü:** İnternet şubesinden indirilen Excel/CSV veya MT940/942 dosyası `/var/lib/bankahareket/gelen/<bağlantı id>/` klasörüne bırakılır. Sonraki turda işlenir ve `arsiv/`e taşınır. Dosya bırakmak için: `scp dosya.xlsx sunucu:/var/lib/bankahareket/gelen/soho-garanti-dosya/` (VPN içinden, yetkili kullanıcıyla).
2. **Simülatör:** Banka erişimi gelmeden akışı denemek için.

Excel/CSV dosyasında IBAN yoksa bağlantı ayarına `iban = "TR..."` eklenir.

## Günlük kontrol (1 dakika)

```bash
sudo /opt/bankahareket/deploy/kurulum.sh durum
```
Bakılacaklar: zamanlayıcının bir sonraki çalışması, son turda hata var mı, `ardisik_hata` 0 mı.

## Uyarılar

- Bir bağlantı art arda 3 tur (ayarlanabilir) hata verirse `uyarilar/<tarih>.log` dosyasına ve (açıksa) iç e-postaya uyarı düşer.
- Aktif kasa `kasa_alt_sinir_tl` altına inerse uyarı.
- Bakiye zinciri tutmazsa (açılış + hareketler ≠ kapanış) uyarı: dosya eksik veya bankada düzeltme kaydı olabilir.

## Sık sorunlar

| Belirti | Olası sebep | Ne yapılır |
|---|---|---|
| "başlık satırı bulunamadı" | Bankanın Excel sütun adları farklı | Bağlantı ayarına sütun eşlemesi eklenir veya `SUTUN_ESLERI` genişletilir |
| Bir hesabın dayanağı "… kapanışı + sonraki hareketler" ve eski tarih | O hesaptan yeni dosya gelmedi | Dosyanın gelen klasörüne bırakıldığını kontrol edin |
| Tur hiç çalışmıyor | Zamanlayıcı kapalı veya mesai dışı | `systemctl status bankahareket.timer` |
| "önceki tur hâlâ çalışıyor" | Bir banka yavaş yanıt veriyor | Normal; bir sonraki tur devam eder. Sürekliyse zaman aşımını düşürün |
| `PermissionError ... izinli adresler` | Banka adresi değişti | Banka yeni IP'yi bildirir, `kurulum.sh ag-izni-ekle` ile eklenir |

## Değişiklik yönetimi

- Kod değişikliği yalnız GitHub deposu üzerinden; sunucuya `git pull` + `sudo deploy/kurulum.sh kur` ile alınır.
- Yeni banka bağlantısı: (1) ayar dosyasına bağlantı, (2) gerekiyorsa ağ izni, (3) gerekiyorsa kimlik, (4) `sudo systemctl start bankahareket.service` ile elle bir tur, (5) `durum` ile kontrol.
- Bağlantı kaldırma: ayardan silin, `kimlik-ekle` ile eklenen `.cred` dosyasını ve drop-in satırını silin, ağ iznini kaldırın.

## Olay durumunda

1. Şüpheli erişim veya sızıntı şüphesi: `systemctl stop bankahareket.timer nginx`, WireGuard'dan şüpheli cihaz anahtarını çıkarın.
2. Etkilenen bankalarda servis şifrelerini değiştirin (bankanın kurumsal internet şubesinden veya şubeden), yenilerini `kimlik-ekle` ile yükleyin.
3. Logları saklayın (`journalctl -u bankahareket`, nginx erişim logu, nft red logları).
4. Firmaları ve gerekiyorsa KVKK kapsamında Kurul'u bilgilendirme yükümlülüğünü değerlendirin.
