#!/usr/bin/env bash
# Pulls the newest version from GitHub and restarts the server.
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"
git pull --ff-only
.venv/bin/pip install -r requirements.txt
sudo systemctl restart infoscreen
echo "Aktualisiert. Den Bildschirm lädt die Seite von selbst neu, sonst: sudo reboot"
