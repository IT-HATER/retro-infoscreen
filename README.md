# Retro-Infoscreen

Ein alter Röhrenfernseher zeigt im Stil eines alten Bernstein-Monitors (schwarzer Grund, leuchtende Amber-Pixel, Scanlines) mit Pixel-Icons automatisch **Wetter mit stündlicher Vorhersage** (standardmäßig 6–17 Uhr), **Stundenplan (WebUntis)**, **Öffis (Wiener Linien)** und **Moodle-Aufgaben**. Gesteuert wird alles über eine Einstellungsseite im WLAN. Dazu kommt das **Secret Thing**: Zu einstellbaren Zeiten glitcht das Bild weg, ein Fenster „TripleT.exe“ läuft in die Mitte und zeigt ein eigenes Bild oder GIF als ASCII-Animation in Amber.

```
Wetter / WebUntis / Wiener Linien / Moodle
                  ↓
   Datensammler (Python auf dem Pi) → Anzeige (Chromium im Vollbild)
                  ↑
   Einstellungsseite (Handy/PC im WLAN)
```

## Was du brauchst

- Raspberry Pi 4 mit Raspberry Pi OS (mit Desktop, Bookworm oder neuer)
- Röhrenfernseher mit Composite-Eingang (gelber Cinch) und ein AV-Kabel 3,5-mm-Klinke auf Cinch
- Zum Einrichten: Bildschirm über HDMI, Tastatur, WLAN

## Installation auf dem Pi

```bash
git clone https://github.com/IT-HATER/retro-infoscreen.git
cd retro-infoscreen
bash pi/install.sh
```

Das Skript installiert alles, legt `config.toml` an, startet den Server als Dienst und öffnet die Anzeige beim Hochfahren automatisch im Vollbild.

## Einrichten

Alles Geheime steht in `config.toml`. Diese Datei kommt nie auf GitHub.

```bash
nano config.toml
```

1. **WebUntis:** `server`, `school`, `username` und `password` eintragen. Server und Schulname stehen in der Adresse, wenn du WebUntis im Browser öffnest: `https://SERVER/WebUntis/?school=SCHULNAME`. Auch Eltern-Konten funktionieren: Dann wird automatisch der Stundenplan des Kindes gezeigt. Bei mehreren Kindern unter `student` einen Teil des Namens eintragen.
2. **Haltestelle:** die StopID suchen und unter `[[wienerlinien.stops]]` als `id` eintragen. Jede Richtung hat eine eigene ID, nimm die mit der richtigen Richtung.
   ```bash
   .venv/bin/python tools/find_stop.py "Meidling Hauptstraße"
   ```
3. **Moodle:** einmal den Token holen. Dein Passwort wird dabei abgefragt, aber nicht gespeichert, nur der Token.
   ```bash
   .venv/bin/python tools/moodle_token.py
   ```
4. **Testen**, ob alles klappt:
   ```bash
   .venv/bin/python tools/check_sources.py
   sudo systemctl restart infoscreen
   ```

## Röhrenfernseher anschließen

```bash
sudo bash pi/setup_composite.sh     # stellt auf Composite PAL 720x576 um, macht vorher ein Backup
sudo reboot
```

Fernseher auf AV/Video stellen. Rückgängig machen: `sudo bash pi/setup_composite.sh --undo`.

## Einstellungsseite

Am Handy im selben WLAN öffnen: `http://<IP-des-Pi>:8080/settings` (die IP zeigt das Installationsskript am Ende an, oder `hostname -I`).

- Module ein- und ausschalten und die Reihenfolge ändern
- Abfahrten pro Linie, ab wann der Stundenplan schon den nächsten Tag zeigt, Zeitraum der Wettervorhersage
- **Secret Thing:** an/aus, wie oft, „Jetzt auslösen“, eigenes Bild oder GIF hochladen (wird als ASCII-Animation gezeigt), Hintergrund entfernen, Breite
- Status jeder Datenquelle und „Daten jetzt neu laden“

## Ohne Konten ausprobieren (Demo)

Auch am eigenen PC, mit Beispieldaten:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m infoscreen --demo
```

Dann `http://localhost:8080` (Anzeige) und `http://localhost:8080/settings` öffnen.

## Aktualisieren

```bash
bash pi/update.sh
```

## Nützliche Befehle

| Was | Befehl |
|---|---|
| Server-Log ansehen | `journalctl -u infoscreen -f` |
| Server neu starten | `sudo systemctl restart infoscreen` |
| Tests laufen lassen | `.venv/bin/pip install -r requirements-dev.txt && .venv/bin/pytest` |

## Gut zu wissen

- **Datenquellen:** Wetter von Open-Meteo, Öffis von der Wiener-Linien-Echtzeit-API (beide ohne Anmeldung), Stundenplan über die WebUntis-JSON-Schnittstelle, Moodle über dieselbe Schnittstelle wie die Moodle-App.
- **Sicherheit:** `config.toml` ist nur für deinen Benutzer lesbar (`chmod 600`). Der Moodle-Token ist wie ein Schlüssel zu deinem Konto, gib ihn nicht weiter.
- **Einbrennschutz:** Die Anzeige verschiebt sich alle 3 Minuten um ein paar Pixel, damit sich nichts in die Röhre einbrennt.
- **Animierte GIFs** werden im Chromium auf dem Pi Bild für Bild umgewandelt. Im Firefox oder Safari kommt in der Vorschau nur das erste Bild.
- Fällt eine Quelle aus, zeigt ihr Fenster „Keine Verbindung“ oder „veraltet“. Die anderen laufen weiter.
