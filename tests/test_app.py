import io
import json

import pytest

from infoscreen.app import create_app
from infoscreen.config import Settings, load_config
from infoscreen.fetcher import Fetcher

GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
       b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


@pytest.fixture
def app(tmp_path):
    settings = Settings(tmp_path / "settings.json")
    config = load_config(tmp_path / "missing.toml")
    fetcher = Fetcher(config, settings, demo_mode=True)
    for mid in ("weather", "transit", "timetable", "homework"):
        fetcher.refresh(mid)
    return create_app(config=config, settings=settings, fetcher=fetcher, data_dir=tmp_path, start_fetcher=False, demo=True)


@pytest.fixture
def client(app):
    return app.test_client()


def test_pages(client):
    assert b"Retro-Infoscreen" in client.get("/").data
    assert b"SECRET THING" in client.get("/settings").data
    assert client.get("/static/display.js").status_code == 200
    assert client.get("/static/icons.js").status_code == 200


def test_data_has_all_modules(client):
    d = client.get("/api/data").get_json()
    assert set(d) == {"weather", "transit", "timetable", "homework"}
    assert all(v["state"] == "ok" for v in d.values())


def test_settings_roundtrip_and_validation(client, tmp_path):
    st = client.get("/api/state").get_json()
    v0 = st["settings_version"]
    mods = [{"id": "moodle", "enabled": True}, {"id": "weather", "enabled": False}, {"id": "bogus", "enabled": True}]   # old name still works
    out = client.post("/api/settings", json={"modules": mods, "secret": {"interval_min": 9999, "cols": 5}}).get_json()
    assert [m["id"] for m in out["modules"]] == ["homework", "weather", "transit", "timetable"]
    assert out["modules"][1]["enabled"] is False and out["modules"][2]["enabled"] is False
    assert out["secret"]["interval_min"] == 240 and out["secret"]["cols"] == 20
    assert client.get("/api/state").get_json()["settings_version"] == v0 + 1
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["modules"][0]["id"] == "homework"
    assert client.post("/api/settings", data="nope", content_type="text/plain").status_code == 400


def test_settings_survive_restart(tmp_path):
    s1 = Settings(tmp_path / "s.json")
    s1.update({"transit_max_departures": 3})
    assert Settings(tmp_path / "s.json").get()["transit_max_departures"] == 3


def test_trigger(client):
    t0 = client.get("/api/state").get_json()["trigger"]
    assert client.post("/api/secret/trigger").get_json()["trigger"] == t0 + 1


def test_image_upload_cycle(client):
    assert client.get("/api/state").get_json()["secret_image"] is None
    bad = client.post("/api/secret/image", data={"image": (io.BytesIO(b"hi"), "x.txt", "text/plain")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    ok = client.post("/api/secret/image", data={"image": (io.BytesIO(GIF), "a.gif", "image/gif")}, content_type="multipart/form-data")
    assert ok.status_code == 200
    url = client.get("/api/state").get_json()["secret_image"]
    assert url.startswith("/secret-image")
    img = client.get(url)
    assert img.status_code == 200 and img.data == GIF and img.headers["Cache-Control"] == "no-store"
    client.post("/api/secret/image", data={"image": (io.BytesIO(b"\x89PNG"), "b.png", "image/png")}, content_type="multipart/form-data")
    assert client.get("/secret-image").data == b"\x89PNG"   # replaced, not two files
    assert client.delete("/api/secret/image").status_code == 200
    assert client.get("/secret-image").status_code == 404


def test_upload_too_big(client):
    big = io.BytesIO(b"0" * (11 * 1024 * 1024))
    r = client.post("/api/secret/image", data={"image": (big, "a.gif", "image/gif")}, content_type="multipart/form-data")
    assert r.status_code == 413


def test_broken_source_keeps_others(tmp_path, fake_session):
    settings = Settings(tmp_path / "s.json")
    config = load_config(tmp_path / "missing.toml")
    session = fake_session({"open-meteo": lambda kw: (_ for _ in ()).throw(ConnectionError("offline"))})
    f = Fetcher(config, settings, session=session)
    assert f.refresh("weather")["state"] == "error"
    assert f.refresh("transit")["state"] == "setup"
    assert f.refresh("homework")["state"] == "setup"
    assert f.snapshot()["weather"]["error"] == "Keine Internetverbindung"


def test_error_keeps_last_good_data(tmp_path, fake_session):
    settings = Settings(tmp_path / "s.json")
    config = load_config(tmp_path / "missing.toml")
    good = {"current": {"temperature_2m": 1, "weather_code": 0}, "daily": {}}
    calls = {"n": 0}

    def answer(kw):
        calls["n"] += 1
        if calls["n"] > 1:
            raise ConnectionError("down")
        return good
    f = Fetcher(config, settings, session=fake_session({"open-meteo": answer}))
    assert f.refresh("weather")["state"] == "ok"
    e = f.refresh("weather")
    assert e["state"] == "error" and e["data"]["temp"] == 1


def test_friendly_errors():
    import requests
    from infoscreen.fetcher import friendly
    assert friendly(requests.ConnectionError("x" * 500)) == "Keine Internetverbindung"
    r = requests.Response(); r.status_code = 503
    assert friendly(requests.HTTPError(response=r)) == "Server-Fehler 503"
    assert len(friendly(ValueError("y" * 200))) == 58


def test_login_error_backs_off(tmp_path, fake_session):
    import time
    from infoscreen import fetcher as fm
    settings = Settings(tmp_path / "s.json")
    config = load_config(tmp_path / "missing.toml")
    config["webuntis"].update(server="x.webuntis.com", school="s", username="u", password="falsch")
    f = Fetcher(config, settings, session=fake_session({"jsonrpc.do": {"error": {"message": "bad credentials"}}}))
    assert f.refresh("timetable")["state"] == "error"
    assert f._due["timetable"] - time.monotonic() > fm.LOGIN_RETRY - 5
