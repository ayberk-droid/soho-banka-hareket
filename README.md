# Soho banka hareketleri

Müşteri firmaların banka hesap hareketlerini **doğrudan bankalardan** alır, tek bir ortak modele çevirir, firma bazında konsolide eder ve her firma için günlük rapor üretir. Arada hiçbir aracı yazılım veya platform yoktur.

Pilot firma: **Soho Finans ve Yönetim Danışmanlık**. Şimdilik `ornek_veri/` klasöründeki uydurma (sentetik) dosyalarla çalışıyor. Gerçek dosyalar geldiğinde aynı komutlarla yüklenecek.

## Akış

```
Banka dosyası / servisi ──► okuyucu ──► ortak model ──► sınıflandırma ──► veritabanı (mükerrer engelli)
                                                                              │
                                    günlük rapor (HTML) + özet (JSON) ◄── analiz
                                                │
                                Claude görevi: değerlendirme yazar, e-postayı hazırlar
```

## Desteklenen girdiler

| Girdi | Nereden gelir | Not |
|---|---|---|
| MT940 (gün sonu) | Bankanın SFTP'si veya e-postası | Açılış + hareket = kapanış kontrolü yapılır |
| MT942 (gün içi) | Aynı kanal | Akşam gelen MT940 aynı hareketi tekrar eklemez |
| Excel (.xlsx) / CSV | İnternet şubesinden indirilen döküm | Yaygın Türkçe sütun başlıklarını kendisi tanır |
| Web servis / API | Banka onayından sonra eklenecek | Her banka için ayrı adaptör |

## Kurulum

```bash
python -m pip install -e ".[test]"
cp config/firmalar.example.toml config/firmalar.toml   # firma ayarları; git'e girmez
```

## Kullanım

```bash
# 1) Örnek dosyaları üret (gerçek dosyalar gelince bu adım yok)
python -m bankahareket ornek --bitis 2026-12-10

# 2) Dosyaları yükle (her banka için ayrı)
python -m bankahareket yukle --firma soho --banka "Garanti BBVA" ornek_veri/garanti_try_mt942.sta ornek_veri/garanti_try_mt940.sta
python -m bankahareket yukle --firma soho --banka Akbank ornek_veri/akbank_try_mt940.sta ornek_veri/akbank_usd_mt940.sta
python -m bankahareket yukle --firma soho --banka Ziraat ornek_veri/ziraat_try.xlsx

# 3) Günlük raporu üret
python -m bankahareket rapor --firma soho --tarih 2026-12-10
#    -> raporlar/soho_2026-12-10.html  (e-postaya gömülecek rapor)
#    -> raporlar/soho_2026-12-10.json  (Claude'un okuyacağı özet)

# Değerlendirme metniyle birlikte:
python -m bankahareket rapor --firma soho --tarih 2026-12-10 --yorum yorum.html
```

Kurlar doğrudan TCMB'nin günlük kur dosyasından alınır. İnternet yoksa `--cevrimdisi` ile ayar dosyasındaki kurlar kullanılır.

## Rapor içeriği

- Toplam nakit (TL karşılığı), bugünkü giriş, çıkış ve net
- **Dikkat edilmesi gerekenler:** eşik üstü tutarlar, ilk kez görülen karşı taraflar, mükerrer olabilecek ödemeler, eksi bakiye, olağandışı banka masrafı
- Hesap bazında bakiye, düne göre değişim, verinin güncel olup olmadığı
- Kategori bazında günün akışı (tahsilat, tedarikçi, maaş, vergi, SGK, kredi, masraf…)
- Önümüzdeki 7 gün için geçmişten tahmin edilen düzenli ödemeler
- Son 30 gün banka bazında işlem hacmi payı (limit görüşmeleri için)
- En çok tahsilat yapılan ve ödeme yapılan karşı taraflar
- Günün tüm hareketleri ve veri kontrol notları

## Klasörler

| Klasör | İçerik |
|---|---|
| `bankahareket/okuyucular/` | MT940/942 ve Excel/CSV okuyucular |
| `bankahareket/kategori.py` | Kural tabanlı sınıflandırma (firmaya özel kurallar ayar dosyasında) |
| `bankahareket/analiz.py` | Konsolidasyon ve günlük analiz |
| `bankahareket/rapor.py` | HTML rapor ve JSON özet |
| `docs/claude-rapor-gorevi.md` | Zamanlanmış Claude görevinin talimatı |
| `ornek_veri/` | Sentetik örnek dosyalar (gerçek veri değildir) |

## Güvenlik kuralları

- Gerçek banka dosyaları, veritabanı, raporlar ve `config/firmalar.toml` **git'e girmez** (`.gitignore`).
- Banka kullanıcı kodu ve şifreleri koda, ayar dosyasına, Notion'a veya e-postaya yazılmaz; sunucuda şifreli kasada tutulur.
- Raporlar web'e yayınlanmaz, yalnızca firmanın yetkili adreslerine gider.

## Sıradaki adımlar

1. Soho'nun gerçek dosyalarıyla deneme (sütun ve :86: açıklama kalıplarının ayarlanması)
2. Statik IP'li sunucu ve bankalara web servis başvuruları
3. Banka web servis adaptörleri (Garanti ve Akbank ile başlayarak)
4. Günde iki kez otomatik çalışma ve Claude rapor görevi
