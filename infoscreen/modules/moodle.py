"""Upcoming deadlines from Moodle via the web service used by the Moodle app."""
from __future__ import annotations

import datetime as dt

INTERVAL = 900  # seconds
SERVICE = "moodle_mobile_app"


class NotConfigured(Exception):
    pass


class MoodleError(Exception):
    pass


def call(session, url: str, token: str, function: str, **params):
    data = {"wstoken": token, "wsfunction": function, "moodlewsrestformat": "json", **params}
    resp = session.post(f"{url.rstrip('/')}/webservice/rest/server.php", data=data, timeout=15)
    resp.raise_for_status()
    out = resp.json()
    if isinstance(out, dict) and out.get("exception"):
        raise MoodleError(out.get("message") or out.get("errorcode") or "Moodle-Fehler")
    return out


def get_token(session, url: str, username: str, password: str) -> str:
    resp = session.post(f"{url.rstrip('/')}/login/token.php",
                        data={"username": username, "password": password, "service": SERVICE}, timeout=15)
    resp.raise_for_status()
    out = resp.json()
    if "token" not in out:
        raise MoodleError(out.get("error") or "Kein Token erhalten")
    return out["token"]


def parse(payload: dict, now: dt.datetime) -> list[dict]:
    items = []
    for ev in payload.get("events", []):
        ts = ev.get("timesort") or ev.get("timestart")
        if not ts:
            continue
        due = dt.datetime.fromtimestamp(int(ts), tz=now.tzinfo)
        if due < now:
            continue
        course = ev.get("course") or {}
        name = str(ev.get("activityname") or ev.get("name") or "").strip()
        items.append({
            "name": name,
            "course": str(course.get("shortname") or course.get("fullname") or "").strip(),
            "due": due.isoformat(),
            "type": ev.get("modulename", ""),
        })
    items.sort(key=lambda i: i["due"])
    return items


def fetch(session, config, settings, now) -> dict:
    cfg = config.get("moodle", {})
    if not cfg.get("url") or not cfg.get("token"):
        raise NotConfigured("Moodle-Token fehlt")
    payload = call(session, cfg["url"], cfg["token"], "core_calendar_get_action_events_by_timesort",
                   timesortfrom=int(now.timestamp()) - 60, limitnum=20)
    return {"items": parse(payload, now)[:8]}
