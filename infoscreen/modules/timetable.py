"""Timetable from WebUntis via its JSON-RPC interface."""
from __future__ import annotations

import datetime as dt

INTERVAL = 600  # seconds
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


class NotConfigured(Exception):
    pass


class UntisError(Exception):
    pass


def _ymd(day: dt.date) -> int:
    return int(day.strftime("%Y%m%d"))


def _hm(value: int) -> str:
    return f"{value // 100:02d}:{value % 100:02d}"


def _names(items, key="name"):
    return ", ".join(str(i.get(key) or i.get("name") or "") for i in items or [] if i)


class Client:
    def __init__(self, session, cfg: dict):
        self.s = session
        self.url = f"https://{cfg['server']}/WebUntis/jsonrpc.do"
        self.school = cfg["school"]
        self.cfg = cfg
        self.person = None

    def call(self, method: str, params=None):
        body = {"id": "infoscreen", "method": method, "params": params or {}, "jsonrpc": "2.0"}
        resp = self.s.post(self.url, params={"school": self.school}, json=body, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise UntisError(data["error"].get("message", "WebUntis-Fehler"))
        return data.get("result")

    def login(self):
        res = self.call("authenticate", {"user": self.cfg["username"], "password": self.cfg["password"], "client": "retro-infoscreen"})
        self.person = (res.get("personType"), res.get("personId"))
        if not self.person[1]:
            raise UntisError("Login ok, aber keine Person gefunden")

    def logout(self):
        try:
            self.call("logout")
        except Exception:  # noqa: BLE001 - logout is best effort
            pass

    def timetable(self, start: dt.date, end: dt.date) -> list[dict]:
        ptype, pid = self.person
        opts = {
            "element": {"id": pid, "type": ptype},
            "startDate": _ymd(start),
            "endDate": _ymd(end),
            "showInfo": True,
            "showSubstText": True,
            "showLsText": True,
            "subjectFields": ["id", "name", "longname"],
            "roomFields": ["id", "name"],
            "teacherFields": ["id", "name"],
        }
        return self.call("getTimetable", {"options": opts}) or []


def lessons_for_day(entries: list[dict], day: dt.date) -> list[dict]:
    """Turn raw WebUntis periods of one day into display rows, merging double lessons."""
    raw = [e for e in entries if e.get("date") == _ymd(day)]
    raw.sort(key=lambda e: (e.get("startTime", 0), e.get("endTime", 0)))
    rows = []
    for e in raw:
        code = e.get("code", "")
        status = "cancelled" if code == "cancelled" else ("changed" if code == "irregular" else "normal")
        subject = _names(e.get("su"))
        room = _names(e.get("ro"))
        orig_room = ", ".join(str(r.get("orgname")) for r in e.get("ro") or [] if r.get("orgname"))
        if orig_room and status == "normal":
            status = "changed"
        note = (e.get("substText") or e.get("info") or e.get("lstext") or "").strip()
        row = {
            "start": _hm(e.get("startTime", 0)),
            "end": _hm(e.get("endTime", 0)),
            "subject": subject or note or "?",
            "subject_long": _names(e.get("su"), "longname") or subject or note or "?",
            "room": room,
            "status": status,
            "note": note,
        }
        prev = rows[-1] if rows else None
        if prev and prev["subject"] == row["subject"] and prev["status"] == row["status"] \
                and prev["room"] == row["room"] and prev["end"] == row["start"]:
            prev["end"] = row["end"]
            continue
        # two entries in the same slot: keep the cancelled info but prefer the replacement
        if prev and prev["start"] == row["start"] and prev["status"] == "cancelled" and row["status"] != "cancelled":
            row["note"] = row["note"] or f"statt {prev['subject']}"
            row["status"] = "changed"
            rows[-1] = row
            continue
        rows.append(row)
    return rows


def label_for(day: dt.date, today: dt.date) -> str:
    if day == today:
        return "Heute"
    if day == today + dt.timedelta(days=1):
        return "Morgen"
    return WEEKDAYS[day.weekday()]


def pick_day(entries: list[dict], now: dt.datetime, switch_hour: int) -> dt.date | None:
    today = now.date()
    days = sorted({dt.datetime.strptime(str(e["date"]), "%Y%m%d").date() for e in entries if e.get("date")})
    for day in days:
        if day < today:
            continue
        if day == today:
            rows = lessons_for_day(entries, day)
            last_end = max((r["end"] for r in rows), default="00:00")
            if now.hour >= switch_hour or now.strftime("%H:%M") >= last_end:
                continue
        return day
    return None


def fetch(session, config, settings, now) -> dict:
    cfg = config.get("webuntis", {})
    if not all(cfg.get(k) for k in ("server", "school", "username", "password")):
        raise NotConfigured("WebUntis-Zugang fehlt")
    client = Client(session, cfg)
    client.login()
    try:
        entries = client.timetable(now.date(), now.date() + dt.timedelta(days=7))
    finally:
        client.logout()
    day = pick_day(entries, now, settings.get("timetable_switch_hour", 16))
    if day is None:
        return {"label": "Keine Stunden", "date": "", "lessons": []}
    return {"label": label_for(day, now.date()), "date": day.strftime("%d.%m."), "lessons": lessons_for_day(entries, day)}
