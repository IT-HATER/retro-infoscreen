"""Departures from the Wiener Linien realtime monitor (free, no key)."""
from __future__ import annotations

URL = "https://www.wienerlinien.at/ogd_realtime/monitor"
INTERVAL = 30  # seconds


class NotConfigured(Exception):
    pass


def _short(stop_name: str) -> str:
    return stop_name.replace("straße", "str.").replace("Straße", "Str.")


def parse(payload: dict, wanted_lines: set[str] | None, max_dep: int, label: str = "") -> list[dict]:
    rows = []
    for mon in payload.get("data", {}).get("monitors", []):
        stop = mon.get("locationStop", {}).get("properties", {}).get("title", "")
        for line in mon.get("lines", []):
            name = str(line.get("name", "")).strip()
            if wanted_lines and name.upper() not in wanted_lines:
                continue
            deps = line.get("departures", {}).get("departure", [])
            mins = []
            for dep in deps:
                cd = dep.get("departureTime", {}).get("countdown")
                if isinstance(cd, int):
                    mins.append(cd)
            mins = sorted(mins)[:max_dep]
            rows.append({
                "line": name,
                "stop": _short(label or stop),
                "towards": str(line.get("towards", "")).strip().title(),
                "minutes": mins,
                "barrier_free": bool(line.get("barrierFree", False)),
            })
    return rows


def fetch(session, config, settings, now) -> dict:
    stops = config.get("wienerlinien", {}).get("stops") or []
    stops = [s for s in stops if int(s.get("id", 0) or 0) > 0]
    if not stops:
        raise NotConfigured("Keine Haltestelle eingetragen")
    max_dep = settings.get("transit_max_departures", 2)
    rows = []
    for stop in stops:
        resp = session.get(URL, params={"stopId": int(stop["id"])}, timeout=10)
        resp.raise_for_status()
        wanted = {str(l).upper() for l in stop.get("lines", [])} or None
        rows.extend(parse(resp.json(), wanted, max_dep, stop.get("label", "")))
    return {"rows": rows}
