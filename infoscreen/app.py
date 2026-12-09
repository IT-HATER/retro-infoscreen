"""Flask app: the screen (/), the settings page (/settings) and a small JSON API."""
from __future__ import annotations

import threading
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_file

from .config import DATA_DIR, Settings, load_config
from .fetcher import Fetcher

ALLOWED_IMAGE_TYPES = {"image/gif": ".gif", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
MAX_UPLOAD = 10 * 1024 * 1024


def create_app(config: dict | None = None, settings: Settings | None = None, demo: bool = False,
               fetcher: Fetcher | None = None, data_dir: Path | None = None, start_fetcher: bool = True) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    data_dir = data_dir or DATA_DIR
    data_dir.mkdir(parents=True, exist_ok=True)
    config = config or load_config()
    settings = settings or Settings(data_dir / "settings.json")
    fetcher = fetcher or Fetcher(config, settings, demo_mode=demo)
    state = {"trigger": 0, "boot": uuid.uuid4().hex[:8]}
    lock = threading.Lock()

    def secret_file() -> Path | None:
        for ext in ALLOWED_IMAGE_TYPES.values():
            p = data_dir / f"secret{ext}"
            if p.exists():
                return p
        return None

    @app.get("/")
    def display():
        return render_template("display.html")

    @app.get("/settings")
    def settings_page():
        return render_template("settings.html", demo=demo)

    @app.get("/api/data")
    def api_data():
        return jsonify(fetcher.snapshot())

    @app.get("/api/state")
    def api_state():
        f = secret_file()
        return jsonify({
            "trigger": state["trigger"],
            "boot": state["boot"],
            "settings_version": settings.version,
            "settings": settings.get(),
            "secret_image": f"/secret-image?v={int(f.stat().st_mtime)}" if f else None,
        })

    @app.get("/api/settings")
    def api_settings_get():
        return jsonify(settings.get())

    @app.post("/api/settings")
    def api_settings_post():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            abort(400)
        try:
            out = settings.update(body)
            # forecast window or day switch changed: fetch those again right away
            if {"forecast_from", "forecast_to", "timetable_switch_hour"} & set(body):
                threading.Thread(target=lambda: [fetcher.refresh(m) for m in ("weather", "timetable")], daemon=True).start()
            return jsonify(out)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/secret/trigger")
    def api_trigger():
        with lock:
            state["trigger"] += 1
        return jsonify({"trigger": state["trigger"]})

    @app.post("/api/refresh")
    def api_refresh():
        enabled = [m["id"] for m in settings.get()["modules"] if m["enabled"]]
        threading.Thread(target=lambda: [fetcher.refresh(m) for m in enabled], daemon=True).start()
        return jsonify({"ok": True})

    @app.post("/api/secret/image")
    def api_upload():
        file = request.files.get("image")
        if not file or file.mimetype not in ALLOWED_IMAGE_TYPES:
            return jsonify({"error": "Bitte ein GIF, PNG, JPG oder WebP wählen."}), 400
        old = secret_file()
        if old:
            old.unlink()
        file.save(data_dir / f"secret{ALLOWED_IMAGE_TYPES[file.mimetype]}")
        settings.update({})  # bump version so the screen reloads the image
        return jsonify({"ok": True})

    @app.delete("/api/secret/image")
    def api_delete_image():
        f = secret_file()
        if f:
            f.unlink()
        settings.update({})
        return jsonify({"ok": True})

    @app.get("/secret-image")
    def secret_image():
        f = secret_file()
        if not f:
            abort(404)
        resp = send_file(f, max_age=0)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(413)
    def too_big(_):
        return jsonify({"error": "Datei ist größer als 10 MB."}), 413

    app.extensions["infoscreen"] = {"fetcher": fetcher, "settings": settings, "config": config}
    if start_fetcher:
        fetcher.start()
    return app
