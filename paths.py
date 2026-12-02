"""Единые пути приложения.

Все файлы ищутся относительно каталога с кодом (main.py), а не текущей
рабочей директории. Поэтому программу можно запускать двойным кликом из
любой папки. Если каталог доступен только для чтения (например,
``C:\\\\Program Files``), данные автоматически переносятся в профиль
пользователя.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "DotaCoach"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = _app_dir()

#: В onefile-сборке PyInstaller распаковывает ресурсы во временную папку.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", "") or APP_DIR).resolve()


def _is_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def _user_data_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME

    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


#: Каталог, куда пишутся config.json, логи, картинки и кеш.
DATA_DIR = APP_DIR if _is_writable(APP_DIR) else _user_data_dir()

CONFIG_PATH = DATA_DIR / "config.json"
LOGS_DIR = DATA_DIR / "logs"
IMAGES_DIR = DATA_DIR / "images"
CACHE_DIR = DATA_DIR / "cache"
API_CACHE_DB = CACHE_DIR / "api_cache.sqlite3"
MATCH_HISTORY_DB = DATA_DIR / "match_history.sqlite3"
PATCH_CACHE_PATH = CACHE_DIR / "current_patch.json"
LOCK_PATH = DATA_DIR / "dota_coach.lock"

#: Ресурсы, которые поставляются вместе с программой (только для чтения).
DATA_RESOURCES_DIR = RESOURCE_DIR / "data"
#: Шаблон GSI-конфига, который лежит рядом с программой (для справки).
GSI_TEMPLATE_PATH = RESOURCE_DIR / "gamestate_integration_coach.cfg"


def ensure_dirs() -> None:
    for folder in (DATA_DIR, LOGS_DIR, IMAGES_DIR, CACHE_DIR):
        folder.mkdir(parents=True, exist_ok=True)
