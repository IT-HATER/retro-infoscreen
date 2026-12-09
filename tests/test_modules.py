import datetime as dt
import zoneinfo

import pytest

from infoscreen.config import DEFAULT_CONFIG, DEFAULT_SETTINGS
from infoscreen.modules import moodle, timetable, transit, weather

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


# ---------- timetable ----------
def lesson(date, start, end, su, ro="R.204", code="", **kw):
    e = {"date": date, "startTime": start, "endTime": end, "su": [{"name": su, "longname": su + "-lang"}], "ro": [{"name": ro}] if ro else []}
    if code:
        e["code"] = code
    e.update(kw)
    return e


DAY1, DAY2 = 20261209, 20261210
ENTRIES = [
    lesson(DAY1, 800, 850, "M"), lesson(DAY1, 850, 940, "M"),          # double lesson -> two rows
    lesson(DAY1, 955, 1045, "PH", code="cancelled"),
    lesson(DAY1, 1050, 1140, "E", ro="R.112", code="irregular", substText="Vertretung"),
    lesson(DAY2, 800, 850, "D"),
]


def test_lessons_merge_and_status():
    rows = timetable.lessons_for_day(ENTRIES, dt.date(2026, 12, 9))
    assert [(r["start"], r["end"], r["subject"], r["status"]) for r in rows] == [
        ("08:00", "08:50", "M", "normal"), ("08:50", "09:40", "M", "normal"), ("09:55", "10:45", "PH", "cancelled"), ("10:50", "11:40", "E", "changed")]
    assert rows[3]["note"] == "Vertretung" and rows[0]["subject_long"] == "M-lang"


def test_replacement_in_cancelled_slot():
    entries = [lesson(DAY1, 800, 850, "M", code="cancelled"), lesson(DAY1, 800, 850, "BIO", ro="R.1")]
    rows = timetable.lessons_for_day(entries, dt.date(2026, 12, 9))
    assert len(rows) == 1 and rows[0]["subject"] == "BIO" and rows[0]["status"] == "changed" and rows[0]["note"] == "statt M"


def test_room_change_marks_changed():
    e = lesson(DAY1, 800, 850, "M")
    e["ro"] = [{"name": "R.5", "orgname": "R.204"}]
    assert timetable.lessons_for_day([e], dt.date(2026, 12, 9))[0]["status"] == "changed"


def test_pick_day_switches_after_school_or_hour():
    assert timetable.pick_day(ENTRIES, NOW, 16) == dt.date(2026, 12, 9)
    assert timetable.pick_day(ENTRIES, NOW.replace(hour=12), 16) == dt.date(2026, 12, 10)   # last lesson over
    assert timetable.pick_day(ENTRIES, NOW.replace(hour=9), 8) == dt.date(2026, 12, 10)     # switch hour reached
    assert timetable.pick_day([], NOW, 16) is None


def test_labels():
    today = dt.date(2026, 12, 9)
    assert timetable.label_for(today, today) == "Heute"
    assert timetable.label_for(dt.date(2026, 12, 10), today) == "Morgen"
    assert timetable.label_for(dt.date(2026, 12, 14), today) == "Montag"


def test_timetable_fetch_full_flow(fake_session):
    def rpc(kw):
        method = kw["json"]["method"]
        assert kw["params"] == {"school": "evgym"}
        if method == "authenticate":
            assert kw["json"]["params"]["user"] == "max"
            return {"result": {"sessionId": "x", "personType": 5, "personId": 42}}
        if method == "getTimetable":
            opts = kw["json"]["params"]["options"]
            assert opts["element"] == {"id": 42, "type": 5} and opts["startDate"] == DAY1
            return {"result": ENTRIES}
        return {"result": None}
    s = fake_session({"jsonrpc.do": rpc})
    c = cfg(webuntis={"server": "neilo.webuntis.com", "school": "evgym", "username": "max", "password": "pw"})
    out = timetable.fetch(s, c, DEFAULT_SETTINGS, NOW)
    assert out["label"] == "Heute" and out["date"] == "09.12." and len(out["lessons"]) == 4
    assert [call[2]["json"]["method"] for call in s.calls] == ["authenticate", "getTimetable", "logout"]
    assert s.calls[0][1] == "https://neilo.webuntis.com/WebUntis/jsonrpc.do"


def test_timetable_login_error(fake_session):
    s = fake_session({"jsonrpc.do": {"error": {"code": -8504, "message": "bad credentials"}}})
    c = cfg(webuntis={"server": "a", "school": "b", "username": "c", "password": "d"})
    with pytest.raises(timetable.UntisError, match="bad credentials"):
        timetable.fetch(s, c, DEFAULT_SETTINGS, NOW)


def test_timetable_not_configured(fake_session):
    with pytest.raises(timetable.NotConfigured):
        timetable.fetch(fake_session({}), cfg(), DEFAULT_SETTINGS, NOW)


# ---------- moodle ----------
def ts(d):
    return int(d.timestamp())


def test_moodle_events(fake_session):
    payload = {"events": [
        {"name": "Englisch Essay ist fällig", "activityname": "Englisch Essay", "timesort": ts(NOW + dt.timedelta(days=4)), "course": {"shortname": "E"}, "modulename": "assign"},
        {"name": "Physik Protokoll", "timesort": ts(NOW + dt.timedelta(days=1)), "course": {"fullname": "Physik"}, "modulename": "assign"},
        {"name": "Alt", "timesort": ts(NOW - dt.timedelta(days=1))},
    ]}
    s = fake_session({"server.php": payload})
    out = moodle.fetch(s, cfg(moodle={"url": "https://m.example/", "token": "T"}), DEFAULT_SETTINGS, NOW)
    assert [i["name"] for i in out["items"]] == ["Physik Protokoll", "Englisch Essay"]
    assert out["items"][0]["course"] == "Physik"
    method, url, kw = s.calls[0]
    assert url == "https://m.example/webservice/rest/server.php"
    assert kw["data"]["wsfunction"] == "core_calendar_get_action_events_by_timesort" and kw["data"]["wstoken"] == "T"


def test_moodle_exception(fake_session):
    s = fake_session({"server.php": {"exception": "x", "errorcode": "invalidtoken", "message": "Ungültiges Token"}})
    with pytest.raises(moodle.MoodleError, match="Ungültiges Token"):
        moodle.fetch(s, cfg(moodle={"url": "https://m", "token": "T"}), DEFAULT_SETTINGS, NOW)


def test_moodle_token(fake_session):
    s = fake_session({"token.php": {"token": "abc"}})
    assert moodle.get_token(s, "https://m", "u", "p") == "abc"
    assert s.calls[0][2]["data"]["service"] == "moodle_mobile_app"
    with pytest.raises(moodle.MoodleError):
        moodle.get_token(fake_session({"token.php": {"error": "Falsches Passwort"}}), "https://m", "u", "p")


def test_moodle_not_configured(fake_session):
    with pytest.raises(moodle.NotConfigured):
        moodle.fetch(fake_session({}), cfg(), DEFAULT_SETTINGS, NOW)


def test_untis_server_accepts_pasted_url():
    for server in ("evgym.webuntis.com", "https://evgym.webuntis.com/WebUntis/", "  http://evgym.webuntis.com  "):
        c = timetable.Client(None, {"server": server, "school": "evgym", "username": "u", "password": "p"})
        assert c.url == "https://evgym.webuntis.com/WebUntis/jsonrpc.do"



def week_payload(sid):
    return {"data": {"result": {"data": {
        "elements": [{"type": 3, "id": 7, "name": "M", "longName": "Mathematik"}, {"type": 3, "id": 8, "name": "PH", "longName": "Physik"},
                     {"type": 4, "id": 20, "name": "R.204"}, {"type": 4, "id": 21, "name": "R.5"}],
        "elementPeriods": {str(sid): [
            {"date": DAY1, "startTime": 800, "endTime": 850, "cellState": "STANDARD",
             "elements": [{"type": 3, "id": 7, "orgId": 0}, {"type": 4, "id": 20, "orgId": 0}]},
            {"date": DAY1, "startTime": 855, "endTime": 945, "cellState": "CANCEL",
             "elements": [{"type": 3, "id": 8, "orgId": 0}, {"type": 4, "id": 20, "orgId": 0}]},
            {"date": DAY1, "startTime": 1000, "endTime": 1050, "cellState": "ROOMSUBSTITUTION",
             "elements": [{"type": 3, "id": 7, "orgId": 0}, {"type": 4, "id": 21, "orgId": 20}]},
        ]}}}}}


def test_parent_account_reads_child_timetable(fake_session):
    def rpc(kw):
        m = kw["json"]["method"]
        if m == "authenticate":
            return {"result": {"sessionId": "x", "personType": 12, "personId": 999}}
        assert m == "logout", "parent accounts must not call getTimetable"
        return {"result": None}
    weeks = []

    def weekly(kw):
        assert kw["params"]["elementType"] == 5 and kw["params"]["elementId"] == 4711
        weeks.append(kw["params"]["date"])
        return week_payload(4711)
    s = fake_session({
        "jsonrpc.do": rpc,
        "token/new": "JWT123",
        "app/data": lambda kw: (kw["headers"]["Authorization"] == "Bearer JWT123") and {"user": {"students": [
            {"id": 1, "displayName": "Anna Koch"}, {"id": 4711, "displayName": "David Koch"}]}},
        "weekly/data": weekly,
    })
    c = cfg(webuntis={"server": "https://evgym.webuntis.com/WebUntis/", "school": "evgym", "username": "u", "password": "p", "student": "david"})
    out = timetable.fetch(s, c, DEFAULT_SETTINGS, NOW)
    assert weeks == ["2026-12-09", "2026-12-16"]
    assert s.cookies["schoolname"] == '"_ZXZneW0="'
    assert [(l["subject"], l["subject_long"], l["status"], l["room"]) for l in out["lessons"]] == [
        ("M", "Mathematik", "normal", "R.204"), ("PH", "Physik", "cancelled", "R.204"), ("M", "Mathematik", "changed", "R.5")]
    assert s.calls[1][1] == "https://evgym.webuntis.com/WebUntis/api/token/new"


def test_parent_picks_first_child_and_errors_without_children(fake_session):
    rpc = lambda kw: {"result": {"personType": 12, "personId": 1}} if kw["json"]["method"] == "authenticate" else {"result": None}
    c = cfg(webuntis={"server": "a", "school": "b", "username": "c", "password": "d"})
    s = fake_session({"jsonrpc.do": rpc, "token/new": "T", "app/data": {"user": {"students": [{"id": 5, "displayName": "X"}]}},
                      "weekly/data": week_payload(5)})
    assert timetable.fetch(s, c, DEFAULT_SETTINGS, NOW)["lessons"][0]["subject"] == "M"
    s2 = fake_session({"jsonrpc.do": rpc, "token/new": "T", "app/data": {"user": {"students": []}}})
    with pytest.raises(timetable.UntisError, match="ohne Kinder"):
        timetable.fetch(s2, c, DEFAULT_SETTINGS, NOW)


def test_afternoon_block_keeps_every_period():
    day = [lesson(DAY1, 1355, 1445, "WE4E", ro="REDVLi"), lesson(DAY1, 1445, 1535, "WE4E", ro="REDVLi"),
           lesson(DAY1, 1535, 1625, "WE4E", ro="REDVLi")]
    rows = timetable.lessons_for_day(day, dt.date(2026, 12, 9))
    assert [r["start"] for r in rows] == ["13:55", "14:45", "15:35"]
