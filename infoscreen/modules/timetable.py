"""Timetable from WebUntis.

Student and teacher accounts use the JSON-RPC interface. Parent (legal guardian) accounts,
person type 12, cannot read a timetable there: for them the child is looked up through the
web app's own endpoints and its week is read the same way the WebUntis website does it."""
from __future__ import annotations

import base64
import datetime as dt
import re

INTERVAL = 600  # seconds
OWN_TIMETABLE_TYPES = {2, 5}   # teacher, student
STUDENT = 5
CELL_STATE_CODE = {"CANCEL": "cancelled", "FREE": "cancelled", "SUBSTITUTION": "irregular", "ROOMSUBSTITUTION": "irregular",
                   "ADDITIONAL": "irregular", "SHIFT": "irregular", "EXAM": "irregular"}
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
        host = re.sub(r"^https?://", "", str(cfg["server"]).strip()).split("/")[0]  # accept a pasted URL too
        self.base = f"https://{host}/WebUntis"
        self.url = f"{self.base}/jsonrpc.do"
        self.school = cfg["school"]
        self.cfg = cfg
        self.person = None
        self.student = None   # (id, name) when reading a child's timetable from a parent account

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
        if self.person[0] not in OWN_TIMETABLE_TYPES:
            self.student = self.find_student()

    def _web_get(self, path: str, **kw):
        cookies = getattr(self.s, "cookies", None)
        if cookies is not None and "schoolname" not in cookies:
            cookies.set("schoolname", '"_' + base64.b64encode(self.school.encode()).decode() + '"')
        resp = self.s.get(f"{self.base}{path}", timeout=15, **kw)
        resp.raise_for_status()
        return resp

    def find_student(self):
        """Parent account: pick the child (config webuntis.student, else the first one)."""
        token = self._web_get("/api/token/new").text.strip()
        data = self._web_get("/api/rest/view/v1/app/data", headers={"Authorization": f"Bearer {token}"}).json()
        kids = (data.get("user") or {}).get("students") or []
        if not kids:
            raise UntisError("Eltern-Konto ohne Kinder gefunden")
        wanted = str(self.cfg.get("student", "")).strip().lower()
        for kid in kids:
            if wanted and wanted in str(kid.get("displayName", "")).lower():
                return kid["id"], kid.get("displayName", "")
        return kids[0]["id"], kids[0].get("displayName", "")

    def week(self, day: dt.date) -> list[dict]:
        """One week of a student's timetable from the website endpoint, converted to JSON-RPC shape."""
        sid = self.student[0]
        data = self._web_get("/api/public/timetable/weekly/data",
                             params={"elementType": STUDENT, "elementId": sid, "date": day.isoformat(), "formatId": 1}).json()
        return convert_week(data, sid)

    def logout(self):
        try:
            self.call("logout")
        except Exception:  # noqa: BLE001 - logout is best effort
            pass

    def timetable(self, start: dt.date, end: dt.date) -> list[dict]:
        if self.student:
            out, seen, day = [], set(), start
            while day <= end:
                for e in self.week(day):
                    key = (e["date"], e["startTime"], e["endTime"], str(e["su"]), e.get("code"))
                    if key not in seen:
                        seen.add(key)
                        out.append(e)
                day += dt.timedelta(days=7)
            return out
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


def convert_week(payload: dict, student_id) -> list[dict]:
    """website weekly data -> entries shaped like JSON-RPC getTimetable results"""
    result = ((payload.get("data") or {}).get("result") or {}).get("data") or {}
    names = {(e.get("type"), e.get("id")): e for e in result.get("elements", [])}
    periods = (result.get("elementPeriods") or {}).get(str(student_id), [])
    out = []
    for p in periods:
        su, ro = [], []
        for el in p.get("elements", []):
            info = names.get((el.get("type"), el.get("id")), {})
            item = {"name": info.get("name", ""), "longname": info.get("longName", "")}
            if el.get("type") == 3:
                su.append(item)
            elif el.get("type") == 4:
                org = names.get((4, el.get("orgId")), {}) if el.get("orgId") and el.get("orgId") != el.get("id") else {}
                if org:
                    item["orgname"] = org.get("name", "")
                ro.append(item)
        entry = {"date": p.get("date"), "startTime": p.get("startTime", 0), "endTime": p.get("endTime", 0), "su": su, "ro": ro,
                 "substText": p.get("substText") or "", "lstext": p.get("lessonText") or "", "info": p.get("periodText") or ""}
        code = CELL_STATE_CODE.get(str(p.get("cellState", "")).upper())
        if code:
            entry["code"] = code
        out.append(entry)
    return out


def lessons_for_day(entries: list[dict], day: dt.date) -> list[dict]:
    """Turn raw WebUntis periods of one day into display rows, one row per period."""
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
