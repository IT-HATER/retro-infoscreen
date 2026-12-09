#!/usr/bin/env python3
"""Fetches a Moodle token once and writes it into config.toml. The password is never stored."""
import getpass
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from infoscreen.config import ROOT, load_config  # noqa: E402
from infoscreen.modules.moodle import MoodleError, get_token  # noqa: E402


def write_token(path: Path, token: str) -> None:
    text = path.read_text(encoding="utf-8")
    section = re.search(r"(?ms)^\[moodle\]\s*$.*?(?=^\[|\Z)", text)
    if not section:
        text = text.rstrip() + f'\n\n[moodle]\ntoken = "{token}"\n'
    else:
        block = section.group(0)
        if re.search(r"(?m)^token\s*=", block):
            new_block = re.sub(r'(?m)^token\s*=.*$', f'token = "{token}"', block)
        else:
            new_block = block.rstrip() + f'\ntoken = "{token}"\n\n'
        text = text[:section.start()] + new_block + text[section.end():]
    path.write_text(text, encoding="utf-8")


def main():
    cfg_path = ROOT / "config.toml"
    if not cfg_path.exists():
        sys.exit("config.toml fehlt. Zuerst: cp config.example.toml config.toml")
    url = load_config(cfg_path)["moodle"].get("url") or input("Moodle-Adresse: ").strip()
    print(f"Moodle: {url}")
    user = input("Benutzername: ").strip()
    pw = getpass.getpass("Passwort (wird nicht gespeichert): ")
    try:
        token = get_token(requests.Session(), url, user, pw)
    except (MoodleError, requests.RequestException) as exc:
        sys.exit(f"Fehler: {exc}")
    write_token(cfg_path, token)
    print("Token gespeichert in config.toml. Dienst neu starten: sudo systemctl restart infoscreen")


if __name__ == "__main__":
    main()
