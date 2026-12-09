# Retro-Infoscreen

Wetter, WebUntis-Stundenplan, Hausübungen und Wiener-Linien-Abfahrten auf einem Röhrenfernseher im Amber-CRT-Stil.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml   # ausfüllen
.venv/bin/python -m infoscreen       # --demo für Beispieldaten
```

Anzeige: `http://localhost:8080` · Einstellungen: `http://<ip>:8080/settings` · Tests: `pip install pytest && pytest`
