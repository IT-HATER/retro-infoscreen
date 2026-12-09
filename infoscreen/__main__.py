"""Start the infoscreen server: python -m infoscreen [--demo] [--port 8080]"""
from __future__ import annotations

import argparse
import logging

from .app import create_app
from .config import load_config


def main():
    parser = argparse.ArgumentParser(description="Retro-Infoscreen Server")
    parser.add_argument("--demo", action="store_true", help="Beispieldaten statt echter Konten verwenden")
    parser.add_argument("--host", help="Adresse (Standard aus config.toml)")
    parser.add_argument("--port", type=int, help="Port (Standard aus config.toml)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
    app = create_app(config=config, demo=args.demo)
    host = args.host or config["server"]["host"]
    port = args.port or config["server"]["port"]
    logging.getLogger("infoscreen").info("Anzeige: http://localhost:%s  Einstellungen: http://<pi-adresse>:%s/settings", port, port)
    app.run(host=host, port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
