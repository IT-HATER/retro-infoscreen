"""Weather from Open-Meteo (free, no key)."""
from __future__ import annotations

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

    return {
        "temp": round(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None,
        "text": describe(cur.get("weather_code")),
        "max": round(first("temperature_2m_max")) if first("temperature_2m_max") is not None else None,
        "min": round(first("temperature_2m_min")) if first("temperature_2m_min") is not None else None,
        "rain": first("precipitation_probability_max"),
    }


def fetch(session, config, settings, now) -> dict:
    loc = config["location"]
    params = {
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "Europe/Vienna",
        "forecast_days": 1,
    }
    resp = session.get(URL, params=params, timeout=10)
    resp.raise_for_status()
    data = parse(resp.json())
    data["place"] = loc.get("name", "")
    return data
