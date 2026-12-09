import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_write_token_replaces_only_moodle_token(tmp_path):
    mt = load("moodle_token")
    p = tmp_path / "config.toml"
    p.write_text((ROOT / "config.example.toml").read_text(encoding="utf-8"), encoding="utf-8")
    mt.write_token(p, "NEU123")
    import tomllib
    cfg = tomllib.loads(p.read_text(encoding="utf-8"))
    assert cfg["moodle"]["token"] == "NEU123"
    assert cfg["moodle"]["url"] == "https://lernplattform.evgym.at"
    assert cfg["webuntis"]["password"] == ""
    mt.write_token(p, "NOCHMAL")
    assert tomllib.loads(p.read_text(encoding="utf-8"))["moodle"]["token"] == "NOCHMAL"


def test_write_token_adds_section(tmp_path):
    mt = load("moodle_token")
    p = tmp_path / "config.toml"
    p.write_text('[server]\nport = 8080\n', encoding="utf-8")
    mt.write_token(p, "X")
    import tomllib
    assert tomllib.loads(p.read_text(encoding="utf-8"))["moodle"]["token"] == "X"


def test_find_stop_matching():
    fs = load("find_stop")
    rows = [{"StopText": "Meidling Hauptstraße", "StopID": "1"}, {"StopText": "Meidling", "StopID": "2"}, {"StopText": "Karlsplatz", "StopID": "3"}]
    assert [r["StopID"] for r in fs.search(rows, "meidling hauptstrasse")] == ["1"]
    assert [r["StopID"] for r in fs.search(rows, "Meidling Hauptstr.")] == ["1"]
    assert len(fs.search(rows, "meidling")) == 2


def test_example_config_parses():
    import tomllib
    cfg = tomllib.loads((ROOT / "config.example.toml").read_text(encoding="utf-8"))
    assert cfg["server"]["port"] == 8080 and cfg["wienerlinien"]["stops"][0]["lines"] == ["U4"]
