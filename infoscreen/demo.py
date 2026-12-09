"""Sample data so the screen can be tried without any accounts (python -m infoscreen --demo)."""
from __future__ import annotations

import datetime as dt


def weather(now, settings=None):
    settings = settings or {}
    start, end = settings.get("forecast_from", 6), settings.get("forecast_to", 17)
    codes = [3, 3, 3, 61, 61, 63, 61, 3, 2, 2, 1, 1, 0, 0]
    return {"temp": 4, "code": 61, "text": "leichter Regen", "max": 7, "min": 1, "rain": 90, "place": "Wien",
            "hours_label": "Morgen" if now.hour >= end else "Heute",
            "hours": [{"h": h, "temp": round(1 + 6 * (1 - abs(h - 14) / 10)), "code": codes[h % len(codes)],
                       "rain": max(0, 90 - abs(h - 10) * 20)} for h in range(start, end + 1)]}


def transit(now, settings=None):
    tick = (now.minute * 60 + now.second) // 30
    a = 1 + (8 - tick % 8) % 8
    return {"rows": [
        {"line": "U4", "stop": "Meidling Hauptstr.", "towards": "Heiligenstadt", "minutes": [a, a + 5], "barrier_free": True},
        {"line": "U4", "stop": "Meidling Hauptstr.", "towards": "Hütteldorf", "minutes": [a + 2, a + 7], "barrier_free": True},
    ]}


def timetable(now, settings=None):
    return {"label": "Heute", "date": now.strftime("%d.%m."), "lessons": [
        {"start": "08:00", "end": "08:50", "subject": "M", "subject_long": "Mathematik", "room": "R.204", "status": "normal", "note": ""},
        {"start": "08:55", "end": "09:45", "subject": "D", "subject_long": "Deutsch", "room": "R.204", "status": "normal", "note": ""},
        {"start": "10:00", "end": "10:50", "subject": "PH", "subject_long": "Physik", "room": "", "status": "cancelled", "note": "entfällt"},
        {"start": "10:55", "end": "11:45", "subject": "E", "subject_long": "Englisch", "room": "R.112", "status": "changed", "note": "Raumänderung"},
        {"start": "11:50", "end": "12:40", "subject": "INF", "subject_long": "Informatik", "room": "EDV2", "status": "normal", "note": ""},
        {"start": "12:45", "end": "13:35", "subject": "GGP", "subject_long": "Geografie", "room": "R.204", "status": "normal", "note": ""},
        {"start": "13:55", "end": "14:45", "subject": "WE4E", "subject_long": "Praktikum/Labor", "room": "REDVLi", "status": "normal", "note": ""},
        {"start": "14:50", "end": "15:40", "subject": "WE4E", "subject_long": "Praktikum/Labor", "room": "REDVLi", "status": "normal", "note": ""},
    ]}


def moodle(now, settings=None):
    def due(days, hour=23, minute=59):
        d = (now + dt.timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return d.isoformat()
    return {"items": [
        {"name": "Physik Protokoll", "course": "PH", "due": due(1), "type": "assign"},
        {"name": "Englisch Essay", "course": "E", "due": due(4), "type": "assign"},
        {"name": "Mathe Quiz", "course": "M", "due": due(6, 18, 0), "type": "quiz"},
    ]}


SOURCES = {"weather": weather, "transit": transit, "timetable": timetable, "moodle": moodle}
