"""Доступ к встроенным справочникам ( работают без интернета )."""

from __future__ import annotations

import json
from functools import lru_cache

import paths


@lru_cache(maxsize=None)
def load_json(name: str):
    """Вернуть JSON из папки data; при отсутствии — пустой dict."""
    path = paths.DATA_RESOURCES_DIR / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[data] не удалось прочитать {path}: {e}")
        return {}


def heroes():
    return load_json("heroes.json")


def items():
    return load_json("items.json")
