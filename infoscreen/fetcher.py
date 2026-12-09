"""Background thread that refreshes every data source on its own interval and caches the result."""
from __future__ import annotations

import datetime as dt
import logging
import threading
import time
import zoneinfo

import requests

from . import demo
from .modules import homework, timetable, transit, weather

log = logging.getLogger("infoscreen.fetcher")
TZ = zoneinfo.ZoneInfo("Europe/Vienna")
MODULES = {"weather": weather, "transit": transit, "timetable": timetable, "homework": homework}
RETRY_AFTER_ERROR = 60
LOGIN_RETRY = 1800


def friendly(exc: Exception) -> str:
    """Short German message for the screen; the full error goes to the log."""
    if isinstance(exc, (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)):
        return "Keine Internetverbindung"
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"Server-Fehler {exc.response.status_code}"
    msg = str(exc) or type(exc).__name__
    return msg if len(msg) <= 60 else msg[:57] + "…"


def now() -> dt.datetime:
    return dt.datetime.now(TZ)


class Fetcher:
    def __init__(self, config: dict, settings, demo_mode: bool = False, session=None):
        self.config, self.settings, self.demo = config, settings, demo_mode
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", "retro-infoscreen/1.0")
        self.cache: dict[str, dict] = {}
        self._due: dict[str, float] = {}
        self._lock = threading.Lock()

    def refresh(self, mid: str) -> dict:
        t = now()
        try:
            source = demo.SOURCES[mid] if self.demo else lambda t, s: MODULES[mid].fetch(self.session, self.config, s, t)
            entry = {"state": "ok", "data": source(t, self.settings.get()), "updated": t.isoformat(), "error": ""}
            wait = 15 if self.demo else MODULES[mid].INTERVAL
        except Exception as exc:  # noqa: BLE001 - one broken source must never stop the others
            kind = type(exc).__name__
            old = self.cache.get(mid, {})
            setup = kind == "NotConfigured"
            entry = {"state": "setup" if setup else "error", "data": None if setup else old.get("data"),
                     "updated": old.get("updated", ""), "error": friendly(exc)}
            # wrong password etc.: wait long so the account is not locked by repeated logins
            wait = 300 if setup else LOGIN_RETRY if kind == "UntisError" else RETRY_AFTER_ERROR
            if not setup:
                log.warning("%s: %s", mid, exc)
        with self._lock:
            self.cache[mid] = entry
            self._due[mid] = time.monotonic() + wait
        return entry

    def snapshot(self) -> dict:
        with self._lock:
            return {k: dict(v) for k, v in self.cache.items()}

    def _loop(self):
        while True:
            for m in self.settings.get()["modules"]:
                if m["enabled"] and time.monotonic() >= self._due.get(m["id"], 0):
                    self.refresh(m["id"])
            time.sleep(1)

    def start(self):
        threading.Thread(target=self._loop, name="fetcher", daemon=True).start()
