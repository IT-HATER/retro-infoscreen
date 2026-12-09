"""Weather from Open-Meteo (free, no key): now, today's min/max and an hourly forecast."""
from __future__ import annotations

import datetime as dt

URL = "https://api.open-meteo.com/v1/forecast"
INTERVAL = 600  # seconds
# WMO weather codes -> short German text (codes in between get the text of the next lower one)
CODES = {0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bewölkt", 45: "Nebel", 51: "leichter Niesel",
         53: "Niesel", 56: "gefrierender Niesel", 61: "leichter Regen", 63: "Regen", 65: "starker Regen",
         66: "gefrierender Regen", 71: "leichter Schnee", 73: "Schnee", 75: "starker Schnee", 77: "Schneegriesel",
         80: "Regenschauer", 82: "heftige Schauer", 85: "Schneeschauer", 95: "Gewitter", 96: "Gewitter mit Hagel"}


def describe(code) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "unbekannt"
    return CODES[max((c for c in CODES if c <= code), default=0)] if 0 <= code <= 99 else "unbekannt"


def _round(v):
    return None if v is None else round(v)


def parse(payload: dict) -> dict:
    cur, daily = payload.get("current", {}), payload.get("daily", {})
    first = lambda key: (daily.get(key) or [None])[0]  # noqa: E731
    return {"temp": _round(cur.get("temperature_2m")), "code": cur.get("weather_code"), "text": describe(cur.get("weather_code")),
            "max": _round(first("temperature_2m_max")), "min": _round(first("temperature_2m_min")),
            "rain": first("precipitation_probability_max")}


def hours(payload: dict, now, start: int, end: int) -> tuple[str, list[dict]]:
    """Hourly forecast from start to end o'clock: today, or tomorrow once today's window is over."""
    h = payload.get("hourly", {})
    day = now.date() if now.hour < end else now.date() + dt.timedelta(days=1)
    col = lambda key, i: (h.get(key) or [])[i] if i < len(h.get(key) or []) else None  # noqa: E731
    out = []
    for i, t in enumerate(h.get("time") or []):
        stamp = dt.datetime.fromisoformat(t)
        if stamp.date() == day and start <= stamp.hour <= end:
            out.append({"h": stamp.hour, "temp": _round(col("temperature_2m", i)), "code": col("weather_code", i),
                        "rain": col("precipitation_probability", i)})
    return ("Heute" if day == now.date() else "Morgen"), out


def fetch(session, config, settings, now) -> dict:
    loc = config["location"]
    resp = session.get(URL, timeout=10, params={
        "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "Europe/Vienna", "forecast_days": 2,
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability"})
    resp.raise_for_status()
    payload = resp.json()
    data = parse(payload)
    data["hours_label"], data["hours"] = hours(payload, now, settings.get("forecast_from", 6), settings.get("forecast_to", 17))
    data["place"] = loc.get("name", "")
    return data
