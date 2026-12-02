"""Проверка актуальности патча Dota 2.

Официальный фид Valve отдаёт патчи в хронологическом порядке (первым идёт
самый старый), поэтому «последний» — это запись с максимальным
``patch_timestamp``, а не первая в списке.

В офлайн-режиме используется только локальный кеш, сеть не трогается.
"""

from __future__ import annotations

import json
import time

import api_client
import online_mode
import paths

FEED_URL = "https://www.dota2.com/datafeed/patchnoteslist?language=english"

#: Раз в сутки достаточно; при ошибке сети остаётся последний известный патч.
CACHE_TTL = 24 * 60 * 60
#: Патч, под который собраны встроенные данные (fallback без сети).
FALLBACK_PATCH = "7.42a"


def _read_cache():
    try:
        raw = paths.PATCH_CACHE_PATH.read_text(encoding="utf-8").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_cache(data):
    try:
        paths.ensure_dirs()
        paths.PATCH_CACHE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        print(f"[patch] не удалось сохранить кеш: {e}")


def fetch_latest_patch(timeout=8):
    """Вернуть номер последнего патча или None при ошибке/офлайне."""
    if not online_mode.network_enabled():
        return None
    data, meta = api_client.get_json(FEED_URL, ttl=CACHE_TTL, timeout=timeout)
    if not isinstance(data, dict):
        return None
    patches = data.get("patches") or []
    if not patches:
        return None
    latest = max(patches, key=lambda p: p.get("patch_timestamp", 0) or 0)
    return latest.get("patch_number")


def refresh():
    """Обновить кеш (если сеть доступна). Возвращает патч или None."""
    latest = fetch_latest_patch()
    cache = _read_cache()
    if latest:
        cache["version"] = latest
        cache["checked_at"] = int(time.time())
        _write_cache(cache)
    return latest


def cached_patch():
    return _read_cache().get("version")


def checked_at():
    return _read_cache().get("checked_at")


def status(data_patch=None, refresh_if_missing=True, max_age=CACHE_TTL):
    """Сводка для интерфейса. В офлайне берём последний известный патч."""
    cache = _read_cache()
    latest = cache.get("version")
    if refresh_if_missing and online_mode.network_enabled():
        checked = cache.get("checked_at") or 0
        stale = (time.time() - checked) > max_age
        if latest is None or stale:
            refreshed = refresh()
            if refreshed:
                latest = refreshed
            cache = _read_cache()

    if data_patch is None:
        import settings
        data_patch = settings.get("app", "data_patch")

    if not latest:
        # В офлайне показываем встроенный патч, но честно помечаем режим.
        latest = FALLBACK_PATCH

    return {
        "latest": latest,
        "data_patch": data_patch,
        "outdated": bool(latest and data_patch and latest != data_patch),
        "checked_at": cache.get("checked_at") or checked_at(),
        "offline": online_mode.is_offline(),
    }


def format_status(info=None):
    info = info or status()
    if not info.get("latest"):
        return "Патч Dota 2: нет данных"
    line = f"Dota 2: {info['latest']}  ·  данные билдов: {info['data_patch'] or '—'}"
    if info.get("offline"):
        line += "  ·  офлайн"
    if info.get("outdated"):
        line += "  ⚠ данные могут быть устаревшими"
    return line
