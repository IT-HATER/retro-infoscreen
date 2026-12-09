"""WebUntis: login plus the timetable. homework.py uses the same Client.

Login goes through JSON-RPC; the data is read the way the WebUntis website reads it, which works for
student, teacher and parent accounts alike (a parent account shows the child's timetable)."""
from __future__ import annotations

import base64
import datetime as dt
import re

INTERVAL = 600  # seconds
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
STATUS = {"CANCEL": "cancelled", "FREE": "cancelled", "SUBSTITUTION": "changed", "ROOMSUBSTITUTION": "changed",
          "ADDITIONAL": "changed", "SHIFT": "changed", "EXAM": "changed"}


class NotConfigured(Exception):
    pass


class UntisError(Exception):
    pass


class Client:
    def __init__(self, session, cfg: dict):
        if not all(cfg.get(k) for k in ("server", "school", "username", "password")):
            raise NotConfigured("WebUntis-Zugang fehlt")
        host = re.sub(r"^https?://", "", str(cfg["server"]).strip()).split("/")[0]  # a pasted URL works too
        self.s, self.cfg, self.base = session, cfg, f"https://{host}/WebUntis"

    def rpc(self, method: str, params=None):
        body = {"id": "infoscreen", "method": method, "params": params or {}, "jsonrpc": "2.0"}
        resp = self.s.post(f"{self.base}/jsonrpc.do", params={"school": self.cfg["school"]}, json=body, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise UntisError(data["error"].get("message", "WebUntis-Fehler"))
        return data.get("result")

    def get(self, path: str, **kw):
        cookies = getattr(self.s, "cookies", None)
        if cookies is not None and "schoolname" not in cookies:
            cookies.set("schoolname", '"_' + base64.b64encode(self.cfg["school"].encode()).decode() + '"')
        resp = self.s.get(self.base + path, timeout=15, **kw)
        resp.raise_for_status()
        return resp

    def __enter__(self):
        res = self.rpc("authenticate", {"user": self.cfg["username"], "password": self.cfg["password"], "client": "retro-infoscreen"})
        self.person = (res.get("personType"), res.get("personId"))
        if not self.person[1]:
            raise UntisError("Login ok, aber keine Person gefunden")
        return self

    def __exit__(self, *_):
        try:
            self.rpc("logout")
        except Exception:  # noqa: BLE001 - logout is best effort
            pass

    def element(self) -> tuple[int, int]:
        """Whose timetable: the own one (student 5, teacher 2) or, for a parent account, the chosen child."""
        ptype, pid = self.person
        if ptype in (2, 5):
            return ptype, pid
        token = self.get("/api/token/new").text.strip()
        user = self.get("/api/rest/view/v1/app/data", headers={"Authorization": f"Bearer {token}"}).json().get("user") or {}
        kids = user.get("students") or []
        if not kids:
            raise UntisError("Eltern-Konto ohne Kinder gefunden")
        want = str(self.cfg.get("student", "")).strip().lower()
        kid = next((k for k in kids if want and want in str(k.get("displayName", "")).lower()), kids[0])
        return 5, kid["id"]


def _hm(v: int) -> str:
    return f"{v // 100:02d}:{v % 100:02d}"


def lessons(payload: dict, eid) -> list[dict]:
    """Website weekly data -> one row per period."""
    res = ((payload.get("data") or {}).get("result") or {}).get("data") or {}
    names = {(e.get("type"), e.get("id")): e for e in res.get("elements", [])}
    out = []
    for p in (res.get("elementPeriods") or {}).get(str(eid), []):
        els = p.get("elements", [])
        su = [names.get((3, e.get("id")), {}) for e in els if e.get("type") == 3]
        ro = [e for e in els if e.get("type") == 4]
        status = STATUS.get(str(p.get("cellState", "")).upper(), "normal")
        if status == "normal" and any(r.get("orgId") and r.get("orgId") != r.get("id") for r in ro):
            status = "changed"   # room changed
        subject = ", ".join(s.get("name", "") for s in su) or p.get("lessonText") or "?"
        out.append({
            "date": p.get("date"), "start": _hm(p.get("startTime", 0)), "end": _hm(p.get("endTime", 0)),
            "subject": subject, "subject_long": ", ".join(s.get("longName", "") for s in su) or subject,
            "room": ", ".join(names.get((4, r.get("id")), {}).get("name", "") for r in ro),
            "status": status, "note": (p.get("substText") or "").strip(),
        })
    return out


def pick_day(rows: list[dict], now: dt.datetime, switch_hour: int):
    """Today until school is over (or switch_hour is reached), then the next day with lessons."""
    for day in sorted({r["date"] for r in rows}):
        date = dt.datetime.strptime(str(day), "%Y%m%d").date()
        if date < now.date():
            continue
        if date == now.date():
            last = max(r["end"] for r in rows if r["date"] == day)
            if now.hour >= switch_hour or now.strftime("%H:%M") >= last:
                continue
        return date
    return None


def label_for(day: dt.date, today: dt.date) -> str:
    return {0: "Heute", 1: "Morgen"}.get((day - today).days, WEEKDAYS[day.weekday()])


def fetch(session, config, settings, now) -> dict:
    rows = []
    with Client(session, config.get("webuntis", {})) as c:
        etype, eid = c.element()
        for start in (now.date(), now.date() + dt.timedelta(days=7)):   # this week and next
            params = {"elementType": etype, "elementId": eid, "date": start.isoformat(), "formatId": 1}
            rows += lessons(c.get("/api/public/timetable/weekly/data", params=params).json(), eid)
    rows = sorted({(r["date"], r["start"], r["subject"], r["status"]): r for r in rows}.values(), key=lambda r: (r["date"], r["start"]))
    day = pick_day(rows, now, settings.get("timetable_switch_hour", 16))
    if day is None:
        return {"label": "Keine Stunden", "date": "", "lessons": []}
    key = int(day.strftime("%Y%m%d"))
    return {"label": label_for(day, now.date()), "date": day.strftime("%d.%m."), "lessons": [r for r in rows if r["date"] == key]}
