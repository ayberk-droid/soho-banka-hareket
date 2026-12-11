#!/usr/bin/env bash
# Soho banka hareketleri toplayıcı — sunucu kurulumu ve bakım komutları.
# Hedef: Ubuntu 24.04 LTS veya Debian 12, disk şifrelemesi (LUKS) açık kurulmuş bir sunucu.
#
#   sudo ./kurulum.sh kur                          # ilk kurulum
#   sudo ./kurulum.sh kimlik-ekle <ad>             # şifre/anahtar ekle (değer stdin'den okunur, ekrana yazılmaz)
#   sudo ./kurulum.sh ag-izni-ekle <ip[/maske]> banka|diger   # dışarı çıkış izni ver
#   sudo ./kurulum.sh kasa-kullanici <ad>          # kasa sayfası için kullanıcı/parola
#   sudo ./kurulum.sh portal-kullanici <firma> <ad> # müşteri portalı kullanıcısı (firma başına)
#   sudo ./kurulum.sh portal-cihaz <firma> <no>     # firmaya WireGuard anahtarı (wg1)
#   sudo ./kurulum.sh durum                        # son turlar, zamanlayıcı, hatalar
set -euo pipefail

KAYNAK="$(cd "$(dirname "$0")/.." && pwd)"
UYG=/opt/bankahareket
VERI=/var/lib/bankahareket
AYAR=/etc/bankahareket
DROPIN=/etc/systemd/system/bankahareket.service.d
KULLANICI=bankahareket

hata() { echo "HATA: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || hata "root olarak çalıştırın (sudo)"

kur() {
    apt-get update -q
    apt-get install -y -q python3 python3-venv openssh-client nftables nginx apache2-utils \
        wireguard unattended-upgrades sqlite3 openssl rsync
    systemctl enable --now unattended-upgrades

    id "$KULLANICI" &>/dev/null || useradd --system --home-dir "$VERI" --shell /usr/sbin/nologin "$KULLANICI"

    # Uygulama: root'a ait, servis kullanıcısı yalnız okuyabilir
    rsync -a --delete --exclude .git --exclude veri --exclude raporlar --exclude gelen "$KAYNAK/" "$UYG/"
    python3 -m venv "$UYG/.venv"
    "$UYG/.venv/bin/pip" install -q "$UYG"
    chown -R root:root "$UYG"; chmod -R go-w "$UYG"

    # Ayarlar ve şifreli kimlik bilgileri
    install -d -m 0750 -o root -g "$KULLANICI" "$AYAR"
    install -d -m 0700 -o root -g root "$AYAR/sirlar" "$AYAR/tls"
    [[ -f "$AYAR/firmalar.toml" ]] || install -m 0640 -o root -g "$KULLANICI" "$UYG/config/firmalar.example.toml" "$AYAR/firmalar.toml"
    touch "$AYAR/izinler.nft"; chmod 0640 "$AYAR/izinler.nft"

    # Veri: yalnız servis kullanıcısı; yayin/ klasörünü nginx okuyabilir
    install -d -m 0700 -o "$KULLANICI" -g "$KULLANICI" "$VERI" "$VERI/veri" "$VERI/gelen" "$VERI/arsiv" "$VERI/raporlar" "$VERI/uyarilar"
    install -d -m 2750 -o "$KULLANICI" -g www-data "$VERI/yayin"

    # systemd
    install -m 0644 "$UYG/deploy/bankahareket.service" "$UYG/deploy/bankahareket.timer" \
        "$UYG/deploy/bankahareket-yedek.service" "$UYG/deploy/bankahareket-yedek.timer" /etc/systemd/system/
    install -d -m 0755 "$DROPIN"
    touch "$DROPIN/kimlikler.conf" "$DROPIN/ag-izinleri.conf"
    grep -q '^\[Service\]' "$DROPIN/kimlikler.conf" || echo "[Service]" > "$DROPIN/kimlikler.conf"
    grep -q '^\[Service\]' "$DROPIN/ag-izinleri.conf" || echo "[Service]" > "$DROPIN/ag-izinleri.conf"
    systemd-creds setup >/dev/null 2>&1 || true   # makineye özel şifreleme anahtarı (TPM varsa onu da kullanır)

    # Güvenlik duvarı
    install -m 0600 "$UYG/deploy/nftables.conf" /etc/nftables.conf
    systemctl enable nftables

    # Kasa sayfası (yalnız VPN içinden)
    if [[ ! -f "$AYAR/tls/kasa.crt" ]]; then
        openssl req -x509 -newkey rsa:3072 -nodes -days 825 -subj "/CN=kasa.soho.ic" \
            -keyout "$AYAR/tls/kasa.key" -out "$AYAR/tls/kasa.crt" 2>/dev/null
        chmod 0640 "$AYAR/tls/kasa.key"; chgrp www-data "$AYAR/tls/kasa.key" "$AYAR/tls/kasa.crt"
        chmod 0750 "$AYAR/tls"; chgrp www-data "$AYAR/tls"
    fi
    install -m 0644 "$UYG/deploy/nginx-kasa.conf" /etc/nginx/sites-available/kasa.conf
    ln -sf /etc/nginx/sites-available/kasa.conf /etc/nginx/sites-enabled/kasa.conf
    rm -f /etc/nginx/sites-enabled/default

    # SSH: yalnız anahtar, root girişi kapalı
    install -d -m 0755 /etc/ssh/sshd_config.d
    cat > /etc/ssh/sshd_config.d/10-soho.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
X11Forwarding no
AllowTcpForwarding no
EOF

    systemctl daemon-reload
    systemctl enable bankahareket.timer bankahareket-yedek.timer
    echo
    echo "Kurulum tamam. Sıradakiler:"
    echo " 1) WireGuard: /etc/wireguard/wg0.conf (adres 10.80.0.1/24), cihaz anahtarlarını ekleyin, 'systemctl enable --now wg-quick@wg0'"
    echo " 2) $AYAR/firmalar.toml içinde firmaları ve bağlantıları tanımlayın"
    echo " 3) Her banka için: kurulum.sh ag-izni-ekle <banka IP> banka ; kurulum.sh kimlik-ekle <id>.sifre ..."
    echo " 4) kurulum.sh ag-izni-ekle <DNS, TCMB, güncelleme, e-posta IP> diger"
    echo " 5) kurulum.sh kasa-kullanici ayberk"
    echo " 6) 'systemctl start nftables nginx bankahareket.timer bankahareket-yedek.timer'"
}

kimlik_ekle() {
    local ad="${1:?kimlik adı gerekli, ör. soho-garanti-ws.sifre}"
    [[ "$ad" =~ ^[a-z0-9._-]+$ ]] || hata "ad yalnız küçük harf, rakam, nokta, tire içerebilir"
    echo "Değeri yapıştırın (dosya ise: kurulum.sh kimlik-ekle $ad < dosya), bitince Ctrl-D:" >&2
    local hedef="$AYAR/sirlar/$ad.cred"
    systemd-creds encrypt --name="$ad" - "$hedef"
    chmod 0600 "$hedef"
    local satir="LoadCredentialEncrypted=$ad:$hedef"
    grep -qxF "$satir" "$DROPIN/kimlikler.conf" || echo "$satir" >> "$DROPIN/kimlikler.conf"
    systemctl daemon-reload
    echo "Eklendi: $ad (şifreli: $hedef)"
}

ag_izni_ekle() {
    local adres="${1:?IP adresi gerekli}" tur="${2:?banka veya diger}"
    [[ "$adres" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}(/[0-9]{1,2})?$ ]] || hata "geçersiz IPv4 adresi"
    local kume; case "$tur" in banka) kume=banka_adresleri ;; diger) kume=diger_izinli ;; *) hata "tür banka veya diger olmalı" ;; esac
    local satir="add element inet filtre $kume { $adres }"
    grep -qxF "$satir" "$AYAR/izinler.nft" || echo "$satir" >> "$AYAR/izinler.nft"
    grep -qxF "IPAddressAllow=$adres" "$DROPIN/ag-izinleri.conf" || echo "IPAddressAllow=$adres" >> "$DROPIN/ag-izinleri.conf"
    nft -c -f /etc/nftables.conf && systemctl reload nftables 2>/dev/null || nft -f /etc/nftables.conf
    systemctl daemon-reload
    echo "İzin verildi: $adres ($tur)"
}

kasa_kullanici() {
    local ad="${1:?kullanıcı adı gerekli}"
    local dosya="$AYAR/kasa.htpasswd"
    if [[ -f "$dosya" ]]; then htpasswd -B "$dosya" "$ad"; else htpasswd -B -c "$dosya" "$ad"; fi
    chmod 0640 "$dosya"; chgrp www-data "$dosya"
}

portal_kullanici() {
    # Müşteri portalı: firma başına ayrı parola dosyası. Firma kodu config'deki anahtar (ör. oz-aras).
    local firma="${1:?firma kodu gerekli}" ad="${2:?kullanıcı adı gerekli}"
    [[ "$firma" =~ ^[a-z0-9-]{2,40}$ ]] || hata "firma kodu yalnız küçük harf, rakam, tire"
    install -d -m 0750 -g www-data "$AYAR/portal"
    local dosya="$AYAR/portal/$firma.htpasswd"
    if [[ -f "$dosya" ]]; then htpasswd -B "$dosya" "$ad"; else htpasswd -B -c "$dosya" "$ad"; fi
    chmod 0640 "$dosya"; chgrp www-data "$dosya"
}

portal_cihaz() {
    # Firmaya WireGuard anahtarı üretir (wg1). Çıktı dosyası firmaya güvenli kanaldan verilir.
    local firma="${1:?firma kodu gerekli}" no="${2:?cihaz no gerekli (2-250)}"
    [[ "$firma" =~ ^[a-z0-9-]{2,40}$ && "$no" =~ ^[0-9]{1,3}$ ]] || hata "geçersiz firma kodu / cihaz no"
    umask 077
    local gizli; gizli="$(wg genkey)"; local acik; acik="$(echo "$gizli" | wg pubkey)"
    wg set wg1 peer "$acik" allowed-ips "10.81.0.$no/32"
    wg-quick save wg1
    cat > "/root/portal-$firma-$no.conf" <<EOC
[Interface]
PrivateKey = $gizli
Address = 10.81.0.$no/32

[Peer]
PublicKey = $(wg show wg1 public-key)
Endpoint = <OFIS_SABIT_IP>:51821
AllowedIPs = 10.81.0.1/32
EOC
    echo "Hazır: /root/portal-$firma-$no.conf (yalnız portala erişir; başka hiçbir yere değil)"
}

durum() {
    systemctl list-timers 'bankahareket*' --no-pager
    echo; journalctl -u bankahareket.service -n 30 --no-pager -o cat
    echo; sudo -u "$KULLANICI" sqlite3 "$VERI/veri/hareket.db" \
        "SELECT id, son_basari, ardisik_hata, coalesce(son_hata,'') FROM baglanti_durum;" 2>/dev/null || true
}

case "${1:-}" in
    kur) kur ;;
    kimlik-ekle) kimlik_ekle "${2:-}" ;;
    ag-izni-ekle) ag_izni_ekle "${2:-}" "${3:-}" ;;
    kasa-kullanici) kasa_kullanici "${2:-}" ;;
    portal-kullanici) portal_kullanici "${2:-}" "${3:-}" ;;
    portal-cihaz) portal_cihaz "${2:-}" "${3:-}" ;;
    durum) durum ;;
    *) sed -n '2,10p' "$0"; exit 1 ;;
esac
