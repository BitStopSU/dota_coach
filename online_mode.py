"""Управление работой с сетью.

По умолчанию программа работает онлайн без какого-либо сервера пользователя:
сама ходит в OpenDota / dotaconstants / Valve и кеширует ответы. В офлайн-
режиме используются только встроенные справочники и локальный кеш.
"""

from __future__ import annotations

import os

import settings

_TRUE = {"1", "true", "yes", "on"}


def is_offline():
    env = os.environ.get("DOTA_COACH_OFFLINE", "").strip().lower()
    if env in _TRUE:
        return True
    return bool((settings.get("app", "offline") or False))


def network_enabled():
    return not is_offline()


def describe():
    return "офлайн" if is_offline() else "онлайн"
