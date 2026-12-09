#!/usr/bin/env python3
"""Fetches every data source once and prints the result, to check config.toml."""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from infoscreen.config import Settings, load_config  # noqa: E402
from infoscreen.fetcher import MODULES, now  # noqa: E402


def main():
    config, settings = load_config(), Settings().get()
    session = requests.Session()
    ok = True
    for name, mod in MODULES.items():
        try:
            data = mod.fetch(session, config, settings, now())
            print(f"[OK]     {name}: {json.dumps(data, ensure_ascii=False)[:300]}")
        except Exception as exc:  # noqa: BLE001
            label = "SETUP" if type(exc).__name__ == "NotConfigured" else "FEHLER"
            ok = ok and label == "SETUP"
            print(f"[{label:6}] {name}: {exc}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
