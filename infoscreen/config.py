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
}

MODULE_IDS = ["weather", "transit", "timetable", "homework"]
RENAMED = {"moodle": "homework"}   # old settings.json files keep their slot and on/off state

DEFAULT_SETTINGS: dict = {
    "modules": [{"id": m, "enabled": True} for m in MODULE_IDS],
    "secret": {"enabled": True, "interval_min": 30, "remove_bg": True, "cols": 52},
    "transit_max_departures": 2,
    "timetable_switch_hour": 16,
    "forecast_from": 6,
    "forecast_to": 17,
}


# (where, key, min, max) for every number the website can change
LIMITS = [("secret", "interval_min", 1, 240), ("secret", "cols", 20, 100), ("", "transit_max_departures", 1, 4),
          ("", "timetable_switch_hour", 0, 23), ("", "forecast_from", 0, 22), ("", "forecast_to", 1, 23)]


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
        ids = [RENAMED.get(m.get("id"), m.get("id")) for m in data.get("modules", []) if isinstance(m, dict)]
        on = {RENAMED.get(m.get("id"), m.get("id")): bool(m.get("enabled", True)) for m in data.get("modules", []) if isinstance(m, dict)}
        order = list(dict.fromkeys(i for i in ids if i in MODULE_IDS)) + [i for i in MODULE_IDS if i not in ids]
        data["modules"] = [{"id": i, "enabled": on.get(i, False)} for i in order]
        sec = data["secret"]
        for key in ("enabled", "remove_bg"):
            sec[key] = bool(sec[key])
        for target, key, lo, hi in LIMITS:
            target = sec if target == "secret" else data
            target[key] = max(lo, min(hi, int(target[key])))
        data["forecast_to"] = max(data["forecast_to"], data["forecast_from"] + 1)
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
