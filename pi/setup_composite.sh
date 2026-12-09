#!/usr/bin/env bash
# Switches the Raspberry Pi 4 video output to composite (3.5 mm jack -> yellow cinch) in PAL 720x576.
# Makes a backup first. Undo: sudo bash pi/setup_composite.sh --undo
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo starten: sudo bash pi/setup_composite.sh"; exit 1; }

BOOT=/boot/firmware
[[ -f $BOOT/config.txt ]] || BOOT=/boot
CFG=$BOOT/config.txt
CMD=$BOOT/cmdline.txt

if [[ "${1:-}" == "--undo" ]]; then
  for f in "$CFG" "$CMD"; do
    [[ -f "$f.vor-infoscreen" ]] && cp "$f.vor-infoscreen" "$f" && echo "wiederhergestellt: $f"
  done
  echo "Neu starten mit: sudo reboot"; exit 0
fi

echo "Das stellt die Bildausgabe auf den Composite-Ausgang (Röhrenfernseher) um."
echo "Danach kommt über HDMI evtl. kein Bild mehr. Rückgängig: sudo bash pi/setup_composite.sh --undo"
read -r -p "Fortfahren? [j/N] " ans
[[ "$ans" =~ ^[jJyY]$ ]] || { echo "Abgebrochen."; exit 0; }

[[ -f "$CFG.vor-infoscreen" ]] || cp "$CFG" "$CFG.vor-infoscreen"
[[ -f "$CMD.vor-infoscreen" ]] || cp "$CMD" "$CMD.vor-infoscreen"

# KMS-Treiber mit Composite-Ausgang
if grep -qE '^dtoverlay=vc4-kms-v3d' "$CFG"; then
  sed -i -E 's/^dtoverlay=vc4-kms-v3d.*/dtoverlay=vc4-kms-v3d,composite/' "$CFG"
else
  echo "dtoverlay=vc4-kms-v3d,composite" >> "$CFG"
fi
grep -q '^enable_tvout=1' "$CFG" || echo "enable_tvout=1" >> "$CFG"

# PAL-Auflösung (Österreich). Für NTSC: 720x480@60ie
if ! grep -q 'video=Composite-1' "$CMD"; then
  sed -i '1 s/$/ video=Composite-1:720x576@50ie/' "$CMD"
fi

echo "Fertig. Fernseher auf AV/Video stellen, dann: sudo reboot"
