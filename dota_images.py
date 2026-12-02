"""Загрузка иконок героев и предметов.

Загрузка идёт в фоновом потоке: первый тик оверлея не должен зависать на
HTTP-запросах. Иконка появится через секунду-две после первого показа.
"""

from __future__ import annotations

import threading

import requests

import online_mode
import paths

_hero_cache = {}
_item_cache = {}
_pending = set()
_lock = threading.Lock()

IMAGES_DIR = paths.IMAGES_DIR
paths.ensure_dirs()

HERO_CDN = "https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react/heroes/{}.png"
ITEM_CDN = "https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react/items/{}_lg.png"
ITEM_CDN_FALLBACK = "https://media.steampowered.com/apps/dota2/images/items/{}_lg.png"

TIMEOUT = 6


def _download(path, urls, key, kind):
    try:
        if not online_mode.network_enabled():
            return
        for url in urls:
            try:
                resp = requests.get(url, timeout=TIMEOUT)
                if resp.status_code == 200 and len(resp.content) > 500:
                    path.write_bytes(resp.content)
                    break
            except Exception as e:
                print(f"[images] ошибка загрузки {kind} {key}: {e}")
    finally:
        with _lock:
            _pending.discard((kind, key))


def _bundled(filename):
    """Иконка, поставляемая вместе с программой (работает офлайн)."""
    src = paths.RESOURCE_DIR / "images" / filename
    return src if src.exists() else None


def _ensure_local(filename):
    """Вернуть путь к иконке в IMAGES_DIR, при необходимости скопировав бандл."""
    target = IMAGES_DIR / filename
    if target.exists():
        return target
    src = _bundled(filename)
    if src is None:
        return None
    try:
        target.write_bytes(src.read_bytes())
        return target
    except Exception:
        return src


def _start(path, urls, key, kind):
    with _lock:
        if (kind, key) in _pending:
            return
        _pending.add((kind, key))
    threading.Thread(
        target=_download, args=(path, urls, key, kind), daemon=True
    ).start()


def hero_image_path(hero_name):
    if not hero_name:
        return None

    key = hero_name.replace("npc_dota_hero_", "")
    if key in _hero_cache:
        return _hero_cache[key]

    path = _ensure_local(f"hero_{key}.png")
    if path is None:
        path = IMAGES_DIR / f"hero_{key}.png"
        _start(path, [HERO_CDN.format(key)], key, "hero")
        return None

    _hero_cache[key] = str(path)
    return str(path)


def item_image_path(item_name):
    if not item_name:
        return None

    key = item_name.replace("item_", "")
    if key in _item_cache:
        return _item_cache[key]

    path = _ensure_local(f"item_{key}.png")
    if path is None:
        path = IMAGES_DIR / f"item_{key}.png"
        _start(
            path,
            [ITEM_CDN.format(key), ITEM_CDN_FALLBACK.format(key)],
            key,
            "item",
        )
        return None

    _item_cache[key] = str(path)
    return str(path)
