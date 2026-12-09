#!/usr/bin/env python3
"""Searches Wiener Linien stops by name and shows which lines and directions each StopID serves.

    python tools/find_stop.py "Meidling Hauptstraße"
"""
import csv
import io
import sys
import unicodedata

import requests

CSV_URL = "https://www.wienerlinien.at/ogd_realtime/doku/ogd/wienerlinien-ogd-haltepunkte.csv"
MONITOR = "https://www.wienerlinien.at/ogd_realtime/monitor"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).replace("ß", "ss")
    return "".join(c for c in s if not unicodedata.combining(c)).replace("strasse", "str").replace("str.", "str")


def search(rows, query):
    q = norm(query)
    return [r for r in rows if q in norm(r.get("StopText", ""))]


def lines_at(session, stop_id):
    try:
        data = session.get(MONITOR, params={"stopId": stop_id}, timeout=10).json()
    except (requests.RequestException, ValueError):
        return []
    out = []
    for mon in data.get("data", {}).get("monitors", []):
        for line in mon.get("lines", []):
            out.append(f"{line.get('name')} Ri. {str(line.get('towards', '')).strip().title()}")
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit('Aufruf: python tools/find_stop.py "Name der Haltestelle"')
    session = requests.Session()
    resp = session.get(CSV_URL, timeout=20)
    resp.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig")), delimiter=";"))
    hits = search(rows, " ".join(sys.argv[1:]))
    if not hits:
        sys.exit("Nichts gefunden. Versuch einen kürzeren Namen.")
    for r in hits[:20]:
        sid = r.get("StopID")
        lines = ", ".join(lines_at(session, sid)) or "(gerade keine Abfahrten)"
        print(f"StopID {sid:>6}  {r.get('StopText')}  ->  {lines}")
    print("\nDie passende StopID in config.toml unter [[wienerlinien.stops]] als id eintragen.")


if __name__ == "__main__":
    main()
