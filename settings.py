"""Загрузка и сохранение config.json.

Файл создаётся автоматически при первом запуске, поэтому пользователю не
нужно ничего настраивать вручную. Ключ DeepSeek сюда больше не вшит: его
можно задать в меню программы или переменной окружения DEEPSEEK_API_KEY.
"""

from __future__ import annotations

import copy
import json
import os

import paths

CONFIG_PATH = paths.CONFIG_PATH

DEFAULTS = {
    "overlay": {
        "x": 1500,
        "y": 350,
        "width": 420,
        "height": 600,
        "opacity": 0.85,
        "font_size": 10,
        "enabled": True,
    },
    "purchase_window": {
        "x": 50,
        "y": 400,
        "width": 440,
        "height": 600,
        "opacity": 0.85,
        "enabled": True,
    },
    "kda_window": {
        "x": 1000,
        "y": 400,
        "width": 500,
        "height": 460,
        "opacity": 0.9,
        "enabled": True,
    },
    "blocks": {
        "timings": True,
        "threats": True,
        "general": True,
    },
    "tts": {
        "enabled": True,
        "volume": 0.9,
        "rate": 180,
    },
    "hotkeys": {
        "menu_key": "delete",
        "overlay_key": "f5",
        "purchase_key": "f6",
        "kda_key": "f7",
        "analysis_key": "f8",
    },
    "gsi": {
        "port": 3000,
        "token": "",
        "autoconfigure": True,
    },
    "app": {
        "first_run": True,
        "check_patch_on_start": True,
        "steam_account_id": "",
        # Патч, под который актуальны захардкоженные билды/закупы.
        "data_patch": "7.41f",
        # true — только встроенные справочники и локальный кеш (без сети).
        # false — программа сама ходит в OpenDota/Valve (сервер не нужен).
        "offline": False,
    },
    "server": {
        "mode": "local",  # local | remote
        "url": "",
        "token": "",
        "full_match": False,
        "fallback_local": True,
        "timeout": 1.5,
    },
    "ai": {
        "provider": "deepseek",
        "deepseek_api_key": "",
        "deepseek_model": "deepseek-chat",
        "deepseek_base_url": "https://api.deepseek.com",
        "gemini_api_key": "",
        "gemini_model": "gemini-2.0-flash",
        "language": "ru",
        "auto_analyze_on_match_end": False,
    },
}


def _merge(defaults, data):
    """Рекурсивно дополняет data недостающими ключами из defaults."""
    if not isinstance(defaults, dict):
        return data
    if not isinstance(data, dict):
        return copy.deepcopy(defaults)

    result = copy.deepcopy(data)
    for key, value in defaults.items():
        if key not in result:
            result[key] = copy.deepcopy(value)
        else:
            result[key] = _merge(value, result[key])
    return result


def load():
    paths.ensure_dirs()
    if not CONFIG_PATH.exists():
        save(DEFAULTS)
        return copy.deepcopy(DEFAULTS)

    try:
        raw = CONFIG_PATH.read_text(encoding="utf-8").strip()
        data = json.loads(raw) if raw else {}
        merged = _merge(DEFAULTS, data)
    except Exception as e:
        print(f"[settings] ошибка чтения config.json: {e}")
        return copy.deepcopy(DEFAULTS)

    # Ключ из переменной окружения имеет приоритет и не требует файла.
    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if env_key and not merged["ai"].get("deepseek_api_key"):
        merged["ai"]["deepseek_api_key"] = env_key

    return merged


def save(data):
    paths.ensure_dirs()
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    try:
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, CONFIG_PATH)
    except Exception as e:
        print(f"[settings] ошибка записи config.json: {e}")
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass


def get(section, key=None):
    data = load()
    if key:
        return data.get(section, {}).get(key)
    return data.get(section, {})


def set_value(section, key, value):
    data = load()
    data.setdefault(section, {})[key] = value
    save(data)
