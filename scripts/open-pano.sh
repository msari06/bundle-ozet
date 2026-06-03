#!/usr/bin/env bash
# Yerel Bundle Özet panosunu tarayıcıda açar.
# config.yaml'daki ui.host / ui.port ile aynı olmalı; gerekirse ortam değişkeni verin.
set -euo pipefail
HOST="${BUNDLE_OZET_UI_HOST:-127.0.0.1}"
PORT="${BUNDLE_OZET_UI_PORT:-8743}"
URL="http://${HOST}:${PORT}/"
echo "Açılıyor: $URL"
exec xdg-open "$URL" 2>/dev/null || open "$URL" 2>/dev/null || sensible-browser "$URL" 2>/dev/null || true
