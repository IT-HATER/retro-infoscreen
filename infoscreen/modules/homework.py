"""Hausübungen for the next 7 days, as teachers enter them in WebUntis (same login as the timetable)."""
from __future__ import annotations

import datetime as dt

from .timetable import Client, NotConfigured, UntisError  # noqa: F401 - the fetcher checks these names

INTERVAL = 1800  # seconds; homework changes rarely and every fetch is one WebUntis login
DAYS_AHEAD = 7


def parse(payload: dict, today: dt.date) -> list[dict]:
    data = payload.get("data") or {}
    subjects = {l.get("id"): l.get("subject", "") for l in data.get("lessons") or []}
    items = []
    for hw in data.get("homeworks") or []:
        try:
            due = dt.datetime.strptime(str(hw.get("dueDate")), "%Y%m%d").date()
        except ValueError:
            continue
        if today <= due <= today + dt.timedelta(days=DAYS_AHEAD) and not hw.get("completed"):
            items.append({"subject": str(subjects.get(hw.get("lessonId")) or "").strip(),
                          "text": " ".join(str(hw.get("text") or "").split()) or "Hausübung", "due": due.isoformat()})
    return sorted(items, key=lambda i: (i["due"], i["subject"]))


def fetch(session, config, settings, now) -> dict:
    start, end = now.date(), now.date() + dt.timedelta(days=DAYS_AHEAD)
    with Client(session, config.get("webuntis", {})) as c:
        payload = c.get("/api/homeworks/lessons", params={"startDate": start.strftime("%Y%m%d"), "endDate": end.strftime("%Y%m%d")}).json()
    return {"items": parse(payload, now.date())}
