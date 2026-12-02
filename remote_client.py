"""Клиент к Raspberry Pi серверу анализа.

Клиент НЕ отправляет GSI auth-токен. При ошибке/таймауте включает circuit
breaker, чтобы не замораживать оверлей каждую секунду.
"""

from __future__ import annotations

import threading
import time

import requests

import settings

_session = requests.Session()
_lock = threading.Lock()
_circuit_open_until = 0.0
_last_error = ""
_last_ok = 0.0

RETRY_AFTER = 20.0
LOCAL_TIMEOUT = 1.5


def _cfg():
    server = settings.get("server") or {}
    return {
        "mode": str(server.get("mode", "local") or "local").lower(),
        "url": str(server.get("url", "") or "").rstrip("/"),
        "token": str(server.get("token", "") or "").strip(),
        "full_match": bool(server.get("full_match", False)),
        "fallback_local": bool(server.get("fallback_local", True)),
        "timeout": float(server.get("timeout", 1.5) or 1.5),
    }


def is_remote_enabled():
    cfg = _cfg()
    return cfg["mode"] == "remote" and bool(cfg["url"])


def local_fallback_enabled():
    return _cfg()["fallback_local"]


def status():
    with _lock:
        return {
            "enabled": is_remote_enabled(),
            "circuit_open": time.time() < _circuit_open_until,
            "last_error": _last_error,
            "last_ok": _last_ok,
        }


def _mark_ok():
    global _circuit_open_until, _last_error, _last_ok
    with _lock:
        _circuit_open_until = 0.0
        _last_error = ""
        _last_ok = time.time()


def _mark_error(err):
    global _circuit_open_until, _last_error
    with _lock:
        _last_error = str(err)
        _circuit_open_until = time.time() + RETRY_AFTER


def _sanitize(state):
    if not isinstance(state, dict):
        return {}
    clean = dict(state)
    clean.pop("auth", None)
    return clean


def _post(path, payload, timeout=None):
    cfg = _cfg()
    if not is_remote_enabled():
        raise RuntimeError("remote mode выключен")
    with _lock:
        if time.time() < _circuit_open_until:
            raise RuntimeError(f"сервер недоступен: {_last_error}")

    headers = {"Content-Type": "application/json"}
    if cfg["token"]:
        headers["Authorization"] = f"Bearer {cfg['token']}"

    resp = _session.post(
        cfg["url"] + path,
        json=payload,
        headers=headers,
        timeout=timeout or cfg["timeout"] or LOCAL_TIMEOUT,
    )
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("error") or resp.text[:200]
        except Exception:
            detail = resp.text[:200]
        raise RuntimeError(f"HTTP {resp.status_code}: {detail}")
    data = resp.json()
    _mark_ok()
    return data


def analyze(state):
    cfg = _cfg()
    payload = {
        "state": _sanitize(state),
        "full_match": cfg["full_match"],
        "client_version": "1",
    }
    try:
        return _post("/v1/analyze", payload)
    except Exception as e:
        _mark_error(e)
        raise


def llm_analyze(state, prompt=None, max_tokens=1200, temperature=0.6):
    cfg = _cfg()
    payload = {
        "state": _sanitize(state),
        "prompt": prompt,
        "full_match": cfg["full_match"],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    try:
        return _post("/v1/llm", payload, timeout=max(5.0, cfg["timeout"]))
    except Exception as e:
        _mark_error(e)
        raise


def health():
    cfg = _cfg()
    if not cfg["url"]:
        return {"ok": False, "error": "URL не задан"}
    try:
        headers = {"Authorization": f"Bearer {cfg['token']}"} if cfg["token"] else {}
        resp = _session.get(
            cfg["url"] + "/health",
            headers=headers,
            timeout=min(2.0, cfg["timeout"]),
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        _mark_ok()
        return data
    except Exception as e:
        _mark_error(e)
        return {"ok": False, "error": str(e)}
