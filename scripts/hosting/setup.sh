#!/usr/bin/env bash
set -euo pipefail
if [[ $(id -u) != 0 ]]; then
    echo "Run with sudo: sudo bash /home/claude/cinemastats-deploy/setup.sh"
    exit 1
fi
staging=/home/claude/cinemastats-deploy
test -s "$staging/site.tar"
test -s "$staging/nginx.conf"
if ! command -v nginx >/dev/null; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y nginx
fi
install -d -o claude -g claude -m 755 /srv/www/cinemaStats /srv/www/cinemaStats/releases
runuser -u claude -- bash "$staging/activate.sh"
install -m 644 "$staging/nginx.conf" /etc/nginx/sites-available/cinemaStats
ln -sfn /etc/nginx/sites-available/cinemaStats /etc/nginx/sites-enabled/cinemaStats
nginx -t
systemctl enable --now nginx
systemctl reload nginx
if command -v ufw >/dev/null && ufw status | grep -q '^Status: active'; then
    ufw allow 80/tcp
fi
echo "Setup complete. Test: http://38.180.106.23/cinemaStats/"
