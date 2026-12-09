"""Loads config.toml (secrets, set once by hand) and settings.json (changed from the website)."""
from __future__ import annotations

import copy
import json
import threading
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

DEFAULT_CONFIG: dict = {
    "server": {"host": "0.0.0.0", "port": 8080},
    "location": {"name": "Wien", "latitude": 48.2082, "longitude": 16.3738},
    "wienerlinien": {"stops": []},
    "webuntis": {"server": "", "school": "", "username": "", "password": ""},
    "moodle": {"url": "", "token": ""},
}

MODULE_IDS = ["weather", "transit", "timetable", "moodle"]

DEFAULT_SETTINGS: dict = {
    "modules": [{"id": m, "enabled": True} for m in MODULE_IDS],
    "secret": {"enabled": True, "interval_min": 30, "remove_bg": True, "cols": 52},
    "transit_max_departures": 2,
    "timetable_switch_hour": 16,
    "forecast_from": 6,
    "forecast_to": 17,
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config.toml"
    if not path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    with path.open("rb") as fh:
        return _merge(DEFAULT_CONFIG, tomllib.load(fh))


class Settings:
    """Thread-safe settings stored as JSON in data/settings.json."""

    def __init__(self, path: Path | None = None):
        self.path = path or DATA_DIR / "settings.json"
        self._lock = threading.Lock()
        self.version = 0
        self._data = self._read()

    def _read(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        return self._clean(_merge(DEFAULT_SETTINGS, raw))

    @staticmethod
    def _clean(data: dict) -> dict:
        seen, modules = set(), []
        for item in data.get("modules", []):
            mid = item.get("id") if isinstance(item, dict) else None
            if mid in MODULE_IDS and mid not in seen:
                seen.add(mid)
                modules.append({"id": mid, "enabled": bool(item.get("enabled", True))})
        for mid in MODULE_IDS:
            if mid not in seen:
                modules.append({"id": mid, "enabled": False})
        data["modules"] = modules
        sec = data["secret"]
        sec["enabled"] = bool(sec.get("enabled", True))
        sec["remove_bg"] = bool(sec.get("remove_bg", True))
        sec["interval_min"] = max(1, min(240, int(sec.get("interval_min", 30))))
        sec["cols"] = max(20, min(100, int(sec.get("cols", 52))))
        data["transit_max_departures"] = max(1, min(4, int(data.get("transit_max_departures", 2))))
        data["timetable_switch_hour"] = max(0, min(23, int(data.get("timetable_switch_hour", 16))))
        data["forecast_from"] = max(0, min(22, int(data.get("forecast_from", 6))))
        data["forecast_to"] = max(data["forecast_from"] + 1, min(23, int(data.get("forecast_to", 17))))
        return data

    def get(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def update(self, new: dict) -> dict:
        with self._lock:
            self._data = self._clean(_merge(self._data, new))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
            self.version += 1
            return copy.deepcopy(self._data)
