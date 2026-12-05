#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 ]] || { echo "Run as root"; exit 1; }
staging=/home/claude/cinemastats-deploy
cd "$staging"
if ! snap list certbot >/dev/null 2>&1; then
    snap install --classic certbot
fi
certbot=/snap/bin/certbot
"$certbot" --version
install -d -m 755 /var/www/letsencrypt/.well-known/acme-challenge
config=nginx.conf
if [[ -s /etc/letsencrypt/live/cinemastats-ip/fullchain.pem ]]; then
    config=nginx-https.conf
fi
install -m 644 "$config" /etc/nginx/sites-available/cinemaStats
nginx -t
systemctl reload nginx
"$certbot" certonly --non-interactive --agree-tos --register-unsafely-without-email \
    --preferred-profile shortlived --webroot --webroot-path /var/www/letsencrypt \
    --cert-name cinemastats-ip --ip-address 38.180.106.23
install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/cinemastats-nginx <<'HOOK'
#!/bin/sh
set -eu
/usr/sbin/nginx -t
/usr/bin/systemctl reload nginx
HOOK
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/cinemastats-nginx
install -m 644 nginx-https.conf /etc/nginx/sites-available/cinemaStats
nginx -t
systemctl reload nginx
if command -v ufw >/dev/null && ufw status | grep -q '^Status: active'; then
    ufw allow 443/tcp
fi
systemctl enable --now snap.certbot.renew.timer
"$certbot" renew --cert-name cinemastats-ip --dry-run --run-deploy-hooks
systemctl list-timers snap.certbot.renew.timer --no-pager
echo "HTTPS ready: https://38.180.106.23/cinemaStats/"
