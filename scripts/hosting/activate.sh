#!/usr/bin/env bash
set -euo pipefail
base=/srv/www/cinemaStats
staging=/home/claude/cinemastats-deploy
cd "$staging"
if [[ ! -w "$base/releases" ]]; then
    echo "Initial setup required: sudo bash $staging/setup.sh"
    exit 2
fi
release="$base/releases/$(date -u +%Y%m%dT%H%M%S)-$$"
mkdir "$release"
tar -xf "$staging/site.tar" -C "$release" --no-same-owner
test -s "$release/index.html"
test -s "$release/data.js"
find "$release" -type d -exec chmod 755 {} +
find "$release" -type f -exec chmod 644 {} +
ln -s "$release" "$base/current-next"
mv -Tf "$base/current-next" "$base/current"
echo "Published: http://38.180.106.23/cinemaStats/"
