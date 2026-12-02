"""Общий HTTP-клиент с дисковым кешем для standalone-режима."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

import requests

import online_mode
import paths

_session = requests.Session()
_session.headers.update(
    {"User-Agent": "DotaCoach/1.1 (+https://github.com/BitStopSU/dota_coach)"}
)

_lock = threading.RLock()
_conn = None
_rate_lock = threading.Lock()
_last = 0.0
MIN_INTERVAL = 0.25


def _db():
    global _conn
    if _conn is None:
        paths.ensure_dirs()
        _conn = sqlite3.connect(str(paths.API_CACHE_DB), check_same_thread=False)
        _conn.execute(
            """
            CREATE TABLE IF NOT EXISTS api_cache (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                fetched_at INTEGER NOT NULL,
                ttl INTEGER NOT NULL
            )
            """
        )
        _conn.commit()
    return _conn


def _key(url, params):
    raw = url + "?" + json.dumps(params or {}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cached(url, params=None, ttl=300):
    if not online_mode.network_enabled():
        return None
    try:
        with _lock:
            row = _db().execute(
                "SELECT value, fetched_at FROM api_cache WHERE key = ?",
                (_key(url, params),),
            ).fetchone()
        if not row:
            return None
        if time.time() - int(row[1]) > ttl:
            return None
        return json.loads(row[0])
    except Exception:
        return None


def _store(key, value, ttl):
    try:
        with _lock:
            _db().execute(
                """
                INSERT INTO api_cache(key, value, fetched_at, ttl)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    fetched_at = excluded.fetched_at,
                    ttl = excluded.ttl
                """,
                (key, json.dumps(value, ensure_ascii=False), int(time.time()), int(ttl)),
            )
            _conn.commit()
    except Exception as e:
        print(f"[api-cache] ошибка записи: {e}")


def _throttle():
    global _last
    with _rate_lock:
        wait = MIN_INTERVAL - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()


def get_json(url, params=None, ttl=300, timeout=8, retries=1, allow_offline=True):
    """Вернуть (данные, мета) или (None, мета)."""
    key = _key(url, params)
    fresh = cached(url, params, ttl)
    if fresh is not None:
        return fresh, {"cached": True, "stale": False}

    if not online_mode.network_enabled():
        if allow_offline:
            try:
                with _lock:
                    row = _db().execute(
                        "SELECT value, fetched_at FROM api_cache WHERE key = ?",
                        (key,),
                    ).fetchone()
                if row:
                    return json.loads(row[0]), {
                        "cached": True,
                        "stale": True,
                        "age": int(time.time()) - int(row[1]),
                    }
            except Exception:
                pass
        return None, {"cached": False, "stale": False, "offline": True}

    last_error = None
    for attempt in range(retries + 1):
        _throttle()
        try:
            resp = _session.get(url, params=params, timeout=timeout)
            if resp.status_code == 429 or resp.status_code >= 500:
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()
            value = resp.json()
            _store(key, value, ttl)
            return value, {"cached": False, "stale": False}
        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(1.0)

    try:
        with _lock:
            row = _db().execute(
                "SELECT value, fetched_at FROM api_cache WHERE key = ?", (key,)
            ).fetchone()
        if row:
            return json.loads(row[0]), {
                "cached": True,
                "stale": True,
                "age": int(time.time()) - int(row[1]),
            }
    except Exception:
        pass

    return None, {"cached": False, "stale": False, "error": str(last_error)}


def status():
    try:
        with _lock:
            count = _db().execute("SELECT COUNT(*) FROM api_cache").fetchone()[0]
        return {"entries": int(count), "path": str(paths.API_CACHE_DB)}
    except Exception as e:
        return {"error": str(e)}
