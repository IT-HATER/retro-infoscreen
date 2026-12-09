"""Weather from Open-Meteo (free, no key)."""
from __future__ import annotations

import datetime as dt

URL = "https://api.open-meteo.com/v1/forecast"
INTERVAL = 600  # seconds

# WMO weather codes -> short German text
CODES = {
    0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bewölkt",
    45: "Nebel", 48: "Raureifnebel",
    51: "leichter Niesel", 53: "Niesel", 55: "starker Niesel",
    56: "gefrierender Niesel", 57: "gefrierender Niesel",
    61: "leichter Regen", 63: "Regen", 65: "starker Regen",
    66: "gefrierender Regen", 67: "gefrierender Regen",
    71: "leichter Schnee", 73: "Schnee", 75: "starker Schnee", 77: "Schneegriesel",
    80: "Regenschauer", 81: "Regenschauer", 82: "heftige Schauer",
    85: "Schneeschauer", 86: "Schneeschauer",
    95: "Gewitter", 96: "Gewitter mit Hagel", 99: "Gewitter mit Hagel",
}


def describe(code) -> str:
    try:
        return CODES.get(int(code), "unbekannt")
    except (TypeError, ValueError):
        return "unbekannt"


def parse(payload: dict) -> dict:
    cur = payload.get("current", {})
    daily = payload.get("daily", {})

    def first(key):
        vals = daily.get(key) or [None]
        return vals[0]

    def rnd(v):
        return round(v) if v is not None else None

    return {
        "temp": rnd(cur.get("temperature_2m")),
        "code": cur.get("weather_code"),
        "text": describe(cur.get("weather_code")),
        "max": rnd(first("temperature_2m_max")),
        "min": rnd(first("temperature_2m_min")),
        "rain": first("precipitation_probability_max"),
    }


def hours(payload: dict, now, start: int, end: int) -> tuple[str, list[dict]]:
    """Hourly forecast from start to end o'clock: today, or tomorrow once today's window is over."""
    h = payload.get("hourly", {})
    times = h.get("time") or []
    day = now.date() if now.hour < end else now.date() + dt.timedelta(days=1)
    label = "Heute" if day == now.date() else "Morgen"
    out = []
    for i, t in enumerate(times):
        stamp = dt.datetime.fromisoformat(t)
        if stamp.date() != day or not start <= stamp.hour <= end:
            continue
        temp = (h.get("temperature_2m") or [None] * len(times))[i]
        out.append({
            "h": stamp.hour,
            "temp": round(temp) if temp is not None else None,
            "code": (h.get("weather_code") or [None] * len(times))[i],
            "rain": (h.get("precipitation_probability") or [None] * len(times))[i],
        })
    return label, out


def fetch(session, config, settings, now) -> dict:
    loc = config["location"]
    params = {
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability",
        "timezone": "Europe/Vienna",
        "forecast_days": 2,
    }
    resp = session.get(URL, params=params, timeout=10)
    resp.raise_for_status()
    payload = resp.json()
    data = parse(payload)
    start, end = settings.get("forecast_from", 6), settings.get("forecast_to", 17)
    data["hours_label"], data["hours"] = hours(payload, now, start, end)
    data["place"] = loc.get("name", "")
    return data
