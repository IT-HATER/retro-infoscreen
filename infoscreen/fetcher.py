"""Background thread that refreshes every data source on its own interval and caches the result."""
from __future__ import annotations

import datetime as dt
import logging
import threading
import time
import zoneinfo

import requests

from . import demo
from .modules import moodle, timetable, transit, weather

log = logging.getLogger("infoscreen.fetcher")
TZ = zoneinfo.ZoneInfo("Europe/Vienna")
MODULES = {"weather": weather, "transit": transit, "timetable": timetable, "moodle": moodle}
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
        self.config = config
        self.settings = settings
        self.demo = demo_mode
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", "retro-infoscreen/1.0")
        self.cache: dict[str, dict] = {}
        self._due: dict[str, float] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def refresh(self, mid: str) -> dict:
        t = now()
        try:
            if self.demo:
                data = demo.SOURCES[mid](t, self.settings.get())
            else:
                data = MODULES[mid].fetch(self.session, self.config, self.settings.get(), t)
            entry = {"state": "ok", "data": data, "updated": t.isoformat(), "error": ""}
            wait = MODULES[mid].INTERVAL if not self.demo else 15
        except Exception as exc:  # noqa: BLE001 - one broken source must never stop the others
            not_configured = type(exc).__name__ == "NotConfigured"
            old = self.cache.get(mid, {})
            entry = {
                "state": "setup" if not_configured else "error",
                "data": old.get("data") if not not_configured else None,
                "updated": old.get("updated", ""),
                "error": friendly(exc),
            }
            login_problem = type(exc).__name__ in ("UntisError", "MoodleError")
            # wrong password etc.: wait long so the account is not locked by repeated logins
            wait = 300 if not_configured else (LOGIN_RETRY if login_problem else RETRY_AFTER_ERROR)
            if not not_configured:
                log.warning("%s: %s", mid, exc)
        with self._lock:
            self.cache[mid] = entry
            self._due[mid] = time.monotonic() + wait
        return entry

    def snapshot(self) -> dict:
        with self._lock:
            return {k: dict(v) for k, v in self.cache.items()}

    def _loop(self):
        while not self._stop.is_set():
            enabled = [m["id"] for m in self.settings.get()["modules"] if m["enabled"]]
            for mid in enabled:
                if self._stop.is_set():
                    break
                if time.monotonic() >= self._due.get(mid, 0):
                    self.refresh(mid)
            self._stop.wait(1)

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="fetcher", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
