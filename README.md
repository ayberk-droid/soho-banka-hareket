# Soho banka hareketleri

Müşteri firmaların banka hesap hareketlerini **doğrudan bankalardan** alır, tek bir ortak modele çevirir, firma bazında konsolide eder ve her firma için günlük rapor üretir. Arada hiçbir aracı yazılım veya platform yoktur.

Pilot firma: **Soho Finans ve Yönetim Danışmanlık**. Şimdilik `ornek_veri/` klasöründeki uydurma (sentetik) dosyalarla çalışıyor. Gerçek dosyalar geldiğinde aynı komutlarla yüklenecek.

## Akış

```
            ┌───────────── kendi sunucumuz (dışa kapalı, yarım saatte bir) ─────────────┐
Banka ──►   │ kaynak ──► okuyucu ──► ortak model ──► sınıflandırma ──► veritabanı       │
(dosya,     │                                                         │                │
 ileride    │            aktif kasa sayfası (VPN içinden) ◄── kasa ◄───┤                │
 servis)    │            gün sonu raporu (HTML + JSON)    ◄── analiz ◄─┘                │
            └────────────────────────────────────────────────────────────────────────────┘
```

Yarım saatlik çalışma Claude'a bağlı değildir. Claude'dan yalnız istendiğinde yorum alınır.

## İki ortam, tek kod

| Ortam | Ne zaman | Nerede çalışır | Veri nerede |
|---|---|---|---|
| `drive` | **Şimdi** (geçiş dönemi) | GitHub Actions, yarım saatte bir | Google Drive: `Banka Hareketleri / Gelen`, `Kasa`, `Sistem` |
| `sunucu` | Kapalı sistem / müşterinin kendi sunucusu | systemd zamanlayıcısı | Sunucunun diski, portal VPN içinden |

Seçimi `BANKAHAREKET_ORTAM` değişkeni yapar; ayar dosyası ve kod iki ortamda aynıdır. Drive'daki birikmiş
veri `drive-aktar` komutuyla sunucuya taşınır. Kurulum ve geçiş: [docs/ortamlar.md](docs/ortamlar.md).

## Desteklenen girdiler

| Girdi | Nereden gelir | Not |
|---|---|---|
| MT940 (gün sonu) | Bankanın SFTP'si veya e-postası | Açılış + hareket = kapanış kontrolü yapılır |
| MT942 (gün içi) | Aynı kanal | Akşam gelen MT940 aynı hareketi tekrar eklemez |
| Excel (.xlsx) / CSV | İnternet şubesinden indirilen döküm | Yaygın Türkçe sütun başlıklarını kendisi tanır |
| Web servis / API | Banka onayından sonra eklenecek | Her banka için ayrı adaptör |

## Kurulum

```bash
python -m pip install -e ".[test]"          # Drive ortamı için: ".[test,drive]"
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

# 4) Yarım saatlik tur (sunucuda systemd, Drive döneminde GitHub Actions çağırır; elle denemek için):
python -m bankahareket tur --zorla --ortam sunucu     # gelen/<Banka>/ klasöründeki dosyalarla
#    -> yayin/kasa.html  (aktif kasa sayfası)
python -m bankahareket drive-kontrol                  # Drive bağlantısını dener (GDRIVE_KIMLIK gerekir)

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
| `bankahareket/kaynaklar/` | Veri kaynakları: gelen klasörü, simülatör; SFTP ve web servis iskeleti |
| `bankahareket/kasa.py` | Aktif kasa bakiyesi ve kasa sayfası |
| `bankahareket/calistirici.py` | Yarım saatlik tur (kilit, mesai penceresi, hata sayacı, uyarı) |
| `bankahareket/ortam.py` | Ortam katmanı: `sunucu` (disk) veya `drive` (Drive'dan indir, turu çalıştır, geri yaz) |
| `bankahareket/drive.py` | Google Drive istemcisi (yalnız `drive` ortamında yüklenir) |
| `.github/workflows/kasa-drive.yml` | Drive dönemi yarım saatlik görev (depo özel değilse çalışmaz) |
| `deploy/` | Sunucu kurulumu: systemd servis/zamanlayıcı, güvenlik duvarı, nginx (VPN içi), şifreli yedek |
| `docs/guvenlik.md` | Güvenlik protokolü |
| `docs/operasyon.md` | Operasyon el kitabı |
| `docs/banka-basvuru.md` | Banka bazında otomatik veri kanalı ve başvuru listesi |
| `docs/ortamlar.md` | Drive kurulumu, günlük kullanım ve kapalı sisteme geçiş |
| `docs/drive-gecis-donemi.md` | Drive dönemi özeti |
| `docs/claude-rapor-gorevi.md` | İstenirse Claude'dan rapor yorumu alma talimatı |
| `ornek_veri/` | Sentetik örnek dosyalar (gerçek veri değildir) |

## Güvenlik kuralları

- Gerçek banka dosyaları, veritabanı, raporlar ve `config/firmalar.toml` **git'e girmez** (`.gitignore`).
- Banka kullanıcı kodu ve şifreleri koda, ayar dosyasına, Notion'a veya e-postaya yazılmaz; sunucuda şifreli kasada tutulur.
- Raporlar web'e yayınlanmaz, yalnızca firmanın yetkili adreslerine gider.

## Sunucu kurulumu

```bash
git clone https://github.com/ayberk-droid/soho-banka-hareket && cd soho-banka-hareket
sudo deploy/kurulum.sh kur
```
Ayrıntılar: [docs/operasyon.md](docs/operasyon.md), [docs/guvenlik.md](docs/guvenlik.md).

## Sıradaki adımlar

1. Depoyu özel yapmak, Drive iznini ve GitHub sırlarını tanımlamak ([docs/ortamlar.md](docs/ortamlar.md))
2. Soho'nun gerçek dosyalarıyla deneme (sütun ve :86: açıklama kalıplarının ayarlanması)
3. Sunucunun kurulması (ofiste veya Türkiye'de bir veri merkezinde) ve WireGuard
4. İkinci plan (banka onayı gerektirir): bankaların web servisi ve SFTP kanalı, adaptörler
