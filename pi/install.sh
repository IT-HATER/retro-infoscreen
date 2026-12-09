#!/usr/bin/env bash
# Installs the Retro-Infoscreen on Raspberry Pi OS (Bookworm or newer, with desktop).
#   cd ~/retro-infoscreen && bash pi/install.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="${SUDO_USER:-$USER}"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
PORT="$(grep -E '^\s*port\s*=' "$APP_DIR/config.toml" 2>/dev/null | head -1 | grep -oE '[0-9]+' || echo 8080)"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

if [[ $EUID -eq 0 ]]; then
  echo "Bitte ohne sudo starten: bash pi/install.sh (sudo wird nur wo nötig benutzt)"; exit 1
fi

say "Pakete installieren"
CHROMIUM_PKG=chromium-browser
apt-cache show chromium >/dev/null 2>&1 && ! apt-cache show chromium-browser >/dev/null 2>&1 && CHROMIUM_PKG=chromium
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip curl "$CHROMIUM_PKG" unclutter || sudo apt-get install -y python3-venv python3-pip curl "$CHROMIUM_PKG"

say "Python-Umgebung einrichten"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

say "Konfiguration"
if [[ ! -f "$APP_DIR/config.toml" ]]; then
  cp "$APP_DIR/config.example.toml" "$APP_DIR/config.toml"
  echo "config.toml angelegt – bitte danach ausfüllen (siehe README)."
fi
chmod 600 "$APP_DIR/config.toml"
mkdir -p "$APP_DIR/data"

say "Dienst für den Server (startet automatisch beim Booten)"
sed -e "s|@USER@|$RUN_USER|g" -e "s|@APP_DIR@|$APP_DIR|g" "$APP_DIR/pi/infoscreen.service" \
  | sudo tee /etc/systemd/system/infoscreen.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now infoscreen.service

say "Browser im Vollbild beim Anmelden starten"
chmod +x "$APP_DIR/pi/kiosk.sh"
mkdir -p "$RUN_HOME/.config/autostart"
cat > "$RUN_HOME/.config/autostart/infoscreen-kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Infoscreen Kiosk
Exec=$APP_DIR/pi/kiosk.sh $PORT
X-GNOME-Autostart-enabled=true
EOF
# labwc (Standard seit Ende 2024)
if [[ -d "$RUN_HOME/.config/labwc" ]] || command -v labwc >/dev/null 2>&1; then
  mkdir -p "$RUN_HOME/.config/labwc"
  touch "$RUN_HOME/.config/labwc/autostart"
  grep -q "pi/kiosk.sh" "$RUN_HOME/.config/labwc/autostart" || echo "$APP_DIR/pi/kiosk.sh $PORT &" >> "$RUN_HOME/.config/labwc/autostart"
fi
# wayfire (ältere Bookworm-Versionen)
if [[ -f "$RUN_HOME/.config/wayfire.ini" ]] && ! grep -q "pi/kiosk.sh" "$RUN_HOME/.config/wayfire.ini"; then
  if grep -q "^\[autostart\]" "$RUN_HOME/.config/wayfire.ini"; then
    sed -i "/^\[autostart\]/a infoscreen = $APP_DIR/pi/kiosk.sh $PORT" "$RUN_HOME/.config/wayfire.ini"
  else
    printf '\n[autostart]\ninfoscreen = %s/pi/kiosk.sh %s\n' "$APP_DIR" "$PORT" >> "$RUN_HOME/.config/wayfire.ini"
  fi
fi

say "Bildschirmschoner und Autologin"
if command -v raspi-config >/dev/null 2>&1; then
  sudo raspi-config nonint do_blanking 1 || true      # 1 = Bildschirm nie ausschalten
  sudo raspi-config nonint do_boot_behaviour B4 || true # B4 = Desktop mit Autologin
fi

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
say "Fertig!"
cat <<EOF
  Anzeige:        http://localhost:$PORT
  Einstellungen:  http://${IP:-<pi-adresse>}:$PORT/settings  (vom Handy im selben WLAN)

  Nächste Schritte:
   1. nano $APP_DIR/config.toml          (WebUntis, Haltestelle eintragen)
   2. $APP_DIR/.venv/bin/python tools/find_stop.py "Meidling Hauptstraße"
   3. $APP_DIR/.venv/bin/python tools/moodle_token.py
   4. $APP_DIR/.venv/bin/python tools/check_sources.py
   5. sudo systemctl restart infoscreen
   Röhrenfernseher anschließen:  sudo bash pi/setup_composite.sh
EOF
