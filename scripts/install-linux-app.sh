#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
SYSTEMD_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/512x512/apps"

mkdir -p "$DESKTOP_DIR" "$SYSTEMD_DIR" "$ICON_DIR"

desktop_target="$DESKTOP_DIR/bundle-ozet.desktop"
service_target="$SYSTEMD_DIR/bundle-ozet.service"
icon_target="$ICON_DIR/bundle-ozet.png"

sed "s#__ROOT__#$ROOT#g" "$ROOT/deploy/bundle-ozet.desktop" > "$desktop_target"
sed "s#%h/Desktop/projeler/bundle_özet#$ROOT#g" \
  "$ROOT/deploy/bundle-ozet.service.example" > "$service_target"
cp "$ROOT/assets/bundle-ozet-icon.png" "$icon_target"

chmod +x "$ROOT/scripts/launch-ui.sh" "$ROOT/scripts/open-pano.sh"

systemctl --user daemon-reload

cat <<EOF
Kurulum tamamlandi.

Masaustu girisi:
  $desktop_target

Ikon:
  $icon_target

Servis dosyasi:
  $service_target

Baslat:
  systemctl --user enable --now bundle-ozet.service

Durum:
  systemctl --user status bundle-ozet.service
EOF
