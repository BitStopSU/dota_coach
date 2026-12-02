"""Приём данных от Dota 2 через официальный Game State Integration.

Сервер работает в фоновом потоке, хранит последнее состояние и умеет
отбрасывать устаревшие данные (если Dota 2 закрылась).
"""

from __future__ import annotations

import logging
import threading
import time

import match_history
import settings

try:
    from flask import Flask, jsonify, request
    FLASK_OK = True
except ImportError:  # pragma: no cover - зависит от окружения
    Flask = None  # type: ignore[assignment]
    jsonify = None  # type: ignore[assignment]
    request = None  # type: ignore[assignment]
    FLASK_OK = False
    print("[gsi] библиотека flask не установлена — приём данных недоступен")

app = Flask(__name__) if FLASK_OK else None

_state = {}
_updated_at = 0.0
_auth_token = ""
_lock = threading.Lock()


def configure(token=""):
    global _auth_token
    _auth_token = (token or "").strip()


if FLASK_OK:

    @app.route("/", methods=["POST"])
    def receive():
        global _state, _updated_at

        data = request.get_json(force=True, silent=True)
        if not isinstance(data, dict) or not data:
            return "bad request", 400

        if _auth_token:
            provided = (data.get("auth") or {}).get("token")
            if provided != _auth_token:
                return "forbidden", 403

        with _lock:
            _state = data
            _updated_at = time.time()
        try:
            match_history.capture_gsi_state(data)
        except Exception:
            logging.getLogger(__name__).exception(
                "Не удалось сохранить локальный снимок матча"
            )
        return "ok"

    @app.route("/health", methods=["GET"])
    def health():
        with _lock:
            age = time.time() - _updated_at if _updated_at else None
            has_state = bool(_state)
        return jsonify(
            status="ok",
            has_state=has_state,
            age_seconds=None if age is None else round(age, 1),
        )


def get_state(max_age=None):
    """Последнее состояние GSI.

    ``max_age`` (секунды) отбрасывает данные, которые давно не обновлялись,
    чтобы оверлей не показывал «застывшую» игру после выхода из матча.
    """
    with _lock:
        state = _state
        updated = _updated_at

    if not state:
        return {}
    if max_age is not None and (time.time() - updated) > max_age:
        return {}
    return state


def last_update_age():
    with _lock:
        if not _updated_at:
            return None
        return time.time() - _updated_at


def is_fresh(max_age=10.0):
    return get_state(max_age=max_age) != {}


def run_server(host="127.0.0.1", port=None, token=None):
    if not FLASK_OK:
        raise RuntimeError(
            "Flask не установлен. Выполни: python -m pip install -r requirements.txt"
        )

    if port is None:
        port = int(settings.get("gsi", "port") or 3000)
    if token is None:
        token = settings.get("gsi", "token") or ""
    configure(token)

    # Werkzeug иначе пишет по строке на каждый POST (несколько раз в секунду).
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    app.run(
        host=host,
        port=port,
        debug=False,
        use_reloader=False,
        threaded=True,
    )
