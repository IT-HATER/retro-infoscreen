import datetime as dt
import zoneinfo

import pytest

from infoscreen.config import DEFAULT_CONFIG, DEFAULT_SETTINGS
from infoscreen.modules import homework, timetable, transit, weather

TZ = zoneinfo.ZoneInfo("Europe/Vienna")
NOW = dt.datetime(2026, 12, 9, 7, 12, tzinfo=TZ)


def cfg(**over):
    import copy
    c = copy.deepcopy(DEFAULT_CONFIG)
    for k, v in over.items():
        c[k].update(v) if isinstance(c.get(k), dict) and isinstance(v, dict) else c.__setitem__(k, v)
    return c


# ---------- weather ----------
def test_weather(fake_session):
    s = fake_session({"open-meteo": {
        "current": {"temperature_2m": 3.6, "weather_code": 3},
        "daily": {"temperature_2m_max": [7.2], "temperature_2m_min": [0.6], "precipitation_probability_max": [20]}}})
    out = weather.fetch(s, cfg(), DEFAULT_SETTINGS, NOW)
    assert {k: out[k] for k in ("temp", "code", "text", "max", "min", "rain", "place")} == \
        {"temp": 4, "code": 3, "text": "bewölkt", "max": 7, "min": 1, "rain": 20, "place": "Wien"}
    assert out["hours"] == [] and out["hours_label"] == "Heute"
    assert s.calls[0][2]["params"]["latitude"] == 48.2082 and "hourly" in s.calls[0][2]["params"]


def hourly_payload():
    times, temps, codes, rain = [], [], [], []
    for d in ("2026-12-09", "2026-12-10"):
        for h in range(24):
            times.append(f"{d}T{h:02d}:00"); temps.append(h / 2); codes.append(61 if h < 12 else 0); rain.append(h)
    return {"current": {"temperature_2m": 2, "weather_code": 61}, "daily": {},
            "hourly": {"time": times, "temperature_2m": temps, "weather_code": codes, "precipitation_probability": rain}}


def test_weather_forecast_window_today_and_tomorrow(fake_session):
    s = fake_session({"open-meteo": hourly_payload()})
    out = weather.fetch(s, cfg(), DEFAULT_SETTINGS, NOW)          # 07:12 -> today 6..17
    assert out["hours_label"] == "Heute" and [h["h"] for h in out["hours"]] == list(range(6, 18))
    assert out["hours"][0] == {"h": 6, "temp": 3, "code": 61, "rain": 6}
    late = weather.fetch(s, cfg(), DEFAULT_SETTINGS, NOW.replace(hour=18))
    assert late["hours_label"] == "Morgen" and len(late["hours"]) == 12
    narrow = weather.fetch(s, cfg(), dict(DEFAULT_SETTINGS, forecast_from=8, forecast_to=10), NOW)
    assert [h["h"] for h in narrow["hours"]] == [8, 9, 10]


def test_weather_unknown_code():
    assert weather.describe(1234) == "unbekannt"
    assert weather.describe(None) == "unbekannt"


# ---------- transit ----------
MONITOR = {"data": {"monitors": [{
    "locationStop": {"properties": {"title": "Meidling Hauptstraße"}},
    "lines": [
        {"name": "U4", "towards": "HEILIGENSTADT", "barrierFree": True,
         "departures": {"departure": [{"departureTime": {"countdown": 8}}, {"departureTime": {"countdown": 3}}, {"departureTime": {"countdown": 13}}]}},
        {"name": "62", "towards": "Lainz", "departures": {"departure": [{"departureTime": {"countdown": 1}}]}},
    ]}]}}


def test_transit_filters_lines_and_sorts(fake_session):
    s = fake_session({"wienerlinien": MONITOR})
    c = cfg(wienerlinien={"stops": [{"id": 4917, "lines": ["u4"], "label": ""}]})
    out = transit.fetch(s, c, DEFAULT_SETTINGS, NOW)
    assert out == {"rows": [{"line": "U4", "stop": "Meidling Hauptstr.", "towards": "Heiligenstadt", "minutes": [3, 8], "barrier_free": True}]}
    assert s.calls[0][2]["params"] == {"stopId": 4917}


def test_transit_all_lines_and_label():
    rows = transit.parse(MONITOR, None, 3, "Meidling")
    assert [r["line"] for r in rows] == ["U4", "62"]
    assert rows[0]["minutes"] == [3, 8, 13] and rows[1]["stop"] == "Meidling"


def test_transit_not_configured(fake_session):
    with pytest.raises(transit.NotConfigured):
        transit.fetch(fake_session({}), cfg(wienerlinien={"stops": [{"id": 0}]}), DEFAULT_SETTINGS, NOW)


# ---------- WebUntis: timetable + homework ----------
UNTIS = {"server": "https://evgym.webuntis.com/WebUntis/", "school": "evgym", "username": "u", "password": "p"}
DAY1, DAY2 = 20261209, 20261210


def period(date, start, end, su, ro=20, state="STANDARD", org=0, **kw):
    return {"date": date, "startTime": start, "endTime": end, "cellState": state, **kw,
            "elements": [{"type": 3, "id": su, "orgId": 0}, {"type": 4, "id": ro, "orgId": org}]}


def week(eid, periods):
    return {"data": {"result": {"data": {
        "elements": [{"type": 3, "id": 7, "name": "M", "longName": "Mathematik"}, {"type": 3, "id": 8, "name": "PH", "longName": "Physik"},
                     {"type": 4, "id": 20, "name": "R.204"}, {"type": 4, "id": 21, "name": "R.5"}],
        "elementPeriods": {str(eid): periods}}}}}


PERIODS = [period(DAY1, 800, 850, 7), period(DAY1, 850, 940, 7), period(DAY1, 955, 1045, 8, state="CANCEL"),
           period(DAY1, 1050, 1140, 7, ro=21, org=20, substText="Vertretung"), period(DAY2, 800, 850, 8)]


def untis_session(fake_session, ptype, pid, periods=PERIODS, homework=None, kids=None):
    calls = []

    def rpc(kw):
        calls.append(kw["json"]["method"])
        assert kw["params"] == {"school": "evgym"}
        return {"result": {"personType": ptype, "personId": pid}} if kw["json"]["method"] == "authenticate" else {"result": None}
    return fake_session({"jsonrpc.do": rpc, "token/new": "JWT", "weekly/data": week(pid if ptype == 5 else 4711, periods),
                         "app/data": {"user": {"students": kids or []}}, "homeworks/lessons": homework or {}}), calls


def test_lessons_rows_and_status():
    rows = timetable.lessons(week(1, PERIODS), 1)
    assert [(r["start"], r["end"], r["subject"], r["status"], r["room"]) for r in rows[:4]] == [
        ("08:00", "08:50", "M", "normal", "R.204"), ("08:50", "09:40", "M", "normal", "R.204"),
        ("09:55", "10:45", "PH", "cancelled", "R.204"), ("10:50", "11:40", "M", "changed", "R.5")]
    assert rows[3]["note"] == "Vertretung" and rows[0]["subject_long"] == "Mathematik"


def test_student_account(fake_session):
    s, calls = untis_session(fake_session, 5, 42)
    out = timetable.fetch(s, cfg(webuntis=UNTIS), DEFAULT_SETTINGS, NOW)
    assert out["label"] == "Heute" and out["date"] == "09.12." and len(out["lessons"]) == 4   # duplicates of week 2 dropped
    assert calls == ["authenticate", "logout"]
    weekly = [c for c in s.calls if "weekly" in c[1]]
    assert [c[2]["params"]["date"] for c in weekly] == ["2026-12-09", "2026-12-16"] and weekly[0][2]["params"]["elementId"] == 42
    assert s.calls[0][1] == "https://evgym.webuntis.com/WebUntis/jsonrpc.do" and s.cookies["schoolname"] == '"_ZXZneW0="'


def test_parent_account_picks_child(fake_session):
    kids = [{"id": 1, "displayName": "Anna Koch"}, {"id": 4711, "displayName": "David Koch"}]
    s, _ = untis_session(fake_session, 12, 999, kids=kids)
    out = timetable.fetch(s, cfg(webuntis=dict(UNTIS, student="david")), DEFAULT_SETTINGS, NOW)
    assert len(out["lessons"]) == 4
    assert [c for c in s.calls if "weekly" in c[1]][0][2]["params"]["elementId"] == 4711
    s2, _ = untis_session(fake_session, 12, 999, kids=[])
    with pytest.raises(timetable.UntisError, match="ohne Kinder"):
        timetable.fetch(s2, cfg(webuntis=UNTIS), DEFAULT_SETTINGS, NOW)


def test_pick_day_and_labels():
    rows = timetable.lessons(week(1, PERIODS), 1)
    assert timetable.pick_day(rows, NOW, 16) == dt.date(2026, 12, 9)
    assert timetable.pick_day(rows, NOW.replace(hour=12), 16) == dt.date(2026, 12, 10)   # school over
    assert timetable.pick_day(rows, NOW.replace(hour=9), 8) == dt.date(2026, 12, 10)     # switch hour reached
    assert timetable.pick_day([], NOW, 16) is None
    today = dt.date(2026, 12, 9)
    assert [timetable.label_for(today + dt.timedelta(days=d), today) for d in (0, 1, 5)] == ["Heute", "Morgen", "Montag"]


def test_untis_errors(fake_session):
    with pytest.raises(timetable.NotConfigured):
        timetable.fetch(fake_session({}), cfg(), DEFAULT_SETTINGS, NOW)
    s = fake_session({"jsonrpc.do": {"error": {"message": "bad credentials"}}})
    with pytest.raises(timetable.UntisError, match="bad credentials"):
        timetable.fetch(s, cfg(webuntis=UNTIS), DEFAULT_SETTINGS, NOW)


def test_homework_next_7_days(fake_session):
    hw = {"data": {"lessons": [{"id": 1, "subject": "M"}, {"id": 2, "subject": "E"}], "homeworks": [
        {"lessonId": 2, "dueDate": 20261212, "text": "Essay\n  200 Wörter"},
        {"lessonId": 1, "dueDate": 20261210, "text": "S. 84"},
        {"lessonId": 1, "dueDate": 20261208, "text": "alt"},
        {"lessonId": 1, "dueDate": 20261220, "text": "zu weit weg"},
        {"lessonId": 2, "dueDate": 20261211, "text": "erledigt", "completed": True}]}}
    s, calls = untis_session(fake_session, 12, 999, homework=hw)
    out = homework.fetch(s, cfg(webuntis=UNTIS), DEFAULT_SETTINGS, NOW)
    assert out["items"] == [{"subject": "M", "text": "S. 84", "due": "2026-12-10"}, {"subject": "E", "text": "Essay 200 Wörter", "due": "2026-12-12"}]
    assert calls == ["authenticate", "logout"]
    assert [c for c in s.calls if "homeworks" in c[1]][0][2]["params"] == {"startDate": "20261209", "endDate": "20261216"}
