#!/usr/bin/env bash
# Opens the screen in Chromium full screen once the server answers.
PORT="${1:-8080}"
URL="http://localhost:$PORT/"

for _ in $(seq 1 60); do
  curl -fs "$URL" >/dev/null 2>&1 && break
  sleep 2
done

BROWSER="$(command -v chromium-browser || command -v chromium)"
exec "$BROWSER" --kiosk --noerrdialogs --disable-infobars --incognito \
  --disable-session-crashed-bubble --check-for-update-interval=31536000 \
  --password-store=basic --autoplay-policy=no-user-gesture-required "$URL"
